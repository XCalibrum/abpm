# SPDX-License-Identifier: LicenseRef-ABPM
"""Definicja szybkiej akcji (API i narzędzia Budowniczego)."""

from __future__ import annotations

from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

from app.core.filter_expr import FilterGroup

#: ikony do wyboru (nazwy z lucide, ten sam zestaw w interfejsie)
Icon = Literal[
    "zap",
    "play",
    "send",
    "mail",
    "phone",
    "message-square",
    "file-text",
    "file-check",
    "check-circle",
    "x-circle",
    "refresh-cw",
    "calendar",
    "user-plus",
    "users",
    "shopping-cart",
    "credit-card",
    "truck",
    "package",
    "bell",
    "flag",
    "star",
    "rocket",
    "sparkles",
    "wand",
    "shield-check",
    "alert-triangle",
    "download",
    "upload",
    "printer",
    "archive",
]
ICONS: tuple[str, ...] = get_args(Icon)
MAX_ACTIONS = 20
MAX_PARAMS = 50


class Param(BaseModel):
    """Wartość parametru wejściowego procesu: pole rekordu, stała albo sam rekord (parametr typu „Rekord”)."""

    model_config = ConfigDict(extra="forbid")

    key: str = Field(
        min_length=1, max_length=80, description="Klucz parametru wejściowego procesu."
    )
    source: Literal["field", "value", "record"] = Field(
        description="field: pole rekordu, value: stała wpisana ręcznie, record: ten rekord."
    )
    field: str = Field(default="", max_length=40, description="Klucz pola rekordu (source=field).")
    value: Any = Field(default=None, description="Stała wartość (source=value).")


class QuickActionSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    label: str = Field(min_length=1, max_length=80)
    description: str = Field(
        default="", max_length=500, description="Co robi akcja (widać w menu)."
    )
    icon: Icon = "zap"
    process_id: str = Field(min_length=1, max_length=36)
    params: list[Param] = Field(default_factory=list, max_length=MAX_PARAMS)
    visibility: FilterGroup = Field(
        default_factory=FilterGroup,
        description="Warunki na polach rekordu, przy których akcja jest widoczna (puste: zawsze).",
    )
