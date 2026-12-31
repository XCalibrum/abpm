# SPDX-License-Identifier: LicenseRef-ABPM
"""Rozwiązywanie identyfikatora z adresu strony (A47).

Adres strony niesie nazwę elementu i początek identyfikatora. Tu zapada jedyna decyzja, czy dana osoba może
ten element zobaczyć: dla każdego rodzaju ten sam warunek (uprawnienie i funkcja dostępu), co w endpoincie
szczegółów. Brak elementu, brak dostępu i niejednoznaczny skrót wyglądają tak samo (``None``).
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import crypto
from app.core.errors import DomainError
from modules import (
    agents,
    chat,
    credentials,
    engine,
    form_library,
    guides,
    human,
    library,
    mcp_gateway,
    objects,
    pages,
    processes,
    quick_actions,
    runtime,
    services,
    sharing,
    transfer,
    triggers,
)
from modules.identity import (
    Folder,
    Permission,
    Principal,
    User,
    UserGroup,
    access,
    folders,
    groups,
)

MIN_SHORT = 8
#: tyle elementów z tym samym początkiem sprawdzamy najwyżej, więcej = niejednoznaczny skrót
MAX_CANDIDATES = 50

_FULL = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_SHORT = re.compile(rf"[0-9a-f]{{{MIN_SHORT},32}}")


@dataclass(frozen=True)
class Found:
    id: str
    kind: str
    name: str = ""
    #: czy ta osoba może element zmieniać (w adresie „edytuje” albo „podgladam”)
    editable: bool = False
    parents: dict[str, str] = field(default_factory=dict)
    short: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "name": self.name,
            "short": self.short,
            "editable": self.editable,
            "parents": self.parents,
        }


#: (sesja, osoba, wiersz) -> element albo wyjątek ``DomainError`` (brak dostępu)
Check = Callable[[AsyncSession, Principal, Any], Awaitable[Found]]


@dataclass(frozen=True)
class Kind:
    model: Any
    check: Check


def _found(row: Any, name: str = "", editable: bool = False, **parents: str) -> Found:
    return Found(id=row.id, kind="", name=name, editable=editable, parents=parents)


def _may_change(p: Principal, permission: Permission, row: Any) -> bool:
    return p.can(permission) and access.can_edit(p, row.owner_id)


def _require_any(p: Principal, *permissions: Permission) -> None:
    if not any(p.can(x) for x in permissions):
        p.require(permissions[0])


class _Hidden(DomainError):
    def __init__(self) -> None:
        super().__init__("not_found", "Nie znaleziono.", status_code=404)


async def _trial(s: AsyncSession, process_run_id: str | None) -> bool:
    """Czy to przebieg próbny (bliźniak). Takie elementy nie mają adresów."""
    if not process_run_id:
        return False
    run = await s.get(engine.ProcessRun, process_run_id)
    return run is not None and run.world_id is not None


async def _agent(s: AsyncSession, p: Principal, row: Any) -> Found:
    item = await agents.get_for(s, p, row.id)
    return _found(item, item.name, _may_change(p, Permission.AGENT_MANAGE, item))


async def _skill(s: AsyncSession, p: Principal, row: Any) -> Found:
    item = await agents.skill_for(s, p, row.id)
    return _found(item, item.name, _may_change(p, Permission.SKILL_MANAGE, item))


async def _knowledge(s: AsyncSession, p: Principal, row: Any) -> Found:
    item = await agents.knowledge_for(s, p, row.id)
    return _found(item, item.title, _may_change(p, Permission.SKILL_MANAGE, item))


async def _process(s: AsyncSession, p: Principal, row: Any) -> Found:
    item = await processes.get_for(s, p, row.id)
    return _found(item, item.name, _may_change(p, Permission.PROCESS_MANAGE, item))


async def _process_run(s: AsyncSession, p: Principal, row: Any) -> Found:
    run = await engine.visibility.ensure(s, p, row)
    # nazwa procesu z chwili startu, nigdy dane wejściowe ani streszczenie
    return _found(run, run.name)


async def _agent_run(s: AsyncSession, p: Principal, row: Any) -> Found:
    run = await runtime.visibility.ensure(s, p, row)
    if await _trial(s, run.context_ref):
        raise _Hidden()
    name = ""
    agent = await s.get(agents.Agent, run.agent_id)
    if agent is not None and access.can_view(p, agent.owner_id, agent.visibility, agent.id):
        name = agent.name
    return _found(run, name)


async def _result(s: AsyncSession, p: Principal, row: Any) -> Found:
    result = await human.get_result(s, p, row.id)
    if await _trial(s, result.run_id):
        raise _Hidden()
    # nazwa procesu, nie opis wyniku (opis może nieść dane sprawy)
    return _found(result, result.process_name)


async def _conversation(s: AsyncSession, p: Principal, row: Any) -> Found:
    item = await chat.get_own(s, p, row.id)
    return _found(item)  # tytuł rozmowy to treść od człowieka, w adresie jest sam skrót


async def _folder(s: AsyncSession, p: Principal, row: Any) -> Found:
    item = await folders.get(s, p, row.id)
    return _found(item, item.name, True)


async def _service(s: AsyncSession, p: Principal, row: Any) -> Found:
    p.require(Permission.SERVICE_VIEW)
    item = await services.get(s, row.id)
    access.ensure_view(p, item, "usługa")
    return _found(item, item.name, _may_change(p, Permission.SERVICE_MANAGE, item))


async def _credential(s: AsyncSession, p: Principal, row: Any) -> Found:
    p.require(Permission.CREDENTIAL_VIEW)
    item = await credentials.get(s, row.id)
    access.ensure_view(p, item, "poświadczenie")
    return _found(item, item.name, _may_change(p, Permission.CREDENTIAL_MANAGE, item))


async def _mcp(s: AsyncSession, p: Principal, row: Any) -> Found:
    p.require(Permission.MCP_VIEW)
    item = await mcp_gateway.get_server(s, row.id)
    access.ensure_view(p, item, "serwer MCP")
    return _found(item, item.name, _may_change(p, Permission.MCP_MANAGE, item))


async def _trigger(s: AsyncSession, p: Principal, row: Any) -> Found:
    item = await triggers.get(s, row.id)
    page = item.kind == triggers.PAGE and p.can(Permission.OBJECT_MANAGE)
    if not page:
        p.require(Permission.TRIGGER_VIEW)
    access.ensure_view(p, item, "usługa wyzwalająca")
    needed = Permission.OBJECT_MANAGE if page else Permission.TRIGGER_MANAGE
    return _found(item, item.name, _may_change(p, needed, item))


async def _package(s: AsyncSession, p: Principal, row: Any) -> Found:
    p.require(Permission.SHARING_VIEW)
    item = await transfer.get_package(s, p, row.id)
    return _found(item, item.name, p.can(Permission.SHARING_MANAGE))


async def _user(s: AsyncSession, p: Principal, row: Any) -> Found:
    p.require(Permission.USER_MANAGE)
    return _found(row, row.display_name, True)


async def _group(s: AsyncSession, p: Principal, row: Any) -> Found:
    p.require(Permission.USER_MANAGE)
    item = await groups.get(s, row.id)
    return _found(item, item.name, True)


async def _guide(s: AsyncSession, p: Principal, row: Any) -> Found:
    item = await guides.get(s, p, row.id)
    return _found(item, item.name, _may_change(p, Permission.GUIDE_MANAGE, item))


async def _library_file(s: AsyncSession, p: Principal, row: Any) -> Found:
    p.require(Permission.LIBRARY_VIEW)
    item = await library.get(s, p, row.id)
    return _found(item, item.name)


async def _form(s: AsyncSession, p: Principal, row: Any) -> Found:
    p.require(Permission.FORM_USE)
    item = await form_library.get(s, p, row.id)
    return _found(item, item.name, access.can_edit(p, item.owner_id))


async def _page(s: AsyncSession, p: Principal, row: Any) -> Found:
    item = await pages.view_for(s, p, row.id)
    return _found(item, item.name, p.can(Permission.OBJECT_MANAGE))


async def _object(s: AsyncSession, p: Principal, row: Any) -> Found:
    _require_any(p, Permission.OBJECT_VIEW, Permission.RECORD_VIEW)
    item = await objects.get(s, row.id)
    return _found(item, item.name, p.can(Permission.OBJECT_MANAGE))


def _record_title(obj: Any, rec: Any) -> str:
    """Wartość pola tytułowego, o ile to pole nie jest poufne (ani teraz, ani w szkicu). Inaczej pusto."""
    live = objects.live(obj)
    key = objects.records.title_key(live)
    if not key:
        return ""
    if key in objects.records.confidential_keys(obj) | objects.records.confidential_keys(live):
        return ""
    value = (rec.data or {}).get(key)
    # zaszyfrowana wartość (pole było poufne przy zapisie) zostaje zaszyfrowana
    if value is None or crypto.is_sealed(value) or not isinstance(value, str | int | float):
        return ""
    return str(value)


async def _record(s: AsyncSession, p: Principal, row: Any) -> Found:
    p.require(Permission.RECORD_VIEW)
    obj = await objects.access.load(s, p, row.object_id)
    rec = await objects.records.get_record(s, objects.live(obj), row.id)
    return _found(rec, _record_title(obj, rec), p.can(Permission.RECORD_MANAGE), objectId=obj.id)


async def _view(s: AsyncSession, p: Principal, row: Any) -> Found:
    _require_any(p, Permission.OBJECT_VIEW, Permission.RECORD_VIEW)
    await objects.access.load(s, p, row.object_id)
    return _found(row, row.name, p.can(Permission.OBJECT_MANAGE), objectId=row.object_id)


async def _quick_action(s: AsyncSession, p: Principal, row: Any) -> Found:
    p.require(Permission.OBJECT_MANAGE)
    await objects.access.load(s, p, row.object_id)
    item = await quick_actions.get_action(s, row.object_id, row.id)
    return _found(item, item.label, True, objectId=item.object_id)


async def _record_trigger(s: AsyncSession, p: Principal, row: Any) -> Found:
    p.require(Permission.OBJECT_MANAGE)
    await objects.access.load(s, p, row.object_id)
    item = await quick_actions.record_triggers.get_trigger(s, row.object_id, row.id)
    return _found(item, item.label, True, objectId=item.object_id)


KINDS: dict[str, Kind] = {
    "agent": Kind(agents.Agent, _agent),
    "skill": Kind(agents.LibrarySkill, _skill),
    "knowledge": Kind(agents.LibraryKnowledge, _knowledge),
    "process": Kind(processes.Process, _process),
    "process_run": Kind(engine.ProcessRun, _process_run),
    "agent_run": Kind(runtime.AgentRun, _agent_run),
    "result": Kind(human.TaskResult, _result),
    "conversation": Kind(chat.Conversation, _conversation),
    "folder": Kind(Folder, _folder),
    "service": Kind(services.Service, _service),
    "credential": Kind(credentials.Credential, _credential),
    "mcp": Kind(mcp_gateway.McpServer, _mcp),
    "trigger": Kind(triggers.TriggerService, _trigger),
    "package": Kind(transfer.TransferPackage, _package),
    "user": Kind(User, _user),
    "group": Kind(UserGroup, _group),
    "guide": Kind(guides.Guide, _guide),
    "library_file": Kind(library.LibraryFile, _library_file),
    "form": Kind(form_library.FormTemplate, _form),
    "page": Kind(pages.Page, _page),
    "object": Kind(objects.ObjectDef, _object),
    "record": Kind(objects.ObjectRecord, _record),
    "view": Kind(objects.ObjectListView, _view),
    "related": Kind(objects.ObjectRelatedList, _view),
    "quick_action": Kind(quick_actions.QuickAction, _quick_action),
    "record_trigger": Kind(quick_actions.RecordTrigger, _record_trigger),
}


def _prefix(hexdigits: str) -> str:
    """Początek identyfikatora UUID z samych cyfr szesnastkowych (myślniki na swoich miejscach)."""
    parts = [hexdigits[0:8], hexdigits[8:12], hexdigits[12:16], hexdigits[16:20], hexdigits[20:]]
    return "-".join(x for x in parts if x)


async def _visible(s: AsyncSession, p: Principal, kind: Kind, prefix: str) -> list[Found] | None:
    """Elementy o tym początku identyfikatora, które ta osoba może otworzyć. ``None`` = za dużo kandydatów."""
    rows = list(
        await s.scalars(
            select(kind.model)
            .where(kind.model.id.like(f"{prefix}%"))
            .order_by(kind.model.id)
            .limit(MAX_CANDIDATES + 1)
        )
    )
    if len(rows) > MAX_CANDIDATES:
        return None
    out = []
    for row in rows:
        try:
            out.append(await kind.check(s, p, row))
        except DomainError:
            continue
    return out


def _short(item_id: str, others: list[str]) -> str:
    """Najkrótszy skrót (co najmniej 8 znaków), który wśród dostępnych wskazuje tylko ten element."""
    mine = item_id.replace("-", "")
    for length in (MIN_SHORT, 12, 16, 20):
        if not any(o.replace("-", "")[:length] == mine[:length] for o in others):
            return mine[:length]
    return mine


async def _external(p: Principal, source: sharing.External, ref: str) -> list[Found] | None:
    """Jak ``_visible`` dla elementów dodatku: ta sama reguła dostępu co w jego ekranach."""
    if source.find is None:
        return []
    ids = await source.find(ref)
    if len(ids) > MAX_CANDIDATES:
        return None
    out = []
    for item_id in ids:
        item = await source.get(item_id)
        if item and access.can_view(p, item.owner_id, item.visibility, item.id):
            out.append(_found(item, item.name, access.can_edit(p, item.owner_id)))
    return out


async def resolve(
    s: AsyncSession,
    p: Principal,
    kind_name: str,
    ref: str,
    *,
    external: sharing.Lookup | None = None,
) -> Found | None:
    """Element o pełnym identyfikatorze albo skrócie ``ref``, jeśli jest dokładnie jeden dostępny."""
    kind = KINDS.get(kind_name)
    source = None
    if external is not None and kind_name.startswith(sharing.EXTERNAL_PREFIX):
        try:
            source = external(kind_name)
        except DomainError:
            return None

    async def visible(prefix: str) -> list[Found] | None:
        if source is not None:
            return await _external(p, source, prefix)
        assert kind is not None
        return await _visible(s, p, kind, prefix)

    ref = ref.lower()
    full = _FULL.fullmatch(ref) is not None
    if (kind is None and source is None) or not (full or _SHORT.fullmatch(ref)):
        return None
    start = ref[:MIN_SHORT]
    near = await visible(start)
    wanted = ref if full else _prefix(ref)
    if near is None:
        # bardzo dużo elementów o tym samym początku: pełny identyfikator nadal działa
        near = await visible(wanted) if full or len(ref) > MIN_SHORT else None
        if near is None:
            return None
    matches = [f for f in near if f.id.startswith(wanted)]
    if len(matches) != 1:
        return None
    item = matches[0]
    others = [f.id for f in near if f.id != item.id]
    return replace(item, kind=kind_name, short=_short(item.id, others))
