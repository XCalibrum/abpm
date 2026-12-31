# SPDX-License-Identifier: LicenseRef-ABPM
"""„Zarządzanie systemem”: czat na ekranie wywołuje API XBPM, to samo, którego używają ekrany, z prawami człowieka.

Uprawnienia sprawdzają więc te same miejsca co przy klikaniu, a odmowa nazywa brakujące uprawnienie. Żądanie idzie
wewnątrz procesu (bez sieci i bez sesji), tożsamość człowieka jest w ``scope``, którego nie da się podać z zewnątrz.
Zmiany wrażliwe, usunięcia i wszystko po treści obcej czekają na „Wykonaj” w panelu.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any
from urllib.parse import parse_qsl

import httpx

from app.core.errors import DomainError
from app.core.redaction import MASK, is_secret_key, redact_text
from modules.identity.deps import ACTING_SCOPE
from modules.view_assistant.external import external

#: grupa narzędzi wbudowanych skilla („Zarządzanie systemem”)
GROUP = "system"
FIND, CALL = "sys_find", "sys_call"
TOOLS = (FIND, CALL)
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")

#: tych adresów agent nie woła: logowanie, ten czat (sam zatwierdzałby swoje zmiany), rozmowy agentów (także
#: asystenci edytorów i czaty na stronach, bo mają własne narzędzia i własne zasady), trasy z własnym tokenem (dla
#: obcych) i transmisje bez końca
_CLOSED = re.compile(
    r"^/api/(auth/(login|logout|password|forgot|password-link)|view-assistant|chat|conversations"
    r"|internal|mcp$|mcp/relay|oauth|ext/oauth|ext/v1|bridge|public-|hooks|soap|form-api|kiosk|live)(/|-|$)"
    r"|^/api/public-|/stream$"
    r"|^/api/(page-helper|processes/[^/]+/assistant|agents/[^/]+/conversations"
    r"|pages/[^/]+/components/[^/]+/chat)(/|$)"
)
#: zmiany, które dają prawa, uruchamiają kod, decydują za człowieka albo dotyczą całej instalacji
_SENSITIVE = re.compile(
    r"^/api/(local-commands|users|roles|groups|permissions|credentials|settings|auth|update|autostart|mcp|addons|x"
    r"|ext|sharing|transfer|skills|trigger-services|tasks|attention|immunity|autonomy|effects"
    r"|services|limits|runs|guests|guest-catalog|compiler|agents/packages)(/|$)"
    # publikuje człowiek, a udostępnienia i usuwanie przez POST to nie są zwykłe zmiany
    r"|/(publish|shares|delete|discard|discard-draft)$|^/api/objects/[^/]+/api$"
)
#: zapis agenta, w którym może dojść skill, czyli nowe zdolności
AGENT_SPEC = re.compile(r"^/api/agents(?:/(?P<id>[^/]+))?$")
#: odczyty z konfiguracji firmy; reszta (rekordy, przebiegi, pliki, poczta) to treść, która mogła przyjść z zewnątrz
_OWN = re.compile(
    r"^/api/(agents|skills|local-commands|settings|users|roles|role-options|user-options|groups|permissions|me"
    r"|processes|services|credentials|folders|models|trigger-services|limits|auth)(/|$)"
)

MAX_ANSWER = 30_000
MAX_BODY = 200_000
MAX_SCHEMA = 20_000
MAX_FOUND = 25
TIMEOUT = 60.0


def clean_path(path: str, query: Any) -> tuple[str, dict[str, Any]]:
    """Ścieżka API i parametry. Odrzuca wszystko, co router mógłby odczytać inaczej niż ten filtr."""
    path, _, tail = str(path or "").strip().partition("?")
    bad = (
        not path.startswith("/api/")
        or len(path) > 500
        or any(c in path for c in "\\%#")
        or "//" in path
        or any(ord(c) <= 32 for c in path)
        or any(x in (".", "..") for x in path.split("/"))
    )
    if bad:
        raise DomainError("view_assistant.bad_path", "Podaj adres API zaczynający się od /api/.")
    params: dict[str, Any] = dict(parse_qsl(tail, keep_blank_values=True))
    if isinstance(query, dict):
        params.update(query)
    return path, params


def closed(path: str) -> bool:
    return bool(_CLOSED.search(path.lower()))


def needs_confirm(method: str, path: str) -> bool:
    return method == "DELETE" or bool(_SENSITIVE.search(path.lower()))


def adds_skills(body: Any, current: list[str]) -> bool:
    skills = body.get("skills") if isinstance(body, dict) else None
    return bool(skills) and (
        not isinstance(skills, list) or any(x not in current for x in skills)
    )


def foreign_read(path: str) -> bool:
    low = path.lower()
    return not _OWN.match(low) or external(low.removeprefix("/api"), "generic")


def has_secret(value: Any, key: str = "") -> bool:
    """Czy w treści jest hasło, klucz albo token (albo maska odczytana wcześniej, której nie wolno zapisać)."""
    if isinstance(value, dict):
        return any(has_secret(v, str(k)) for k, v in value.items())
    if isinstance(value, list):
        return any(has_secret(v, key) for v in value)
    if not isinstance(value, str) or not value:
        return False
    return value == MASK or _secret_field(key)


def _secret_field(key: str) -> bool:
    low = key.lower()
    return is_secret_key(low) and not low.endswith(("_id", "_ids", "_ref", "_name", "_at", "_set"))


def masked(value: Any, key: str = "") -> Any:
    if isinstance(value, dict):
        return {k: masked(v, str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [masked(v, key) for v in value]
    if isinstance(value, str) and value:
        return MASK if _secret_field(key) else redact_text(value)
    return value


async def perform(
    app: Any, user_id: str, method: str, path: str, query: dict[str, Any], body: Any
) -> dict[str, Any]:
    """Jedno żądanie do API z prawami tej osoby. Zwraca status i treść, odmowy też (agent je cytuje)."""

    async def as_user(scope: Any, receive: Any, send: Any) -> None:
        await app({**scope, ACTING_SCOPE: user_id}, receive, send)

    transport = httpx.ASGITransport(app=as_user, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as client:
        try:
            response = await asyncio.wait_for(
                client.request(
                    method,
                    path,
                    params=query or None,
                    json=body if body is not None and method != "GET" else None,
                ),
                TIMEOUT,
            )
        except TimeoutError:
            raise DomainError(
                "view_assistant.timeout",
                "System nie odpowiedział na czas. Sprawdź odczytem, czy zmiana się wykonała.",
            ) from None
    out: dict[str, Any] = {"status": response.status_code, "ok": response.is_success}
    # odpowiedź 204 ma typ JSON, ale pustą treść
    if response.content and "json" in response.headers.get("content-type", ""):
        text = json.dumps(masked(response.json()), ensure_ascii=False)
    elif response.headers.get("content-type", "").startswith("text/"):
        text = redact_text(response.text)
    else:
        text = json.dumps(f"(plik, {len(response.content)} bajtów)") if response.content else "null"
    if len(text) > MAX_ANSWER:
        out["cut"] = f"Ucięte, jeszcze {len(text) - MAX_ANSWER} znaków. Zawęź: limit, offset, q."
        out["text"] = text[:MAX_ANSWER]
    else:
        out["data"] = json.loads(text) if text[:1] in '{["n' else text
    return out


def error_message(answer: dict[str, Any]) -> str:
    error = (answer.get("data") or {}) if isinstance(answer.get("data"), dict) else {}
    error = error.get("error") or {}
    issues = "; ".join(
        f"{i.get('path')}: {i.get('message')}" if i.get("path") else str(i.get("message"))
        for i in error.get("issues") or []
    )
    return (
        " ".join(x for x in (error.get("message", ""), issues) if x) or f"Błąd {answer['status']}."
    )


# ------------------------------------------------------------------ katalog operacji


def _operations(spec: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    return [
        (method.upper(), path, op)
        for path, ops in spec.get("paths", {}).items()
        for method, op in ops.items()
        if method.upper() in METHODS and path.startswith("/api/") and not closed(path)
    ]


def known(app: Any, path: str) -> bool:
    """Czy adres pasuje do którejś trasy (albo należy do dodatku, którego tras nie ma w opisie)."""
    if path.startswith("/api/x/"):
        return True
    return any(
        re.fullmatch(re.sub(r"\{[^}]+\}", "[^/]+", template), path)
        for template in app.openapi().get("paths", {})
    )


def _inline(node: Any, spec: dict[str, Any], depth: int = 0) -> Any:
    if isinstance(node, list):
        return [_inline(x, spec, depth) for x in node]
    if not isinstance(node, dict):
        return node
    if ref := node.get("$ref"):
        name = str(ref).rsplit("/", 1)[-1]
        if depth >= 6:
            return {"$ref": name}
        return _inline(spec.get("components", {}).get("schemas", {}).get(name, {}), spec, depth + 1)
    return {k: _inline(v, spec, depth) for k, v in node.items() if k != "title"}


def find(app: Any, query: str, method: str, path: str) -> dict[str, Any]:
    spec = app.openapi()
    operations = _operations(spec)
    if path:
        out = []
        for m, p, op in operations:
            if p != path or (method and m != method.upper()):
                continue
            content = (op.get("requestBody") or {}).get("content", {})
            schema = content.get("application/json", {}).get("schema")
            item: dict[str, Any] = {
                "method": m,
                "path": p,
                "description": op.get("description") or op.get("summary", ""),
                "query": [x["name"] for x in op.get("parameters", []) if x["in"] == "query"],
            }
            if schema:
                text = json.dumps(_inline(schema, spec), ensure_ascii=False)
                item["body"] = text[:MAX_SCHEMA]
            elif content:
                item["body"] = (
                    "Plik (formularz), tego agent nie wyśle: człowiek robi to na ekranie."
                )
            out.append(item)
        if not out:
            raise DomainError(
                "view_assistant.bad_path", "Nie ma takiej operacji. Szukaj przez `q`."
            )
        return {"operations": out}
    words = [w for w in re.split(r"[^\w-]+", query.lower()) if len(w) > 1]
    if not words:
        areas = sorted({p.split("/")[2] for _, p, _ in operations})
        return {"areas": areas, "hint": "Podaj q (np. nazwę obszaru) albo path."}
    found = []
    for m, p, op in operations:
        where = p.lower()
        text = f"{op.get('summary', '')} {op.get('description', '')}".lower()
        score = sum(3 * (w in where) + (w in text) for w in words)
        if score:
            found.append((-score, p.count("/"), p, m, op))
    found.sort(key=lambda x: x[:4])
    return {
        "total": len(found),
        "operations": [
            {
                "method": m,
                "path": p,
                "about": (op.get("description") or op.get("summary", "")).split("\n")[0][:160],
            }
            for _, _, p, m, op in found[:MAX_FOUND]
        ],
    }
