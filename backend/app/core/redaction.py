# SPDX-License-Identifier: LicenseRef-ABPM
"""Maskowanie sekretów przed zapisem do logów, audytu, pamięci agentów i odpowiedzi API.

Jedno miejsce reguł — używane przez audyt, runtime agentów, pamięć i eksporty.
"""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

MASK = "***"
_SECRET_KEY = re.compile(
    r"(pass(word)?|secret|token|api[_-]?key|authorization|cookie|credential|private[_-]?key"
    # polskie nazwy pól z procesów użytkowników („sekretarz” i „sekretariat” to nie sekrety)
    r"|has[łl]o|sekret(?!ar)|klucz[ _-]?(api|prywatny|dost[eę]pu))",
    re.IGNORECASE,
)
_BEARER = re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}")
_TRUTHY_STRINGS = frozenset({"true", "1", "yes", "y", "on", "t"})
# ``klucz=wartość`` / ``klucz: wartość`` / ``"klucz": "wartość"`` w dowolnym tekście (także podglądzie
# ładunku, który nie jest JSON-em); wartość może zaczynać się od schematu ``Bearer``/``Basic``
_TEXT_SECRET = re.compile(
    r"(?i)((?:password|passwd|secret|token|api[_-]?key|authorization|bearer"
    r"|has[łl]o|sekret(?!ar)|klucz[ _-]?(?:api|prywatny|dost[eę]pu))[\w-]{0,32})"
    r"([\"']?\s*[=:]\s*)"
    r"((?:(?:bearer|basic)\s+)?(?:\"[^\"]*\"|'[^']*'|[^\s,;&\"'}\])]+))"
)
_TEXT_SCHEME = re.compile(r"(?i)\b(bearer|basic)\s+[^\s,;\"'}\])]+")
# rozpoznawalne tokeny po treści (nie po nazwie pola): OpenAI-like, GitHub, Slack, GitLab, Atlassian, AWS, JWT
TOKEN_LITERAL = re.compile(
    r"\b(?:(?:sk|pk|rk)-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
    r"|xox[abprs]-[A-Za-z0-9-]{10,}|glpat-[A-Za-z0-9_-]{16,}|ATATT[A-Za-z0-9_=-]{16,}|AKIA[0-9A-Z]{16}"
    r"|eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*)"
)
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
MAX_DEPTH = 20


def is_truthy_flag(value: Any) -> bool:
    """Prawdziwościowa postać flagi: ``True``, liczba ≠ 0, napis ``true``/``1``/``yes``/…"""
    if isinstance(value, bool):
        return value
    if isinstance(value, int | float):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in _TRUTHY_STRINGS
    return False


def _masked(m: re.Match[str]) -> str:
    quote = m[3][0] if m[3][0] in "\"'" else ""  # cudzysłów zostaje, żeby JSON dalej był poprawny
    return f"{m[1]}{m[2]}{quote}{MASK}{quote}"


def redact_text(text: str) -> str:
    """Maskuje w tekście wzorce ``klucz=wartość``/``klucz: wartość`` kluczy sekretów i nagłówki
    ``Bearer``/``Basic`` (bez rozróżniania wielkości liter)."""
    text = _TEXT_SECRET.sub(_masked, text)
    return _TEXT_SCHEME.sub(lambda m: f"{m.group(1)} {MASK}", text)


def redact_message(value: Any, limit: int = 300) -> str:
    """Tekst bezpieczny do komunikatu dla użytkownika: struktura maskowana po nazwach kluczy,
    potem tekst (``klucz=wartość``, Bearer/Basic, tokeny po treści), bez znaków sterujących, skrócony."""
    safe = redact(value)
    text = safe if isinstance(safe, str) else json.dumps(safe, ensure_ascii=False, default=str)
    text = TOKEN_LITERAL.sub(MASK, redact_text(_CONTROL.sub(" ", text))).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def is_secret_key(key: str) -> bool:
    return bool(_SECRET_KEY.search(key))


def url_secret_params(url: str) -> list[str]:
    """Nazwy parametrów adresu z niepustą wartością o nazwie sekretu (``?api_key=…``, ``?token=…``)."""
    query = urlsplit(url).query
    return [k for k, v in parse_qsl(query, keep_blank_values=True) if v and is_secret_key(k)]


def mask_url(url: str | None) -> str | None:
    """Adres z zamaskowanymi wartościami parametrów o nazwach sekretów (do pokazania i eksportu)."""
    if not url or not url_secret_params(url):
        return url
    parts = urlsplit(url)
    pairs = [
        (k, MASK if v and is_secret_key(k) else v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
    ]
    return urlunsplit(parts._replace(query=urlencode(pairs, safe="*")))


def redact(value: Any, *, text: bool = False, _depth: int = 0) -> Any:
    """Zwraca kopię wartości z zamaskowanymi sekretami.

    Maskuje: klucze o nazwach sekretów, rekordy z ``access.secret`` prawdziwościowym (true, "true", 1, "yes"),
    pola ``secret_ref`` oraz nagłówki ``Bearer``/``Basic`` w tekstach. Z ``text=True`` także ``klucz=wartość`` /
    ``X-API-Key: wartość`` i tokeny rozpoznawalne po treści w każdym napisie (zdarzenia przebiegów i audyt, gdzie
    trafiają polecenia powłoki agenta). Bez tego dane biznesowe, np. odpowiedzi formularzy, zostają dosłowne.
    """
    if _depth > MAX_DEPTH:
        return MASK
    if isinstance(value, dict):
        access = value.get("access")
        if isinstance(access, dict) and is_truthy_flag(access.get("secret")) and "body" in value:
            masked = {
                k: redact(v, text=text, _depth=_depth + 1) for k, v in value.items() if k != "body"
            }
            masked["body"] = MASK
            return masked
        out: dict[str, Any] = {}
        for k, v in value.items():
            key = str(k)
            if is_secret_key(key) and not isinstance(v, bool) and v is not None:
                out[key] = MASK
            else:
                out[key] = redact(v, text=text, _depth=_depth + 1)
        return out
    if isinstance(value, list | tuple):
        return [redact(v, text=text, _depth=_depth + 1) for v in value]
    if isinstance(value, str):
        if text:
            return TOKEN_LITERAL.sub(MASK, redact_text(value))
        return _BEARER.sub(lambda m: f"{m.group(1)} {MASK}", value)
    return value


def mask_path(text: str) -> str:
    """Ścieżka żądania do logu bez tokenów w zapytaniu (``?token=…``)."""
    return redact_text(text)
