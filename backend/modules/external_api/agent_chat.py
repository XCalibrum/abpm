# SPDX-License-Identifier: LicenseRef-ABPM
"""Rozmowy z agentami w aplikacji na pulpicie i na telefonie (``/api/ext/v1/agents``, ``/conversations``).

Te same rozmowy co czat w XBPM (moduł ``chat``): ta sama sesja CLI, katalog, załączniki, tagi, gwiazdka, audyt
i limity. Agent jest dostępny, gdy administrator włączył funkcję (``external_api.desktop.agents`` albo
``external_api.mobile.agents``), agent ma „Dostępny w aplikacji” tego kanału (``spec.desktop`` albo ``spec.mobile``),
a osoba widzi go w XBPM i ma prawo ``agent.run``. Zużycie AI z aplikacji ma źródło równe kanałowi.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError, NotFound
from modules import agents, audit, chat, files
from modules.external_api.api import feature_on
from modules.external_api.clients import Client
from modules.identity import Folder, Permission, Principal
from modules.runtime import ACTIVE, AgentRun, RunManager

#: źródła w zapisie zużycia AI (Wykorzystanie AI, filtr „Źródło”): kanał aplikacji
SOURCES = ("desktop", "mobile")
PAGE_MAX = 100
#: dopisek, który czat dokleja do treści wiadomości z listą załączników (aplikacja pokazuje same nazwy)
FILES_HEADER = "\n\nZałączniki (pliki w katalogu roboczym):"


class ConversationIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class ConversationPatch(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    favorite: bool | None = None
    #: cała lista tagów rozmowy (zastępuje dotychczasowe)
    tags: list[str] | None = Field(default=None, max_length=50)


class MessageIn(BaseModel):
    text: str = Field(default="", max_length=100_000)
    #: pliki wgrane wcześniej przez ``POST /v1/files`` (wymaga funkcji plików)
    files: list[str] = Field(default_factory=list, max_length=10)


async def enabled(s: AsyncSession, client: Client) -> bool:
    return client.channel in SOURCES and await feature_on(s, client, "agents")


async def _require(s: AsyncSession, client: Client) -> None:
    if not await enabled(s, client):
        raise DomainError("not_found", "Nie ma takiego adresu.", status_code=404)


def _shown(agent: Any, client: Client) -> bool:
    """Czy agent ma włączone „Dostępny w aplikacji” kanału klienta (``spec.desktop`` albo ``spec.mobile``)."""
    return client.channel in SOURCES and bool((agent.spec or {}).get(client.channel))


async def available(s: AsyncSession, p: Principal, client: Client) -> list[Any]:
    """Agenci, z którymi osoba może rozmawiać w aplikacji (widoczni dla niej i włączeni w tym kanale)."""
    return [a for a in await agents.list_agents(s, p) if _shown(a, client)]


async def _agent(s: AsyncSession, p: Principal, client: Client, agent_id: str) -> Any:
    """Agent dostępny w aplikacji. Cudzy prywatny i niedostępny w aplikacji wyglądają jak nieistniejące."""
    await _require(s, client)
    p.require(Permission.AGENT_RUN)
    agent = await agents.get_for(s, p, agent_id)
    if not _shown(agent, client):
        raise NotFound("agent", agent_id)
    return agent


def _agent_item(agent: Any, folders: dict[str, str]) -> dict[str, Any]:
    spec = agent.spec or {}
    avatar = spec.get("avatar") or {}
    return {
        "id": agent.id,
        "name": str(spec.get("name") or agent.name),
        "role": str(spec.get("role") or ""),
        "description": str(spec.get("description") or ""),
        "avatar": {"color": avatar.get("color", "blue"), "variant": avatar.get("variant", 0)},
        "folder": folders.get(agent.folder_id or ""),
    }


async def _own_folders(s: AsyncSession, p: Principal) -> dict[str, str]:
    """Nazwy folderów osoby (foldery są prywatne, cudzego folderu nie pokazujemy)."""
    rows = await s.execute(select(Folder.id, Folder.name).where(Folder.owner_id == p.user_id))
    return {fid: name for fid, name in rows}


async def list_agents(
    s: AsyncSession, p: Principal, client: Client, q: str, offset: int, limit: int
) -> dict[str, Any]:
    """Agenci dostępni w aplikacji: szukanie po nazwie, roli i opisie, strony, nazwa folderu osoby."""
    await _require(s, client)
    p.require(Permission.AGENT_RUN)
    found = await available(s, p, client)
    words = q.strip().lower().split()
    if words:
        found = [
            a
            for a in found
            if all(
                w
                in " ".join(
                    str((a.spec or {}).get(k) or "") for k in ("name", "role", "description")
                ).lower()
                for w in words
            )
        ]
    folders = await _own_folders(s, p)
    limit = max(1, min(limit, PAGE_MAX))
    page = found[max(0, offset) : max(0, offset) + limit]
    return {"items": [_agent_item(a, folders) for a in page], "total": len(found)}


def question(prompt: str) -> str:
    """Treść wiadomości osoby bez doklejonych przez czat list załączników i rekordów."""
    text = prompt.split(FILES_HEADER)[0]
    return text.split("\n\n" + chat.RECORDS_HEADER)[0]


def _message(run: AgentRun, names: list[str]) -> dict[str, Any]:
    return {
        "id": run.id,
        "status": run.status,
        "text": question(run.prompt),
        "attachments": names,
        "answer": run.result_text or "",
        "error": run.error if run.status != "succeeded" else None,
        "created_at": run.created_at.isoformat() if run.created_at else None,
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
    }


def _conv_item(conv: Any, tags: list[str], names: dict[str, str]) -> dict[str, Any]:
    return {
        **chat.to_dict_conv(conv, tags),
        "agent_name": names.get(conv.agent_id, ""),
    }


async def conversation_view(s: AsyncSession, conv: Any, agent: Any) -> dict[str, Any]:
    runs = await chat.messages(s, conv.id)
    by_run: dict[str | None, list[str]] = {}
    for a in await chat.attachments(s, conv.id):
        by_run.setdefault(a.run_id, []).append(a.name)
    tags = (await chat.tags_of(s, [conv.id]))[conv.id]
    active = next((r.id for r in runs if r.status in ACTIVE), None)
    return {
        **_conv_item(conv, tags, {agent.id: str((agent.spec or {}).get("name") or agent.name)}),
        "agent": _agent_item(agent, {}),
        "messages": [_message(r, by_run.get(r.id, [])) for r in runs],
        "active_run_id": active,
        "can_attach": await chat.can_read_files(s, agent.id),
    }


async def _conversation(
    s: AsyncSession, p: Principal, client: Client, conv_id: str
) -> tuple[Any, Any]:
    """Własna rozmowa z agentem dostępnym w aplikacji. Rozmowy ze stron i asystenta zadania zostają w XBPM."""
    await _require(s, client)
    conv = await chat.get_own(s, p, conv_id)
    if conv.page_id is not None or conv.task_id is not None:
        raise NotFound("rozmowa", conv_id)
    agent = await _agent(s, p, client, conv.agent_id)
    return conv, agent


async def start(
    s: AsyncSession,
    p: Principal,
    client: Client,
    agent_id: str,
    body: ConversationIn,
    ip: str | None,
) -> dict[str, Any]:
    agent = await _agent(s, p, client, agent_id)
    conv = await chat.create(s, p, agent.id, body.title)
    audit.record(
        s,
        action="ext.chat_start",
        actor_type="user",
        actor_id=p.user_id,
        target_type="conversation",
        target_id=conv.id,
        data={"client": client.id, "agent_id": agent.id},
        ip=ip,
    )
    await s.commit()
    return await conversation_view(s, conv, agent)


async def get(s: AsyncSession, p: Principal, client: Client, conv_id: str) -> dict[str, Any]:
    conv, agent = await _conversation(s, p, client, conv_id)
    return await conversation_view(s, conv, agent)


async def list_conversations(
    s: AsyncSession,
    p: Principal,
    client: Client,
    *,
    agent_id: str | None,
    q: str,
    favorite: bool | None,
    tags: list[str] | None,
    offset: int,
    limit: int,
) -> dict[str, Any]:
    """Historia rozmów osoby z agentami dostępnymi w aplikacji (z ``agent_id`` tylko z tym agentem)."""
    await _require(s, client)
    p.require(Permission.AGENT_RUN)
    if agent_id:
        await _agent(s, p, client, agent_id)
    pool = await available(s, p, client)
    names = {a.id: str((a.spec or {}).get("name") or a.name) for a in pool}
    rows, total = await chat.list_for_agent(
        s,
        agent_id or None,
        owner_id=p.user_id,
        limit=max(1, min(limit, PAGE_MAX)),
        offset=max(0, offset),
        favorite=favorite,
        query=q,
        tags=tags,
        agent_ids=list(names),
    )
    rows = [c for c in rows if c.task_id is None]
    tag_map = await chat.tags_of(s, [c.id for c in rows])
    return {"items": [_conv_item(c, tag_map[c.id], names) for c in rows], "total": total}


async def _attach(
    s: AsyncSession, p: Principal, client: Client, runs: RunManager, conv: Any, ids: list[str]
) -> list[str]:
    """Pliki z ``POST /v1/files`` (tylko własne) jako załączniki rozmowy, jak przeciągnięte w czacie XBPM."""
    if not ids:
        return []
    if not await feature_on(s, client, "files"):
        raise DomainError("not_found", "Nie ma takiego adresu.", status_code=404)
    out: list[str] = []
    for fid in dict.fromkeys(ids):
        f = await s.get(files.StoredFile, fid)
        if f is None or f.created_by != p.user_id:
            raise DomainError("not_found", "Nie znaleziono: plik.", status_code=404)
        _, data = await files.content(s, fid)
        att = await chat.add_attachment(s, runs, conv, f.name, f.content_type, data)
        out.append(att.id)
    return out


async def send(
    s: AsyncSession,
    runs: RunManager,
    p: Principal,
    client: Client,
    conv_id: str,
    body: MessageIn,
    ip: str | None,
) -> dict[str, Any]:
    """Wiadomość do agenta: ta sama ścieżka co czat w XBPM (``chat.send``), źródło zużycia ``desktop``."""
    conv, _ = await _conversation(s, p, client, conv_id)
    attached = await _attach(s, p, client, runs, conv, body.files)
    run = await chat.send(s, runs, p, conv, body.text, attached, source=client.channel)
    audit.record(
        s,
        action="ext.chat_message",
        actor_type="user",
        actor_id=p.user_id,
        target_type="conversation",
        target_id=conv.id,
        run_id=run.id,
        data={"client": client.id, "files": len(attached)},
        ip=ip,
    )
    await s.commit()
    return await message_view(s, run)


async def message_view(s: AsyncSession, run: AgentRun) -> dict[str, Any]:
    """Wiadomość z nazwami jej załączników."""
    names = [
        a.name for a in await chat.attachments(s, run.conversation_id or "") if a.run_id == run.id
    ]
    return _message(run, names)


async def message_run(
    s: AsyncSession, p: Principal, client: Client, conv_id: str, run_id: str
) -> AgentRun:
    """Odpowiedź z tej rozmowy (do strumienia na żywo)."""
    conv, _ = await _conversation(s, p, client, conv_id)
    run = await s.get(AgentRun, run_id)
    if run is None or run.conversation_id != conv.id:
        raise NotFound("wiadomość", run_id)
    return run


async def cancel(
    s: AsyncSession, runs: RunManager, p: Principal, client: Client, conv_id: str, ip: str | None
) -> str | None:
    """Przerywa trwającą odpowiedź agenta w rozmowie. ``None``, gdy nic nie trwa."""
    p.require(Permission.AGENT_RUN)
    conv, _ = await _conversation(s, p, client, conv_id)
    run_id = await s.scalar(
        select(AgentRun.id).where(AgentRun.conversation_id == conv.id, AgentRun.status.in_(ACTIVE))
    )
    if run_id is None:
        return None
    audit.record(
        s,
        action="ext.chat_cancel",
        actor_type="user",
        actor_id=p.user_id,
        target_type="conversation",
        target_id=conv.id,
        run_id=run_id,
        data={"client": client.id},
        ip=ip,
    )
    await s.commit()  # bez otwartej transakcji podczas przerywania
    await runs.cancel(run_id)
    return str(run_id)


async def update(
    s: AsyncSession, p: Principal, client: Client, conv_id: str, body: ConversationPatch
) -> dict[str, Any]:
    p.require(Permission.AGENT_RUN)
    conv, agent = await _conversation(s, p, client, conv_id)
    conv = await chat.update(s, conv, body.title, body.favorite)
    if body.tags is not None:
        tags = await chat.set_tags(s, conv, body.tags)
    else:
        tags = (await chat.tags_of(s, [conv.id]))[conv.id]
    await s.commit()
    return _conv_item(conv, tags, {agent.id: str((agent.spec or {}).get("name") or agent.name)})


async def delete(
    s: AsyncSession, runs: RunManager, p: Principal, client: Client, conv_id: str
) -> None:
    p.require(Permission.AGENT_RUN)
    conv, _ = await _conversation(s, p, client, conv_id)
    await chat.delete(s, runs, p, conv)
    await s.commit()
