# SPDX-License-Identifier: LicenseRef-ABPM
"""Co dokładnie usunie narzędzie ``builder_delete_*``: nazwa dla człowieka i wersja rzeczy (A46).

W przebiegu z obcą treścią usunięcie czeka na decyzję. Wersja (skrót wszystkich pól wiersza) pilnuje, żeby po
zgodzie zniknęło to, co człowiek widział, a nie rzecz zmieniona w międzyczasie.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import (
    agents,
    form_library,
    identity,
    mcp_gateway,
    objects,
    pages,
    processes,
    services,
    sources,
    triggers,
)
from modules.builder import session
from modules.builder.helpers import actor_for, link_for

P = identity.Permission
#: narzędzie → uprawnienie, model, argument z id, typ w rejestrze rozmowy, argument wpisu w rejestrze, rodzaj
TARGETS: dict[str, tuple[identity.Permission, Any, str, str, str, str]] = {
    "builder_delete_service": (P.SERVICE_MANAGE, services.Service, "id", "service", "id", "usługa"),
    "builder_delete_operation": (
        P.SERVICE_MANAGE,
        services.Service,
        "service_id",
        "service",
        "service_id",
        "operacja usługi",
    ),
    "builder_delete_skill": (P.SKILL_MANAGE, agents.LibrarySkill, "id", "skill", "id", "skill"),
    "builder_delete_knowledge": (
        P.SKILL_MANAGE,
        agents.LibraryKnowledge,
        "id",
        "knowledge",
        "id",
        "źródło wiedzy",
    ),
    "builder_delete_knowledge_relation": (
        P.SKILL_MANAGE,
        sources.KnowledgeRelation,
        "relation_id",
        "knowledge",
        "id",
        "powiązanie wiedzy",
    ),
    "builder_delete_agent": (P.AGENT_MANAGE, agents.Agent, "id", "agent", "id", "agent"),
    "builder_delete_process": (
        P.PROCESS_MANAGE,
        processes.Process,
        "id",
        "process",
        "id",
        "proces",
    ),
    "builder_delete_object": (P.OBJECT_MANAGE, objects.ObjectDef, "id", "object", "id", "obiekt"),
    "builder_delete_record": (
        P.RECORD_MANAGE,
        objects.ObjectRecord,
        "record_id",
        "record",
        "record_id",
        "rekord",
    ),
    "builder_delete_view": (
        P.OBJECT_MANAGE,
        objects.ObjectListView,
        "view_id",
        "object",
        "id",
        "widok listy",
    ),
    "builder_delete_page": (P.OBJECT_MANAGE, pages.Page, "id", "page", "id", "strona"),
    "builder_delete_form_template": (
        P.PROCESS_MANAGE,
        form_library.FormTemplate,
        "id",
        "form_template",
        "id",
        "szablon formularza",
    ),
    "builder_delete_trigger": (
        P.TRIGGER_MANAGE,
        triggers.TriggerService,
        "id",
        "trigger",
        "id",
        "usługa wyzwalająca",
    ),
}


def _text(args: dict[str, Any], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value:
        raise DomainError("builder.bad_args", f"Podaj „{key}” (tekst).")
    return value


def fingerprint(row: Any) -> str:
    values = {c.key: getattr(row, c.key) for c in inspect(row).mapper.column_attrs}
    raw = json.dumps(values, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


async def require_session(s: AsyncSession, grant: mcp_gateway.Grant, what: str) -> None:
    if await session.conversation_of(s, grant) is None:
        raise DomainError(
            "builder.no_session", f"{what} działa tylko w rozmowie z agentem w trybie przewodnika."
        )


async def _name(s: AsyncSession, row: Any, args: dict[str, Any]) -> str:
    if isinstance(row, objects.ObjectRecord):
        obj = await s.get(objects.ObjectDef, row.object_id)
        first = ", ".join(
            str(v) for v in list((row.data or {}).values())[:3] if v not in (None, "")
        )
        return f"{obj.name if obj else ''}: {first}".strip(": ")
    if isinstance(row, services.Service) and isinstance(args.get("name"), str):
        return f"{row.name}: {args['name']}"
    return str(getattr(row, "name", None) or getattr(row, "title", None) or row.id)


def describer(sessionmaker: async_sessionmaker[AsyncSession], tool: str) -> Any:
    """``describe`` narzędzia usuwającego: te same warunki, które odrzuciłyby usunięcie od razu."""
    permission, model, id_arg, owned_type, owned_arg, kind = TARGETS[tool]

    async def describe(grant: mcp_gateway.Grant, args: dict[str, Any]) -> tuple[str, str]:
        item_id, owner = _text(args, id_arg), _text(args, owned_arg)
        async with sessionmaker() as s:
            await actor_for(s, grant, permission)
            await require_session(s, grant, "Usuwanie")
            try:
                link = link_for(owned_type, owner)
            except KeyError:
                link = ""
            await session.require_owned(s, grant, owned_type, owner, link)
            row = await s.get(model, item_id)
            if row is None or getattr(row, "deleted_at", None) is not None:
                raise DomainError("builder.not_found", f"Nie ma takiej rzeczy ({kind}).")
            return f"{kind} „{await _name(s, row, args)}”"[:200], fingerprint(row)

    return describe
