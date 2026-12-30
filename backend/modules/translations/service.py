# SPDX-License-Identifier: LicenseRef-ABPM
"""Języki i nadpisania tłumaczeń: odczyt migawki dla UI i zmiany administratora."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from modules.translations.models import FieldTranslation, UiLanguage, UiTranslation

BUILTIN = {"pl": "Polski", "en": "English"}
CODE_RE = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$", re.IGNORECASE)
MAX_VALUE = 4000
FIELD_MAX = 20_000
KEY_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,200}$")


async def _ensure_builtin(s: AsyncSession) -> list[UiLanguage]:
    rows = list((await s.execute(select(UiLanguage).order_by(UiLanguage.code))).scalars())
    have = {r.code for r in rows}
    for slot, (code, name) in enumerate(BUILTIN.items(), start=1):
        if code not in have:
            row = UiLanguage(code=code, name=name, builtin=True, slot=slot)
            s.add(row)
            rows.append(row)
    if len(have) != len(rows):
        await s.flush()
    return rows


def _lang(row: UiLanguage) -> dict[str, Any]:
    return {"code": row.code, "name": row.name, "builtin": row.builtin, "slot": row.slot}


async def snapshot(s: AsyncSession) -> dict[str, Any]:
    """Języki (z dwoma głównymi) i wszystkie nadpisania: ekran logowania też z tego korzysta."""
    langs = sorted(await _ensure_builtin(s), key=lambda r: (r.slot or 9, r.code))
    over: dict[str, dict[str, str]] = {}
    for row in (await s.execute(select(UiTranslation))).scalars():
        over.setdefault(row.locale, {})[row.key] = row.value
    return {"languages": [_lang(r) for r in langs], "overrides": over}


async def _get(s: AsyncSession, code: str) -> UiLanguage:
    for row in await _ensure_builtin(s):
        if row.code == code:
            return row
    raise DomainError("translations.language_missing", "Nie ma takiego języka.", status_code=404)


async def add_language(s: AsyncSession, code: str, name: str) -> dict[str, Any]:
    code = code.strip()
    name = name.strip()
    if not CODE_RE.match(code) or not name or len(name) > 80:
        raise DomainError(
            "translations.bad_language",
            "Podaj kod języka (np. de, pt-BR) i jego nazwę.",
            status_code=422,
        )
    rows = await _ensure_builtin(s)
    if any(r.code.lower() == code.lower() for r in rows):
        raise DomainError(
            "translations.language_exists", "Ten język już istnieje.", status_code=409
        )
    row = UiLanguage(code=code, name=name, builtin=False, slot=None)
    s.add(row)
    await s.flush()
    return _lang(row)


async def delete_language(s: AsyncSession, code: str) -> None:
    """Usuwa język dodany przez administratora razem z jego tekstami i wartościami pól.

    Język główny oddaje swoje miejsce wbudowanemu językowi, który nie jest teraz główny.
    """
    rows = await _ensure_builtin(s)
    row = await _get(s, code)
    if row.builtin:
        raise DomainError(
            "translations.builtin",
            "Języków polskiego i angielskiego nie można usunąć.",
            status_code=409,
        )
    if row.slot:
        spare = next(r for c in BUILTIN for r in rows if r.code == c and not r.slot)
        spare.slot, row.slot = row.slot, None
    await s.execute(delete(UiTranslation).where(UiTranslation.locale == code))
    await s.execute(delete(FieldTranslation).where(FieldTranslation.locale == code))
    await s.delete(row)
    await s.flush()


async def set_main(s: AsyncSession, first: str, second: str) -> None:
    """Dwa różne języki główne: między nimi przełącza się użytkownik."""
    if first == second:
        raise DomainError(
            "translations.same_language", "Wybierz dwa różne języki główne.", status_code=422
        )
    rows = {r.code: r for r in await _ensure_builtin(s)}
    for code in (first, second):
        if code not in rows:
            raise DomainError(
                "translations.language_missing", "Nie ma takiego języka.", status_code=404
            )
    for row in rows.values():
        row.slot = 1 if row.code == first else 2 if row.code == second else None
    await s.flush()


async def set_value(s: AsyncSession, locale: str, key: str, value: str) -> None:
    await _get(s, locale)
    if not KEY_RE.match(key):
        raise DomainError("translations.bad_key", "Nieprawidłowy klucz tekstu.", status_code=422)
    if len(value) > MAX_VALUE:
        raise DomainError(
            "translations.too_long", f"Tekst może mieć do {MAX_VALUE} znaków.", status_code=422
        )
    row = await s.get(UiTranslation, (locale, key))
    if row is None:
        s.add(UiTranslation(locale=locale, key=key, value=value))
    else:
        row.value = value
    await s.flush()


async def reset_value(s: AsyncSession, locale: str, key: str) -> None:
    await s.execute(
        delete(UiTranslation).where(UiTranslation.locale == locale, UiTranslation.key == key)
    )
    await s.flush()


REF_RE = re.compile(r"^[A-Za-z0-9_.:\-]{1,200}$")


def _check_ref(ref: str) -> None:
    if not REF_RE.match(ref):
        raise DomainError("translations.bad_ref", "Nieprawidłowe pole.", status_code=422)


async def field_values(s: AsyncSession, ref: str) -> dict[str, str]:
    """Wszystkie zapisane języki jednego pola (locale -> wartość)."""
    _check_ref(ref)
    rows = await s.execute(select(FieldTranslation).where(FieldTranslation.ref == ref))
    return {r.locale: r.value for r in rows.scalars()}


async def prefix_values(s: AsyncSession, prefix: str, locale: str) -> dict[str, str]:
    """Wszystkie wartości pól jednego elementu w jednym języku (odnośniki zaczynające się od `prefix`)."""
    _check_ref(prefix)
    rows = await s.execute(
        select(FieldTranslation).where(
            FieldTranslation.locale == locale, FieldTranslation.ref.startswith(prefix)
        )
    )
    return {r.ref: r.value for r in rows.scalars()}


async def resolve_fields(s: AsyncSession, refs: list[str], locale: str) -> dict[str, str]:
    """Wartości pól w jednym języku (brakujące pola pomijamy, UI zostaje przy oryginale)."""
    refs = [r for r in dict.fromkeys(refs) if REF_RE.match(r)][:200]
    if not refs:
        return {}
    rows = await s.execute(
        select(FieldTranslation).where(
            FieldTranslation.locale == locale, FieldTranslation.ref.in_(refs)
        )
    )
    return {r.ref: r.value for r in rows.scalars()}


async def set_field_value(s: AsyncSession, ref: str, locale: str, value: str) -> None:
    _check_ref(ref)
    await _get(s, locale)
    if len(value) > FIELD_MAX:
        raise DomainError(
            "translations.too_long", f"Tekst może mieć do {FIELD_MAX} znaków.", status_code=422
        )
    row = await s.get(FieldTranslation, (ref, locale))
    if not value.strip():
        if row is not None:
            await s.delete(row)
    elif row is None:
        s.add(FieldTranslation(ref=ref, locale=locale, value=value))
    else:
        row.value = value
    await s.flush()


async def forget_fields(s: AsyncSession, prefix: str) -> None:
    """Usuwa wartości (wszystkie języki) odnośników zaczynających się od `prefix`."""
    _check_ref(prefix)
    await s.execute(
        delete(FieldTranslation).where(FieldTranslation.ref.startswith(prefix, autoescape=True))
    )
    await s.flush()


async def language_name(s: AsyncSession, locale: str) -> str:
    return (await _get(s, locale)).name
