# SPDX-License-Identifier: LicenseRef-ABPM
"""Rozmowy z agentem (A11): wiadomości = uruchomienia A09 w jednej sesji CLI i jednym katalogu.

Pierwsza wiadomość zakłada sesję (``--session-id``), kolejne ją kontynuują (``--resume``) —
o ile CLI rzeczywiście ją utworzyło (zdarzenie ``session`` w którymś uruchomieniu rozmowy).
"""

from __future__ import annotations

import re
import shutil
import unicodedata
from pathlib import Path
from typing import Any

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import Conflict, DomainError, NotFound
from modules import agents, audit, objects
from modules.chat.models import Attachment, Conversation
from modules.identity import Principal
from modules.runtime import ACTIVE, AgentRun, RunEvent, RunManager, to_dict

DEFAULT_TITLE = "Nowa rozmowa"
TITLE_FROM_MESSAGE = 60
MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024
MAX_ATTACHMENTS = 50
ATTACHMENTS_DIR = "attachments"


def safe_name(raw: str) -> str:
    """Nazwa pliku bez ścieżki i znaków sterujących (polskie litery zostają)."""
    base = unicodedata.normalize("NFC", Path(raw.replace("\\", "/")).name).strip()
    base = re.sub(r"[\x00-\x1f<>:\"/\\|?*]", "_", base).strip(". ")
    return (base or "plik")[:150]


def workdir(runs: RunManager, conv: Conversation) -> Path:
    return runs.runs_dir / conv.id


async def create(
    s: AsyncSession, actor: Principal, agent_id: str, title: str | None
) -> Conversation:
    await agents.get(s, agent_id)
    conv = Conversation(
        agent_id=agent_id,
        title=(title or "").strip()[:200] or DEFAULT_TITLE,
        owner_id=actor.user_id,
    )
    s.add(conv)
    await s.flush()
    return conv


async def get(s: AsyncSession, conv_id: str) -> Conversation:
    conv = await s.get(Conversation, conv_id)
    if conv is None:
        raise NotFound("rozmowa", conv_id)
    return conv


async def list_for_agent(s: AsyncSession, agent_id: str) -> list[Conversation]:
    rows = await s.scalars(
        select(Conversation)
        .where(Conversation.agent_id == agent_id)
        .order_by(Conversation.updated_at.desc())
    )
    return list(rows)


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


def to_dict_conv(conv: Conversation) -> dict[str, Any]:
    return {
        "id": conv.id,
        "agent_id": conv.agent_id,
        "title": conv.title,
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
        **to_dict_conv(conv),
        "messages": [{**to_dict(r), "attachments": by_run.get(r.id, [])} for r in runs],
        "pending_attachments": by_run.get(None, []),
    }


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


async def _session_started(s: AsyncSession, conv_id: str) -> bool:
    stmt = select(
        exists().where(
            RunEvent.kind == "session",
            RunEvent.run_id.in_(select(AgentRun.id).where(AgentRun.conversation_id == conv_id)),
        )
    )
    return bool(await s.scalar(stmt))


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
) -> AgentRun:
    if not text.strip() and not attachment_ids and not record_refs:
        raise DomainError("chat.empty", "Napisz wiadomość.", status_code=422)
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
    attached = [await objects.records.context_text(s, o, r) for o, r in record_refs or []]
    resume = await _session_started(s, conv.id)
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
        workdir_key=conv.id,
        session_id=conv.session_id,
        resume=resume,
        extra_builtin_tools=["Read"] if pending else None,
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
