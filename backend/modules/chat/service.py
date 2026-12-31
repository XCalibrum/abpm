# SPDX-License-Identifier: LicenseRef-ABPM
"""Rozmowy z agentem (A11): wiadomości = uruchomienia A09 w jednej sesji CLI i jednym katalogu.

Pierwsza wiadomość zakłada sesję (``--session-id``), kolejne ją kontynuują (``--resume``) —
o ile CLI rzeczywiście ją utworzyło (zdarzenie ``session`` w którymś uruchomieniu rozmowy).
"""

from __future__ import annotations

import asyncio
import logging
import re
import shutil
import unicodedata
from collections.abc import Awaitable, Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import delete as sa_delete
from sqlalchemy import exists, func, select
from sqlalchemy import update as sa_update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import utcnow
from app.core.errors import Conflict, DomainError, NotFound
from app.core.taint import Mark, foreign, join
from modules import agents, audit, files, human, objects, settings
from modules.chat.models import Attachment, Conversation, ConversationTag
from modules.identity import Permission, Principal
from modules.runtime import ACTIVE, AgentRun, RunEvent, RunManager, metrics, to_dict

log = logging.getLogger(__name__)

DEFAULT_TITLE = "Nowa rozmowa"
TITLE_FROM_MESSAGE = 60
#: ``page_component`` rozmowy z pomocnikiem w edytorze strony. Identyfikator komponentu zaczyna się od litery,
#: więc nie zderzy się z chatem osadzonym na stronie
PAGE_HELPER = "_helper"
MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024
MAX_ATTACHMENTS = 50
ATTACHMENTS_DIR = "attachments"
WINDOWS_RESERVED = frozenset(
    {"CON", "PRN", "AUX", "NUL"} | {f"{p}{n}" for p in ("COM", "LPT") for n in range(1, 10)}
)


def safe_name(raw: str) -> str:
    """Nazwa pliku bez ścieżki i znaków sterujących (polskie litery zostają)."""
    base = unicodedata.normalize("NFC", Path(raw.replace("\\", "/")).name).strip()
    base = re.sub(r"[\x00-\x1f<>:\"/\\|?*]", "_", base).strip(". ")
    if (
        base.split(".", 1)[0].upper() in WINDOWS_RESERVED
    ):  # CON, NUL.txt… to na Windows urządzenia, nie pliki
        base = f"_{base}"
    return (base or "plik")[:150]


def workdir(runs: RunManager, conv: Conversation) -> Path:
    return runs.runs_dir / conv.id


async def create(
    s: AsyncSession, actor: Principal, agent_id: str, title: str | None
) -> Conversation:
    # cudzy prywatny agent wygląda jak nieistniejący: nie wolno go uruchomić z jego narzędziami i poświadczeniami
    await agents.get_for(s, actor, agent_id)
    conv = Conversation(
        agent_id=agent_id,
        title=(title or "").strip()[:200] or DEFAULT_TITLE,
        owner_id=actor.user_id,
    )
    s.add(conv)
    await s.flush()
    return conv


async def create_for_page(
    s: AsyncSession, actor: Principal, agent_id: str, page_id: str, component_id: str
) -> Conversation:
    """Rozmowa z komponentu strony. Dostęp do agenta sprawdza wywołujący (udostępnienie strony), bo agenta wybrał
    edytor strony, który go widzi."""
    await agents.get(s, agent_id)
    conv = Conversation(
        agent_id=agent_id,
        title=DEFAULT_TITLE,
        owner_id=actor.user_id,
        page_id=page_id,
        page_component=component_id,
    )
    s.add(conv)
    await s.flush()
    return conv


async def create_for_process(
    s: AsyncSession, actor: Principal, agent_id: str, process_id: str, process_name: str
) -> Conversation:
    """Rozmowa z edytora procesu. Dostęp do agenta i procesu sprawdza wywołujący (``builder.process_chat``)."""
    conv = Conversation(
        agent_id=agent_id,
        title=f"Proces: {process_name}"[:200],
        owner_id=actor.user_id,
        process_id=process_id,
    )
    s.add(conv)
    await s.flush()
    return conv


async def latest_for_process(
    s: AsyncSession, owner_id: str, process_id: str | None, agent_id: str | None = None
) -> Conversation | None:
    """Ostatnia rozmowa tej osoby z edytora procesu (``process_id=None``: dowolnego procesu)."""
    where = [Conversation.owner_id == owner_id]
    where.append(
        Conversation.process_id == process_id
        if process_id is not None
        else Conversation.process_id.is_not(None)
    )
    if agent_id is not None:
        where.append(Conversation.agent_id == agent_id)
    return await s.scalar(
        select(Conversation).where(*where).order_by(Conversation.updated_at.desc()).limit(1)
    )


async def list_for_page(
    s: AsyncSession, owner_id: str, page_id: str, component_id: str, agent_id: str, limit: int = 20
) -> list[Conversation]:
    """Rozmowy tej osoby z komponentu strony (z tym samym agentem), od najnowszej."""
    rows = await s.scalars(
        select(Conversation)
        .where(
            Conversation.owner_id == owner_id,
            Conversation.page_id == page_id,
            Conversation.page_component == component_id,
            Conversation.agent_id == agent_id,
        )
        .order_by(Conversation.updated_at.desc())
        .limit(limit)
    )
    return list(rows)


async def get(s: AsyncSession, conv_id: str) -> Conversation:
    conv = await s.get(Conversation, conv_id)
    if conv is None:
        raise NotFound("rozmowa", conv_id)
    return conv


async def get_own(s: AsyncSession, actor: Principal, conv_id: str) -> Conversation:
    """Rozmowa tej osoby. Cudza (także dla administratora) wygląda jak nieistniejąca: historia rozmowy i jej sesja
    CLI z załącznikami należą tylko do właściciela."""
    conv = await get(s, conv_id)
    if conv.owner_id != actor.user_id:
        raise NotFound("rozmowa", conv_id)
    return conv


async def list_for_agent(
    s: AsyncSession,
    agent_id: str | None,
    *,
    owner_id: str,
    limit: int | None = None,
    offset: int = 0,
    favorite: bool | None = None,
    query: str = "",
    tags: list[str] | None = None,
    agent_ids: list[str] | None = None,
) -> tuple[list[Conversation], int]:
    """Rozmowy agenta od najnowszej: strona wyników i liczba wszystkich pasujących. ``tags``: z którymkolwiek.
    Bez ``agent_id`` rozmowy ze wszystkimi agentami z ``agent_ids`` (historia w aplikacji na pulpicie)."""
    # rozmowy ze stron zostają na stronie (agent mógł być dostępny tylko przez udostępnienie strony)
    where = [Conversation.owner_id == owner_id, Conversation.page_id.is_(None)]
    if agent_id is not None:
        where.append(Conversation.agent_id == agent_id)
    if agent_ids is not None:
        where.append(Conversation.agent_id.in_(agent_ids))
    if favorite is not None:
        where.append(Conversation.favorite.is_(favorite))
    if query.strip():
        like = "%" + query.strip().replace("%", "").replace("_", "") + "%"
        where.append(Conversation.title.ilike(like))
    wanted = {t.lower() for t in clean_tags(tags or [], strict=False)}
    if wanted:
        # porównanie bez wielkości liter w Pythonie: SQLite ``lower()`` nie zna polskich liter
        spelled = [t for t in await user_tag_names(s, owner_id) if t.lower() in wanted]
        where.append(
            exists().where(
                ConversationTag.conversation_id == Conversation.id,
                ConversationTag.tag.in_(spelled),
            )
        )
    total = await s.scalar(select(func.count()).select_from(Conversation).where(*where))
    stmt = select(Conversation).where(*where).order_by(Conversation.updated_at.desc())
    if limit is not None:
        stmt = stmt.limit(limit).offset(offset)
    return list(await s.scalars(stmt)), int(total or 0)


#: zakres historii rozmów bez elementu (np. czat na ekranie): zwraca warunek albo ``None``, gdy rozmowa nie jest jego
HistoryScope = Callable[[AsyncSession, Conversation], Awaitable[Any]]
_history_scopes: list[HistoryScope] = []


def add_history_scope(scope: HistoryScope) -> None:
    _history_scopes.append(scope)


async def history(
    s: AsyncSession, conv: Conversation, *, query: str = "", limit: int = 20, offset: int = 0
) -> dict[str, Any]:
    """Rozmowy tej samej osoby z tym samym agentem przy tym samym elemencie co ``conv`` (strona, proces, zadanie
    albo czat na ekranie), od najnowszej. Puste pomija. ``preview`` to pierwsza wiadomość."""
    said = exists().where(AgentRun.conversation_id == Conversation.id)
    where = [
        Conversation.owner_id == conv.owner_id,
        Conversation.agent_id == conv.agent_id,
        said,
    ]
    if conv.page_id:
        where += [
            Conversation.page_id == conv.page_id,
            Conversation.page_component == conv.page_component,
        ]
    elif conv.process_id:
        where.append(Conversation.process_id == conv.process_id)
    elif conv.task_id:
        where.append(Conversation.task_id == conv.task_id)
    else:
        for scope in _history_scopes:
            found = await scope(s, conv)
            if found is not None:
                where.append(found)
                break
        else:
            where += [
                Conversation.page_id.is_(None),
                Conversation.process_id.is_(None),
                Conversation.task_id.is_(None),
            ]
    if needle := query.strip().replace("%", "").replace("_", ""):
        like = f"%{needle}%"
        where.append(
            Conversation.title.ilike(like)
            | exists().where(
                AgentRun.conversation_id == Conversation.id, AgentRun.prompt.ilike(like)
            )
        )
    total = await s.scalar(select(func.count()).select_from(Conversation).where(*where))
    rows = list(
        await s.scalars(
            select(Conversation)
            .where(*where)
            .order_by(Conversation.updated_at.desc(), Conversation.id)
            .limit(limit)
            .offset(offset)
        )
    )
    first: dict[str, str] = {}
    if rows:
        prompts = await s.execute(
            select(AgentRun.conversation_id, AgentRun.prompt)
            .where(
                AgentRun.conversation_id.in_([c.id for c in rows]),
                AgentRun.parent_run_id.is_(None),
            )
            .order_by(AgentRun.created_at)
        )
        for conv_id, prompt in prompts:
            first.setdefault(str(conv_id), str(prompt)[:300])
    return {
        "items": [{**to_dict_conv(c), "preview": first.get(c.id, "")} for c in rows],
        "total": int(total or 0),
    }


async def update(
    s: AsyncSession, conv: Conversation, title: str | None, favorite: bool | None
) -> Conversation:
    """Zmiana tytułu albo ulubionej. Nie dotyka ``updated_at``, żeby rozmowa nie skakała na początek listy."""
    values: dict[str, Any] = {}
    if title is not None:
        clean = " ".join(title.split())[:200]
        if not clean:
            raise DomainError("chat.title_empty", "Podaj tytuł rozmowy.", status_code=422)
        values["title"] = clean
    if favorite is not None:
        values["favorite"] = favorite
    if values:
        # jawna data: zmiana tytułu czy gwiazdki nie przesuwa rozmowy na początek listy
        await s.execute(
            sa_update(Conversation)
            .where(Conversation.id == conv.id)
            .values(**values, updated_at=conv.updated_at)
        )
        await s.refresh(conv)
    return conv


MAX_TAGS = 20
TAG_LENGTH = 40


def clean_tags(raw: list[str], *, strict: bool = True) -> list[str]:
    """Tagi bez nadmiarowych spacji i powtórzeń (wielkość liter bez znaczenia, zostaje pierwsza pisownia)."""
    out: list[str] = []
    seen: set[str] = set()
    for item in raw:
        tag = " ".join(str(item).split()).lstrip("#")
        if not tag:
            continue
        if len(tag) > TAG_LENGTH:
            if strict:
                raise DomainError(
                    "chat.tag_too_long",
                    f"Tag może mieć najwyżej {TAG_LENGTH} znaków.",
                    status_code=422,
                )
            tag = tag[:TAG_LENGTH]
        if tag.lower() in seen:
            continue
        seen.add(tag.lower())
        out.append(tag)
    if strict and len(out) > MAX_TAGS:
        raise DomainError(
            "chat.too_many_tags", f"Rozmowa może mieć najwyżej {MAX_TAGS} tagów.", status_code=422
        )
    return out


async def tags_of(s: AsyncSession, conv_ids: list[str]) -> dict[str, list[str]]:
    """Tagi podanych rozmów, alfabetycznie."""
    out: dict[str, list[str]] = {cid: [] for cid in conv_ids}
    if not conv_ids:
        return out
    rows = await s.execute(
        select(ConversationTag.conversation_id, ConversationTag.tag).where(
            ConversationTag.conversation_id.in_(conv_ids)
        )
    )
    for cid, tag in rows:
        out[cid].append(tag)
    for items in out.values():
        items.sort(key=str.lower)
    return out


async def set_tags(s: AsyncSession, conv: Conversation, tags: list[str]) -> list[str]:
    """Zastępuje tagi rozmowy. Pisownię bierze z tagu, którego ta osoba już używa (bez dubli „Pilne” i „pilne”)."""
    clean = clean_tags(tags)
    known = {t.lower(): t for t in await user_tag_names(s, conv.owner_id)}
    clean = [known.get(t.lower(), t) for t in clean]
    await s.execute(sa_delete(ConversationTag).where(ConversationTag.conversation_id == conv.id))
    s.add_all(ConversationTag(conversation_id=conv.id, tag=t) for t in clean)
    await s.flush()
    return sorted(clean, key=str.lower)


async def user_tag_names(s: AsyncSession, owner_id: str) -> list[str]:
    rows = await s.scalars(
        select(ConversationTag.tag)
        .join(Conversation, Conversation.id == ConversationTag.conversation_id)
        .where(Conversation.owner_id == owner_id)
        .distinct()
    )
    return list(rows)


async def user_tags(
    s: AsyncSession, owner_id: str, agent_id: str | None = None
) -> list[dict[str, Any]]:
    """Tagi tej osoby z liczbą rozmów, od najczęstszego. Z ``agent_id`` tylko z rozmów z tym agentem."""
    where = [Conversation.owner_id == owner_id, Conversation.page_id.is_(None)]
    if agent_id:
        where.append(Conversation.agent_id == agent_id)
    count = func.count(ConversationTag.conversation_id)
    rows = await s.execute(
        select(ConversationTag.tag, count)
        .join(Conversation, Conversation.id == ConversationTag.conversation_id)
        .where(*where)
        .group_by(ConversationTag.tag)
        .order_by(count.desc(), func.lower(ConversationTag.tag))
    )
    return [{"tag": tag, "count": int(n)} for tag, n in rows]


RETENTION_DAYS = 30


async def purge_old(
    sessionmaker: async_sessionmaker[AsyncSession], runs: RunManager, days: int = RETENTION_DAYS
) -> int:
    """Usuwa rozmowy bez ruchu od ``days`` dni, poza ulubionymi i tymi z trwającą odpowiedzią."""
    cutoff = utcnow() - timedelta(days=days)
    async with sessionmaker() as s:
        busy = select(AgentRun.conversation_id).where(
            AgentRun.conversation_id.is_not(None), AgentRun.status.in_(ACTIVE)
        )
        old = list(
            await s.scalars(
                select(Conversation).where(
                    Conversation.favorite.is_(False),
                    Conversation.updated_at < cutoff,
                    Conversation.id.not_in(busy),
                )
            )
        )
        for conv in old:
            shutil.rmtree(workdir(runs, conv), ignore_errors=True)
            await s.delete(conv)
        if old:
            audit.record(
                s,
                action="chat.purge",
                actor_type=audit.ActorType.SYSTEM,
                target_type="conversation",
                data={"count": len(old), "days": days},
            )
        await s.commit()
        return len(old)


async def purge_loop(sessionmaker: async_sessionmaker[AsyncSession], runs: RunManager) -> None:
    """Co godzinę czyści starą historię rozmów (ulubione zostają)."""
    while True:
        try:
            await purge_old(sessionmaker, runs)
        except Exception:
            log.exception("Czyszczenie starej historii rozmów zawiodło")
        await asyncio.sleep(3600)


async def messages(s: AsyncSession, conv_id: str) -> list[AgentRun]:
    rows = await s.scalars(
        select(AgentRun).where(AgentRun.conversation_id == conv_id).order_by(AgentRun.created_at)
    )
    return list(rows)


async def attachments(s: AsyncSession, conv_id: str) -> list[Attachment]:
    rows = await s.scalars(
        select(Attachment)
        .where(Attachment.conversation_id == conv_id)
        .order_by(Attachment.created_at)
    )
    return list(rows)


def attachment_dict(a: Attachment) -> dict[str, Any]:
    return {
        "id": a.id,
        "name": a.name,
        "size": a.size,
        "content_type": a.content_type,
        "run_id": a.run_id,
    }


def to_dict_conv(conv: Conversation, tags: list[str] | None = None) -> dict[str, Any]:
    return {
        "tags": tags or [],
        "id": conv.id,
        "agent_id": conv.agent_id,
        "title": conv.title,
        "task_id": conv.task_id,
        "process_id": conv.process_id,
        "favorite": conv.favorite,
        "created_at": conv.created_at.isoformat(),
        "updated_at": conv.updated_at.isoformat(),
    }


async def detail(s: AsyncSession, conv: Conversation) -> dict[str, Any]:
    runs = await messages(s, conv.id)
    files = await attachments(s, conv.id)
    by_run: dict[str | None, list[dict[str, Any]]] = {}
    for f in files:
        by_run.setdefault(f.run_id, []).append(attachment_dict(f))
    return {
        **to_dict_conv(conv, (await tags_of(s, [conv.id]))[conv.id]),
        "messages": [{**to_dict(r), "attachments": by_run.get(r.id, [])} for r in runs],
        "pending_attachments": by_run.get(None, []),
        "can_read_files": await can_read_files(s, conv.agent_id),
        "context": await context_info(s, runs),
    }


FILE_READ = "files_read"
#: okno kontekstu modeli Claude (przybliżone, ten sam rząd wielkości dla rodziny)
CLAUDE_CONTEXT_WINDOW = 200_000


async def can_read_files(s: AsyncSession, agent_id: str) -> bool:
    """Czy skille agenta dają odczyt plików. Bez tego agent nie dostaje nawet załączników (zero obejść)."""
    agent = await agents.get(s, agent_id)
    spec = await agents.resolve(s, agents.AgentSpec.model_validate(agent.spec))
    return FILE_READ in spec.builtin_tools


async def context_info(s: AsyncSession, runs: list[AgentRun]) -> dict[str, Any] | None:
    """Model i zajętość kontekstu po ostatniej odpowiedzi (z danych dostawcy, przybliżenie)."""
    done = [r for r in runs if r.model or r.usage]
    if not done:
        return None
    last = done[-1]
    usage = metrics.normalize_usage(last.usage)
    used = sum(
        int(usage.get(k) or 0) for k in ("input_tokens", "cache_read_tokens", "cache_write_tokens")
    )
    window: int | None = None
    if last.runtime == "claude-cli":
        window = CLAUDE_CONTEXT_WINDOW
    elif last.runtime == "openai-compatible":
        window = int(await settings.get_value(s, settings.OPENAI_CONTEXT_SIZE)) or None
    return {"model": last.model, "runtime": last.runtime, "used": used or None, "window": window}


async def add_attachment(
    s: AsyncSession,
    runs: RunManager,
    conv: Conversation,
    filename: str,
    content_type: str,
    data: bytes,
) -> Attachment:
    if len(data) > MAX_ATTACHMENT_BYTES:
        raise DomainError(
            "chat.attachment_too_large",
            f"Plik jest za duży (maksymalnie {MAX_ATTACHMENT_BYTES // (1024 * 1024)} MB).",
            status_code=413,
        )
    if not await can_read_files(s, conv.agent_id):
        raise DomainError(
            "chat.no_file_access",
            "Ten agent nie ma umiejętności odczytu plików. Dodaj mu skill z grupą „Odczyt plików”.",
            status_code=409,
        )
    count = await s.scalar(
        select(func.count()).select_from(Attachment).where(Attachment.conversation_id == conv.id)
    )
    if int(count or 0) >= MAX_ATTACHMENTS:
        raise DomainError(
            "chat.too_many_attachments", "Rozmowa ma już zbyt wiele załączników.", status_code=409
        )
    target_dir = workdir(runs, conv) / ATTACHMENTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    name, stem, suffix, n = (
        safe_name(filename),
        Path(safe_name(filename)).stem,
        Path(safe_name(filename)).suffix,
        2,
    )
    while (target_dir / name).exists():
        name, n = f"{stem} ({n}){suffix}", n + 1
    (target_dir / name).write_bytes(data)
    att = Attachment(
        conversation_id=conv.id, name=name, size=len(data), content_type=content_type[:120]
    )
    s.add(att)
    await s.flush()
    return att


async def remove_attachment(
    s: AsyncSession, runs: RunManager, conv: Conversation, att_id: str
) -> None:
    att = await s.get(Attachment, att_id)
    if att is None or att.conversation_id != conv.id:
        raise NotFound("załącznik", att_id)
    if att.run_id is not None:
        raise Conflict("chat.attachment_sent", "Ten plik został już wysłany agentowi.")
    (workdir(runs, conv) / ATTACHMENTS_DIR / att.name).unlink(missing_ok=True)
    await s.delete(att)


async def export_attachments(
    s: AsyncSession, actor: Principal, runs: RunManager, conv: Conversation
) -> list[dict[str, Any]]:
    """Kopie załączników rozmowy w magazynie plików (dla procesu startowanego z rozmowy)."""
    out: list[dict[str, Any]] = []
    for att in await attachments(s, conv.id):
        path = workdir(runs, conv) / ATTACHMENTS_DIR / att.name
        if not path.is_file():
            continue
        data = await asyncio.to_thread(path.read_bytes)
        stored = await files.save(s, data, att.name, att.content_type, created_by=actor.user_id)
        out.append(files.ref(stored))
    return out


async def _session_started(s: AsyncSession, conv_id: str) -> bool:
    stmt = select(
        exists().where(
            RunEvent.kind == "session",
            RunEvent.run_id.in_(select(AgentRun.id).where(AgentRun.conversation_id == conv_id)),
        )
    )
    return bool(await s.scalar(stmt))


def _task_origin(task: human.HumanTask) -> Mark | None:
    """Zadanie bez zapisanego pochodzenia (sprzed wyboru agenta) traktujemy jak treść z zewnątrz."""
    stored = task.assistant or {}
    return Mark.from_dict(stored["taint"]) if "taint" in stored else foreign("task", task.title)


async def _origin(
    s: AsyncSession, conv: Conversation, pending: list[Attachment], record_ids: list[str]
) -> Mark:
    """Pochodzenie wiadomości: tekst pisze człowiek, ale treść załączników, rekordów i zadania mogła przyjść z zewnątrz."""
    task = await s.get(human.HumanTask, conv.task_id) if conv.task_id else None
    return join(
        *(foreign("file", a.name) for a in pending),
        await objects.records.origin(s, record_ids) if record_ids else None,
        _task_origin(task) if task is not None else None,
    )


RECORDS_HEADER = "Rekordy dołączone do rozmowy:"


def compose_prompt(text: str, files: list[Attachment], records: list[str] | None = None) -> str:
    if records:
        text = "\n\n".join([text, RECORDS_HEADER, *records])
    if not files:
        return text
    listing = "\n".join(f"- {ATTACHMENTS_DIR}/{f.name}" for f in files)
    return f"{text}\n\nZałączniki (pliki w katalogu roboczym):\n{listing}"


async def send(
    s: AsyncSession,
    runs: RunManager,
    actor: Principal,
    conv: Conversation,
    text: str,
    attachment_ids: list[str],
    record_refs: list[tuple[str, str]] | None = None,
    *,
    via_page: bool = False,
    source: str | None = None,
    context_ref: str | None = None,
    extra_taint: Mark | None = None,
) -> AgentRun:
    """``context_ref`` i ``extra_taint``: kontekst wiadomości od wywołującego (czat na ekranie) i pochodzenie
    danych, które do niego dołączył.
    ``via_page``: wiadomość z komponentu strony, dostęp sprawdził wywołujący (udostępnienie strony).
    ``source``: źródło w zapisie zużycia AI (np. ``desktop``), domyślnie czat albo strona."""
    if not text.strip() and not attachment_ids and not record_refs:
        raise DomainError("chat.empty", "Napisz wiadomość.", status_code=422)
    if via_page and conv.page_id is None:
        raise NotFound("rozmowa", conv.id)
    if conv.page_component == PAGE_HELPER:
        # pomocnik w edytorze strony (agent systemowy): tylko dla kogoś, kto może edytować strony
        actor.require(Permission.OBJECT_MANAGE)
    elif not via_page:
        # agent mógł od założenia rozmowy stać się prywatny. Asystenta z kroku procesu wybiera autor procesu
        task = await s.get(human.HumanTask, conv.task_id) if conv.task_id else None
        if task is None or (task.assistant or {}).get("agent_id") != conv.agent_id:
            await agents.get_for(s, actor, conv.agent_id)
    busy = await s.scalar(
        select(exists().where(AgentRun.conversation_id == conv.id, AgentRun.status.in_(ACTIVE)))
    )
    if busy:
        raise Conflict(
            "chat.busy",
            "Agent jeszcze odpowiada na poprzednią wiadomość — poczekaj albo ją przerwij.",
        )
    pending = [
        a for a in await attachments(s, conv.id) if a.run_id is None and a.id in set(attachment_ids)
    ]
    if pending and not await can_read_files(s, conv.agent_id):
        raise DomainError(
            "chat.no_file_access",
            "Ten agent nie ma umiejętności odczytu plików. Usuń załączniki albo dodaj mu skill z grupą „Odczyt plików”.",
            status_code=409,
        )
    attached = []
    for object_id, record_id in record_refs or []:
        await objects.access.load(s, actor, object_id)
        attached.append(
            await objects.records.context_text(
                s, object_id, record_id, lambda target: objects.access.can_view(actor, target)
            )
        )
    resume = await _session_started(s, conv.id)
    origin = await _origin(s, conv, pending, [r for _, r in record_refs or []])
    if extra_taint is not None:
        origin = join(origin, extra_taint)
    if conv.title == DEFAULT_TITLE and text.strip():
        conv.title = text.strip().splitlines()[0][:TITLE_FROM_MESSAGE]
    conv.updated_at = utcnow()
    await s.commit()
    run = await runs.start(
        agent_id=conv.agent_id,
        prompt=compose_prompt(
            text.strip()
            or ("Przeanalizuj załączone pliki." if pending else "Przeanalizuj dołączone rekordy."),
            pending,
            attached,
        ),
        owner_id=actor.user_id,
        conversation_id=conv.id,
        kind="chat",
        source=source or ("page" if conv.page_id else None),
        workdir_key=conv.id,
        session_id=conv.session_id,
        resume=resume,
        taint=origin,
        context_ref=context_ref,
    )
    for a in pending:
        a.run_id = run.id
    audit.record(
        s,
        action="chat.message",
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="conversation",
        target_id=conv.id,
        run_id=run.id,
        data={
            "attachments": [a.name for a in pending],
            "records": [r for _, r in record_refs or []],
            "resume": resume,
            **({"via": source} if source else {}),
        },
    )
    await s.commit()
    return run


async def delete(s: AsyncSession, runs: RunManager, actor: Principal, conv: Conversation) -> None:
    busy = await s.scalar(
        select(exists().where(AgentRun.conversation_id == conv.id, AgentRun.status.in_(ACTIVE)))
    )
    if busy:
        raise Conflict("chat.busy", "Najpierw przerwij odpowiedź agenta.")
    shutil.rmtree(workdir(runs, conv), ignore_errors=True)
    await s.delete(conv)
    audit.record(
        s,
        action="chat.delete",
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="conversation",
        target_id=conv.id,
        data={"title": conv.title},
    )
