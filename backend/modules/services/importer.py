# SPDX-License-Identifier: LicenseRef-ABPM
"""Import definicji usługi: OpenAPI 3 / Swagger 2 (JSON lub YAML) albo WSDL — format wykrywany sam.

Źródło: xbpm ``integration_api/catalog.py`` (``import_openapi``, ``import_wsdl``, ``_deref``,
``_ident``, limity). Zmiany: wynik to ``OperationDef`` z pełnym JSON Schema parametrów i treści
(``$ref`` rozwiązane), Swagger 2, WSDL document/literal (pola z ``xs:element``), wykrywanie formatu.
"""

from __future__ import annotations

import copy
import re
from typing import Any
from urllib.parse import urljoin

import yaml
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
from pydantic import ValidationError

from app.core.errors import DomainError
from modules.services.examples import example_for
from modules.services.spec import OperationDef, guess_read_only

MAX_IMPORT_BYTES = 2_000_000
MAX_OPERATIONS = 300
MAX_SCHEMA_DEPTH = 14
MAX_SCHEMA_NODES = 2000
HTTP_METHODS = ("get", "post", "put", "patch", "delete")


def _invalid(message: str, technical: str | None = None) -> DomainError:
    return DomainError("services.import_invalid", message, technical=technical, status_code=422)


def ident(raw: str) -> str:
    out = re.sub(r"[^a-z0-9_]", "_", re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(raw)).lower())
    out = re.sub(r"_+", "_", out).strip("_") or "op"
    return out if out[0].isalpha() else "op_" + out


def _op_name(raw: str, taken: dict[str, Any]) -> str:
    base = ident(raw)[:60]
    name, i = base, 2
    while name in taken:
        name, i = f"{base}_{i}", i + 1
    return name


class _Resolver:
    """Rozwiązuje lokalne ``$ref`` (``#/...``) w schematach; cykle i nadmiar → ogólny obiekt."""

    def __init__(self, doc: dict[str, Any], keep_examples: bool = False) -> None:
        self.doc = doc
        self.nodes = 0
        self.keep_examples = keep_examples

    def _lookup(self, ref: str) -> Any:
        if not ref.startswith("#/"):
            return None
        node: Any = self.doc
        for part in ref[2:].split("/"):
            key = part.replace("~1", "/").replace("~0", "~")
            node = node.get(key) if isinstance(node, dict) else None
        return node

    def resolve(self, schema: Any, depth: int = 0, trail: tuple[str, ...] = ()) -> Any:
        if not isinstance(schema, dict | list):
            return schema
        self.nodes += 1
        if depth > MAX_SCHEMA_DEPTH or self.nodes > MAX_SCHEMA_NODES:
            return {"type": "object"}
        if isinstance(schema, list):
            return [self.resolve(x, depth + 1, trail) for x in schema]
        if not isinstance(schema, dict):
            return schema
        if "$ref" in schema:
            ref = str(schema["$ref"])
            if ref in trail:
                return {"type": "object"}
            target = self._lookup(ref)
            if not isinstance(target, dict):
                return {"type": "object"}
            return self.resolve(target, depth, (*trail, ref))
        return {
            k: self.resolve(v, depth + 1, trail)
            for k, v in schema.items()
            if k
            not in (
                ("xml", "externalDocs", "discriminator")
                if self.keep_examples
                else ("xml", "example", "examples", "externalDocs", "discriminator")
            )
        }

    def shallow(self, value: Any) -> dict[str, Any]:
        """Obiekt bez rozwijania zagnieżdżeń: tylko łańcuch ``$ref`` na samym wierzchu."""
        for _ in range(10):
            if isinstance(value, dict) and "$ref" in value:
                value = self._lookup(str(value["$ref"]))
            else:
                break
        return value if isinstance(value, dict) else {}

    def obj(self, value: Any) -> dict[str, Any]:
        """Obiekt OpenAPI (parametr, requestBody), który sam może być ``$ref``."""
        out = self.resolve(value)
        return out if isinstance(out, dict) else {}


def _media(resp: dict[str, Any], swagger2: bool) -> tuple[Any, Any]:
    """Schemat i gotowy przykład z odpowiedzi (Swagger 2: ``schema`` i ``examples``, OpenAPI 3: ``content``)."""
    if swagger2:
        examples = resp.get("examples")
        sample = next(iter(examples.values()), None) if isinstance(examples, dict) else None
        return resp.get("schema"), sample
    content = resp.get("content")
    if not isinstance(content, dict) or not content:
        return None, None
    media = content.get("application/json") or next(iter(content.values()))
    if not isinstance(media, dict):
        return None, None
    sample = media.get("example")
    named = media.get("examples")
    if sample is None and isinstance(named, dict) and named:
        first = next(iter(named.values()))
        sample = first.get("value") if isinstance(first, dict) else None
    return media.get("schema"), sample


def _response_pair(
    op: dict[str, Any], r: _Resolver, rx: _Resolver, swagger2: bool
) -> dict[str, Any]:
    """Schemat i przykład odpowiedzi poprawnej (pierwsze 2xx) oraz błędu (pierwsze 4xx, 5xx albo ``default``)."""
    responses = op.get("responses")
    if not isinstance(responses, dict):
        return {}
    codes = sorted(str(c) for c in responses)
    picks = {
        "response": next((c for c in codes if c.startswith("2")), None),
        "error": next(
            (c for c in codes if c[:1] in "45"), "default" if "default" in codes else None
        ),
    }
    out: dict[str, Any] = {}
    for prefix, code in picks.items():
        if code is None:
            continue
        resp = rx.obj(responses[code])
        schema, sample = _media(resp, swagger2)
        if schema is None and sample is None:
            continue
        plain = r.resolve(_media(r.obj(responses[code]), swagger2)[0])
        if plain:
            out[f"{prefix}_schema"] = plain
        value = sample if sample is not None else example_for(schema)
        if value is not None:
            out[f"{prefix}_example"] = value
    return out


def _schema_from_swagger_param(p: dict[str, Any]) -> dict[str, Any]:
    keys = ("type", "format", "enum", "items", "default", "minimum", "maximum", "pattern")
    schema = {k: copy.deepcopy(p[k]) for k in keys if k in p}
    return schema or {"type": "string"}


def _base_url(doc: dict[str, Any], source_url: str | None) -> str:
    if "swagger" in doc:
        host = str(doc.get("host") or "")
        if not host:
            return urljoin(source_url, str(doc.get("basePath") or "/")) if source_url else ""
        scheme = (doc.get("schemes") or ["https"])[0]
        return f"{scheme}://{host}{doc.get('basePath') or ''}".rstrip("/")
    servers = doc.get("servers") or []
    if not servers or not isinstance(servers[0], dict):
        return ""
    server = servers[0]
    url = str(server.get("url") or "")
    for var, spec in (server.get("variables") or {}).items():
        if isinstance(spec, dict) and "default" in spec:
            url = url.replace("{" + var + "}", str(spec["default"]))
    if url and "://" not in url and source_url:
        url = urljoin(source_url, url)
    return url.rstrip("/")


def import_openapi(doc: dict[str, Any], source_url: str | None = None) -> dict[str, Any]:
    swagger2 = "swagger" in doc
    r = _Resolver(doc)
    rx = _Resolver(doc, keep_examples=True)
    operations: dict[str, Any] = {}
    total = 0
    for path, raw_item in (doc.get("paths") or {}).items():
        item = r.shallow(raw_item)  # tylko ``$ref`` ścieżki, treść operacji rozwiązujemy osobno
        shared = item.get("parameters") or []
        for method in HTTP_METHODS:
            op = item.get(method)
            if not isinstance(op, dict):
                continue
            total += 1
            if len(operations) >= MAX_OPERATIONS:
                continue
            r.nodes = rx.nodes = 0  # limit węzłów liczy się osobno dla każdej operacji
            name = _op_name(op.get("operationId") or f"{method}_{path}", operations)
            params: list[dict[str, Any]] = []
            body_schema: dict[str, Any] | None = None
            body_required = False
            seen: set[tuple[str, str]] = set()
            for raw_p in [*op.get("parameters", []), *shared]:  # parametr operacji wygrywa
                p = r.obj(raw_p)
                where, pname = p.get("in"), str(p.get("name") or "")
                if not pname or (where, pname) in seen:
                    continue
                seen.add((str(where), pname))
                if swagger2 and where == "body":
                    body_schema = r.obj(p.get("schema") or {"type": "object"})
                    body_required = bool(p.get("required"))
                    continue
                if where not in ("path", "query", "header"):
                    continue
                if where == "header" and pname.lower() in (
                    "authorization",
                    "content-type",
                    "accept",
                ):
                    continue
                schema = _schema_from_swagger_param(p) if swagger2 else r.obj(p.get("schema"))
                params.append(
                    {
                        "name": pname,
                        "location": where,
                        "required": bool(p.get("required", where == "path")),
                        "description": str(p.get("description") or "")[:1000],
                        "schema": schema or {"type": "string"},
                    }
                )
            if not swagger2 and op.get("requestBody"):
                rb = r.obj(op["requestBody"])
                content = rb.get("content") or {}
                ctype = next((c for c in content if "json" in c), None)
                if ctype is not None:
                    body_schema = r.obj((content.get(ctype) or {}).get("schema")) or {
                        "type": "object"
                    }
                    body_required = bool(rb.get("required"))
            operations[name] = {
                "title": str(op.get("summary") or op.get("operationId") or name)[:200],
                "description": str(op.get("description") or op.get("summary") or "")[:2000],
                "protocol": "rest",
                "method": method.upper(),
                "path": str(path),
                "params": params,
                "body_schema": body_schema,
                "body_required": body_required,
                "read_only": guess_read_only(method.upper(), name),
                **_response_pair(op, r, rx, swagger2),
            }
    info = doc.get("info") or {}
    return {
        "format": "swagger2" if swagger2 else "openapi",
        "title": str(info.get("title") or "")[:200],
        "base_url": _base_url(doc, source_url),
        "operations": operations,
        "total": total,
    }


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def import_wsdl(text: str) -> dict[str, Any]:
    try:
        root = ElementTree.fromstring(text.encode())
    except (ElementTree.ParseError, DefusedXmlException) as exc:
        raise _invalid("Nie udało się odczytać pliku WSDL.", type(exc).__name__) from exc
    if _local(root.tag) != "definitions":
        raise _invalid("To nie wygląda na definicję WSDL (brak „definitions”).")
    target_ns = root.get("targetNamespace", "")
    # document/literal: element schematu → nazwy pól (sequence/all)
    elements: dict[str, list[str]] = {}
    for el in root.iter():
        if _local(el.tag) != "element" or not el.get("name"):
            continue
        fields = [
            str(c.get("name") or c.get("ref", "").split(":")[-1])
            for c in el.iter()
            if c is not el and _local(c.tag) == "element" and (c.get("name") or c.get("ref"))
        ]
        elements.setdefault(str(el.get("name")), fields)
    messages: dict[str, list[tuple[str, str | None]]] = {}
    for m in (x for x in root if _local(x.tag) == "message"):
        messages[str(m.get("name"))] = [
            (str(p.get("name")), (p.get("element") or "").split(":")[-1] or None)
            for p in m
            if _local(p.tag) == "part"
        ]
    actions: dict[str, str] = {}
    version = "1.1"
    for binding in (b for b in root if _local(b.tag) == "binding"):
        for el in binding:
            if _local(el.tag) == "binding" and "soap12" in el.tag:
                version = "1.2"
            if _local(el.tag) == "operation":
                for sub in el:
                    if _local(sub.tag) == "operation":
                        actions[el.get("name", "")] = sub.get("soapAction", "")
    base_url = ""
    for svc in (x for x in root if _local(x.tag) == "service"):
        for port in svc:
            for addr in port:
                if _local(addr.tag) == "address" and not base_url:
                    base_url = addr.get("location", "")
    operations: dict[str, Any] = {}
    total = 0
    for pt in (x for x in root if _local(x.tag) == "portType"):
        for op in (o for o in pt if _local(o.tag) == "operation"):
            total += 1
            if len(operations) >= MAX_OPERATIONS:
                continue
            op_name = str(op.get("name", ""))
            msg = next(
                (i.get("message", "").split(":")[-1] for i in op if _local(i.tag) == "input"), ""
            )
            parts = messages.get(msg, [])
            wrapper, fields = op_name, [p for p, _ in parts]
            if len(parts) == 1 and parts[0][1] and parts[0][1] in elements:
                wrapper, fields = parts[0][1], elements[parts[0][1]]
            name = _op_name(op_name, operations)
            operations[name] = {
                "title": op_name[:200],
                "description": "",
                "protocol": "soap",
                "method": "POST",
                "path": "",
                "params": [],
                "body_schema": {
                    "type": "object",
                    "properties": {f: {"type": "string"} for f in fields},
                }
                if fields
                else None,
                "body_required": bool(fields),
                "soap": {
                    "operation": wrapper,
                    "namespace": target_ns,
                    "action": actions.get(op_name, ""),
                    "version": version,
                },
                "read_only": guess_read_only("POST", op_name, "soap"),
            }
    if not operations:
        raise _invalid("Nie znaleziono operacji w pliku WSDL.")
    return {
        "format": "wsdl",
        "title": str(root.get("name") or "")[:200],
        "base_url": base_url,
        "operations": operations,
        "total": total,
    }


def _validated(result: dict[str, Any]) -> dict[str, Any]:
    """Każda operacja przechodzi walidator; niepasujące są pomijane z informacją."""
    ok: dict[str, Any] = {}
    skipped: list[str] = []
    for name, raw in result["operations"].items():
        try:
            ok[name] = OperationDef.model_validate(raw).model_dump(by_alias=True)
        except ValidationError:
            skipped.append(name)
    if not ok:
        raise _invalid("Definicja nie zawiera operacji, które da się wywołać.")
    result["operations"] = ok
    result["skipped"] = skipped
    result["truncated"] = result["total"] > len(ok) + len(skipped)
    return result


def import_definition(text: str, source_url: str | None = None) -> dict[str, Any]:
    """Wykrywa format i importuje definicję. Błędy kształtu pliku → czytelny komunikat."""
    if len(text.encode()) > MAX_IMPORT_BYTES:
        raise _invalid("Plik definicji jest zbyt duży (maksymalnie 2 MB).")
    stripped = text.lstrip("﻿ \t\r\n")
    if not stripped:
        raise _invalid("Wklej definicję usługi, wskaż plik albo adres.")
    try:
        if stripped.startswith("<"):
            return _validated(import_wsdl(stripped))
        try:
            doc = yaml.safe_load(stripped)
        except yaml.YAMLError as exc:
            raise _invalid("Nie udało się odczytać definicji (JSON/YAML).") from exc
        if not isinstance(doc, dict) or not ("openapi" in doc or "swagger" in doc):
            raise _invalid(
                "Nie rozpoznano definicji. Obsługiwane: OpenAPI 3, Swagger 2 (JSON lub YAML) i WSDL."
            )
        return _validated(import_openapi(doc, source_url))
    except (TypeError, AttributeError, KeyError, IndexError, RecursionError) as exc:
        raise _invalid(
            "Definicja ma nieoczekiwaną strukturę — sprawdź, czy to poprawny plik.",
            type(exc).__name__,
        ) from exc
