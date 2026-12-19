# SPDX-License-Identifier: LicenseRef-ABPM
"""API języków i tłumaczeń UI. Odczyt bez logowania (ekran logowania), zmiany: ``settings.manage``."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import db_session
from modules.identity import Permission, Principal
from modules.identity.deps import require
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
