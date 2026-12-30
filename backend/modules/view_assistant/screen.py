# SPDX-License-Identifier: LicenseRef-ABPM
"""Ekran, który zgłasza przeglądarka. Serwer nie wierzy mu w sprawach praw: służy do wskazania obiektu i rekordu,
a dostęp, pola poufne i zapisy sprawdzane są od nowa przy każdym narzędziu."""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from app.core.redaction import redact_text
from modules import objects
from modules.view_assistant.forms_state import FormState, is_secret_path
from modules.view_assistant.lists import ListState

#: ekrany z rekordami jednego obiektu (lista i formularz)
RECORD_KINDS = ("object_data", "record")
MAX_STATE = 40_000


class Screen(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["generic", "object_data", "record", "list", "form"] = "generic"
    #: ścieżka kanoniczna XBPM (z parametrami)
    path: str = Field(max_length=500)
    title: str = Field(default="", max_length=200)
    object_id: str = Field(default="", max_length=36)
    #: pusty na formularzu nowego rekordu
    record_id: str = Field(default="", max_length=36)
    state: dict[str, Any] = Field(default_factory=dict)
    selected: list[str] = Field(default_factory=list, max_length=200)

    @field_validator("state")
    @classmethod
    def _small(cls, value: dict[str, Any]) -> dict[str, Any]:
        if len(json.dumps(value, ensure_ascii=False, default=str)) > MAX_STATE:
            raise ValueError("Stan ekranu jest za duży")
        return value

    @field_validator("selected")
    @classmethod
    def _ids(cls, value: list[str]) -> list[str]:
        if any(len(x) > 36 for x in value):
            raise ValueError("Niepoprawny identyfikator")
        return value


def _without_fields(tree: Any, keys: set[str]) -> Any:
    """Drzewo filtra bez warunków na podanych polach."""
    if not isinstance(tree, dict):
        return tree
    if "items" in tree:
        items = [_without_fields(i, keys) for i in tree.get("items") or []]
        return {**tree, "items": [i for i in items if i is not None]}
    return None if tree.get("field") in keys else tree


async def sanitize(s: AsyncSession, screen: Screen) -> dict[str, Any]:
    """Ekran do zapisania i pokazania agentowi: bez wartości pól poufnych."""
    data = screen.model_dump()
    if screen.kind == "list":
        try:
            state = ListState.model_validate(screen.state).model_dump()
        except ValueError as exc:
            raise DomainError(
                "view_assistant.bad_list", "Ekran zgłosił listę w złym formacie.", status_code=422
            ) from exc
        if state["outline"]:
            state["outline"] = redact_text(state["outline"])
        data.update(object_id="", record_id="", selected=[], state=state)
        return data
    if screen.kind == "form":
        try:
            form = FormState.model_validate(screen.state)
        except ValueError as exc:
            raise DomainError(
                "view_assistant.bad_form",
                "Ekran zgłosił formularz w złym formacie.",
                status_code=422,
            ) from exc
        if is_secret_path(screen.path):
            form = form.hidden()
        data.update(object_id="", record_id="", selected=[], state=form.cleaned())
        return data
    if screen.kind not in RECORD_KINDS:
        data.update(object_id="", record_id="", selected=[], state={})
        return data
    if not screen.object_id:
        raise DomainError(
            "view_assistant.no_object", "Ekran nie wskazuje obiektu.", status_code=422
        )
    obj = await objects.get_live(s, screen.object_id)
    secret = objects.records.confidential_keys(obj)
    hidden = {f["key"] for f in obj.fields or [] if f.get("hidden")}
    state = dict(data["state"])
    if isinstance(state.get("values"), dict):
        state["values"] = {
            k: v for k, v in state["values"].items() if k not in secret and k not in hidden
        }
    if state.get("sort") in secret:
        # człowiek może sortować po polu poufnym, agent nie: bez tego odmawiałby czytania listy
        state.pop("sort", None)
        state.pop("desc", None)
    if secret and state.get("filters"):
        state["filters"] = _without_fields(state["filters"], secret)
    data["state"] = state
    return data
