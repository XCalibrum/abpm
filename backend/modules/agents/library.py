# SPDX-License-Identifier: LicenseRef-ABPM
"""Biblioteka: skille i źródła wiedzy definiowane raz, wybierane w agentach po identyfikatorze."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import local_dirs
from app.core.errors import Conflict, Issue, NotFound, ValidationFailed
from app.core.revision import revision
from modules import audit, local_commands, mcp_gateway, services
from modules.agents.models import Agent, LibraryKnowledge, LibrarySkill
from modules.agents.spec import (
    BUILDER_PERMISSIONS,
    AbpmData,
    AgentSpec,
    Audience,
    KnowledgeConfig,
    KnowledgeIn,
    SkillIn,
    ToolRefIn,
    capability_permission,
    privileged,
)
from modules.credentials import Credential, UsageRef
from modules.identity import Permission, Principal, Role, User, UserGroup, access, principal_for
from modules.identity import library as shared
from modules.services import Service

ToolIndex = dict[tuple[str, str, str], mcp_gateway.ToolInfo]


async def tool_index(s: AsyncSession) -> ToolIndex:
    tools = await mcp_gateway.list_tools(s, include_disabled=True)
    return {(t.ref.service_id, t.ref.operation, t.ref.environment): t for t in tools}


def resolve_tool(ref: ToolRefIn, index: ToolIndex) -> dict[str, Any]:
    """Odwołanie do operacji usługi → dane do pokazania (brakująca usługa = ``missing``)."""
    info = index.get(ref.key)
    return {
        "service_id": ref.service_id,
        "operation": ref.operation,
        **({"environment": ref.environment} if ref.environment else {}),
        "name": info.name if info else None,
        "title": info.title if info else ref.operation,
        "service_name": info.service_name if info else None,
        "read_only": info.read_only if info else False,
        "missing": info is None,
    }


def _audit(
    s: AsyncSession, actor: Principal, action: str, target: str, id_: str, name: str
) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type=target,
        target_id=id_,
        data={"name": name},
    )


def _seen(viewer: Principal | None, row: Any) -> bool:
    """Listy „używane przez” pokazują tylko elementy widoczne dla oglądającego (bez nazw cudzych prywatnych)."""
    return viewer is None or access.can_view(viewer, row.owner_id, row.visibility, row.id)


async def _used_by_agents(
    s: AsyncSession, field: str, item_id: str, viewer: Principal | None = None
) -> list[dict[str, str]]:
    """Agenci (id + nazwa), których bieżąca konfiguracja wybiera dany skill / źródło wiedzy."""
    agents = await s.scalars(select(Agent).order_by(func.lower(Agent.name)))
    return [
        {"id": a.id, "name": a.name}
        for a in agents
        if item_id in (a.spec.get(field) or []) and _seen(viewer, a)
    ]


async def _used_by(
    s: AsyncSession, field: str, item_id: str, viewer: Principal | None = None
) -> list[str]:
    """Nazwy agentów, których bieżąca konfiguracja wybiera dany skill / źródło wiedzy."""
    return [a["name"] for a in await _used_by_agents(s, field, item_id, viewer)]


def _names(rows: list[Any], viewer: Principal, label: str = "") -> list[str]:
    """Nazwy do komunikatu o użyciu: cudzy prywatny element bez nazwy (tylko liczba)."""
    seen = [f"{label}„{r.name}”" if label else r.name for r in rows if _seen(viewer, r)]
    hidden = len(rows) - len(seen)
    return seen + ([f"prywatne elementy innych osób ({hidden})"] if hidden else [])


async def mcp_server_skills(
    s: AsyncSession, server_id: str, viewer: Principal | None = None
) -> list[dict[str, str]]:
    """Skille, które wybierają serwer MCP."""
    rows = await s.scalars(select(LibrarySkill).order_by(func.lower(LibrarySkill.name)))
    return [
        {"id": k.id, "name": k.name}
        for k in rows
        if server_id in (k.mcp_servers or []) and _seen(viewer, k)
    ]


async def mcp_server_usage(
    s: AsyncSession, server_id: str, viewer: Principal | None = None
) -> list[dict[str, Any]]:
    """Agenci, którzy wybierają serwer MCP bezpośrednio lub przez wybrany skill."""
    if await s.get(mcp_gateway.McpServer, server_id) is None:
        raise NotFound("serwer MCP", server_id)
    skill_ids = {
        skill.id
        for skill in await s.scalars(select(LibrarySkill))
        if server_id in skill.mcp_servers
    }
    agents = await s.scalars(select(Agent).order_by(func.lower(Agent.name)))
    used_by: list[dict[str, Any]] = []
    for agent in agents:
        spec = AgentSpec.model_validate(agent.spec)
        if any(skill_id in skill_ids for skill_id in spec.skills) and _seen(viewer, agent):
            used_by.append({"id": agent.id, "name": agent.name, "direct": False})
    return used_by


async def toolset_usage(
    s: AsyncSession, toolset_id: str, viewer: Principal | None = None
) -> dict[str, list[dict[str, str]]]:
    """Kto używa zestawu Narzędzi XBPM (usługa albo ``builder``): skille, ich agenci i źródła wiedzy."""
    rows = list(await s.scalars(select(LibrarySkill).order_by(func.lower(LibrarySkill.name))))
    if toolset_id == "builder":
        skills = [k for k in rows if k.builder]
    else:
        skills = [k for k in rows if any(t.get("service_id") == toolset_id for t in k.tools or [])]
    skill_ids = {k.id for k in skills}
    agents = [
        {"id": a.id, "name": a.name}
        for a in await s.scalars(select(Agent).order_by(func.lower(Agent.name)))
        if skill_ids & set(AgentSpec.model_validate(a.spec).skills) and _seen(viewer, a)
    ]
    knowledge = await s.scalars(
        select(LibraryKnowledge).order_by(func.lower(LibraryKnowledge.title))
    )
    return {
        "used_by_agents": agents,
        "used_by_skills": [{"id": k.id, "name": k.name} for k in skills if _seen(viewer, k)],
        "used_by_knowledge": [
            {"id": k.id, "name": k.title}
            for k in knowledge
            if (k.config or {}).get("mcp_server_id") == toolset_id and _seen(viewer, k)
        ],
    }


# --- skille -----------------------------------------------------------------------------------


async def _check_skill(s: AsyncSession, body: SkillIn, except_id: str | None = None) -> None:
    stmt = select(LibrarySkill.id).where(func.lower(LibrarySkill.name) == body.name.lower())
    if except_id:
        stmt = stmt.where(LibrarySkill.id != except_id)
    if await s.scalar(stmt):
        raise Conflict("skills.exists", "Skill o tej nazwie już istnieje.")
    index = await tool_index(s)
    issues = [
        Issue(
            "skills.tool_missing",
            f"Narzędzie „{t.operation}” już nie istnieje. Usuń je ze skilla.",
            f"tools.{i}",
        )
        for i, t in enumerate(body.tools)
        if t.key not in index
    ]
    servers = {server.id: server for server in await s.scalars(select(mcp_gateway.McpServer))}
    issues.extend(
        Issue(
            "skills.mcp_missing",
            "Ten serwer MCP już nie istnieje. Usuń go ze skilla.",
            f"mcp_servers.{i}",
        )
        for i, server_id in enumerate(body.mcp_servers)
        if server_id not in servers
    )
    for server_id, names in body.mcp_tool_filter.items():
        server = servers.get(server_id)
        known_names = {t.get("name") for t in server.tools} if server else set()
        if server:
            issues.extend(
                Issue(
                    "skills.mcp_tool_missing",
                    f"Serwer nie ma już narzędzia „{name}”. Usuń je ze skilla.",
                    f"mcp_tool_filter.{server_id}.{name}",
                )
                for name in names
                if name not in known_names
            )
    known = await knowledge_by_id(s, body.knowledge)
    issues.extend(
        Issue(
            "skills.knowledge_missing",
            "To źródło wiedzy już nie istnieje. Usuń je ze skilla.",
            f"knowledge.{i}",
        )
        for i, kid in enumerate(body.knowledge)
        if kid not in known
    )
    refs = [(i, v) for i, v in enumerate(body.builtin_tools) if local_commands.is_skill_ref(v)]
    if refs:
        alive = await local_commands.existing_ids(s)
        issues.extend(
            Issue(
                "skills.command_missing",
                f"Komenda lokalna „{v}” nie istnieje albo jest wyłączona. Usuń ją ze skilla.",
                f"builtin_tools.{i}",
            )
            for i, v in refs
            if v.removeprefix(local_commands.SKILL_PREFIX) not in alive
        )
    if issues:
        raise ValidationFailed("Popraw narzędzia, serwery MCP, wiedzę i komendy skilla.", issues)


async def _check_skill_access(
    s: AsyncSession, actor: Principal, body: SkillIn, before: SkillIn | None = None
) -> None:
    """Skill dostaje tylko usługi, serwery MCP i wiedzę widoczne dla zapisującego."""
    for model, field, now, old in (
        (
            Service,
            "tools",
            [t.service_id for t in body.tools],
            [t.service_id for t in before.tools] if before else [],
        ),
        (
            mcp_gateway.McpServer,
            "mcp_servers",
            body.mcp_servers,
            before.mcp_servers if before else [],
        ),
        (LibraryKnowledge, "knowledge", body.knowledge, before.knowledge if before else []),
    ):
        await access.ensure_usable(s, actor, model, now, field, old)
    await _check_write_tools(s, actor, body, before)
    _check_data_access(actor, body.abpm_data, before.abpm_data if before else None)


async def _check_write_tools(
    s: AsyncSession, actor: Principal, body: SkillIn, before: SkillIn | None
) -> None:
    """Nowe operacje zapisujące cudzej usługi podpina tylko jej właściciel (``services.may_write``)."""
    old = {(t.service_id, t.operation) for t in before.tools} if before else set()
    issues: list[Issue] = []
    for i, tool in enumerate(body.tools):
        if (tool.service_id, tool.operation) in old:
            continue
        svc = await s.get(Service, tool.service_id)
        if svc is not None and not services.may_write(actor, svc, tool.operation):
            message = "Operację zapisującą cudzej usługi podpina tylko jej właściciel."
            issues.append(Issue("skill.tool_write", message, f"tools.{i}"))
    if issues:
        raise ValidationFailed("Popraw narzędzia skilla.", issues)


def _check_data_access(actor: Principal, now: AbpmData, old: AbpmData | None) -> None:
    """Dane z XBPM daje skillowi tylko osoba z dostępem do danych obiektów (``object.manage``): agent czyta przez
    nie rekordy, których autor skilla sam może nie widzieć. Dotyczy tylko rozszerzenia dostępu (włączenie, nowe
    obiekty, „wszystkie obiekty”), zapis bez takiej zmiany przechodzi."""
    if not now.enabled or actor.can(Permission.OBJECT_MANAGE):
        return
    was = old if old is not None and old.enabled else None
    wider = (
        was is None
        or (not now.objects and bool(was.objects))
        or bool(set(now.objects) - set(was.objects) and was.objects)
    )
    if wider:
        message = "Dane z XBPM w skillu włącza osoba z dostępem do danych obiektów."
        raise ValidationFailed(message, [Issue("agents.data_forbidden", message, "abpm_data")])


async def list_skills(
    s: AsyncSession,
    actor: Principal | None = None,
    *,
    limit: int = 100,
    offset: int = 0,
    **filters: Any,
) -> tuple[list[LibrarySkill], int]:
    """Skille widoczne dla użytkownika (filtry scope/folder_id/tag/q) — strona + łączna liczba."""
    stmt = select(LibrarySkill)
    if actor is not None:
        stmt = shared.apply_filters(stmt, LibrarySkill, actor, **filters)
    total = await s.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = await s.scalars(
        stmt.order_by(func.lower(LibrarySkill.name))
        .limit(max(1, min(limit, 200)))
        .offset(max(0, offset))
    )
    return list(rows), int(total)


async def skill_for(
    s: AsyncSession, actor: Principal, skill_id: str, *, edit: bool = False
) -> LibrarySkill:
    skill = await get_skill(s, skill_id)
    (access.ensure_edit if edit else access.ensure_view)(actor, skill, "skill")
    return skill


async def get_skill(s: AsyncSession, skill_id: str) -> LibrarySkill:
    skill = await s.get(LibrarySkill, skill_id)
    if skill is None:
        raise NotFound("skill", skill_id)
    return skill


def check_builder(actor: Principal, scopes: list[str], before: list[str] | None = None) -> None:
    """Nie wolno nadać zakresu budowania, do którego sam nie masz uprawnień (dotyczy tylko nowych zakresów)."""
    issues = [
        Issue(
            "agents.builder_forbidden",
            f"Nie możesz włączyć zakresu „{scope}”, brak uprawnienia {BUILDER_PERMISSIONS[scope]}.",
            f"builder.{i}",
        )
        for i, scope in enumerate(scopes)
        if scope not in (before or []) and not actor.can(BUILDER_PERMISSIONS[scope])
    ]
    if issues:
        raise ValidationFailed("Brak uprawnień do zakresu budowania.", issues)


def check_capabilities(
    actor: Principal, entries: list[str], before: list[str] | None = None
) -> bool:
    """Powłokę (``shell``) i komendy lokalne (``cmd:<id>``) nadaje tylko człowiek z uprawnieniem (domyślnie
    administrator). Dotyczy tylko wpisów nowych dla skilla. Zwraca, czy dodano taki wpis."""
    added = [e for e in entries if capability_permission(e) and e not in (before or [])]
    issues = [
        Issue(
            "agents.capability_forbidden",
            "Powłokę (shell) nadaje skillowi tylko administrator."
            if e == "shell"
            else "Zarządzanie systemem nadaje skillowi tylko osoba z uprawnieniem settings.manage."
            if e == "system"
            else f"Komendę lokalną „{e[4:]}” nadaje skillowi tylko administrator.",
            f"builtin_tools.{entries.index(e)}",
        )
        for e in added
        if not actor.can(capability_permission(e) or "")
    ]
    if issues:
        raise ValidationFailed("Brak uprawnień do zdolności skilla.", issues)
    return bool(added)


async def capability_holders(s: AsyncSession, skills: list[LibrarySkill]) -> dict[str, Principal]:
    """Konta, które nadały skillom zdolności ``shell``/``cmd:`` (``capabilities_by``, puste = właściciel)."""
    ids = {k.capabilities_by or k.owner_id for k in skills if privileged(k.builtin_tools)}
    out: dict[str, Principal] = {}
    for user in await s.scalars(select(User).where(User.id.in_(ids))) if ids else []:
        out[user.id] = await principal_for(s, user)
    return out


def granted_builtins(skill: LibrarySkill, holders: dict[str, Principal]) -> list[str]:
    """Narzędzia wbudowane skilla, które działają teraz: ``shell`` i ``cmd:<id>`` tylko wtedy, gdy konto, które je
    nadało, nadal ma uprawnienie (odebrana rola, wyłączone konto, stary skill autora bez uprawnień = bez nich)."""
    holder = holders.get(skill.capabilities_by or skill.owner_id)
    return [
        e
        for e in skill.builtin_tools or []
        if not (perm := capability_permission(e)) or (holder is not None and holder.can(perm))
    ]


async def create_skill(s: AsyncSession, actor: Principal, body: SkillIn) -> LibrarySkill:
    check_builder(actor, list(body.builder))
    granted = check_capabilities(actor, list(body.builtin_tools))
    await _check_skill(s, body)
    await _check_skill_access(s, actor, body)
    data = body.model_dump()
    skill = LibrarySkill(
        **data, owner_id=actor.user_id, capabilities_by=actor.user_id if granted else None
    )
    s.add(skill)
    await s.flush()
    _audit(s, actor, "skill.create", "skill", skill.id, skill.name)
    return skill


async def update_skill(
    s: AsyncSession, actor: Principal, skill_id: str, body: SkillIn
) -> LibrarySkill:
    skill = await get_skill(s, skill_id)
    check_builder(actor, list(body.builder), list(skill.builder or []))
    granted = check_capabilities(actor, list(body.builtin_tools), list(skill.builtin_tools or []))
    await _check_skill(s, body, skill.id)
    await _check_skill_access(s, actor, body, as_skill_in(skill))
    for key, value in body.model_dump().items():
        setattr(skill, key, value)
    held = privileged(skill.builtin_tools)
    if not held:
        skill.capabilities_by = None
    elif granted or all(actor.can(capability_permission(e) or "") for e in held):
        # zapis przez uprawnionego = zatwierdzenie (też starego skilla autora bez uprawnień)
        skill.capabilities_by = actor.user_id
    _audit(s, actor, "skill.update", "skill", skill.id, skill.name)
    return skill


async def delete_skill(s: AsyncSession, actor: Principal, skill_id: str) -> None:
    skill = await get_skill(s, skill_id)
    rows = [a for a in await s.scalars(select(Agent)) if skill.id in (a.spec.get("skills") or [])]
    if users := _names(rows, actor):
        raise Conflict("skills.in_use", f"Skill jest używany przez: {', '.join(users)}.")
    await s.delete(skill)
    _audit(s, actor, "skill.delete", "skill", skill.id, skill.name)


async def detach_from_skill(
    s: AsyncSession, actor: Principal, skill_id: str, field: str, item_id: str
) -> LibrarySkill:
    """Usuwa ze skilla odwołanie do źródła wiedzy (``knowledge``) albo serwera MCP (``mcp_servers``)."""
    if field not in ("knowledge", "mcp_servers"):
        raise NotFound("rodzaj powiązania", field)
    skill = await get_skill(s, skill_id)
    body = as_skill_in(skill).model_dump()
    body[field] = [i for i in body[field] if i != item_id]
    return await update_skill(s, actor, skill_id, SkillIn.model_validate(body))


def as_skill_in(skill: LibrarySkill) -> SkillIn:
    return SkillIn(
        name=skill.name,
        instructions=skill.instructions,
        tools=[ToolRefIn.model_validate(t) for t in skill.tools],
        mcp_servers=skill.mcp_servers,
        mcp_tool_filter=dict(skill.mcp_tool_filter or {}),
        knowledge=list(skill.knowledge or []),
        builtin_tools=list(skill.builtin_tools or []),
        builder=list(skill.builder or []),
        abpm_data=AbpmData.model_validate(skill.abpm_data or {}),
        output_template=skill.output_template,
    )


def skill_content(skill: LibrarySkill) -> dict[str, Any]:
    return as_skill_in(skill).model_dump()


def knowledge_content(item: LibraryKnowledge) -> dict[str, Any]:
    """Bez przepisu pobierania: układa go serwer w tle i nie może to wyglądać na cudzą edycję."""
    config = {k: v for k, v in (item.config or {}).items() if k != "recipe"}
    return {
        "title": item.title,
        "value": item.value,
        "credential_id": item.credential_id,
        "config": config,
    }


async def skill_out(
    s: AsyncSession, skill: LibrarySkill, index: ToolIndex, viewer: Principal | None = None
) -> dict[str, Any]:
    spec = as_skill_in(skill)
    servers = (
        {
            server.id: server
            for server in await s.scalars(
                select(mcp_gateway.McpServer).where(mcp_gateway.McpServer.id.in_(spec.mcp_servers))
            )
        }
        if spec.mcp_servers
        else {}
    )
    known = await knowledge_by_id(s, spec.knowledge)
    return {
        **access.classification(skill),
        "id": skill.id,
        **spec.model_dump(),
        "resolved_knowledge": [
            {
                "knowledge_id": kid,
                "title": known[kid].title if kid in known else None,
                "kind": known[kid].kind if kid in known else None,
                "missing": kid not in known,
            }
            for kid in spec.knowledge
        ],
        "resolved_tools": [resolve_tool(t, index) for t in spec.tools],
        "resolved_mcp_servers": [
            {
                "server_id": server_id,
                "name": servers[server_id].name if server_id in servers else None,
                "missing": server_id not in servers,
            }
            for server_id in spec.mcp_servers
        ],
        "used_by": await _used_by(s, "skills", skill.id, viewer),
        "used_by_agents": await _used_by_agents(s, "skills", skill.id, viewer),
        "updated_at": skill.updated_at.isoformat(),
        "revision": revision(skill_content(skill)),
    }


async def skills_by_id(s: AsyncSession, ids: list[str]) -> dict[str, LibrarySkill]:
    if not ids:
        return {}
    rows = await s.scalars(select(LibrarySkill).where(LibrarySkill.id.in_(ids)))
    return {r.id: r for r in rows}


# --- wiedza -----------------------------------------------------------------------------------


async def knowledge_for(
    s: AsyncSession, actor: Principal, item_id: str, *, edit: bool = False
) -> LibraryKnowledge:
    item = await get_knowledge(s, item_id)
    (access.ensure_edit if edit else access.ensure_view)(actor, item, "źródło wiedzy")
    return item


async def list_knowledge_for(
    s: AsyncSession,
    actor: Principal,
    *,
    limit: int = 100,
    offset: int = 0,
    **filters: Any,
) -> tuple[list[LibraryKnowledge], int]:
    stmt = shared.apply_filters(select(LibraryKnowledge), LibraryKnowledge, actor, **filters)
    total = await s.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = await s.scalars(
        stmt.order_by(func.lower(LibraryKnowledge.title))
        .limit(max(1, min(limit, 200)))
        .offset(max(0, offset))
    )
    return list(rows), int(total)


async def list_knowledge(s: AsyncSession) -> list[LibraryKnowledge]:
    rows = await s.scalars(select(LibraryKnowledge).order_by(func.lower(LibraryKnowledge.title)))
    return list(rows)


async def get_knowledge(s: AsyncSession, item_id: str) -> LibraryKnowledge:
    item = await s.get(LibraryKnowledge, item_id)
    if item is None:
        raise NotFound("źródło wiedzy", item_id)
    return item


async def _check_knowledge_access(
    s: AsyncSession, actor: Principal, body: KnowledgeIn, before: LibraryKnowledge | None = None
) -> None:
    """Źródło wiedzy korzysta tylko z poświadczenia i serwera MCP widocznych dla zapisującego, a katalog na serwerze
    tylko z katalogów dozwolonych (``app.core.local_dirs``)."""
    if body.kind == "dir" and (before is None or before.value.strip() != body.value.strip()):
        reason = local_dirs.problem(body.value, admin=actor.can(Permission.SERVER_FILES))
        if reason:
            raise ValidationFailed(reason, [Issue("knowledge.dir", reason, "value")])
    # zmiany plików na serwerze włącza tylko ktoś z prawem do plików serwera (także po zmianie ścieżki)
    was_writable = (
        before is not None
        and bool((before.config or {}).get("writable"))
        and before.value.strip() == body.value.strip()
    )
    if (
        body.config
        and body.config.writable
        and not was_writable
        and not actor.can(Permission.SERVER_FILES)
    ):
        reason = "Zmiany plików w katalogu może włączyć tylko administrator"
        raise ValidationFailed(reason, [Issue("knowledge.writable", reason, "config.writable")])
    same_place = (
        before is not None
        and before.kind == body.kind
        and before.value.strip() == body.value.strip()
        and (before.config or {}).get("mcp_server_id")
        == (body.config.mcp_server_id if body.config else None)
    )
    await access.ensure_bindable(
        s,
        actor,
        Credential,
        [body.credential_id],
        "credential_id",
        [before.credential_id] if before is not None and same_place else [],
    )
    server_id = body.config.mcp_server_id if body.config else ""
    old = (before.config or {}) if before else {}
    # w miejscu serwera MCP może stać usługa zewnętrzna
    is_service = bool(server_id) and await s.get(Service, server_id) is not None
    await access.ensure_usable(
        s,
        actor,
        Service if is_service else mcp_gateway.McpServer,
        [server_id or None],
        "config.mcp_server_id",
        [old.get("mcp_server_id")],
    )
    if is_service and body.config:
        kept = set(old.get("mcp_tools") or []) if old.get("mcp_server_id") == server_id else set()
        server = await mcp_gateway.get_any(s, server_id)
        if any(
            not mcp_gateway.may_call(actor, server, t)
            for t in body.config.mcp_tools
            if t not in kept
        ):
            reason = "Operację zapisującą cudzej usługi podpina tylko jej właściciel."
            raise ValidationFailed(
                reason, [Issue("knowledge.mcp_write", reason, "config.mcp_tools")]
            )


async def create_knowledge(
    s: AsyncSession, actor: Principal, body: KnowledgeIn
) -> LibraryKnowledge:
    await _check_knowledge_credential(s, body)
    await _check_knowledge_access(s, actor, body)
    data = body.model_dump()
    data["config"] = (body.config or KnowledgeConfig()).model_dump()
    item = LibraryKnowledge(**data, owner_id=actor.user_id)
    s.add(item)
    await s.flush()
    _audit(s, actor, "knowledge.create", "knowledge", item.id, item.title)
    return item


async def update_knowledge(
    s: AsyncSession, actor: Principal, item_id: str, body: KnowledgeIn
) -> LibraryKnowledge:
    item = await get_knowledge(s, item_id)
    if body.kind != item.kind:
        raise Conflict(
            "knowledge.kind",
            "Rodzaju zapisanego źródła nie da się zmienić. Utwórz nowe źródło.",
        )
    await _check_knowledge_credential(s, body)
    await _check_knowledge_access(s, actor, body, item)
    data = body.model_dump()
    if body.config is None:
        del data["config"]
    else:
        old = item.config or {}
        same = (
            all(
                old.get(key, data["config"][key]) == data["config"][key]
                for key in ("mcp_server_id", "mcp_tools")
            )
            and old.get("agent_hint", "") == data["config"]["agent_hint"]
        )
        # przepis układa serwer w tle: formularz bez niego nie ma go kasować
        if data["config"]["recipe"] is None and same:
            data["config"]["recipe"] = old.get("recipe")
    for key, value in data.items():
        setattr(item, key, value)
    _audit(s, actor, "knowledge.update", "knowledge", item.id, item.title)
    return item


async def delete_knowledge(s: AsyncSession, actor: Principal, item_id: str) -> None:
    item = await get_knowledge(s, item_id)
    agents = [
        a for a in await s.scalars(select(Agent)) if item.id in (a.spec.get("knowledge") or [])
    ]
    skills = [k for k in await s.scalars(select(LibrarySkill)) if item.id in (k.knowledge or [])]
    users = _names(agents, actor) + _names(skills, actor, "skill ")
    if users:
        raise Conflict("knowledge.in_use", f"Źródło jest używane przez: {', '.join(users)}.")
    await s.delete(item)
    _audit(s, actor, "knowledge.delete", "knowledge", item.id, item.title)


async def knowledge_out(
    s: AsyncSession, item: LibraryKnowledge, viewer: Principal | None = None
) -> dict[str, Any]:
    return {
        **access.classification(item),
        "id": item.id,
        "kind": item.kind,
        "title": item.title,
        "value": item.value,
        "credential_id": item.credential_id,
        "config": KnowledgeConfig.model_validate(item.config or {}).model_dump(),
        "used_by": await _used_by(s, "knowledge", item.id, viewer),
        "used_by_skills": await knowledge_skills(s, item.id, viewer),
        "used_by_agents": await knowledge_agents(s, item.id, viewer),
        "updated_at": item.updated_at.isoformat(),
        "revision": revision(knowledge_content(item)),
    }


async def knowledge_skills(
    s: AsyncSession, item_id: str, viewer: Principal | None = None
) -> list[dict[str, str]]:
    """Skille, które wymagają źródła wiedzy."""
    rows = await s.scalars(select(LibrarySkill).order_by(func.lower(LibrarySkill.name)))
    return [
        {"id": k.id, "name": k.name}
        for k in rows
        if item_id in (k.knowledge or []) and _seen(viewer, k)
    ]


async def knowledge_agents(
    s: AsyncSession, item_id: str, viewer: Principal | None = None
) -> list[dict[str, str]]:
    """Agenci używający źródła wiedzy: wprost (``via=direct``) albo przez wybrany skill (``via=skill``)."""
    skills = {k["id"]: k["name"] for k in await knowledge_skills(s, item_id, viewer)}
    out: list[dict[str, str]] = []
    for a in await s.scalars(select(Agent).order_by(func.lower(Agent.name))):
        if not _seen(viewer, a):
            continue
        for sid in a.spec.get("skills") or []:
            if sid in skills:
                out.append({"id": a.id, "name": a.name, "via": "skill", "skill_name": skills[sid]})
    return out


async def knowledge_by_id(s: AsyncSession, ids: list[str]) -> dict[str, LibraryKnowledge]:
    if not ids:
        return {}
    rows = await s.scalars(select(LibraryKnowledge).where(LibraryKnowledge.id.in_(ids)))
    return {r.id: r for r in rows}


async def _check_audience(s: AsyncSession, audience: Audience) -> None:
    roles = {r.value for r in Role}
    issues = [
        Issue("knowledge.audience_role", f"Nie ma roli „{r}”.", "config.audience.roles")
        for r in audience.roles
        if r not in roles
    ]
    if audience.users:
        known = set(await s.scalars(select(User.id).where(User.id.in_(audience.users))))
        if set(audience.users) - known:
            issues.append(
                Issue(
                    "knowledge.audience_user",
                    "Wybierz użytkowników z listy.",
                    "config.audience.users",
                )
            )
    if audience.groups:
        known_groups = set(
            await s.scalars(select(UserGroup.id).where(UserGroup.id.in_(audience.groups)))
        )
        if set(audience.groups) - known_groups:
            issues.append(
                Issue(
                    "knowledge.audience_group",
                    "Wybierz grupy z listy.",
                    "config.audience.groups",
                )
            )
    if issues:
        raise ValidationFailed("Popraw odbiorców.", issues)


async def _check_knowledge_credential(s: AsyncSession, body: KnowledgeIn) -> None:
    if body.config:
        await _check_audience(s, body.config.audience)
    server_id = body.config.mcp_server_id if body.config else ""
    if (
        server_id
        and await s.get(mcp_gateway.McpServer, server_id) is None
        and await s.get(Service, server_id) is None
    ):
        raise ValidationFailed(
            "Wybrany serwer MCP albo usługa nie istnieje.",
            [Issue("knowledge.mcp", "Wybierz serwer MCP z listy.", "config.mcp_server_id")],
        )
    if body.credential_id and await s.get(Credential, body.credential_id) is None:
        raise ValidationFailed(
            "Wybrane poświadczenie nie istnieje.",
            [
                Issue(
                    "knowledge.credential",
                    "Wybierz poświadczenie z listy.",
                    "credential_id",
                )
            ],
        )


async def credential_usage(s: AsyncSession, cred_id: str) -> list[str]:
    """Port A06: zewnętrzne źródła wiedzy korzystające z poświadczenia."""
    rows = await s.execute(
        select(LibraryKnowledge.id, LibraryKnowledge.title).where(
            LibraryKnowledge.credential_id == cred_id
        )
    )
    return [UsageRef(f"źródło wiedzy „{title}”", f"/config/knowledge/{id_}") for id_, title in rows]
