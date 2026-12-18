# SPDX-License-Identifier: LicenseRef-ABPM
"""Opcje przyjmowania żądań przez webhook, których wymagają dostawcy zdarzeń: potwierdzenie adresu (GET), podpis HMAC,
kod odpowiedzi, rozbicie paczki na osobne zdarzenia i pole chroniące przed duplikatem. Wszystkie domyślnie wyłączone.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import time
from typing import Any

from app.core.errors import DomainError

ALGORITHMS = ("sha256", "sha1", "sha512")
ENCODINGS = ("hex", "base64")
#: co obejmuje podpis przy nagłówku czasu: ``{czas}.{treść}`` albo jak Slack ``v0:{czas}:{treść}``
TIMESTAMP_FORMATS = ("dot", "slack")
#: podpisane żądanie starsze (albo nowsze) o tyle sekund jest odrzucane: nagranego żądania nie da się powtórzyć
TIMESTAMP_TOLERANCE = 300
STATUSES = (200, 202, 204)
DEFAULT_STATUS = 202
#: tyle elementów najwyżej ma jedna paczka po rozbiciu
MAX_ITEMS = 1000
#: poświadczenia, z których bierze się sekret podpisu
SIGNATURE_CREDENTIALS = ("api_key", "bearer")


def _text(raw: dict[str, Any], key: str, limit: int = 120) -> str:
    return str(raw.get(key) or "").strip()[:limit]


def _fail(message: str) -> DomainError:
    return DomainError("triggers.webhook_config", message, status_code=422)


def _verify(raw: Any) -> dict[str, str] | None:
    if not isinstance(raw, dict):
        return None
    out = {
        "challenge_param": _text(raw, "challenge_param"),
        "token_param": _text(raw, "token_param"),
        "token": _text(raw, "token", 200),
    }
    if not any(out.values()):
        return None
    if not out["challenge_param"]:
        raise _fail("Podaj nazwę parametru, którego wartość webhook ma odesłać.")
    if bool(out["token_param"]) != bool(out["token"]):
        raise _fail("Parametr do sprawdzenia i jego oczekiwaną wartość podaje się razem.")
    return out


def _signature(raw: Any) -> dict[str, str] | None:
    if not isinstance(raw, dict):
        return None
    header, credential_id = _text(raw, "header"), _text(raw, "credential_id", 36)
    if not header and not credential_id:
        return None
    if not header or not credential_id:
        raise _fail("Podpis wymaga nazwy nagłówka i poświadczenia z sekretem.")
    algorithm = _text(raw, "algorithm") or "sha256"
    encoding = _text(raw, "encoding") or "hex"
    if algorithm not in ALGORITHMS or encoding not in ENCODINGS:
        raise _fail("Nieznany algorytm albo zapis podpisu.")
    out = {
        "header": header,
        "prefix": _text(raw, "prefix", 40),
        "algorithm": algorithm,
        "encoding": encoding,
        "credential_id": credential_id,
    }
    if timestamp_header := _text(raw, "timestamp_header"):
        timestamp_format = _text(raw, "timestamp_format") or "dot"
        if timestamp_format not in TIMESTAMP_FORMATS:
            raise _fail("Nieznany zapis podpisu z czasem.")
        out |= {"timestamp_header": timestamp_header, "timestamp_format": timestamp_format}
    return out


def clean(config: dict[str, Any]) -> dict[str, Any]:
    """Sprawdzone opcje webhooka. Zwraca tylko te, które coś włączają."""
    out: dict[str, Any] = {}
    if verify := _verify(config.get("verify")):
        out["verify"] = verify
    if signature := _signature(config.get("signature")):
        out["signature"] = signature
    raw_status = config.get("response_status")
    if raw_status not in (None, "", DEFAULT_STATUS):
        if raw_status not in STATUSES:
            raise _fail("Kod odpowiedzi to 200, 202 albo 204.")
        out["response_status"] = raw_status
    for key in ("split", "dedupe"):
        if value := _text(config, key, 200):
            out[key] = value
    return out


def signature_ok(
    signature: dict[str, str],
    secret: str,
    body: bytes,
    header: str,
    timestamp: str = "",
    now: float | None = None,
) -> bool:
    """Czy nagłówek niesie HMAC treści żądania policzony sekretem (porównanie w stałym czasie). Z
    ``timestamp_header`` podpis obejmuje też czas z nagłówka, a żądanie spoza okna ``TIMESTAMP_TOLERANCE`` odpada."""
    prefix = signature.get("prefix", "")
    if not secret or not header.startswith(prefix):
        return False
    if signature.get("timestamp_header"):
        stamp = timestamp.strip()
        if not stamp.isdigit() or abs((now or time.time()) - int(stamp)) > TIMESTAMP_TOLERANCE:
            return False
        lead = f"v0:{stamp}:" if signature.get("timestamp_format") == "slack" else f"{stamp}."
        body = lead.encode() + body
    given = header[len(prefix) :].strip()
    digest = hmac.new(secret.encode(), body, getattr(hashlib, signature["algorithm"])).digest()
    if signature["encoding"] == "base64":
        wanted = base64.b64encode(digest).decode()
    else:
        wanted, given = digest.hex(), given.lower()
    return hmac.compare_digest(wanted.encode(), given.encode())


def _flatten(value: Any) -> list[Any]:
    if isinstance(value, list):
        return [x for item in value for x in _flatten(item)]
    return [value]


def split_items(payload: dict[str, Any], path: str) -> list[dict[str, Any]]:
    """Elementy listy spod ścieżki ``a.b``. Listy po drodze są rozwijane, więc ``entry.changes`` daje wszystkie
    zmiany ze wszystkich wpisów. Bez ścieżki cały ładunek to jeden element, brak pola to pusta lista."""
    if not path:
        return [payload]
    nodes: list[Any] = [payload]
    for part in path.split("."):
        nodes = [x for n in nodes if isinstance(n, dict) and part in n for x in _flatten(n[part])]
    return [n if isinstance(n, dict) else {"value": n} for n in nodes]


def field_key(item: dict[str, Any], path: str) -> str | None:
    """Wartość pola chroniącego przed duplikatem (tekst albo liczba), ``None`` gdy go brak."""
    cur: Any = item
    for part in path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return None
    if isinstance(cur, bool) or not isinstance(cur, str | int | float):
        return None
    return str(cur)[:200] or None
