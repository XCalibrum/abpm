# SPDX-License-Identifier: LicenseRef-ABPM
"""API języków i tłumaczeń UI. Odczyt bez logowania (ekran logowania), zmiany: ``settings.manage``."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from app.deps import db_session, get_container
from app.wiring import Container
from modules.identity import Permission, Principal, access
from modules.identity.deps import current_user, require
from modules.translations import service

router = APIRouter(prefix="/translations", tags=["translations"])
_manage = require(Permission.SETTINGS_MANAGE)


class LanguageBody(BaseModel):
    code: str
    name: str


class MainBody(BaseModel):
    first: str
    second: str


class ValueBody(BaseModel):
    value: str


@router.get("")
async def read_all(s: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    data = await service.snapshot(s)
    await s.commit()  # pierwszy odczyt dosiewa języki wbudowane
    return data


@router.post("/languages", status_code=201)
async def add_language(
    body: LanguageBody, _: Principal = Depends(_manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    out = await service.add_language(s, body.code, body.name)
    await s.commit()
    return out


@router.delete("/languages/{code}", status_code=204)
async def delete_language(
    code: str, _: Principal = Depends(_manage), s: AsyncSession = Depends(db_session)
) -> Response:
    await service.delete_language(s, code)
    await s.commit()
    return Response(status_code=204)


@router.put("/main")
async def set_main(
    body: MainBody, _: Principal = Depends(_manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    await service.set_main(s, body.first, body.second)
    await s.commit()
    return await service.snapshot(s)


class FieldValueBody(BaseModel):
    value: str = Field(max_length=20_000)


class ResolveBody(BaseModel):
    refs: list[str] = Field(max_length=200)
    locale: str


class TranslateBody(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)
    locale: str
    format: Literal["plain", "markdown"] = "plain"


def _author(p: Principal = Depends(current_user)) -> Principal:
    """Wartości pól w innych językach zapisuje ten, kto buduje agentów, procesy albo strony."""
    allowed = (
        Permission.AGENT_MANAGE,
        Permission.PROCESS_MANAGE,
        Permission.OBJECT_MANAGE,
        Permission.USER_MANAGE,
    )
    if not any(p.can(x) for x in allowed):
        raise DomainError(
            "identity.forbidden", "Nie masz uprawnień do tej operacji.", status_code=403
        )
    return p


#: teksty elementów dodatków (`x.<dodatek>:<element>:<pole>`) widzi i zmienia tylko ten, kto zmienia element
ADDON_PREFIX = "x."


async def _addon_item(c: Container, s: AsyncSession, p: Principal, ref: str) -> None:
    kind, _, rest = ref.partition(":")
    if not kind.startswith(ADDON_PREFIX):
        return
    owner = None
    if c.addon_field_owner is not None:
        addon_id = kind.removeprefix(ADDON_PREFIX)
        owner = await c.addon_field_owner(s, addon_id, rest.partition(":")[0])
    if owner is None or not access.can_edit(p, owner):
        raise DomainError(
            "identity.forbidden", "Nie masz uprawnień do tej operacji.", status_code=403
        )


@router.get("/fields")
async def field_values(
    ref: str,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, str]:
    await _addon_item(c, s, p, ref)
    return await service.field_values(s, ref)


@router.post("/fields/resolve")
async def resolve_fields(
    body: ResolveBody, _: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, str]:
    refs = [r for r in body.refs if not r.startswith(ADDON_PREFIX)]
    return await service.resolve_fields(s, refs, body.locale)


@router.post("/fields/translate")
async def translate_field(
    body: TranslateBody,
    p: Principal = Depends(_author),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, str]:
    """Automatyczne tłumaczenie na żądanie (nic nie jest zapisywane, człowiek sprawdza i zapisuje)."""
    name = await service.language_name(s, body.locale)
    instruction = (
        f"Przetłumacz ten tekst na język: {name} (kod {body.locale}). Zachowaj sens, ton i formatowanie. "
        "Wstawek w nawiasach klamrowych, np. {link}, nie tłumacz i nie zmieniaj. "
        "Zwróć wyłącznie tłumaczenie."
    )
    return {"text": await c.runs.assist_text(instruction, body.text, body.format, p.user_id)}


@router.put("/fields/{locale}", status_code=204)
async def put_field_value(
    locale: str,
    ref: str,
    body: FieldValueBody,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> Response:
    # teksty poczty systemowej trafiają do wiadomości z linkami do haseł: tylko zarządzający kontami
    if ref.startswith("mail:"):
        p.require(Permission.USER_MANAGE)
    else:
        _author(p)
    await _addon_item(c, s, p, ref)
    await service.set_field_value(s, ref, locale, body.value)
    await s.commit()
    return Response(status_code=204)


@router.put("/{locale}/{key}", status_code=204)
async def put_value(
    locale: str,
    key: str,
    body: ValueBody,
    _: Principal = Depends(_manage),
    s: AsyncSession = Depends(db_session),
) -> Response:
    await service.set_value(s, locale, key, body.value)
    await s.commit()
    return Response(status_code=204)


@router.delete("/{locale}/{key}", status_code=204)
async def reset_value(
    locale: str,
    key: str,
    _: Principal = Depends(_manage),
    s: AsyncSession = Depends(db_session),
) -> Response:
    await service.reset_value(s, locale, key)
    await s.commit()
    return Response(status_code=204)
