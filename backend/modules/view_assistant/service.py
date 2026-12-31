# SPDX-License-Identifier: LicenseRef-ABPM
"""Czat na ekranie: kto może odpowiadać, rozmowa z panelu, wiadomość ze stanem ekranu i działania w karcie."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import begin_write, utcnow
from app.core.errors import Conflict, DomainError, NotFound
from app.core.taint import OWN_DATA, Mark, foreign
from modules import agents, audit, chat, objects, runtime
from modules.identity import Permission, Principal, new_id
from modules.view_assistant import data, elements, lists
from modules.view_assistant.external import external
from modules.view_assistant.models import ViewAction, ViewChat, ViewMessage
from modules.view_assistant.screen import RECORD_KINDS, Screen, sanitize

#: grupa narzędzi wbudowanych skilla („Obsługa ekranu”)
GROUP = "view"
#: działanie na ekranie, którego karta nie odebrała, po tym czasie nie jest już wykonywane
ACTION_TTL = timedelta(minutes=2)
MAX_CHANGES_SHOWN = 50


# ------------------------------------------------------------------ kto odpowiada


async def _view_skills(s: AsyncSession) -> set[str]:
    rows = await s.execute(select(agents.LibrarySkill.id, agents.LibrarySkill.builtin_tools))
    return {sid for sid, tools in rows if GROUP in (tools or [])}


async def has_view(s: AsyncSession, spec: dict[str, Any]) -> bool:
    return bool(set(spec.get("skills") or []) & await _view_skills(s))


async def agent_page(
    s: AsyncSession,
    actor: Principal,
    *,
    q: str = "",
    ids: str = "",
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    """Agenci dostępni tej osobie, którzy na ekranie potrafią coś zrobić."""
    skills = await _view_skills(s)
    found = (
        [a for a in await agents.list_agents(s, actor) if set(a.spec.get("skills") or []) & skills]
        if skills
        else []
    )
    if ids:
        wanted = set(ids.split(","))
        found = [a for a in found if a.id in wanted]
    if needle := q.strip().lower():
        found = [a for a in found if needle in a.name.lower()]
    items = [
        {
            "agent_id": a.id,
            "name": a.name,
            "color": agents.AgentSpec.model_validate(a.spec).avatar.color,
        }
        for a in found[offset : offset + limit]
    ]
    return {"items": items, "total": len(found)}


async def usable_agent(s: AsyncSession, actor: Principal, agent_id: str) -> agents.Agent:
    """Agent, którego ta osoba widzi i który ma „Obsługę ekranu”. Sprawdzane przy każdej wiadomości."""
    agent = await agents.get_for(s, actor, agent_id)
    if not await has_view(s, agent.spec):
        raise DomainError(
            "view_assistant.no_view",
            "Ten agent nie ma „Obsługi ekranu”. Wybierz innego agenta albo dodaj mu skill z tą grupą.",
            status_code=409,
        )
    return agent


# ------------------------------------------------------------------ rozmowa i wiadomość


async def _history_scope(s: AsyncSession, conv: chat.Conversation) -> Any:
    """Historia rozmowy z panelu na ekranie: tylko inne rozmowy z panelu."""
    if await s.get(ViewChat, conv.id) is None:
        return None
    return chat.Conversation.id.in_(select(ViewChat.conversation_id))


chat.add_history_scope(_history_scope)


async def open_conversation(
    s: AsyncSession, actor: Principal, agent_id: str, *, fresh: bool = False
) -> chat.Conversation:
    """Bieżąca rozmowa tej osoby z agentem z panelu (ta sama na każdym ekranie) albo nowa."""
    await usable_agent(s, actor, agent_id)
    if not fresh:
        found = await s.scalar(
            select(chat.Conversation)
            .join(ViewChat, ViewChat.conversation_id == chat.Conversation.id)
            .where(
                chat.Conversation.owner_id == actor.user_id,
                chat.Conversation.agent_id == agent_id,
            )
            .order_by(chat.Conversation.updated_at.desc())
            .limit(1)
        )
        if found is not None:
            return found
    conv = await chat.create(s, actor, agent_id, None)
    s.add(ViewChat(conversation_id=conv.id))
    await s.flush()
    return conv


async def own_conversation(s: AsyncSession, actor: Principal, conv_id: str) -> chat.Conversation:
    conv = await chat.get_own(s, actor, conv_id)
    if await s.get(ViewChat, conv.id) is None:
        raise NotFound("rozmowa", conv_id)
    return conv


async def send(
    s: AsyncSession,
    runs: runtime.RunManager,
    actor: Principal,
    conv: chat.Conversation,
    text: str,
    tab: str,
    screen: Screen,
) -> runtime.AgentRun:
    await usable_agent(s, actor, conv.agent_id)
    seen = await sanitize(s, screen)
    mark = await limit(s, actor, seen)
    row = ViewMessage(
        id=new_id(),
        conversation_id=conv.id,
        user_id=actor.user_id,
        tab=tab,
        origin=seen,
        screen=seen,
    )
    s.add(row)
    await s.flush()
    log_read(s, row, "screen", brief(seen), name=seen["title"])
    return await chat.send(s, runs, actor, conv, text, [], context_ref=row.id, extra_taint=mark)


async def limit(s: AsyncSession, actor: Principal, seen: dict[str, Any]) -> Mark | None:
    """Przycina ekran do praw człowieka i zwraca pochodzenie danych, które ekran niesie do agenta. Dla każdego ekranu,
    który trafia do agenta: z wiadomości i po przejściu przez ``view_open``."""
    kind = seen["kind"]
    if kind == "list":
        state = seen["state"]
        if not state.get("items") and not state.get("outline"):
            return None
        return foreign("screen", seen["path"]) if external(seen["path"], kind) else OWN_DATA
    if kind == "form":
        return OWN_DATA
    if kind not in RECORD_KINDS:
        return foreign("screen", seen["path"]) if external(seen["path"], kind) else None
    if not actor.can(Permission.RECORD_VIEW):
        seen.update(state={}, selected=[])
    ids = [x for x in [seen["record_id"], *seen["selected"]] if x]
    return await objects.records.origin(s, ids) if ids else None


def brief(screen: dict[str, Any]) -> dict[str, Any]:
    """Ekran do opisu w poleceniu systemowym. Treść danych (pozycje list, wartości pól, sekcje, obce tytuły) agent
    czyta narzędziem ``view_get``, więc nie trafia do poleceń i widać ją w tym, co przeczytał."""
    out = {k: v for k, v in screen.items() if v not in ("", [], {})}
    if screen["kind"] == "list":
        out["state"] = lists.brief(screen["state"])
    elif screen["kind"] == "form":
        out["state"] = {
            "fields": [f["key"] for f in screen["state"]["fields"] if not f["secret"]],
            "saves": screen["state"]["saves"],
        }
    if external(screen["path"], screen["kind"]):
        out.pop("title", None)
    return out


def log_read(
    s: AsyncSession, msg: ViewMessage, what: str, content: Any, *, name: str = "", count: int = 0
) -> None:
    """Co agent przeczytał przy tej wiadomości i ile to mniej więcej tekstu (bez samej treści)."""
    s.add(
        ViewAction(
            message_id=msg.id,
            conversation_id=msg.conversation_id,
            user_id=msg.user_id,
            tab=msg.tab,
            type="read",
            op=what,
            status="done",
            payload={
                "name": name[:200],
                "count": count,
                "chars": len(json.dumps(content, ensure_ascii=False, default=str)),
            },
        )
    )


def log_call(
    s: AsyncSession, msg: ViewMessage, run_id: str, method: str, path: str, status: int
) -> None:
    """Zmiana zrobiona przez API (bez treści): do limitu, panelu i audytu. Sam zapis audytuje też endpoint."""
    s.add(
        ViewAction(
            message_id=msg.id,
            conversation_id=msg.conversation_id,
            user_id=msg.user_id,
            tab=msg.tab,
            type="call",
            op="call",
            status="done" if status < 400 else "failed",
            payload={"method": method, "path": path},
        )
    )
    log_read(s, msg, "call", "", name=f"{method} {path}")
    audit.record(
        s,
        action="view_assistant.call",
        actor_type=audit.ActorType.AGENT,
        actor_id=msg.user_id,
        run_id=run_id,
        target_type="api",
        target_id=path.rsplit("/", 1)[-1][:36],
        data={"method": method, "path": path, "status": status},
    )


#: ile ostatnich wiadomości dostaje w panelu opis odczytów i kosztu
MAX_TURNS = 50
#: przybliżenie: tyle znaków na token
CHARS_PER_TOKEN = 4


async def turns(s: AsyncSession, conv: chat.Conversation) -> dict[str, Any]:
    """Dla każdej odpowiedzi: co agent przeczytał (szacunek tokenów) i ile zużył (z licznika przebiegu)."""
    runs = list(
        await s.scalars(
            select(runtime.AgentRun)
            .where(
                runtime.AgentRun.conversation_id == conv.id,
                runtime.AgentRun.parent_run_id.is_(None),
                runtime.AgentRun.context_ref.is_not(None),
            )
            .order_by(runtime.AgentRun.created_at.desc())
            .limit(MAX_TURNS)
        )
    )
    rows = await s.scalars(
        select(ViewAction)
        .where(
            ViewAction.message_id.in_([r.context_ref for r in runs] or [""]),
            ViewAction.type == "read",
        )
        .order_by(ViewAction.created_at, ViewAction.id)
    )
    reads: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        p = row.payload
        reads.setdefault(row.message_id, []).append(
            {
                "what": row.op,
                "name": p.get("name", ""),
                "count": p.get("count", 0),
                "tokens": max(1, round(p.get("chars", 0) / CHARS_PER_TOKEN)),
            }
        )
    out: dict[str, Any] = {}
    for run in runs:
        usage = run.usage or {}

        def number(key: str) -> int:
            value = usage.get(key)  # noqa: B023
            return int(value) if isinstance(value, int | float) else 0

        cached = number("cache_read_input_tokens")
        out[run.id] = {
            "reads": reads.get(str(run.context_ref), []),
            "input_tokens": number("input_tokens") + number("cache_creation_input_tokens") + cached,
            "cached_tokens": cached,
            "output_tokens": number("output_tokens"),
            "cost_usd": run.cost_usd,
        }
    return out


async def message_of_run(s: AsyncSession, run_id: str | None) -> ViewMessage | None:
    """Wiadomość z panelu, z której powstał przebieg. Inne przebiegi (proces, delegacja, zwykły czat) nie mają
    ekranu, więc nie dostają narzędzi ``view_*``."""
    run = await s.get(runtime.AgentRun, run_id, populate_existing=True) if run_id else None
    if run is None or run.kind != "chat" or run.parent_run_id or not run.context_ref:
        return None
    msg = await s.get(ViewMessage, run.context_ref, populate_existing=True)
    if msg is None or msg.conversation_id != run.conversation_id or msg.user_id != run.owner_id:
        return None
    return msg


# ------------------------------------------------------------------ działania w karcie i zmiany


async def actions(
    s: AsyncSession, actor: Principal, conv: chat.Conversation, tab: str
) -> dict[str, Any]:
    """Działania czekające na tę kartę i zmiany danych wykonane w rozmowie."""
    pending = await s.scalars(
        select(ViewAction)
        .where(
            ViewAction.conversation_id == conv.id,
            ViewAction.user_id == actor.user_id,
            ViewAction.type == "screen",
            ViewAction.status == "pending",
            ViewAction.tab == tab,
            ViewAction.created_at > utcnow() - ACTION_TTL,
        )
        .order_by(ViewAction.created_at)
    )
    changes = await s.scalars(
        select(ViewAction)
        .where(
            ViewAction.conversation_id == conv.id,
            ViewAction.user_id == actor.user_id,
            ViewAction.type == "change",
        )
        .order_by(ViewAction.created_at.desc(), ViewAction.id)
        .limit(MAX_CHANGES_SHOWN)
    )
    confirms = await s.scalars(
        select(ViewAction)
        .where(
            ViewAction.conversation_id == conv.id,
            ViewAction.user_id == actor.user_id,
            ViewAction.type == "confirm",
            ViewAction.status.in_(("pending", "conflict")),
        )
        .order_by(ViewAction.created_at)
    )
    return {
        "confirms": [confirm_view(a) for a in confirms],
        "turns": await turns(s, conv),
        "pending": [{"id": a.id, "op": a.op, **a.payload} for a in pending],
        "changes": [data.change_view(a) for a in changes],
    }


async def _own_action(s: AsyncSession, actor: Principal, action_id: str) -> ViewAction:
    row = await s.get(ViewAction, action_id)
    if row is None or row.user_id != actor.user_id:
        raise NotFound("działanie", action_id)
    return row


async def report(
    s: AsyncSession,
    actor: Principal,
    action_id: str,
    tab: str,
    *,
    ok: bool,
    message: str,
    screen: Screen | None,
) -> None:
    """Wynik z karty przeglądarki. Przyjmowany raz i tylko od karty, która wysłała wiadomość."""
    row = await _own_action(s, actor, action_id)
    if row.type != "screen" or row.tab != tab:
        raise NotFound("działanie", action_id)
    result: dict[str, Any] = {"message": message}
    if screen is not None:
        result["screen"] = await sanitize(s, screen)
    done = await s.execute(
        update(ViewAction)
        .where(ViewAction.id == row.id, ViewAction.status == "pending")
        .values(status="done" if ok else "failed", result=result)
        .returning(ViewAction.id)
    )
    if done.first() is None:
        raise Conflict("view_assistant.expired", "To działanie już wygasło.")


async def undo(s: AsyncSession, actor: Principal, action_id: str) -> dict[str, Any]:
    row = await _own_action(s, actor, action_id)
    if row.type != "change":
        raise NotFound("działanie", action_id)
    await data.undo(s, actor, row)
    return data.change_view(row)


_ANSWERS = {
    "done": "człowiek potwierdził",
    "rejected": "człowiek anulował",
    "conflict": "nie udało się",
}


async def asked(s: AsyncSession, conversation_id: str) -> str:
    """Co stało się z ostatnimi prośbami o potwierdzenie. Bez tego agent powtarza z historii rozmowy, że zapisane
    albo anulowane nadal czeka. Tylko nazwy pól i liczby, żadnych wartości."""
    rows = list(
        await s.scalars(
            select(ViewAction)
            .where(ViewAction.conversation_id == conversation_id, ViewAction.type == "confirm")
            .order_by(ViewAction.created_at.desc())
            .limit(8)
        )
    )
    if not rows:
        return ""
    waiting: list[str] = []
    answered: list[str] = []
    for row in reversed(rows):
        if (row.result or {}).get("superseded"):
            continue
        p = row.payload
        if row.op == "call":
            what = f"{p['method']} {p['path']}"
        elif row.op == "fill":
            what = "zapis pól " + ", ".join(f["label"] for f in p["fields"])
        elif row.op == "element":
            name = {"delete": "usunięcie", "move": "przeniesienie", "duplicate": "kopia"}[
                p["action"]
            ]
            what = f"{name} (liczba elementów: {len(p['items'])})"
        else:
            what = f"usunięcie (liczba elementów: {len(p['items'])})"
        if row.status == "pending":
            waiting.append(what)
        else:
            why = (row.result or {}).get("message", "") if row.op in ("call", "element") else ""
            answered.append(f"{what}: {_ANSWERS.get(row.status, row.status)} {why}".rstrip())
    out = f"Na kliknięcie w panelu czeka teraz tylko: {'; '.join(waiting) or 'nic'}. "
    if answered:
        out += f"Już rozstrzygnięte: {'; '.join(answered)}. "
    return out + "To stan z serwera, ważniejszy niż Twoje wcześniejsze odpowiedzi w tej rozmowie. "


async def save_failed(
    s: AsyncSession, actor: Principal, action_id: str, message: str
) -> dict[str, Any]:
    """Karta po „Zapisz”: ekran nie zapisał (np. brak praw w tej chwili). Panel pokazuje powód."""
    row = await _own_action(s, actor, action_id)
    if row.type != "confirm" or row.op != "fill" or row.status != "done":
        raise NotFound("działanie", action_id)
    row.status = "conflict"
    row.result = {"message": message}
    return confirm_view(row)


async def called(s: AsyncSession, action_id: str, status: int, message: str) -> dict[str, Any]:
    """Wynik zatwierdzonego wywołania API. Nieudane zostaje w panelu z powodem."""
    row = await s.get(ViewAction, action_id)
    assert row is not None
    msg = await s.get(ViewMessage, row.message_id)
    assert msg is not None
    p = row.payload
    log_call(s, msg, p["run_id"], p["method"], p["path"], status)
    if status >= 400:
        row.status = "conflict"
        row.result = {"message": message}
    return confirm_view(row)


async def element_done(
    s: AsyncSession, action_id: str, message_id: str, done: list[dict[str, str]], problem: str
) -> dict[str, Any]:
    """Wynik zatwierdzonej operacji na pozycjach listy. Przerwana zostaje w panelu z powodem."""
    row = await s.get(ViewAction, action_id)
    msg = await s.get(ViewMessage, message_id)
    assert row is not None and msg is not None
    p = row.payload
    elements.record(s, msg, p["run_id"], elements.KINDS[p["path"]], p["action"], done)
    if problem:
        row.status = "conflict"
        row.result = {"message": problem}
    return confirm_view(row)


def confirm_view(row: ViewAction) -> dict[str, Any]:
    p = row.payload
    out = {
        "id": row.id,
        "op": row.op,
        "status": row.status,
        "object": p.get("object", ""),
        "items": [x["title"] for x in p.get("items") or []],
        "message": (row.result or {}).get("message", ""),
    }
    if row.op == "fill":
        # zapis wykonuje karta zwykłymi kontrolkami ekranu: potrzebuje ekranu, wartości i stanu sprzed propozycji
        out.update({k: p[k] for k in ("path", "fields", "values", "before")})
    if row.op == "element":
        out.update({k: p[k] for k in ("action", "folder")})
    if row.op == "call":
        body = {**p["query"], **({"body": p["body"]} if p["body"] is not None else {})}
        out["request"] = f"{p['method']} {p['path']}"
        out["details"] = json.dumps(body, ensure_ascii=False, indent=2) if body else ""
    return out


async def confirm(
    s: AsyncSession, actor: Principal, action_id: str, *, accept: bool
) -> dict[str, Any]:
    """„Usuń” albo „Zapisz” i „Anuluj” z panelu. Usunięcie idzie z prawami człowieka i sprawdza wersje od nowa
    (wszystko albo nic). Zapis na ekranie, który zapisuje od razu, serwer tylko zatwierdza: wykonuje go karta
    zwykłymi żądaniami ekranu, więc prawa do elementu sprawdza ten sam endpoint co przy ręcznej zmianie.
    Odpowiedź przyjmowana raz. „Anuluj” zamyka też nieudane."""
    row = await _own_action(s, actor, action_id)
    if row.type != "confirm":
        raise NotFound("działanie", action_id)
    if accept and row.op == "delete":
        actor.require(Permission.RECORD_MANAGE)
    await begin_write(s)
    open_states = ("pending",) if accept else ("pending", "conflict")
    claimed = await s.execute(
        update(ViewAction)
        .where(ViewAction.id == row.id, ViewAction.status.in_(open_states))
        .values(status="done" if accept else "rejected")
        .returning(ViewAction.id)
    )
    if claimed.first() is None:
        raise Conflict("view_assistant.expired", "Na to pytanie już odpowiedziano.")
    await s.refresh(row)
    if not accept:
        return confirm_view(row)
    p = row.payload
    if row.op in ("call", "element"):
        return confirm_view(row)  # wykonuje router po zatwierdzeniu, z prawami człowieka
    if row.op == "fill":
        audit.record(
            s,
            action="view_assistant.fill",
            actor_type=audit.ActorType.USER,
            actor_id=actor.user_id,
            run_id=p["run_id"],
            target_type="screen",
            target_id=p["path"][:36],
            data={"path": p["path"], "fields": list(p["values"]), "confirmed": True},
        )
        return confirm_view(row)
    try:
        async with s.begin_nested():
            await objects.access.load(s, actor, p["object_id"])
            obj = await objects.get_live(s, p["object_id"])
            for item in p["items"]:
                rec, undo = await data.delete_record(
                    s, obj, actor, record_id=item["record_id"], version=item["version"]
                )
                data.change(
                    s,
                    message_id=row.message_id,
                    conversation_id=row.conversation_id,
                    actor_id=actor.user_id,
                    tab=row.tab,
                    run_id=p["run_id"],
                    op="delete",
                    payload={
                        "object_id": obj.id,
                        "object": obj.name,
                        "record_id": rec.id,
                        "title": item["title"],
                        "version_after": rec.updated_at.isoformat(),
                        **undo,
                    },
                )
    except DomainError as exc:
        if exc.status_code == 403:
            raise
        row.status = "conflict"
        row.result = {
            "message": "Nie usunięto: rekord zmienił się albo już go nie ma. Poproś agenta jeszcze raz."
        }
    return confirm_view(row)
