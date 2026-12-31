# SPDX-License-Identifier: LicenseRef-ABPM
"""API agentów (lista, konfiguracja, wersje, duplikat, prompt) i biblioteki (skille, wiedza)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import listing
from app.core.errors import Issue, ValidationFailed
from app.core.revision import guarded
from app.deps import db_session
from modules import mcp_gateway
from modules.agents import library, service
from modules.agents.models import Agent, LibraryKnowledge, LibrarySkill
from modules.agents.spec import AgentSpec, KnowledgeIn, SkillIn
from modules.identity import Permission, Principal, Visibility, access
from modules.identity import library as shared
from modules.identity.deps import current_user, require

router = APIRouter(
    tags=["agents"], route_class=shared.audited_route(Agent, LibrarySkill, LibraryKnowledge)
)
manage = require(Permission.AGENT_MANAGE)
library_manage = require(Permission.SKILL_MANAGE)  # skille i wiedza: rola skill_author
#: wersja, na której pracował zapisujący (``revision`` z odpowiedzi), patrz ``app.core.revision``
Base = Query(default=None, max_length=32)


@router.get("/agents")
async def list_agents(
    scope: str = "all",
    folder_id: str | None = None,
    tag: str | None = None,
    q: str = "",
    ids: str = "",
    exclude: str = "",
    text: str = Query(default="", max_length=200),
    limit: int | None = Query(default=None, ge=0, le=listing.MAX_PAGE),
    offset: int = Query(default=0, ge=0),
    in_folder: str | None = None,
    letter: str = "",
    sort: listing.SortKey = "name",
    direction: listing.SortDir | None = Query(default=None, alias="dir"),
    model: str = Query(default="", max_length=2000),
    effort: str = Query(default="", max_length=100),
    skill: str = Query(default="", max_length=2000),
    sub_agents: bool | None = None,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Agenci widoczni dla użytkownika: ``scope`` = all | mine | public, opcjonalnie folder (``root`` — główny), tag, nazwa.
    Filtry przyjmują kilka wartości („a|b”, pasuje dowolna): ``model`` i ``effort`` (``@default`` = brak własnego), ``skill`` (id), ``sub_agents``.
    ``in_folder`` pokazuje zawartość folderu tak jak lista w UI (``root`` obejmuje agentów z niewidocznych folderów),
    z ``limit`` tak samo działa ``folder_id=root``. Bez ``limit`` wychodzi najwyżej 200 pozycji. ``text`` szuka słów w nazwie, roli i modelu.
    ``ids`` i ``exclude`` (po przecinku), ``letter``, ``sort``, ``dir``, ``limit`` i ``offset`` dają stronę: ``total``
    to wszyscy pasujący, ``letters`` i ``folder_counts`` opisują listę, ``models`` to modele do filtra."""
    listing.only(effort, ("@default", "low", "medium", "high", "xhigh", "max"), "effort")
    if folder_id == "root" and limit is not None and in_folder is None:
        in_folder, folder_id = "root", None
    result = await service.page_agents(
        s,
        p,
        scope=scope,
        folder_id=folder_id,
        tag=tag,
        ids=listing.id_set(ids) if ids else None,
        exclude=listing.id_set(exclude),
        text=text,
        filters=service.AgentFilters(
            model=model, effort=effort, skill=skill, sub_agents=sub_agents
        ),
        in_folder=in_folder,
        q=q,
        letter=letter,
        sort=sort,
        direction=direction,
        limit=listing.MAX_PAGE if limit is None else limit,
        offset=offset,
    )
    found = result.listed
    counts = await service.counts(s)
    kc = await service.capability_counts(s, found.items)
    usage = await service.sub_agent_usage(s, p)
    return {
        "items": [service.summary(a, counts, kc, usage) for a in found.items],
        "total": found.total,
        "letters": found.letters,
        "folder_counts": found.folder_counts,
        "all_total": found.all_total,
        "models": result.models,
    }


@router.get("/agents/mcp-servers/{server_id}/usage")
async def mcp_server_usage(
    server_id: str, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    agents = await library.mcp_server_usage(s, server_id, p)
    return {
        "used_by": [a["name"] for a in agents],
        "used_by_agents": agents,
        "used_by_skills": await library.mcp_server_skills(s, server_id, p),
    }


@router.get("/agents/toolsets/{toolset_id}/usage")
async def toolset_usage(
    toolset_id: str, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return await library.toolset_usage(s, toolset_id, p)


@router.delete("/agents/{agent_id}/links/{field}/{item_id}", status_code=204)
async def detach_link(
    agent_id: str,
    field: str,
    item_id: str,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    """Odpina skill, źródło wiedzy albo serwer MCP od agenta (``field``: skills | knowledge | mcp_servers)."""
    await service.get_for(s, p, agent_id, edit=True)
    await service.detach(s, p, agent_id, field, item_id)
    await s.commit()


class AgentPackageInstall(BaseModel):
    name: str = Field(default="", max_length=120)


@router.post("/agents/packages/{slug}/install", status_code=201)
async def install_agent_package(
    slug: str,
    body: AgentPackageInstall,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Paczka agenta tematycznego jako jedna operacja: skill z instrukcjami i serwerami MCP oraz agent z tym skillem."""
    if not p.can(Permission.MCP_MANAGE.value):
        raise ValidationFailed(
            "Instalacja paczki agenta wymaga uprawnienia do serwerów MCP.",
            [Issue("mcp.agent_package_perm", "Brak uprawnienia.")],
        )
    plan = await mcp_gateway.agent_package_plan(s, slug)
    spec = plan["spec"]
    name = body.name.strip() or spec["name"]
    rules = "\n".join(f"- {r}" for r in spec["rules"])
    examples = "\n".join(f"- {x}" for x in spec["examples"])
    skill = await library.create_skill(
        s,
        p,
        SkillIn(
            name=name,
            instructions=f"{spec['system_prompt']}\n\nZasady:\n{rules}\n\nPrzykładowe zadania:\n{examples}",
            mcp_servers=plan["server_ids"],
        ),
    )
    agent = await service.create(
        s,
        p,
        AgentSpec(
            name=name,
            description=spec["description"],
            goal=spec["system_prompt"],
            model=spec["model"],
            skills=[skill.id],
        ),
    )
    await s.commit()
    return {"agent_id": agent.id, "skill_id": skill.id, "name": name}


@router.post("/agents", status_code=201)
async def create_agent(
    body: AgentSpec, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    agent = await service.create(s, p, body)
    await s.commit()
    return await service.detail(s, agent, p)


@router.get("/agents/{agent_id}")
async def get_agent(
    agent_id: str, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return await service.detail(s, await service.get_for(s, p, agent_id), p)


@router.put("/agents/{agent_id}")
async def update_agent(
    agent_id: str,
    body: AgentSpec,
    base: str | None = Base,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    await service.get_for(s, p, agent_id, edit=True)
    async with guarded(
        s,
        Agent,
        agent_id,
        base,
        service.content,
        kind="agents",
        what="agent",
        subject="Agent zmienił się",
    ):
        agent = await service.update(s, p, agent_id, body)
    await s.commit()
    return await service.detail(s, agent, p)


@router.delete("/agents/{agent_id}", status_code=204)
async def delete_agent(
    agent_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> None:
    await service.get_for(s, p, agent_id, edit=True)
    await service.delete(s, p, agent_id)
    await s.commit()


@router.post("/agents/{agent_id}/duplicate", status_code=201)
async def duplicate_agent(
    agent_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    await service.get_for(
        s, p, agent_id
    )  # kopię może zrobić każdy, kto agenta widzi (nowy właściciel, prywatna)
    agent = await service.duplicate(s, p, agent_id)
    await s.commit()
    return await service.detail(s, agent, p)


class MetaIn(BaseModel):
    visibility: Visibility | None = None
    folder_id: str | None = Field(default=None, max_length=36)
    clear_folder: bool = False
    tags: list[str] | None = Field(default=None, max_length=50)


@router.patch("/agents/{agent_id}/meta")
async def agent_meta(
    agent_id: str,
    body: MetaIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Widoczność, folder i tagi agenta (właściciel albo administrator)."""
    agent = await service.get_for(s, p, agent_id, edit=True)
    await shared.set_meta(
        s,
        p,
        agent,
        visibility=body.visibility,
        folder_id=None if body.clear_folder else (body.folder_id if body.folder_id else False),
        tags=body.tags,
    )
    await s.commit()
    return await service.detail(s, agent, p)


class ChildIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    overrides: dict[str, Any] = Field(default_factory=dict)


class ParentIn(BaseModel):
    parent_id: str | None = Field(default=None, max_length=36)


@router.post("/agents/{agent_id}/children", status_code=201)
async def create_child(
    agent_id: str,
    body: ChildIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Child agent: dziedziczy konfigurację tego agenta, nadpisuje tylko podane pola."""
    child = await service.create_child(s, p, agent_id, body.name.strip(), body.overrides)
    await s.commit()
    return await service.detail(s, child, p)


@router.get("/agents/{agent_id}/children")
async def list_children(
    agent_id: str, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    await service.get_for(s, p, agent_id)
    counts = await service.counts(s)
    kids = [
        c
        for c in await service.children(s, agent_id)
        if access.can_view(p, c.owner_id, c.visibility, c.id)
    ]
    kc = await service.capability_counts(s, kids)
    return {"items": [service.summary(c, counts, kc) for c in kids]}


@router.get("/agents/{agent_id}/tool-scope")
async def tool_scope_options(
    agent_id: str, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Z czego można wybrać zakres narzędzi zadania (krok procesu)."""
    agent = await service.get_for(s, p, agent_id)
    return await service.scope_options(s, AgentSpec.model_validate(agent.spec))


@router.get("/agents/{agent_id}/effective")
async def effective_spec(
    agent_id: str, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Pełna konfiguracja efektywna (dla childa: parent + nadpisania) — to ją przypina uruchomienie."""
    agent = await service.get_for(s, p, agent_id)
    return {"spec": agent.spec, "version": agent.version}


@router.put("/agents/{agent_id}/parent")
async def set_parent(
    agent_id: str,
    body: ParentIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Zmiana parenta (``null`` — odłączenie: agent staje się pełnym, niezależnym)."""
    agent = await service.set_parent(s, p, agent_id, body.parent_id)
    await s.commit()
    return await service.detail(s, agent, p)


@router.get("/agents/{agent_id}/versions")
async def list_versions(
    agent_id: str, _: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    await service.get_for(s, _, agent_id)
    rows = await service.versions(s, agent_id)
    return {
        "items": [
            {
                "version": v.version,
                "created_at": v.created_at.isoformat(),
                "created_by": v.created_by,
            }
            for v in rows
        ]
    }


@router.get("/agents/{agent_id}/prompt")
async def preview_prompt(
    agent_id: str, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    agent = await service.get_for(s, p, agent_id)
    return {"prompt": await service.system_prompt(s, AgentSpec.model_validate(agent.spec))}


def _ids(raw: str) -> list[str] | None:
    """``ids=a,b`` → lista identyfikatorów (puste = bez filtra), do rozwiązania nazw wybranych elementów."""
    found = [x for x in raw.split(",") if x][:200]
    return found or None


# --- biblioteka: skille -----------------------------------------------------------------------


@router.get("/skills")
async def list_skills(
    scope: str = "all",
    folder_id: str | None = None,
    tag: str | None = None,
    q: str = "",
    ids: str = "",
    limit: int = 100,
    offset: int = 0,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Skille widoczne dla użytkownika (zakres, folder, tag, nazwa), stronicowane."""
    rows, total = await library.list_skills(
        s,
        p,
        limit=limit,
        offset=offset,
        scope=scope,
        folder_id=folder_id,
        tag=tag,
        q=q,
        ids=_ids(ids),
    )
    index = await library.tool_index(s)
    return {"items": [await library.skill_out(s, k, index, p) for k in rows], "total": total}


@router.post("/skills", status_code=201)
async def create_skill(
    body: SkillIn, p: Principal = Depends(library_manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    skill = await library.create_skill(s, p, body)
    await s.commit()
    return await library.skill_out(s, skill, await library.tool_index(s), p)


@router.get("/skills/{skill_id}")
async def get_skill(
    skill_id: str, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    skill = await library.skill_for(s, p, skill_id)
    return await library.skill_out(s, skill, await library.tool_index(s), p)


@router.put("/skills/{skill_id}")
async def update_skill(
    skill_id: str,
    body: SkillIn,
    base: str | None = Base,
    p: Principal = Depends(library_manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    await library.skill_for(s, p, skill_id, edit=True)
    async with guarded(
        s,
        LibrarySkill,
        skill_id,
        base,
        library.skill_content,
        kind="skills",
        what="skill",
        subject="Skill zmienił się",
    ):
        skill = await library.update_skill(s, p, skill_id, body)
    await s.commit()
    return await library.skill_out(s, skill, await library.tool_index(s), p)


@router.delete("/skills/{skill_id}/links/{field}/{item_id}", status_code=204)
async def detach_skill_link(
    skill_id: str,
    field: str,
    item_id: str,
    p: Principal = Depends(library_manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    """Odpina od skilla źródło wiedzy albo serwer MCP (``field``: knowledge | mcp_servers)."""
    await library.skill_for(s, p, skill_id, edit=True)
    await library.detach_from_skill(s, p, skill_id, field, item_id)
    await s.commit()


@router.delete("/skills/{skill_id}", status_code=204)
async def delete_skill(
    skill_id: str, p: Principal = Depends(library_manage), s: AsyncSession = Depends(db_session)
) -> None:
    await library.skill_for(s, p, skill_id, edit=True)
    await library.delete_skill(s, p, skill_id)
    await s.commit()


# --- biblioteka: wiedza -----------------------------------------------------------------------


@router.get("/knowledge")
async def list_knowledge(
    scope: str = "all",
    folder_id: str | None = None,
    tag: str | None = None,
    q: str = "",
    ids: str = "",
    limit: int = 100,
    offset: int = 0,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Źródła wiedzy widoczne dla użytkownika (zakres, folder, tag, nazwa), stronicowane."""
    rows, total = await library.list_knowledge_for(
        s,
        p,
        limit=limit,
        offset=offset,
        scope=scope,
        folder_id=folder_id,
        tag=tag,
        q=q,
        ids=_ids(ids),
    )
    return {"items": [await library.knowledge_out(s, k, p) for k in rows], "total": total}


@router.post("/knowledge", status_code=201)
async def create_knowledge(
    body: KnowledgeIn, p: Principal = Depends(library_manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    item = await library.create_knowledge(s, p, body)
    await s.commit()
    return await library.knowledge_out(s, item, p)


@router.get("/knowledge/{item_id}")
async def get_knowledge(
    item_id: str, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return await library.knowledge_out(s, await library.knowledge_for(s, p, item_id), p)


@router.put("/knowledge/{item_id}")
async def update_knowledge(
    item_id: str,
    body: KnowledgeIn,
    base: str | None = Base,
    p: Principal = Depends(library_manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    await library.knowledge_for(s, p, item_id, edit=True)
    async with guarded(
        s,
        LibraryKnowledge,
        item_id,
        base,
        library.knowledge_content,
        kind="knowledge",
        what="źródło wiedzy",
        subject="Źródło wiedzy zmieniło się",
    ):
        item = await library.update_knowledge(s, p, item_id, body)
    await s.commit()
    return await library.knowledge_out(s, item, p)


@router.delete("/knowledge/{item_id}", status_code=204)
async def delete_knowledge(
    item_id: str, p: Principal = Depends(library_manage), s: AsyncSession = Depends(db_session)
) -> None:
    await library.knowledge_for(s, p, item_id, edit=True)
    await library.delete_knowledge(s, p, item_id)
    await s.commit()


@router.patch("/skills/{skill_id}/meta")
async def skill_meta(
    skill_id: str,
    body: MetaIn,
    p: Principal = Depends(library_manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Widoczność, folder i tagi skilla (właściciel albo administrator)."""
    skill = await library.skill_for(s, p, skill_id, edit=True)
    await shared.set_meta(
        s,
        p,
        skill,
        visibility=body.visibility,
        folder_id=None if body.clear_folder else (body.folder_id if body.folder_id else False),
        tags=body.tags,
    )
    await s.commit()
    return await library.skill_out(s, skill, await library.tool_index(s), p)


@router.patch("/knowledge/{item_id}/meta")
async def knowledge_meta(
    item_id: str,
    body: MetaIn,
    p: Principal = Depends(library_manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Widoczność, folder i tagi źródła wiedzy. Poświadczenia nigdy nie są udostępniane (zostają przy źródle)."""
    item = await library.knowledge_for(s, p, item_id, edit=True)
    await shared.set_meta(
        s,
        p,
        item,
        visibility=body.visibility,
        folder_id=None if body.clear_folder else (body.folder_id if body.folder_id else False),
        tags=body.tags,
    )
    await s.commit()
    return await library.knowledge_out(s, item, p)
