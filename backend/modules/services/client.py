# SPDX-License-Identifier: LicenseRef-ABPM
"""Wywołanie operacji usługi z argumentami JSON (od agenta przez MCP albo z podglądu w UI).

Źródło pomocników: xbpm ``integration_api/client.py`` (``xml_to_obj``, ``parse_body``,
``_encode_segment``, ``_check_path``, ``_check_soap_fault``, limity). Bez szablonów i KMD.
Poświadczenie dołączane tylko do żądań pod adres bazowy usługi (ścieżka operacji jest względna).
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, unquote, urlsplit

import httpx
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from app.core.outbound import MAX_RESPONSE_BYTES, HttpFactory, OutboundDenied
from app.core.redaction import redact_message
from modules import files
from modules.credentials import ResolvedCredential
from modules.services.auth import TokenCache, apply_auth
from modules.services.errors import ServiceCallError
from modules.services.spec import BODY_ARG, OperationDef

MAX_TEXT_CHARS = 100_000
SOAP_NS = {
    "1.1": "http://schemas.xmlsoap.org/soap/envelope/",
    "1.2": "http://www.w3.org/2003/05/soap-envelope",
}


@dataclass
class CallResult:
    status: int
    ok: bool
    content_type: str
    body: Any
    elapsed_ms: int
    #: bajty odpowiedzi binarnej (obraz, PDF); ``body`` jest wtedy puste, a brama zapisuje plik
    raw: bytes | None = None
    #: nazwa pliku z ostatniego członu adresu (np. ``404`` z ``https://http.cat/404``)
    file_name: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "ok": self.ok,
            "content_type": self.content_type,
            "body": self.body,
            "elapsed_ms": self.elapsed_ms,
        }


def xml_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )


def xml_to_obj(element: Any) -> Any:
    """Prosta konwersja XML → dict/tekst (bez przestrzeni nazw)."""
    tag = element.tag.rsplit("}", 1)[-1]
    children = list(element)
    if not children:
        return (
            {tag: (element.text or "").strip()}
            if not element.attrib
            else {tag: {"@": dict(element.attrib), "#text": (element.text or "").strip()}}
        )
    out: dict[str, Any] = {}
    for child in children:
        for key, value in xml_to_obj(child).items():
            if key in out:
                out[key] = [*out[key], value] if isinstance(out[key], list) else [out[key], value]
            else:
                out[key] = value
    return {tag: out}


def _cut_text(text: str) -> str:
    """Długi tekst, który nie jest JSON ani XML, z dopiskiem, że to nie całość."""
    if len(text) <= MAX_TEXT_CHARS:
        return text
    return f"{text[:MAX_TEXT_CHARS]}\n…(ucięta odpowiedź: pokazano {MAX_TEXT_CHARS} z {len(text)} znaków)"


def parse_body(content: bytes, content_type: str) -> Any:
    if not content:
        return None
    ctype = content_type.split(";")[0].strip().lower()
    text = content.decode("utf-8", errors="replace")
    if ctype.endswith("json") or text.lstrip()[:1] in "{[":
        try:
            return json.loads(text)
        except (ValueError, RecursionError):
            return _cut_text(text)
    if ctype.endswith("xml") or text.lstrip().startswith("<"):
        try:
            return xml_to_obj(ElementTree.fromstring(content))
        except (DefusedXmlException, ElementTree.ParseError, RecursionError):
            return _cut_text(text)
    return _cut_text(text)


def _soap_fault(body: Any) -> str | None:
    def find(obj: Any) -> str | None:
        if isinstance(obj, dict):
            if "Fault" in obj:
                fault = obj["Fault"]
                if isinstance(fault, dict):
                    text = fault.get("faultstring") or fault.get("Reason") or fault.get("Text")
                    return str(text) if text else "SOAP Fault"
                return "SOAP Fault"
            for v in obj.values():
                if (r := find(v)) is not None:
                    return r
        return None

    return find(body)


def check_value(schema: dict[str, Any], value: Any) -> str | None:
    """Podstawowa kontrola wartości względem schematu parametru (typ, lista dozwolonych, zakres, długość, elementy listy).
    Zwraca opis problemu dla człowieka albo ``None``."""
    kind = schema.get("type")
    if kind == "array":
        if not isinstance(value, list):
            return "oczekiwano listy."
        for item in value:
            if (problem := check_value(schema.get("items") or {}, item)) is not None:
                return problem
        return None
    if kind in ("integer", "number"):
        if isinstance(value, str):  # liczba podana tekstem (np. z formularza) — sprawdź jako liczbę
            try:
                value = float(value) if kind == "number" else int(value)
            except ValueError:
                return "oczekiwano liczby."
        if isinstance(value, bool) or not isinstance(value, int | float):
            return "oczekiwano liczby."
        if kind == "integer" and isinstance(value, float) and not value.is_integer():
            return "oczekiwano liczby całkowitej."
        low, high = schema.get("minimum"), schema.get("maximum")
        if isinstance(low, int | float) and value < low:
            return f"najmniejsza dozwolona wartość to {low}."
        if isinstance(high, int | float) and value > high:
            return f"największa dozwolona wartość to {high}."
    elif kind == "boolean":
        if not isinstance(value, bool):
            return "oczekiwano wartości tak/nie."
    elif kind == "string" or kind is None:
        if kind == "string" and not isinstance(value, str):
            return "oczekiwano tekstu."
        max_len = schema.get("maxLength")
        if isinstance(value, str) and isinstance(max_len, int) and len(value) > max_len:
            return f"najwyżej {max_len} znaków."
    options = schema.get("enum")
    if isinstance(options, list) and value not in options:
        return "dozwolone wartości: " + ", ".join(str(o) for o in options) + "."
    return None


def _encode_segment(value: Any) -> str:
    text = value if isinstance(value, str) else json.dumps(value)
    if text.strip() in (".", ".."):
        raise ServiceCallError("Niedozwolona wartość w ścieżce wywołania.", code="service.bad_args")
    return quote(text, safe="")


def _scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False) if isinstance(value, dict | list) else str(value)


def _xml_fields(value: Any) -> str:
    if isinstance(value, dict):
        out = []
        for k, v in value.items():
            tag = str(k)
            if not tag.replace("_", "").replace("-", "").isalnum():
                raise ServiceCallError(f"Niedozwolona nazwa pola: {tag}", code="service.bad_args")
            out.append(f"<{tag}>{_xml_fields(v)}</{tag}>")
        return "".join(out)
    if isinstance(value, list):
        return "".join(_xml_fields(v) for v in value)
    return xml_escape(_scalar(value)) if value is not None else ""


def _set_header(headers: dict[str, str], name: str, value: str) -> None:
    """Nagłówki nie rozróżniają wielkości liter: nowa wartość zastępuje poprzednią."""
    for old in [k for k in headers if k.lower() == name.lower()]:
        del headers[old]
    headers[name] = value


def build_request(
    base_url: str,
    op: OperationDef,
    args: dict[str, Any],
    service_headers: dict[str, str] | None = None,
) -> tuple[str, str, dict[str, str], dict[str, Any], bytes | None]:
    """(metoda, adres, nagłówki, parametry zapytania, treść). Brak wymaganych → błąd ludzki."""
    unknown = (
        set(args)
        - {p.name for p in op.params if p.fixed is None}
        - ({BODY_ARG} if op.body_schema else set())
    )
    if unknown:
        raise ServiceCallError(f"Nieznany parametr: {sorted(unknown)[0]}.", code="service.bad_args")
    args = {**args, **{p.name: p.fixed for p in op.params if p.fixed is not None}}
    for p in op.params:
        if p.required and args.get(p.name) in (None, ""):
            raise ServiceCallError(
                f"Brak wymaganego parametru „{p.name}”.", code="service.bad_args"
            )
        if args.get(p.name) is not None and p.fixed is None:
            problem = check_value(p.schema_, args[p.name])
            if problem:
                raise ServiceCallError(f"Parametr „{p.name}”: {problem}", code="service.bad_args")
    if op.body_required and args.get(BODY_ARG) is None:
        raise ServiceCallError("Brak treści żądania („body”).", code="service.bad_args")
    path = op.path
    headers: dict[str, str] = {"Accept": "application/json, application/xml;q=0.9, */*;q=0.5"}
    for name, fixed in {**(service_headers or {})}.items():
        _set_header(headers, name, fixed)
    for name, fixed in op.headers.items():
        _set_header(headers, name, fixed)
    query: dict[str, Any] = {}
    for p in op.params:
        value = args.get(p.name)
        if value is None:
            continue
        if p.location == "path":
            path = path.replace("{" + p.name + "}", _encode_segment(value))
        elif p.location == "query":
            if isinstance(value, list):
                items = [_scalar(v) for v in value]
                query[p.name] = ",".join(items) if p.style == "csv" else items
            else:
                query[p.name] = _scalar(value)
        else:
            text = _scalar(value)
            if "\r" in text or "\n" in text:
                raise ServiceCallError("Niedozwolona wartość nagłówka.", code="service.bad_args")
            _set_header(headers, p.name, text)
    if any(seg in (".", "..") for seg in path.split("/")):
        raise ServiceCallError("Niedozwolona ścieżka wywołania.", code="service.bad_args")
    url = base_url.rstrip("/") + ("/" + path.lstrip("/") if path else "")
    content: bytes | None = None
    body = args.get(BODY_ARG)
    if op.protocol == "soap" and op.soap is not None:
        ns = xml_escape(op.soap.namespace)
        inner = f'<{op.soap.operation} xmlns="{ns}">{_xml_fields(body or {})}</{op.soap.operation}>'
        env = SOAP_NS[op.soap.version]
        content = (
            f'<?xml version="1.0" encoding="utf-8"?><soap:Envelope xmlns:soap="{env}">'
            f"<soap:Body>{inner}</soap:Body></soap:Envelope>"
        ).encode()
        if op.soap.version == "1.1":
            _set_header(headers, "Content-Type", "text/xml; charset=utf-8")
            headers["SOAPAction"] = f'"{op.soap.action}"'
        else:
            _set_header(
                headers,
                "Content-Type",
                f'application/soap+xml; charset=utf-8; action="{op.soap.action}"',
            )
    elif body is not None:
        content = json.dumps(body, ensure_ascii=False).encode()
        # własny typ (np. application/merge-patch+json) zostaje
        if not any(k.lower() == "content-type" for k in headers):
            headers["Content-Type"] = "application/json"
    return op.method, url, headers, query, content


def _safe_url(url: str) -> str:
    p = urlsplit(url)
    return f"{p.scheme}://{p.hostname}{p.path}"


async def _read_limited(resp: httpx.Response) -> bytes:
    chunks: list[bytes] = []
    size = 0
    async for chunk in resp.aiter_bytes():
        size += len(chunk)
        if size > MAX_RESPONSE_BYTES:
            raise ServiceCallError("Odpowiedź usługi jest zbyt duża.", code="service.too_large")
        chunks.append(chunk)
    return b"".join(chunks)


async def call(
    *,
    base_url: str,
    op: OperationDef,
    args: dict[str, Any],
    http: HttpFactory,
    timeout: float,
    credential: ResolvedCredential | None = None,
    tokens: TokenCache | None = None,
    service_headers: dict[str, str] | None = None,
) -> CallResult:
    method, url, headers, query, content = build_request(base_url, op, args, service_headers)
    started = time.monotonic()
    try:
        async with http.client(timeout=timeout) as client:
            signer = None
            if credential is not None:
                signer = await apply_auth(
                    credential, headers, query, client, tokens or TokenCache()
                )
            async with client.stream(
                method,
                url,
                headers=headers,
                params=query,
                content=content,
                auth=signer or httpx.USE_CLIENT_DEFAULT,
            ) as resp:
                raw = await _read_limited(resp)
                status, ctype = resp.status_code, resp.headers.get("content-type", "")
                answered = {k: v for k, v in resp.headers.items() if k.lower() != "set-cookie"}
    except OutboundDenied as exc:
        raise ServiceCallError(
            f"Adres usługi jest zablokowany: {exc.message}",
            technical=exc.technical,
            code="service.denied",
        ) from exc
    except httpx.TimeoutException as exc:
        raise ServiceCallError(
            "Usługa nie odpowiedziała w wyznaczonym czasie.",
            technical=_safe_url(url),
            retryable=True,
            code="service.timeout",
        ) from exc
    except httpx.HTTPError as exc:
        raise ServiceCallError(
            "Nie udało się połączyć z usługą. Sprawdź adres i dostępność serwera.",
            technical=f"{type(exc).__name__} {_safe_url(url)}",
            retryable=True,
            code="service.unreachable",
        ) from exc
    ok = 200 <= status < 300
    if raw and files.is_binary(ctype, raw):
        return CallResult(
            status=status,
            ok=ok,
            content_type=ctype.split(";")[0].strip() or "application/octet-stream",
            body=None,
            elapsed_ms=int((time.monotonic() - started) * 1000),
            raw=raw,
            file_name=unquote(urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1]) or "odpowiedz",
        )
    # HEAD i OPTIONS odpowiadają nagłówkami, nie treścią
    body = (
        answered
        if method == "HEAD" or (method == "OPTIONS" and not raw)
        else parse_body(raw, ctype)
    )
    if op.protocol == "soap" and (fault := _soap_fault(body)) is not None:
        ok = False
        body = {"fault": redact_message(fault), "response": body}
    return CallResult(
        status=status,
        ok=ok,
        content_type=ctype.split(";")[0].strip(),
        body=body,
        elapsed_ms=int((time.monotonic() - started) * 1000),
    )
