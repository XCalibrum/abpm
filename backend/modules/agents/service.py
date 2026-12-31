# SPDX-License-Identifier: LicenseRef-ABPM
"""Katalog agentów: zapis bloczków z walidacją odwołań, wersje, duplikowanie, podgląd promptu."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import listing
from app.core.errors import Conflict, Issue, NotFound, ValidationFailed
from app.core.revision import revision
from modules import audit, mcp_gateway
from modules.agents import inherit, library, prompt
from modules.agents.models import Agent, AgentVersion, LibrarySkill
from modules.agents.spec import (
    BUILDER_PERMISSIONS,
    INDEXED_KINDS,
    AgentSpec,
    McpServerRef,
    ResolvedAgentSpec,
    ToolRefIn,
    capability_permission,
    privileged,
)
from modules.identity import Principal, access, folders
from modules.identity import library as shared

COPY_SUFFIX = " (kopia)"


async def _servers(s: AsyncSession) -> dict[str, mcp_gateway.McpServer]:
    return {m.id: m for m in await s.scalars(select(mcp_gateway.McpServer))}


async def _sub_agent_graph(s: AsyncSession) -> dict[str, list[str]]:
    """Agent → id jego sub-agentów (z bieżących konfiguracji)."""
    rows = await s.execute(select(Agent.id, Agent.spec))
    return {i: [r["agent_id"] for r in (spec.get("sub_agents") or [])] for i, spec in rows}


def reaches(graph: dict[str, list[str]], start: str, target: str) -> bool:
    """Czy z ``start`` da się dojść do ``target`` po sub-agentach (przeszukanie grafu, odporne na pętle)."""
    seen: set[str] = set()
    stack = [start]
    while stack:
        cur = stack.pop()
        if cur == target:
            return True
        if cur not in seen:
            seen.add(cur)
            stack.extend(graph.get(cur, []))
    return False


async def _check_sub_agents(s: AsyncSession, spec: AgentSpec, agent_id: str | None) -> list[Issue]:
    if not spec.sub_agents:
        return []
    existing = set(
        await s.scalars(
            select(Agent.id).where(
                Agent.id.in_([r.agent_id for r in spec.sub_agents]), Agent.system_key.is_(None)
            )
        )
    )
    graph = await _sub_agent_graph(s)
    issues: list[Issue] = []
    for i, ref in enumerate(spec.sub_agents):
        path = f"sub_agents.{i}"
        if ref.agent_id == agent_id:
            issues.append(
                Issue("agents.sub_agent_self", "Agent nie może być własnym sub-agentem.", path)
            )
        elif ref.agent_id not in existing:
            issues.append(Issue("agents.sub_agent_missing", "Ten agent nie istnieje.", path))
        elif agent_id and reaches(graph, ref.agent_id, agent_id):
            issues.append(
                Issue(
                    "agents.sub_agent_cycle",
                    "Ten agent już (pośrednio) deleguje do edytowanego agenta, powstałby cykl.",
                    path,
                )
            )
    return issues


def _sub_ids(refs: Any) -> list[str]:
    return [r["agent_id"] if isinstance(r, dict) else r.agent_id for r in refs]


async def _check_refs(s: AsyncSession, spec: AgentSpec, agent_id: str | None = None) -> None:
    skills = await library.skills_by_id(s, spec.skills)
    issues = [
        Issue("agents.skill_missing", "Ten skill nie istnieje.", f"skills.{i}")
        for i, sid in enumerate(spec.skills)
        if sid not in skills
    ]
    issues += await _check_sub_agents(s, spec, agent_id)
    if issues:
        raise ValidationFailed("Popraw konfigurację agenta.", issues)


async def _check_name(s: AsyncSession, name: str, except_id: str | None = None) -> None:
    stmt = select(Agent.id).where(func.lower(Agent.name) == name.lower())
    if except_id:
        stmt = stmt.where(Agent.id != except_id)
    if await s.scalar(stmt):
        raise Conflict("agents.exists", "Agent o tej nazwie już istnieje.")


async def _check_builder(
    s: AsyncSession, actor: Principal, spec: AgentSpec, before: list[str] | None = None
) -> None:
    """Nie wolno dodać agentowi skilla z zakresem budowania albo zdolnością (``shell``, ``cmd:<id>``), do których
    sam nie masz uprawnień. Dotyczy tylko skilli nowych dla agenta (``before`` = skille przed zmianą)."""
    skills = await library.skills_by_id(s, spec.skills)
    issues: list[Issue] = []
    for i, sid in enumerate(spec.skills):
        if sid in (before or []) or sid not in skills:
            continue
        denied = [x for x in skills[sid].builder or [] if not actor.can(BUILDER_PERMISSIONS[x])]
        if denied:
            issues.append(
                Issue(
                    "agents.builder_forbidden",
                    f"Skill „{skills[sid].name}” włącza zakres budowania „{denied[0]}”, "
                    f"a nie masz uprawnienia {BUILDER_PERMISSIONS[denied[0]]}.",
                    f"skills.{i}",
                )
            )
        if forbidden := sorted(
            e
            for e in privileged(skills[sid].builtin_tools)
            if not actor.can(capability_permission(e) or "")
        ):
            issues.append(
                Issue(
                    "agents.capability_forbidden",
                    f"Skill „{skills[sid].name}” daje "
                    + (
                        "powłokę (shell)"
                        if "shell" in forbidden
                        else "zarządzanie systemem (potrzebne settings.manage)"
                        if "system" in forbidden
                        else f"komendę lokalną „{forbidden[0][4:]}”"
                    )
                    + ", a dodać go do agenta może tylko administrator.",
                    f"skills.{i}",
                )
            )
    if issues:
        raise ValidationFailed("Popraw konfigurację agenta.", issues)


def _audit(s: AsyncSession, actor: Principal, action: str, agent: Agent, **data: Any) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="agent",
        target_id=agent.id,
        data={"name": agent.name, **data},
    )


async def create(s: AsyncSession, actor: Principal, spec: AgentSpec) -> Agent:
    await _check_name(s, spec.name)
    await _check_refs(s, spec)
    await access.ensure_usable(s, actor, LibrarySkill, spec.skills, "skills")
    await access.ensure_usable(s, actor, Agent, _sub_ids(spec.sub_agents), "sub_agents")
    await _check_builder(s, actor, spec)
    agent = Agent(name=spec.name, spec=spec.model_dump(), owner_id=actor.user_id)
    s.add(agent)
    await s.flush()
    s.add(AgentVersion(agent_id=agent.id, version=1, spec=agent.spec, created_by=actor.user_id))
    _audit(s, actor, "agent.create", agent)
    return agent


async def get(s: AsyncSession, agent_id: str) -> Agent:
    agent = await s.get(Agent, agent_id)
    if agent is None:
        raise NotFound("agent", agent_id)
    return agent


def content(agent: Agent) -> dict[str, Any]:
    """Treść, którą podmienia zapis konfiguracji (do ``revision``)."""
    return agent.spec


async def update(s: AsyncSession, actor: Principal, agent_id: str, spec: AgentSpec) -> Agent:
    agent = await get(s, agent_id)
    await _check_name(s, spec.name, agent.id)
    await _check_refs(s, spec, agent.id)
    before = list(agent.spec.get("skills") or [])
    await access.ensure_usable(s, actor, LibrarySkill, spec.skills, "skills", before)
    # delegacja uruchamia sub-agenta z jego narzędziami: wskazać wolno tylko agenta, którego się widzi
    await access.ensure_usable(
        s,
        actor,
        Agent,
        _sub_ids(spec.sub_agents),
        "sub_agents",
        _sub_ids(agent.spec.get("sub_agents") or []),
    )
    await _check_builder(s, actor, spec, before)
    data = spec.model_dump()
    if agent.parent_id:
        # child: zapisujemy tylko to, czym różni się od parenta; przywrócona wartość parenta czyści nadpisanie
        parent = await get(s, agent.parent_id)
        agent.overrides = inherit.diff(parent.spec, data)
        data = inherit.merge(parent.spec, agent.overrides, spec.name)
    if data == agent.spec and spec.name == agent.name:
        return agent  # bez zmian — bez nowej wersji
    _new_version(s, actor, agent, data, "agent.update")
    await _propagate(s, actor, agent)
    return agent


LINK_FIELDS = ("skills", "sub_agents")


async def detach(
    s: AsyncSession, actor: Principal, agent_id: str, field: str, item_id: str
) -> Agent:
    """Usuwa z konfiguracji agenta odwołanie do skilla, by dało się usunąć skill."""
    agent = await get(s, agent_id)
    if field not in LINK_FIELDS:
        raise NotFound("rodzaj powiązania", field)
    spec = dict(agent.spec)
    spec[field] = [
        i for i in spec.get(field) or [] if (i["agent_id"] if isinstance(i, dict) else i) != item_id
    ]
    return await update(s, actor, agent_id, AgentSpec.model_validate(spec))


def _new_version(
    s: AsyncSession, actor: Principal, agent: Agent, data: dict[str, Any], action: str, **extra: Any
) -> None:
    """Zapisuje nową konfigurację (efektywną) agenta jako kolejną wersję i audytuje zmienione pola."""
    changed = sorted(k for k in set(data) | set(agent.spec) if data.get(k) != agent.spec.get(k))
    agent.name, agent.spec, agent.version = str(data["name"]), data, agent.version + 1
    s.add(
        AgentVersion(agent_id=agent.id, version=agent.version, spec=data, created_by=actor.user_id)
    )
    _audit(s, actor, action, agent, version=agent.version, fields=changed, **extra)


async def children(s: AsyncSession, agent_id: str) -> list[Agent]:
    rows = await s.scalars(
        select(Agent).where(Agent.parent_id == agent_id).order_by(func.lower(Agent.name))
    )
    return list(rows)


async def _propagate(s: AsyncSession, actor: Principal, parent: Agent) -> None:
    """Zmiana parenta odświeża konfigurację efektywną wszystkich potomków (każdy dostaje nową wersję)."""
    for child in await children(s, parent.id):
        data = inherit.merge(parent.spec, child.overrides, child.name)
        if data != child.spec:
            _new_version(s, actor, child, data, "agent.inherit", parent=parent.id)
        await _propagate(s, actor, child)


async def _parent_map(s: AsyncSession) -> dict[str, str | None]:
    rows = await s.execute(select(Agent.id, Agent.parent_id))
    return {i: p for i, p in rows}


async def create_child(
    s: AsyncSession, actor: Principal, parent_id: str, name: str, overrides: dict[str, Any]
) -> Agent:
    """Nowy child: dziedziczy konfigurację parenta, nadpisuje tylko ``overrides`` (zawsze ma własną nazwę)."""
    parent = await get_for(s, actor, parent_id)
    clean = {k: v for k, v in overrides.items() if k in inherit.OVERRIDABLE}
    unknown = sorted(set(overrides) - set(inherit.OVERRIDABLE))
    if unknown:
        raise ValidationFailed(
            "Tego pola nie można nadpisać.",
            [
                Issue(
                    "agents.override_field",
                    f"Pole „{unknown[0]}” nie podlega nadpisaniu.",
                    "overrides",
                )
            ],
        )
    data = inherit.merge(parent.spec, clean, name)
    spec = AgentSpec.model_validate(data)  # pełna, zwalidowana konfiguracja efektywna
    await _check_name(s, spec.name)
    await _check_refs(s, spec)
    await _check_builder(s, actor, spec)
    data = spec.model_dump()
    agent = Agent(
        name=spec.name, spec=data, owner_id=actor.user_id, parent_id=parent.id, overrides=clean
    )
    s.add(agent)
    await s.flush()
    s.add(AgentVersion(agent_id=agent.id, version=1, spec=data, created_by=actor.user_id))
    _audit(s, actor, "agent.create_child", agent, parent=parent.id, fields=sorted(clean))
    return agent


async def set_parent(
    s: AsyncSession, actor: Principal, agent_id: str, parent_id: str | None
) -> Agent:
    """Zmiana parenta jedną akcją (z walidacją cyklu i konfiguracji efektywnej); ``None`` = odłączenie.

    Odłączenie kopiuje bieżącą konfigurację efektywną do własnych nadpisań — agent staje się pełnym, niezależnym."""
    agent = await get_for(s, actor, agent_id, edit=True)
    if parent_id is None:
        if agent.parent_id is None:
            return agent
        agent.overrides = {k: agent.spec[k] for k in inherit.OVERRIDABLE if k in agent.spec}
        agent.parent_id = None
        _audit(s, actor, "agent.detach", agent)
        await s.flush()
        return agent
    parent = await get_for(s, actor, parent_id)
    if inherit.would_cycle(agent.id, parent.id, await _parent_map(s)):
        raise Conflict(
            "agents.cycle", "Agent nie może dziedziczyć od samego siebie ani od swojego potomka."
        )
    data = AgentSpec.model_validate(
        inherit.merge(parent.spec, agent.overrides, agent.name)
    ).model_dump()
    agent.parent_id = parent.id
    if data != agent.spec:
        _new_version(s, actor, agent, data, "agent.reparent", parent=parent.id)
    else:
        _audit(s, actor, "agent.reparent", agent, parent=parent.id)
    await _propagate(s, actor, agent)
    await s.flush()
    return agent


async def counts(s: AsyncSession) -> dict[str, tuple[int, int]]:
    """Dla każdego agenta z potomkami: (dzieci bezpośrednie, wszyscy potomkowie) — z jednej kwerendy."""
    parent_of = await _parent_map(s)
    kids: dict[str, list[str]] = {}
    for i, p in parent_of.items():
        if p:
            kids.setdefault(p, []).append(i)

    def total(i: str, seen: frozenset[str]) -> int:
        return sum(1 + total(k, seen | {k}) for k in kids.get(i, []) if k not in seen)

    return {i: (len(ks), total(i, frozenset({i}))) for i, ks in kids.items()}


async def descendant_ids(s: AsyncSession, agent_id: str) -> set[str]:
    parent_of = await _parent_map(s)
    out: set[str] = set()
    frontier = {agent_id}
    while frontier:
        nxt = {i for i, p in parent_of.items() if p in frontier} - out
        out |= nxt
        frontier = nxt
    return out


async def duplicate(s: AsyncSession, actor: Principal, agent_id: str) -> Agent:
    source = await get(s, agent_id)
    spec = AgentSpec.model_validate(source.spec)
    base = spec.name[: 120 - len(COPY_SUFFIX) - 3] + COPY_SUFFIX
    name, n = base, 2
    while await s.scalar(select(Agent.id).where(func.lower(Agent.name) == name.lower())):
        name, n = f"{base} {n}", n + 1
    return await create(s, actor, spec.model_copy(update={"name": name}))


async def delete(s: AsyncSession, actor: Principal, agent_id: str) -> None:
    agent = await get(s, agent_id)
    kids = await children(s, agent.id)
    if kids:
        raise Conflict(
            "agents.has_children",
            f"Agent ma agentów potomnych ({len(kids)}) — odłącz je albo usuń najpierw.",
        )
    users = (await sub_agent_usage(s)).get(agent.id, [])
    if users:
        seen = (await sub_agent_usage(s, actor)).get(agent.id, [])
        names = ", ".join(u["name"] for u in seen[:3]) or "prywatni agenci innych osób"
        raise Conflict(
            "agents.used_as_sub_agent",
            f"Agent jest sub-agentem innych agentów ({names}). Odepnij go najpierw.",
        )
    await s.delete(agent)
    _audit(s, actor, "agent.delete", agent)


async def sub_agent_usage(
    s: AsyncSession, viewer: Principal | None = None
) -> dict[str, list[dict[str, str]]]:
    """Agent → lista agentów, którzy mają go jako sub-agenta (``{"id", "name"}``). Z ``viewer`` bez cudzych
    prywatnych agentów (ich nazwy nie wychodzą poza właściciela)."""
    # z definicji tylko lista sub-agentów: przy tysiącach agentów całe ``spec`` to megabajty na każdej stronie
    rows = await s.execute(
        select(
            Agent.id, Agent.name, Agent.spec["sub_agents"], Agent.owner_id, Agent.visibility
        ).order_by(func.lower(Agent.name))
    )
    out: dict[str, list[dict[str, str]]] = {}
    for agent_id, name, refs, owner_id, visibility in rows:
        if viewer is not None and not access.can_view(viewer, owner_id, visibility, agent_id):
            continue
        for ref in refs or []:
            out.setdefault(ref["agent_id"], []).append({"id": agent_id, "name": name})
    return out


#: wartość filtrów ``model`` i ``effort`` oznaczająca brak własnego ustawienia (domyślny z Ustawień)
DEFAULT_CHOICE = "@default"


@dataclass(frozen=True)
class AgentFilters:
    """Filtry listy agentów po polach konfiguracji (efektywnej, więc child liczy się z dziedziczonymi)."""

    model: str = ""
    effort: str = ""
    skill: str = ""
    sub_agents: bool | None = None

    @property
    def active(self) -> bool:
        return bool(self.model or self.effort or self.skill) or self.sub_agents is not None

    def matches(self, agent: Any) -> bool:
        """``agent``: encja albo wiersz z ``spec``."""
        spec = agent.spec
        if self.model and (spec.get("model") or DEFAULT_CHOICE) not in listing.picked(self.model):
            return False
        effort = spec.get("effort") or DEFAULT_CHOICE
        if self.effort and effort not in listing.picked(self.effort):
            return False
        skills = spec.get("skills") or []
        if self.skill and not any(x in skills for x in listing.picked(self.skill)):
            return False
        return self.sub_agents is None or bool(spec.get("sub_agents")) == self.sub_agents


def models_in_use(models: Iterable[str | None]) -> list[str]:
    """Wybrane modele bez powtórzeń, do listy filtra. Brak własnego: ``DEFAULT_CHOICE``."""
    used = {str(m or DEFAULT_CHOICE) for m in models}
    return sorted(used, key=lambda m: (m != DEFAULT_CHOICE, m.lower()))


async def list_agents(
    s: AsyncSession, actor: Principal | None = None, **filters: Any
) -> list[Agent]:
    """Lista agentów; z ``actor`` — tylko widoczni dla niego (z filtrami scope/folder_id/tag/q)."""
    stmt = select(Agent).where(Agent.system_key.is_(None)).order_by(func.lower(Agent.name))
    if actor is not None:
        stmt = shared.apply_filters(stmt, Agent, actor, **filters)
    return list(await s.scalars(stmt))


@dataclass
class AgentPage:
    listed: listing.Listed[Agent]
    #: modele w użyciu wśród wszystkich agentów zakresu (przed szukaniem i filtrami)
    models: list[str]


async def page_agents(
    s: AsyncSession,
    actor: Principal,
    *,
    scope: str = "all",
    folder_id: str | None = None,
    tag: str | None = None,
    ids: list[str] | None = None,
    exclude: list[str] | None = None,
    text: str = "",
    filters: AgentFilters | None = None,
    in_folder: str | None = None,
    q: str = "",
    letter: str = "",
    sort: listing.SortKey = "name",
    direction: listing.SortDir | None = None,
    limit: int | None = None,
    offset: int = 0,
) -> AgentPage:
    """Strona listy agentów. Uprawnienia, zakres, folder i tag zawęża SQL (przed stroną), a konfiguracje
    czytane są tylko dla pozycji ze strony (i dla wierszy objętych filtrem po konfiguracji).

    ``text``: słowa szukane naraz w nazwie, roli i modelu (wybór sub-agentów); ``q`` to tylko nazwa."""
    filters = filters or AgentFilters()
    words = text.casefold().split()
    columns: list[Any] = [
        Agent.id,
        Agent.name,
        Agent.folder_id,
        Agent.created_at,
        Agent.updated_at,
        Agent.spec["model"].as_string().label("model"),
    ]
    if words:
        columns.append(Agent.spec["role"].as_string().label("role"))
    if filters.active:
        columns.append(Agent.spec)
    stmt = shared.apply_filters(
        select(*columns).where(Agent.system_key.is_(None)).order_by(func.lower(Agent.name)),
        Agent,
        actor,
        scope=scope,
        folder_id=folder_id,
        tag=tag,
        ids=ids,
    )
    if exclude:
        stmt = stmt.where(Agent.id.not_in(exclude))
    rows: list[Any] = list((await s.execute(stmt)).all())

    def match(row: Any) -> bool:
        if words:
            blob = f"{row.name} {row.role or ''} {row.model or ''}".casefold()
            if not all(w in blob for w in words):
                return False
        return not filters.active or filters.matches(row)

    found = listing.arrange(
        rows,
        known_folders=(
            [f.id for f in await folders.list_for(s, actor, "agents")] if in_folder else ()
        ),
        in_folder=in_folder,
        q=q,
        match=match,
        letter=letter,
        sort=sort,
        direction=direction,
        limit=limit,
        offset=offset,
    )
    page = listing.Listed(
        await listing.load_in_order(s, Agent, [r.id for r in found.items]),
        found.total,
        found.letters,
        found.folder_counts,
        found.all_total,
    )
    return AgentPage(page, models_in_use(r.model for r in rows))


async def get_for(s: AsyncSession, actor: Principal, agent_id: str, *, edit: bool = False) -> Agent:
    """Agent z kontrolą dostępu: cudzy prywatny = 404, cudzy publiczny do edycji = 403."""
    agent = await get(s, agent_id)
    if agent.system_key:  # agenta systemowego nikt nie ogląda, nie zmienia i nie wybiera
        raise NotFound("agent", agent_id)
    (access.ensure_edit if edit else access.ensure_view)(actor, agent, "agent")
    return agent


async def ensure_system(s: AsyncSession, actor: Principal, key: str, spec: AgentSpec) -> Agent:
    """Agent systemowy o kluczu ``key`` z konfiguracją ``spec``: zakłada go przy pierwszym użyciu, a po zmianie
    ustawień (np. modelu) dopisuje nową wersję. Właścicielem zostaje osoba, która użyła go pierwsza."""
    agent = await s.scalar(select(Agent).where(Agent.system_key == key))
    if agent is None:
        name, n = spec.name, 2
        while await s.scalar(select(Agent.id).where(func.lower(Agent.name) == name.lower())):
            name, n = f"{spec.name} {n}", n + 1
        agent = Agent(
            name=name,
            spec=spec.model_copy(update={"name": name}).model_dump(),
            owner_id=actor.user_id,
            system_key=key,
        )
        s.add(agent)
        await s.flush()
        s.add(AgentVersion(agent_id=agent.id, version=1, spec=agent.spec, created_by=actor.user_id))
        _audit(s, actor, "agent.create", agent, system=key)
        return agent
    wanted = spec.model_copy(update={"name": agent.name}).model_dump()
    if agent.spec != wanted:
        agent.spec, agent.version = wanted, agent.version + 1
        s.add(
            AgentVersion(
                agent_id=agent.id, version=agent.version, spec=wanted, created_by=actor.user_id
            )
        )
        _audit(s, actor, "agent.update", agent, system=key)
    return agent


async def versions(s: AsyncSession, agent_id: str) -> list[AgentVersion]:
    await get(s, agent_id)
    rows = await s.scalars(
        select(AgentVersion)
        .where(AgentVersion.agent_id == agent_id)
        .order_by(AgentVersion.version.desc())
    )
    return list(rows)


async def get_version(s: AsyncSession, agent_id: str, version: int) -> AgentSpec:
    row = await s.scalar(
        select(AgentVersion).where(
            AgentVersion.agent_id == agent_id, AgentVersion.version == version
        )
    )
    if row is not None:
        return AgentSpec.model_validate(row.spec)
    # brak wiersza historii (np. po przeniesieniu danych) dla bieżącej wersji: bierzemy konfigurację agenta
    agent = await s.get(Agent, agent_id)
    if agent is not None and agent.version == version:
        return AgentSpec.model_validate(agent.spec)
    raise NotFound("wersja agenta", f"{agent_id}@{version}")


def summary(
    agent: Agent,
    counts: dict[str, tuple[int, int]] | None = None,
    knowledge: dict[str, tuple[int, int]] | None = None,
    usage: dict[str, list[dict[str, str]]] | None = None,
) -> dict[str, Any]:
    """``counts``: id → (dzieci bezpośrednie, wszyscy potomkowie); composite = ma co najmniej jedno dziecko.
    ``usage``: id → agenci, którzy używają go jako sub-agenta (ikonka na karcie)."""
    spec = AgentSpec.model_validate(agent.spec)
    direct, total = (counts or {}).get(agent.id, (0, 0))
    return {
        "used_by_agents": (usage or {}).get(agent.id, []),
        "sub_agent_count": len(spec.sub_agents),
        "parent_id": agent.parent_id,
        "children_count": direct,
        "descendants_count": total,
        "composite": direct > 0,
        **access.classification(agent),
        "id": agent.id,
        "name": spec.name,
        "role": spec.role,
        "description": spec.description,
        "avatar": spec.avatar.model_dump(),
        "model": spec.model,
        "runtime": spec.runtime,
        "effort": spec.effort,
        "skill_count": len(spec.skills),
        "knowledge_count": (knowledge or {}).get(agent.id, (0, 0))[0],
        "tool_count": (knowledge or {}).get(agent.id, (0, 0))[1],
        "memory_mode": spec.memory_mode,
        "version": agent.version,
        "updated_at": agent.updated_at.isoformat(),
    }


async def _inheritance(s: AsyncSession, agent: Agent) -> dict[str, Any]:
    """Skąd bierze się konfiguracja: rodzic, nadpisania, pola dziedziczone i nadpisane."""
    parent = await s.get(Agent, agent.parent_id) if agent.parent_id else None
    overridden = sorted(agent.overrides) if parent else []
    return {
        "parent_name": parent.name if parent else None,
        "overrides": agent.overrides if parent else {},
        "overridden_fields": overridden,
        "inherited_fields": [f for f in inherit.OVERRIDABLE if f not in overridden]
        if parent
        else [],
        "effective_spec": agent.spec,
    }


async def detail(s: AsyncSession, agent: Agent, viewer: Principal | None = None) -> dict[str, Any]:
    """Pełna konfiguracja + to, co agent dostaje przez skille (narzędzia, serwery MCP, wiedza)."""
    spec = AgentSpec.model_validate(agent.spec)
    index = await library.tool_index(s)
    servers = await _servers(s)
    skills = await library.skills_by_id(s, spec.skills)
    via_tool: dict[tuple[str, str, str], list[str]] = {}
    via_server: dict[str, list[str]] = {}
    for sid in spec.skills:
        skill = skills.get(sid)
        if skill is None:
            continue
        for t in skill.tools:
            key = (t["service_id"], t["operation"], t.get("environment", ""))
            via_tool.setdefault(key, []).append(skill.name)
        for server_id in skill.mcp_servers:
            via_server.setdefault(server_id, []).append(skill.name)
    mcp = [
        {
            "server_id": m.server_id,
            "name": servers[m.server_id].name if m.server_id in servers else None,
            "tools": m.tools,
            "missing": m.server_id not in servers,
            "via": via_server.get(m.server_id, []),
        }
        for m in await effective_mcp_servers(s, spec)
    ]
    return {
        **summary(
            agent,
            await counts(s),
            await capability_counts(s, [agent]),
            await sub_agent_usage(s, viewer),
        ),
        **await shared.audit_of(s, agent),
        **await _inheritance(s, agent),
        "spec": spec.model_dump(),
        "revision": revision(content(agent)),
        "effective_tools": [
            {
                **library.resolve_tool(ref, index),
                "via": via_tool.get(ref.key, []),
            }
            for ref in await effective_tools(s, spec)
        ],
        "effective_mcp": mcp,
        "resolved_skills": [
            {
                "id": sid,
                "name": skills[sid].name if sid in skills else None,
                "missing": sid not in skills,
            }
            for sid in spec.skills
        ],
        "effective_knowledge": await effective_knowledge_info(s, spec),
        "effective_builtin": _granted(
            spec,
            skills,
            "builtin_tools",
            await library.capability_holders(s, list(skills.values())),
        ),
        "effective_builder": _granted(spec, skills, "builder"),
        "resolved_sub_agents": await _resolve_sub_agents(s, spec),
    }


def _granted(
    spec: AgentSpec,
    skills: dict[str, LibrarySkill],
    field: str,
    holders: dict[str, Principal] | None = None,
) -> list[dict[str, Any]]:
    """Grupy narzędzi wbudowanych albo zakresy budowania z wybranych skilli: ``{key, via}`` w kolejności skilli.
    Narzędzia wbudowane tylko zatwierdzone (``holders`` z ``library.capability_holders``)."""
    via: dict[str, list[str]] = {}
    for sid in spec.skills:
        if skill := skills.get(sid):
            keys = (
                library.granted_builtins(skill, holders or {})
                if field == "builtin_tools"
                else getattr(skill, field) or []
            )
            for key in keys:
                via.setdefault(key, []).append(skill.name)
    return [{"key": key, "via": names} for key, names in via.items()]


def _merged_abpm_data(spec: AgentSpec, skills: dict[str, LibrarySkill]) -> dict[str, Any]:
    """„Dane z XBPM” z wybranych skilli: włączone, gdy któryś skill je włącza. Skill bez wskazanych obiektów
    daje wszystkie, w przeciwnym razie suma wskazanych obiektów."""
    enabled, everything, objects = False, False, []
    for sid in spec.skills:
        data = (skills[sid].abpm_data or {}) if sid in skills else {}
        if not data.get("enabled"):
            continue
        enabled = True
        if data.get("objects"):
            objects += [o for o in data["objects"] if o not in objects]
        else:
            everything = True
    return {"enabled": enabled, "objects": [] if everything else objects}


async def resolve(s: AsyncSession, spec: AgentSpec) -> ResolvedAgentSpec:
    """Konfiguracja agenta z narzędziami wbudowanymi i zakresami Budowania w XBPM z jego skilli (do przebiegu)."""
    skills = await library.skills_by_id(s, spec.skills)
    indexed = [k.id for k in await effective_knowledge(s, spec) if k.kind in INDEXED_KINDS]
    # powłoka i komendy lokalne tylko ze skilli, którym nadał je ktoś, kto nadal ma uprawnienie
    holders = await library.capability_holders(s, list(skills.values()))
    return ResolvedAgentSpec.model_validate(
        {
            **spec.model_dump(),
            "knowledge_ids": indexed,
            "builtin_tools": [g["key"] for g in _granted(spec, skills, "builtin_tools", holders)],
            "builder": [g["key"] for g in _granted(spec, skills, "builder")],
            "abpm_data": _merged_abpm_data(spec, skills),
        }
    )


async def _resolve_sub_agents(s: AsyncSession, spec: AgentSpec) -> list[dict[str, Any]]:
    found = {
        a.id: a
        for a in await s.scalars(
            select(Agent).where(Agent.id.in_([r.agent_id for r in spec.sub_agents]))
        )
    }
    return [
        {
            "agent_id": r.agent_id,
            "name": found[r.agent_id].name if r.agent_id in found else None,
            "role": found[r.agent_id].spec.get("role", "") if r.agent_id in found else "",
            "hint": r.hint,
            "missing": r.agent_id not in found,
        }
        for r in spec.sub_agents
    ]


async def effective_tools(s: AsyncSession, spec: AgentSpec) -> list[ToolRefIn]:
    """Narzędzia usług agenta: te, które dają mu skille (bez powtórzeń)."""
    skills = await library.skills_by_id(s, spec.skills)
    refs: list[ToolRefIn] = []
    for sid in spec.skills:
        if sid in skills:
            refs += [ToolRefIn.model_validate(t) for t in skills[sid].tools]
    seen: set[tuple[str, str, str]] = set()
    out = []
    for ref in refs:
        if (key := ref.key) not in seen:
            seen.add(key)
            out.append(ref)
    return out


async def effective_mcp_servers(s: AsyncSession, spec: AgentSpec) -> list[McpServerRef]:
    """Serwery MCP agenta z jego skilli: skill bez zawężenia daje cały serwer, z zawężeniem wskazane narzędzia."""
    skills = await library.skills_by_id(s, spec.skills)
    merged: dict[str, list[str] | None] = {}
    for sid in spec.skills:
        skill = skills.get(sid)
        if skill is None:
            continue
        for server_id in skill.mcp_servers:
            names = (skill.mcp_tool_filter or {}).get(server_id)
            if server_id not in merged:
                merged[server_id] = list(names) if names is not None else None
                continue
            current = merged[server_id]
            if current is None or names is None:
                merged[server_id] = None
            else:
                merged[server_id] = list(dict.fromkeys([*current, *names]))
    return [McpServerRef(server_id=server_id, tools=tools) for server_id, tools in merged.items()]


async def scope_options(s: AsyncSession, spec: AgentSpec) -> dict[str, Any]:
    """Narzędzia usług i serwerów MCP, które agent ma ze skilli: z nich wybiera się zakres kroku procesu."""
    refs = [mcp_gateway.ToolRef(*t.key) for t in await effective_tools(s, spec)]
    services = [
        {
            "service_id": t.ref.service_id,
            "operation": t.ref.operation,
            **({"environment": t.ref.environment} if t.ref.environment else {}),
            "service_name": t.service_name,
            "name": t.title,
            "description": t.description.split("\n")[0][:300],
        }
        for t in await mcp_gateway.tools_for(s, refs)
    ]
    mcp_refs = await effective_mcp_servers(s, spec)
    rows = {m.id: m for m in await s.scalars(select(mcp_gateway.McpServer))}
    servers = []
    for ref in mcp_refs:
        if (server := rows.get(ref.server_id)) is None:
            continue
        known = {str(t.get("name")): str(t.get("description") or "") for t in server.tools or []}
        names = list(known) if ref.tools is None else ref.tools
        servers.append(
            {
                "server_id": server.id,
                "name": server.name,
                "tools": [{"name": n, "description": known.get(n, "")[:300]} for n in names],
            }
        )
    return {"services": services, "servers": servers}


async def effective_knowledge_info(s: AsyncSession, spec: AgentSpec) -> list[dict[str, Any]]:
    """Wiedza agenta z jego skilli (kolejność skilli i wiedzy w skillu), bez powtórzeń.
    Brakujące odwołanie zostaje na liście jako ``missing`` (bez ciszy)."""
    skills = await library.skills_by_id(s, spec.skills)
    required: dict[str, list[str]] = {}
    for sid in spec.skills:
        if sid in skills:
            for kid in skills[sid].knowledge or []:
                if skills[sid].name not in required.setdefault(kid, []):
                    required[kid].append(skills[sid].name)
    ids = list(dict.fromkeys(required))
    items = await library.knowledge_by_id(s, ids)
    return [
        {
            "knowledge_id": kid,
            "title": items[kid].title if kid in items else None,
            "kind": items[kid].kind if kid in items else None,
            "required_by": required.get(kid, []),
            "missing": kid not in items,
        }
        for kid in ids
    ]


async def effective_knowledge(s: AsyncSession, spec: AgentSpec) -> list[Any]:
    """Istniejące źródła wiedzy agenta (wprost + ze skilli) jako encje biblioteki."""
    info = [i for i in await effective_knowledge_info(s, spec) if not i["missing"]]
    items = await library.knowledge_by_id(s, [i["knowledge_id"] for i in info])
    return [items[i["knowledge_id"]] for i in info]


async def capability_counts(s: AsyncSession, agents: list[Agent]) -> dict[str, tuple[int, int]]:
    """Na agenta: (źródła wiedzy, narzędzia usług i serwery MCP) z jego skilli, bez powtórzeń i bez brakujących."""
    wanted = list(dict.fromkeys(i for a in agents for i in a.spec.get("skills") or []))
    skills = await library.skills_by_id(s, wanted)
    out: dict[str, tuple[int, int]] = {}
    for a in agents:
        knowledge: set[str] = set()
        tools: set[tuple[str, ...] | str] = set()
        for sid in a.spec.get("skills") or []:
            if skill := skills.get(sid):
                knowledge |= set(skill.knowledge or [])
                tools |= {
                    (t["service_id"], t["operation"], t.get("environment", "")) for t in skill.tools
                }
                tools |= set(skill.mcp_servers or [])
                tools |= {("builtin", g) for g in skill.builtin_tools or []}
        out[a.id] = (len(knowledge), len(tools))
    return out


async def knowledge_dirs(s: AsyncSession, spec: AgentSpec) -> list[str]:
    """Katalogi ze skutecznych źródeł wiedzy (Claude CLI ``--add-dir``): wprost i wymagane przez skille."""
    # katalog o zawężonych odbiorcach nie trafia do agenta jako pliki, tylko przez indeks z filtrem
    return [
        k.value
        for k in await effective_knowledge(s, spec)
        if k.kind == "dir" and not any(((k.config or {}).get("audience") or {}).values())
    ]


async def writable_knowledge_dirs(s: AsyncSession, spec: AgentSpec) -> list[str]:
    """Te z ``knowledge_dirs``, w których agent może zmieniać pliki (katalog oznaczony „agent zmienia pliki”)."""
    dirs = set(await knowledge_dirs(s, spec))
    return [
        k.value
        for k in await effective_knowledge(s, spec)
        if k.kind == "dir" and k.value in dirs and (k.config or {}).get("writable")
    ]


async def system_prompt(s: AsyncSession, spec: AgentSpec) -> str:
    index = await library.tool_index(s)
    skills = await library.skills_by_id(s, spec.skills)
    return prompt.compose(
        spec,
        skills=[library.as_skill_in(skills[sid]) for sid in spec.skills if sid in skills],
        tool_names={k: v.name for k, v in index.items()},
    )
