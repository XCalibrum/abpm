# SPDX-License-Identifier: LicenseRef-ABPM
"""Maskowanie danych osobowych w tekście: e-mail, PESEL, NIP, IBAN, karty płatnicze, telefony, adresy IP.

Zamienniki są numerowane w obrębie jednego wywołania (``[EMAIL-1]``) — ta sama wartość dostaje ten sam
znacznik, więc sens tekstu (kto z kim, które konto) zostaje, a dane nie. Sekrety (hasła, tokeny) maskuje
``app.core.redaction`` — anonimizator dotyczy danych osobowych.
"""

from __future__ import annotations

import re
from collections.abc import Callable

_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_IBAN = re.compile(r"\b(?:PL)?\s?\d{2}(?:[ -]?\d{4}){6}\b", re.IGNORECASE)
_CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")
_PHONE = re.compile(r"(?<![\w-])(?:\+48[ -]?|0048[ -]?)?(?:\d{3}[ -]?\d{3}[ -]?\d{3})(?![\w-])")
_PESEL = re.compile(r"\b\d{11}\b")
_NIP = re.compile(r"\b\d{3}[- ]?\d{3}[- ]?\d{2}[- ]?\d{2}\b")
_IPV4 = re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b")


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s)


def _luhn(number: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(number)):
        d = int(ch)
        if i % 2:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


def _pesel_ok(n: str) -> bool:
    if len(n) != 11:
        return False
    weights = (1, 3, 7, 9, 1, 3, 7, 9, 1, 3)
    return (10 - sum(int(a) * w for a, w in zip(n, weights, strict=False)) % 10) % 10 == int(n[10])


def _nip_ok(n: str) -> bool:
    if len(n) != 10:
        return False
    weights = (6, 5, 7, 2, 3, 4, 5, 6, 7)
    check = sum(int(a) * w for a, w in zip(n, weights, strict=False)) % 11
    return check != 10 and check == int(n[9])


def _iban_ok(raw: str) -> bool:
    d = _digits(raw)
    if len(d) != 26:
        return False
    moved = d[2:] + "2521" + d[:2]  # PL = 25 21
    return int(moved) % 97 == 1


# kolejność ma znaczenie: dłuższe i bardziej rozpoznawalne wzorce przed krótkimi
_RULES: list[tuple[str, re.Pattern[str], Callable[[str], bool]]] = [
    ("EMAIL", _EMAIL, lambda _: True),
    ("IBAN", _IBAN, _iban_ok),
    ("KARTA", _CARD, lambda m: 13 <= len(_digits(m)) <= 19 and _luhn(_digits(m))),
    ("PESEL", _PESEL, lambda m: _pesel_ok(m)),
    ("NIP", _NIP, lambda m: _nip_ok(_digits(m))),
    ("TELEFON", _PHONE, lambda _: True),
    ("IP", _IPV4, lambda _: True),
]


def anonymize(text: str) -> str:
    """Tekst z zamaskowanymi danymi osobowymi (puste wejście → puste wyjście)."""
    if not text:
        return text
    seen: dict[tuple[str, str], str] = {}
    counters: dict[str, int] = {}
    out = text
    for label, pattern, valid in _RULES:

        def repl(m: re.Match[str], label: str = label, valid: Callable[[str], bool] = valid) -> str:
            raw = m.group(0)
            if not valid(raw):
                return raw
            key = (label, _digits(raw) if label != "EMAIL" else raw.lower())
            if key not in seen:
                counters[label] = counters.get(label, 0) + 1
                seen[key] = f"[{label}-{counters[label]}]"
            return seen[key]

        out = pattern.sub(repl, out)
    return out
