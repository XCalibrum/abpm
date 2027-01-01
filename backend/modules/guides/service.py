# SPDX-License-Identifier: LicenseRef-ABPM
"""A31 — przewodniki: definicja kroków, widoczność, postęp użytkownika, eksport i import."""

from __future__ import annotations

import html
import logging
import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete as sql_delete
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import DomainError, Issue, NotFound, ValidationFailed
from app.core.text import contains
from modules import agents, audit, chat, identity, objects, translations
from modules.guides import targets
from modules.guides.models import Guide, GuideProgress
from modules.identity import Principal, access, new_id

log = logging.getLogger("abpm.guides")

KIND = "przewodnik"
FORMAT = "abpm.guide/1"
MAX_STEPS = 50
StepKind = Literal["create", "verify", "talk", "present"]
#: ekran bez własnego celu w menu (np. „/settings”), do którego może prowadzić krok „Prezentuj”
ROUTE = re.compile(r"^/[A-Za-z0-9_\-./]{0,198}$")


#: źródła odsłuchu kroków „Prezentuj” (dodatki), ustawia ``addons.connect_servers``. Każde ma ``read_aloud()``,
#: które oddaje obiekt z ``available(język)`` i ``say(tekst, język) -> WAV`` albo ``None``.
READ_ALOUD: list[Any] = []


def reader() -> Any | None:
    """Odsłuch z włączonego dodatku (np. Talker). ``None``: ten system nie umie czytać na głos."""
    return next((found for p in READ_ALOUD if (found := p.read_aloud()) is not None), None)


class StepSpec(BaseModel):
    """Krok przewodnika. Utwórz i Zweryfikuj wskazują pozycję menu, Rozmawiaj agenta z gotowym pytaniem."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: str = Field(default="", max_length=36)
    kind: StepKind
    title: str = Field(default="", max_length=160)
    text: str = Field(default="", max_length=4000)
    menu: str = Field(default="", max_length=24)
    item_id: str | None = Field(default=None, max_length=36)
    item_name: str = Field(default="", max_length=200)
    #: chodzi o rekord obiektu (tylko menu „objects”): Zweryfikuj wskazuje rekord, Utwórz obiekt, w którym powstaje rekord
    on_record: bool = False
    record_id: str | None = Field(default=None, max_length=36)
    record_name: str = Field(default="", max_length=200)
    agent_id: str | None = Field(default=None, max_length=36)
    prompt: str = Field(default="", max_length=4000)
    #: Zweryfikuj: po przejściu do kroku otwiera się kolumna komentarzy elementu
    show_comments: bool = False
    #: Prezentuj: ekran w aplikacji, gdy krok nie wskazuje pozycji menu (np. ustawienia)
    route: str = Field(default="", max_length=200)
    #: Prezentuj: w dymku jest ikona odsłuchu (gdy dodatek z mową, np. Talker, działa)
    listen: bool = False


class GuideSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)
    visibility: access.Visibility = "private"
    shared_progress: bool = False
    steps: list[StepSpec] = Field(default_factory=list, max_length=MAX_STEPS)


def _issue(code: str, message: str, path: str) -> Issue:
    return Issue(code, message, path)


async def _check_steps(s: AsyncSession, steps: list[StepSpec]) -> list[Issue]:
    issues: list[Issue] = []
    for i, st in enumerate(steps):
        at = f"steps.{i}"
        if not st.title:
            issues.append(_issue("guides.title", "Wpisz tytuł kroku.", f"{at}.title"))
        if st.kind == "present":
            if not st.text.strip():
                issues.append(
                    _issue("guides.text", "Wpisz tekst, który zobaczy użytkownik.", f"{at}.text")
                )
            if st.menu and targets.target_of(st.menu) is None:
                issues.append(_issue("guides.menu", "Wybierz pozycję menu.", f"{at}.menu"))
            elif st.item_id and await targets.name_of(s, st.menu, st.item_id) is None:
                issues.append(
                    _issue("guides.item_gone", "Tego elementu już nie ma.", f"{at}.item_id")
                )
            if st.route and (not ROUTE.match(st.route) or "//" in st.route):
                issues.append(
                    _issue("guides.route", "Adres ekranu jest niepoprawny.", f"{at}.route")
                )
        elif st.kind in ("create", "verify") and targets.target_of(st.menu) is None:
            issues.append(_issue("guides.menu", "Wybierz pozycję menu.", f"{at}.menu"))
        elif st.on_record and st.menu != "objects":
            issues.append(
                _issue("guides.record_menu", "Rekordy mają tylko obiekty.", f"{at}.on_record")
            )
        elif (
            st.on_record
            and st.kind == "create"
            and (not st.item_id or await targets.name_of(s, st.menu, st.item_id) is None)
        ):
            issues.append(
                _issue("guides.item", "Wskaż obiekt, w którym powstaje rekord.", f"{at}.item_id")
            )
        elif st.on_record and st.kind == "verify":
            if not st.item_id or await targets.name_of(s, st.menu, st.item_id) is None:
                issues.append(_issue("guides.item", "Wskaż obiekt.", f"{at}.item_id"))
            elif (
                not st.record_id or await targets.record_label(s, st.item_id, st.record_id) is None
            ):
                issues.append(
                    _issue("guides.record", "Wskaż rekord do sprawdzenia.", f"{at}.record_id")
                )
        elif st.kind == "verify":
            if not st.item_id:
                issues.append(
                    _issue("guides.item", "Wskaż element do sprawdzenia.", f"{at}.item_id")
                )
            elif await targets.name_of(s, st.menu, st.item_id) is None:
                issues.append(
                    _issue("guides.item_gone", "Tego elementu już nie ma.", f"{at}.item_id")
                )
        elif st.kind == "talk":
            if not st.agent_id or await s.get(agents.Agent, st.agent_id) is None:
                issues.append(_issue("guides.agent", "Wybierz agenta.", f"{at}.agent_id"))
    return issues


def _clean(steps: list[StepSpec]) -> list[dict[str, Any]]:
    """Kroki do zapisu: pola nieużywane przez rodzaj kroku odpadają, brakujący identyfikator powstaje."""
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for st in steps:
        sid = st.id if st.id and st.id not in seen else new_id()[:12]
        seen.add(sid)
        data: dict[str, Any] = {"id": sid, "kind": st.kind, "title": st.title, "text": st.text}
        if st.kind in ("create", "verify"):
            data["menu"] = st.menu
        if st.on_record and st.menu == "objects":
            data.update(on_record=True, item_id=st.item_id, item_name=st.item_name)
            if st.kind == "verify":
                data.update(record_id=st.record_id, record_name=st.record_name)
        elif st.kind == "verify":
            data.update(item_id=st.item_id, item_name=st.item_name)
        if st.kind == "present":
            data.update(menu=st.menu, item_id=st.item_id if st.menu else None, route=st.route)
            data["item_name"] = st.item_name if st.menu and st.item_id else ""
            if st.listen:
                data["listen"] = True
        if st.kind == "talk":
            data.update(agent_id=st.agent_id, prompt=st.prompt)
        if st.kind == "verify" and st.show_comments:
            data["show_comments"] = True
        out.append(data)
    return out


async def view_steps(
    s: AsyncSession, guide: Guide, viewer: Principal | None = None
) -> list[dict[str, Any]]:
    """Kroki z bieżącymi nazwami elementów i wskazaniem, czy cel jeszcze istnieje."""
    out: list[dict[str, Any]] = []
    for st in guide.steps:
        row = dict(st)
        target = targets.target_of(st.get("menu", ""))
        if target:
            row["menu_label_key"] = target.label_key
            row["route"] = target.route
        if st.get("on_record"):
            name = await targets.name_of(s, "objects", st.get("item_id") or "")
            row["item_name"] = name or st.get("item_name", "")
            row["missing"] = name is None
            row["route"] = f"/config/objects/{st.get('item_id')}/data"
            if st["kind"] == "verify":
                label = await targets.record_label(
                    s, st.get("item_id") or "", st.get("record_id") or ""
                )
                # nazwa rekordu z cudzego prywatnego obiektu nie jest pokazywana
                hidden = viewer is not None and bool(
                    await objects.access.private_refs(s, viewer, [st.get("item_id") or ""])
                )
                row["record_name"] = "" if hidden else label or st.get("record_name", "")
                row["missing"] = row["missing"] or label is None
                row["route"] = f"/config/objects/{st.get('item_id')}/data/{st.get('record_id')}"
        elif st["kind"] == "verify":
            name = await targets.name_of(s, st["menu"], st.get("item_id") or "")
            row["item_name"] = name or st.get("item_name", "")
            row["missing"] = name is None
            if target and st.get("item_id"):
                row["route"] = target.item_route.format(id=st["item_id"])
        elif st["kind"] == "present":
            if target and st.get("item_id"):
                name = await targets.name_of(s, st["menu"], st["item_id"])
                row["item_name"] = name or st.get("item_name", "")
                # krok prowadzi na listę (route z pozycji menu), a element jest na niej podświetlany
                row["missing"] = name is None
            elif not target and st.get("route"):
                row["route"] = st["route"]
        elif st["kind"] == "talk":
            agent = await s.get(agents.Agent, st.get("agent_id") or "")
            row["agent_name"] = agent.name if agent else ""
            row["missing"] = agent is None
        out.append(row)
    return out


async def to_dict(s: AsyncSession, item: Guide, me: Principal) -> dict[str, Any]:
    return {
        "id": item.id,
        "name": item.name,
        "description": item.description,
        "visibility": item.visibility,
        "shared_progress": item.shared_progress,
        "folder_id": item.folder_id,
        "owner_id": item.owner_id,
        "steps": await view_steps(s, item, me),
        "can_edit": access.can_edit(me, item.owner_id),
        "created_at": item.created_at.isoformat(),
        "updated_at": item.updated_at.isoformat(),
    }


def summary(item: Guide, me: Principal, prog: GuideProgress | None) -> dict[str, Any]:
    done = _done_in(item, prog)
    return {
        "id": item.id,
        "name": item.name,
        "description": item.description,
        "visibility": item.visibility,
        "shared_progress": item.shared_progress,
        "folder_id": item.folder_id,
        "owner_id": item.owner_id,
        "can_edit": access.can_edit(me, item.owner_id),
        "step_count": len(item.steps),
        "done_count": len(done),
        "status": _status(item, prog),
        "updated_at": item.updated_at.isoformat(),
    }


def _done_in(item: Guide, prog: GuideProgress | None) -> list[str]:
    ids = {st["id"] for st in item.steps}
    return [d for d in (prog.done if prog else []) if d in ids]


def _status(item: Guide, prog: GuideProgress | None) -> str:
    if prog is None:
        return "todo"
    return "done" if item.steps and len(_done_in(item, prog)) == len(item.steps) else "active"


async def get(s: AsyncSession, me: Principal, guide_id: str) -> Guide:
    item = await s.get(Guide, guide_id)
    if item is None:
        raise NotFound(KIND, guide_id)
    access.ensure_view(me, item, KIND)
    return item


def _holder(item: Guide, me: Principal) -> str:
    """Do kogo należy wiersz postępu: przy wspólnym stanie do właściciela (jeden dla wszystkich), inaczej do użytkownika."""
    return item.owner_id if item.shared_progress else me.user_id


async def _progress_rows(
    s: AsyncSession, me: Principal, items: list[Guide]
) -> dict[str, GuideProgress]:
    holders = {i.id: _holder(i, me) for i in items}
    rows = await s.scalars(
        select(GuideProgress).where(
            GuideProgress.guide_id.in_(holders), GuideProgress.user_id.in_(set(holders.values()))
        )
    )
    return {r.guide_id: r for r in rows if holders.get(r.guide_id) == r.user_id}


async def search(
    s: AsyncSession,
    me: Principal,
    *,
    q: str = "",
    scope: str = "all",
    folder_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    stmt = identity.library.apply_filters(
        select(Guide).order_by(func.lower(Guide.name)), Guide, me, scope=scope, folder_id=folder_id
    )
    rows = [r for r in await s.scalars(stmt) if not q or contains(r.name, q)]
    shown = rows[offset : offset + limit]
    mine = await _progress_rows(s, me, shown)
    page = [summary(r, me, mine.get(r.id)) for r in shown]
    return page, len(rows)


async def _check_name(s: AsyncSession, owner_id: str, name: str, own_id: str | None) -> None:
    found = await s.scalar(select(Guide.id).where(Guide.owner_id == owner_id, Guide.name == name))
    if found and found != own_id:
        message = "Masz już przewodnik o tej nazwie. Wybierz inną."
        raise ValidationFailed(message, [_issue("guides.name_taken", message, "name")])


def _audit(s: AsyncSession, me: Principal, action: str, item: Guide) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=me.user_id,
        target_type="guide",
        target_id=item.id,
        data={"name": item.name, "visibility": item.visibility},
    )


async def _apply(s: AsyncSession, item: Guide, spec: GuideSpec, *, strict: bool = True) -> None:
    if strict and (issues := await _check_steps(s, spec.steps)):
        raise ValidationFailed("Popraw kroki przewodnika.", issues)
    item.name, item.description, item.visibility = spec.name, spec.description, spec.visibility
    if item.shared_progress != spec.shared_progress and item.id:
        # inny sposób liczenia stanu: zaczynamy od zera, żeby cudzy postęp nie stał się wspólnym
        await s.execute(sql_delete(GuideProgress).where(GuideProgress.guide_id == item.id))
    item.shared_progress = spec.shared_progress
    item.steps = _clean(spec.steps)


async def create(s: AsyncSession, me: Principal, spec: GuideSpec, *, strict: bool = True) -> Guide:
    await _check_name(s, me.user_id, spec.name, None)
    item = Guide(owner_id=me.user_id)
    await _apply(s, item, spec, strict=strict)
    s.add(item)
    await s.flush()
    _audit(s, me, "guide.create", item)
    return item


async def update(
    s: AsyncSession, me: Principal, guide_id: str, spec: GuideSpec, *, strict: bool = True
) -> Guide:
    item = await get(s, me, guide_id)
    access.ensure_edit(me, item, KIND)
    await _check_name(s, item.owner_id, spec.name, item.id)
    await _apply(s, item, spec, strict=strict)
    await s.flush()
    _audit(s, me, "guide.update", item)
    return item


async def delete(s: AsyncSession, me: Principal, guide_id: str) -> None:
    item = await get(s, me, guide_id)
    access.ensure_edit(me, item, KIND)
    _audit(s, me, "guide.delete", item)
    await s.execute(sql_delete(GuideProgress).where(GuideProgress.guide_id == item.id))
    await s.delete(item)
    await s.flush()


# --- postęp ------------------------------------------------------------------------------------------


async def _happened(s: AsyncSession, me: Principal, step: dict[str, Any], since: datetime) -> bool:
    """Czy użytkownik zrobił to, czego wymaga krok, od chwili rozpoczęcia przewodnika."""
    if step["kind"] == "present":
        return False  # zaznacza ręcznie użytkownik („Rozumiem”)
    if step["kind"] == "talk":
        stmt = select(chat.Conversation.id).where(
            chat.Conversation.agent_id == step.get("agent_id"),
            chat.Conversation.owner_id == me.user_id,
            chat.Conversation.updated_at >= since,
        )
        return (await s.scalars(stmt.limit(1))).first() is not None
    t = targets.target_of(step.get("menu", ""))
    if t is None:
        return False
    if step.get("on_record"):
        rec = objects.ObjectRecord
        if step["kind"] == "create":
            stmt = select(rec.id).where(
                rec.object_id == step.get("item_id"),
                rec.created_by.in_((me.user_id, f"user:{me.user_id}")),
                rec.created_at >= since,
                rec.deleted_at.is_(None),
            )
        else:
            stmt = select(rec.id).where(
                rec.id == step.get("record_id"), rec.updated_at >= since, rec.deleted_at.is_(None)
            )
        return (await s.scalars(stmt.limit(1))).first() is not None
    if step["kind"] == "create":
        stamp = getattr(t.model, "created_at", t.model.updated_at)
        stmt = select(t.model.id).where(t.model.created_by == me.user_id, stamp >= since)
    else:
        stmt = select(t.model.id).where(
            t.model.id == step.get("item_id"),
            t.model.updated_by == me.user_id,
            t.model.updated_at >= since,
        )
    return (await s.scalars(stmt.limit(1))).first() is not None


def _state(item: Guide, prog: GuideProgress | None) -> dict[str, Any]:
    return {
        "guide_id": item.id,
        "status": _status(item, prog),
        "started_at": prog.started_at.isoformat() if prog else None,
        "done": _done_in(item, prog),
        "total": len(item.steps),
    }


async def progress(
    s: AsyncSession, me: Principal, guide_id: str, *, sync: bool = True
) -> dict[str, Any]:
    """Stan przewodnika dla użytkownika. Przy ``sync`` kroki zrobione w aplikacji zaznaczają się same."""
    item = await get(s, me, guide_id)
    prog = await s.get(GuideProgress, (item.id, _holder(item, me)))
    if prog is not None and sync:
        marked = list(prog.done)
        for st in item.steps:
            if (
                st["id"] not in marked
                and st["id"] not in prog.muted
                and await _happened(s, me, st, prog.started_at)
            ):
                marked.append(st["id"])
        if marked != prog.done:
            prog.done = marked
        _finish(item, prog)
        await s.flush()
    return _state(item, prog)


def _finish(item: Guide, prog: GuideProgress) -> None:
    complete = bool(item.steps) and len(_done_in(item, prog)) == len(item.steps)
    if complete and prog.finished_at is None:
        prog.finished_at = utcnow()
    elif not complete:
        prog.finished_at = None


async def start(s: AsyncSession, me: Principal, guide_id: str) -> dict[str, Any]:
    item = await get(s, me, guide_id)
    prog = await s.get(GuideProgress, (item.id, _holder(item, me)))
    if prog is None:
        prog = GuideProgress(guide_id=item.id, user_id=_holder(item, me), done=[])
        s.add(prog)
        await s.flush()
    return await progress(s, me, guide_id)


async def mark(
    s: AsyncSession, me: Principal, guide_id: str, step_id: str, *, done: bool = True
) -> dict[str, Any]:
    """Ręczne oznaczenie kroku jako wykonanego albo odznaczenie (zaczyna przewodnik, jeśli jeszcze nie zaczęty).
    Odznaczony krok nie zaznacza się już sam."""
    item = await get(s, me, guide_id)
    if step_id not in {st["id"] for st in item.steps}:
        raise NotFound("krok przewodnika", step_id)
    await start(s, me, guide_id)
    prog = await s.get(GuideProgress, (item.id, _holder(item, me)))
    assert prog is not None
    if done and step_id not in prog.done:
        prog.done = [*prog.done, step_id]
    if done:
        prog.muted = [m for m in prog.muted if m != step_id]
    else:
        prog.done = [d for d in prog.done if d != step_id]
        if step_id not in prog.muted:
            prog.muted = [*prog.muted, step_id]
    _finish(item, prog)
    await s.flush()
    return _state(item, prog)


async def reset(s: AsyncSession, me: Principal, guide_id: str) -> dict[str, Any]:
    item = await get(s, me, guide_id)
    await s.execute(
        sql_delete(GuideProgress).where(
            GuideProgress.guide_id == item.id, GuideProgress.user_id == _holder(item, me)
        )
    )
    await s.flush()
    return _state(item, None)


# --- eksport i import --------------------------------------------------------------------------------


async def export(s: AsyncSession, me: Principal, guide_id: str) -> dict[str, Any]:
    """Przenośna postać: elementy wskazane po nazwach (identyfikatory są własne dla instalacji)."""
    item = await get(s, me, guide_id)
    steps: list[dict[str, Any]] = []
    for st in await view_steps(s, item, me):
        out: dict[str, Any] = {"kind": st["kind"], "title": st["title"], "text": st["text"]}
        if st["kind"] in ("create", "verify"):
            out["menu"] = st["menu"]
        if st["kind"] == "present":
            out.update(menu=st.get("menu", ""), route=st.get("route", ""))
            if st.get("menu") and st.get("item_id"):
                out["item_name"] = st.get("item_name", "")
        if st.get("on_record"):
            out.update(on_record=True, item_name=st.get("item_name", ""))
            if st["kind"] == "verify":
                out["record_name"] = st.get("record_name", "")
        elif st["kind"] == "verify":
            out["item_name"] = st["item_name"]
        if st["kind"] == "talk":
            out.update(agent_name=st.get("agent_name", ""), prompt=st["prompt"])
        if st.get("show_comments"):
            out["show_comments"] = True
        if st.get("listen"):
            out["listen"] = True
        steps.append(out)
    return {"format": FORMAT, "name": item.name, "description": item.description, "steps": steps}


async def import_guide(s: AsyncSession, me: Principal, data: dict[str, Any]) -> dict[str, Any]:
    """Zakłada przewodnik z pliku. Elementy szuka po nazwie, a niewidoczne zostawia do ręcznego wskazania."""
    if data.get("format") != FORMAT or not isinstance(data.get("steps"), list):
        message = "To nie jest plik przewodnika XBPM."
        raise ValidationFailed(message, [_issue("guides.format", message, "file")])
    steps: list[StepSpec] = []
    unresolved: list[str] = []
    #: kroki z odsłuchem, którego ten system nie umie dać
    silent: list[str] = []
    speaks = reader() is not None
    for raw in data["steps"][:MAX_STEPS]:
        st = StepSpec(
            kind=raw.get("kind", "create"),
            title=str(raw.get("title", ""))[:160] or "Krok",
            text=str(raw.get("text", ""))[:4000],
            menu=str(raw.get("menu", "")),
            item_name=str(raw.get("item_name", "")),
            prompt=str(raw.get("prompt", "")),
            on_record=bool(raw.get("on_record")) and raw.get("menu") == "objects",
            record_name=str(raw.get("record_name", "")),
            show_comments=bool(raw.get("show_comments")) and raw.get("kind") == "verify",
            route=str(raw.get("route", "")),
        )
        if st.kind == "present":
            if raw.get("listen"):
                if speaks:
                    st.listen = True
                else:
                    silent.append(st.title)
            if st.menu and st.item_name:
                st.item_id = await targets.id_by_name(s, me, st.menu, st.item_name)
                if st.item_id is None:
                    st.item_name = (
                        ""  # element wskazany po nazwie nie istnieje: krok prowadzi do listy
                    )
            if st.route and not ROUTE.match(st.route):
                st.route = ""
        elif st.route:
            st.route = ""
        if st.on_record:
            st.item_id = await targets.id_by_name(s, me, "objects", st.item_name)
            # rekordów nie szuka po nazwie (nie są unikalne): wskazuje się je ręcznie
            if st.item_id is None or st.kind == "verify":
                unresolved.append(st.title)
        elif st.kind == "verify":
            st.item_id = await targets.id_by_name(s, me, st.menu, st.item_name)
            if st.item_id is None:
                unresolved.append(st.title)
        if st.kind == "talk":
            name = str(raw.get("agent_name", ""))
            st.agent_id = await targets.id_by_name(s, me, "agents", name)
            if st.agent_id is None:
                unresolved.append(st.title)
        steps.append(st)
    name = str(data.get("name") or "Przewodnik")[:100]
    base, n = name, 1
    while await s.scalar(select(Guide.id).where(Guide.owner_id == me.user_id, Guide.name == name)):
        n += 1
        name = f"{base} ({n})"
    spec = GuideSpec(name=name, description=str(data.get("description", ""))[:1000], steps=steps)
    item = await create(s, me, spec, strict=False)
    return {
        "guide": await to_dict(s, item, me),
        "unresolved": unresolved,
        "listen_skipped": silent,
    }


def listen_note(steps: list[str]) -> str:
    """Komunikat po imporcie do systemu bez odsłuchu (pusty, gdy nic nie pominięto)."""
    if not steps:
        return ""
    return (
        f"Odsłuch w krokach: {', '.join(steps)} został pominięty i nie będzie pokazywany, "
        "bo ten system nie ma dodatku z odsłuchem (Talker)."
    )


# --- odsłuch -----------------------------------------------------------------------------------------

#: litery, po których poznajemy polski tekst bez tłumaczenia
_POLISH = re.compile("[ąćęłńśźż]", re.IGNORECASE)
_ENGLISH = re.compile(r"\b(the|and|you|your|here|is|are)\b", re.IGNORECASE)
_BLOCK_END = re.compile(r"</(p|div|li|h[1-6]|tr|blockquote)>|<br\s*/?>", re.IGNORECASE)


def plain_text(value: str) -> str:
    """Tekst z edytora (HTML) jako zwykłe zdania: akapity i punkty w osobnych wierszach."""
    text = html.unescape(re.sub(r"<[^>]*>", "", _BLOCK_END.sub("\n", value)))
    return "\n".join(line for line in (x.strip() for x in text.splitlines()) if line)


def _language_of(text: str) -> str:
    """Język tekstu bez tłumaczenia: platforma nie zapisuje, w jakim autor go napisał."""
    if _POLISH.search(text):
        return "pl"
    return "en" if len(_ENGLISH.findall(text)) >= 2 else "pl"


async def speech_of(
    s: AsyncSession, me: Principal, guide_id: str, step_id: str, locale: str
) -> tuple[str, str]:
    """Co przeczytać w dymku kroku (tytuł i treść, w języku użytkownika, gdy jest tłumaczenie) i w jakim języku.
    Czytany jest tylko zapisany tekst kroku z włączonym odsłuchem, nigdy tekst z żądania."""
    item = await get(s, me, guide_id)
    step = next((st for st in item.steps if st["id"] == step_id), None)
    if step is None or step["kind"] != "present" or not step.get("listen"):
        raise NotFound("odsłuch kroku", step_id)
    prefix = f"guide:{item.id}:s:{step_id}:"
    found = await translations.resolve_fields(s, [prefix + "title", prefix + "text"], locale[:16])
    title = found.get(prefix + "title") or step["title"]
    body = plain_text(found.get(prefix + "text") or step["text"])
    if title and title[-1].isalnum():
        title += "."
    text = "\n".join(x for x in (title, body) if x)
    return text, locale[:2].lower() if found else _language_of(text)


async def can_listen(language: str) -> bool:
    """Czy teraz da się przeczytać w tym języku (dodatek jest i jego serwer mowy odpowiada)."""
    speaker = reader()
    if speaker is None:
        return False
    try:
        return bool(await speaker.available(language))
    except Exception:  # cudzy kod: błąd dodatku to po prostu brak ikony
        log.warning("Odsłuch z dodatku nie odpowiada", exc_info=True)
        return False


async def say(text: str, language: str) -> bytes:
    speaker = reader()
    if speaker is None:
        raise DomainError("guides.no_listen", "Odsłuch nie jest teraz dostępny.", status_code=409)
    try:
        return bytes(await speaker.say(text, language))
    except DomainError:
        raise
    except Exception:
        log.warning("Odsłuch z dodatku nie udał się", exc_info=True)
        raise DomainError(
            "guides.listen_failed", "Nie udało się przygotować nagrania.", status_code=502
        ) from None
