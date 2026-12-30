# SPDX-License-Identifier: LicenseRef-ABPM
"""Asystent zadania: rozmowa przy zadaniu i narzędzia MCP do czytania i wypełniania formularza.

Narzędzia dostaje tylko uruchomienie z rozmowy, która ma ``task_id`` otwartego zadania. Agent niczego w zadaniu
nie zmienia: przy zadaniu manualnym składa propozycję, którą człowiek przyjmuje albo odrzuca
(``modules/human/draft.py``), a przy ocenie i zapoznaniu się tylko czyta i wyjaśnia. Zadanie wysyła człowiek.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import utcnow
from app.core.errors import Conflict, DomainError
from app.core.redaction import redact
from modules import agents, engine, human, mcp_gateway, objects
from modules.chat.models import Conversation
from modules.forms import RESULT_TYPES, Form, FormField, validate_values
from modules.identity import Principal
from modules.runtime import AgentRun

GET, PROPOSE, READ = "task_get", "task_propose", "task_read"
#: rodzaje zadań z czatem. Propozycje zmian ma tylko zadanie manualne, decyzję oceny podejmuje sam człowiek
KINDS = ("manual", "review", "ack")


async def _chat_task(s: AsyncSession, actor: Principal, task_id: str) -> human.HumanTask:
    task = await human.get(s, task_id, actor)
    if task.kind not in KINDS:
        raise DomainError("chat.no_assistant", "To zadanie nie ma asystenta.", status_code=422)
    return task


def _agent_out(agent: agents.Agent) -> dict[str, Any]:
    color = agents.AgentSpec.model_validate(agent.spec).avatar.color
    return {"agent_id": agent.id, "name": agent.name, "color": color}


async def _chosen(s: AsyncSession, actor: Principal, task: human.HumanTask) -> agents.Agent | None:
    """Agent z ostatniej rozmowy tej osoby przy zadaniu, a bez niej asystent z kroku procesu."""
    default = (task.assistant or {}).get("agent_id")
    last = await s.scalar(
        select(Conversation.agent_id)
        .where(Conversation.task_id == task.id, Conversation.owner_id == actor.user_id)
        .order_by(Conversation.updated_at.desc())
        .limit(1)
    )
    for agent_id in (last, default):
        if not agent_id:
            continue
        try:
            if agent_id == default:
                return await agents.get(s, agent_id)
            return await agents.get_for(s, actor, agent_id)
        except DomainError:  # agent usunięty albo już niewidoczny
            continue
    return None


async def overview(s: AsyncSession, actor: Principal, task_id: str) -> dict[str, Any]:
    """Wybrany agent zadania i liczba agentów do wyboru."""
    task = await _chat_task(s, actor, task_id)
    agent = await _chosen(s, actor, task)
    total = len(await agents.list_agents(s, actor))
    return {"agent": _agent_out(agent) if agent else None, "total": total}


async def agent_page(
    s: AsyncSession,
    actor: Principal,
    task_id: str,
    *,
    q: str = "",
    ids: str = "",
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """Strona agentów do okna wyboru."""
    await _chat_task(s, actor, task_id)
    found = await agents.list_agents(s, actor)
    if ids:
        wanted = set(ids.split(","))
        found = [a for a in found if a.id in wanted]
    if q.strip():
        found = [a for a in found if q.strip().lower() in a.name.lower()]
    return {"items": [_agent_out(a) for a in found[offset : offset + limit]], "total": len(found)}


async def open_conversation(
    s: AsyncSession, actor: Principal, task_id: str, agent_id: str | None = None
) -> Conversation:
    """Rozmowa tej osoby z wybranym agentem przy zadaniu (jedna na parę zadanie i agent)."""
    task = await _chat_task(s, actor, task_id)
    if task.status != "open":
        raise Conflict("human.closed", "To zadanie zostało już zamknięte.")
    if agent_id is None:
        chosen = await _chosen(s, actor, task)
        if chosen is None:
            raise DomainError("chat.no_assistant", "Wybierz agenta do pomocy.", status_code=422)
        agent_id = chosen.id
    elif agent_id != (task.assistant or {}).get("agent_id"):
        await agents.get_for(s, actor, agent_id)
    conv = await s.scalar(
        select(Conversation)
        .where(
            Conversation.task_id == task.id,
            Conversation.owner_id == actor.user_id,
            Conversation.agent_id == agent_id,
        )
        .order_by(Conversation.created_at.desc())
    )
    if conv is None:
        conv = Conversation(
            agent_id=agent_id,
            task_id=task.id,
            title=f"Zadanie: {task.title}"[:200],
            owner_id=actor.user_id,
        )
        s.add(conv)
    conv.updated_at = utcnow()  # po tym poznajemy, którego agenta ta osoba wybrała ostatnio
    await s.flush()
    return conv


async def _task_of_run(s: AsyncSession, run_id: str | None) -> human.HumanTask | None:
    run = await s.get(AgentRun, run_id) if run_id else None
    if run is None or not run.conversation_id:
        return None
    conv = await s.get(Conversation, run.conversation_id)
    if conv is None or not conv.task_id:
        return None
    task = await s.get(human.HumanTask, conv.task_id)
    return task if task is not None and task.status == "open" else None


async def tools_for_run(s: AsyncSession, run: AgentRun) -> list[str]:
    task = await _task_of_run(s, run.id)
    if task is None:
        return []
    tools = [GET, PROPOSE] if task.kind == "manual" else [GET]
    # doczytywanie tylko, gdy kontekst zadania jest skrócony
    return [*tools, READ] if (task.assistant or {}).get("excerpts") else tools


async def prompt_for(s: AsyncSession, spec: agents.ResolvedAgentSpec, run_id: str) -> str:
    task = await _task_of_run(s, run_id)
    if task is None:
        return ""
    if task.kind != "manual":
        return (
            f"\n\n# Asystent zadania\nPomagasz człowiekowi przy zadaniu „{task.title}”. Treść, pola i wyniki "
            f"wcześniejszych kroków daje narzędzie `{GET}`. Wywołaj je, zanim odpowiesz o zadaniu. Wyjaśniasz i "
            "czytasz, niczego w zadaniu nie zmieniasz. Decyzję podejmuje i wysyła wyłącznie człowiek. "
            "Nie zmyślaj wartości."
        )
    return (
        f"\n\n# Asystent zadania manualnego\nPomagasz człowiekowi wykonać zadanie „{task.title}”. "
        f"Formularz, obecne wartości, polecenie i wyniki wcześniejszych kroków daje narzędzie `{GET}`. "
        f"Wywołaj je, zanim odpowiesz o zadaniu, i ponownie, gdy człowiek mógł coś zmienić. "
        f"Niczego w formularzu nie zmienisz bez zgody człowieka. Gdy chcesz coś wpisać lub poprawić, użyj "
        f"`{PROPOSE}`: człowiek zobaczy listę zmian i je przyjmie albo odrzuci. Napisz krótko, co proponujesz "
        "i dlaczego, i nie twierdź, że coś jest wpisane, dopóki `task_get` nie pokaże nowej wartości. "
        "Nie zmyślaj wartości. Zadanie wysyła wyłącznie człowiek."
    )


def _fields(task: human.HumanTask) -> list[FormField]:
    return Form.model_validate(task.form or {}).input_fields()


def _editable(f: FormField) -> bool:
    if f.type == "table":
        return f.select != "none"
    return f.type != "object" and f.type not in RESULT_TYPES


def _field_info(task: human.HumanTask, f: FormField) -> dict[str, Any]:
    info: dict[str, Any] = {
        "key": f.key,
        "label": f.label,
        "type": f.type,
        "required": f.required,
        "editable": _editable(f),
    }
    if f.help:
        info["help"] = f.help
    if f.options:
        info["options"] = [{"key": o.key, "label": o.label} for o in f.options]
    if f.type == "table":
        rows = (task.prefill or {}).get(f.key)
        value = (task.draft or {}).get("values", {}).get(f.key)
        info["rows"] = rows if isinstance(rows, list) else []
        info["selected"] = value.get("selected", []) if isinstance(value, dict) else []
        info["select"] = f.select
    else:
        info["value"] = human.draft.current_value(task, f.key)
    return info


async def _object_info(
    s: AsyncSession, task: human.HumanTask, f: FormField
) -> dict[str, Any] | None:
    payload = (task.prefill or {}).get(f.key)
    if not isinstance(payload, dict):
        return None
    obj = await objects.get(s, str(payload.get("object_id")))
    drafted = (task.draft or {}).get("records", {}).get(f.key, {})
    fields = [x for x in payload.get("fields") or [] if x.get("type") != "file"]
    return {
        "key": f.key,
        "label": f.label,
        "object": payload.get("object"),
        "editable": payload.get("editable") is not False,
        "fields": [
            {k: x[k] for k in ("key", "label", "type", "options") if x.get(k)} for x in fields
        ],
        "records": [
            {
                "id": r["id"],
                "values": objects.public_data(obj, {**r["data"], **drafted.get(r["id"], {})}),
            }
            for r in payload.get("records") or []
        ],
    }


async def _state(s: AsyncSession, task: human.HumanTask) -> dict[str, Any]:
    fields = _fields(task)
    records = [await _object_info(s, task, f) for f in fields if f.type == "object"]
    return {
        "title": task.title,
        "instructions": task.body,
        "fields": [_field_info(task, f) for f in fields if f.type != "object"],
        "objects": [r for r in records if r],
        "proposals": [
            {"status": p["status"], "changes": p["changes"]}
            for p in human.draft.proposals(task)[-5:]
        ],
        "process_context": (task.assistant or {}).get("context", ""),
    }


def _convert(task: human.HumanTask, f: FormField, raw: Any) -> tuple[Any, str]:
    """Wartość od agenta → wartość formularza w przeglądarce albo powód odrzucenia."""
    if f.type == "table":
        rows = (task.prefill or {}).get(f.key)
        rows = rows if isinstance(rows, list) else []
        picked = raw if isinstance(raw, list) else None
        if picked is None or any(
            not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < len(rows) for i in picked
        ):
            return None, f"{f.label}: podaj numery wierszy od 0 do {len(rows) - 1}."
        if f.select == "one" and len(picked) > 1:
            return None, f"{f.label}: wybierz jeden wiersz."
        return {"rows": rows, "selected": sorted(set(picked))}, ""
    if raw is None or raw == "":
        return ([] if f.type == "multi" else False if f.type == "boolean" else ""), ""
    alone = Form.model_validate({"sections": [{"fields": [f.model_dump()]}]})
    clean, issues = validate_values(alone, {f.key: raw})
    if issues:
        return None, issues[0].message
    value = clean.get(f.key)
    if f.type in ("number", "amount"):  # przeglądarka trzyma liczby jako tekst
        value = str(value)
    return value, ""


def builtins(sessionmaker: async_sessionmaker[AsyncSession]) -> dict[str, mcp_gateway.BuiltinTool]:
    async def get_tool(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            task = await _task_of_run(s, grant.run_id)
            if task is None:
                return "Zadanie nie czeka już na odpowiedź."
            return await _state(s, task)

    async def propose_tool(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        values = args.get("values") or {}
        records = args.get("records") or {}
        if not isinstance(values, dict) or not isinstance(records, dict):
            return "Pola `values` i `records` muszą być obiektami."
        async with sessionmaker() as s:
            task = await _task_of_run(s, grant.run_id)
            if task is None:
                return "Zadanie nie czeka już na odpowiedź."
            if task.kind != "manual":
                return "Przy tym zadaniu tylko wyjaśniasz, zmian nie można proponować."
            by_key = {f.key: f for f in _fields(task)}
            clean: dict[str, Any] = {}
            errors: list[str] = []
            for key, raw in values.items():
                f = by_key.get(key)
                if f is None or not _editable(f):
                    errors.append(f"{key}: nie ma takiego pola do wypełnienia.")
                    continue
                value, problem = _convert(task, f, raw)
                if problem:
                    errors.append(problem)
                else:
                    clean[key] = value
            changes: dict[str, dict[str, dict[str, Any]]] = {}
            for element, rows in records.items():
                payload = (task.prefill or {}).get(element)
                if not isinstance(payload, dict) or not isinstance(rows, dict):
                    errors.append(f"{element}: nie ma takiego elementu „Obiekt”.")
                    continue
                if payload.get("editable") is False:
                    errors.append(f"{element}: te rekordy są tylko do odczytu.")
                    continue
                obj = await objects.get(s, str(payload.get("object_id")))
                known = {r["id"] for r in payload.get("records") or []}
                allowed = {
                    x["key"]: x.get("label") or x["key"]
                    for x in payload.get("fields") or []
                    if x.get("type") != "file"
                }
                for record_id, data in rows.items():
                    if record_id not in known or not isinstance(data, dict):
                        errors.append(f"{element}: nie ma rekordu {record_id}.")
                        continue
                    # pól ukrytych przed agentem (poufnych) nie wolno też nadpisać
                    visible = objects.public_data(obj, dict.fromkeys(data, ""))
                    for key, raw in data.items():
                        if key not in allowed or visible.get(key) != "":
                            errors.append(f"{key}: tego pola nie możesz zmieniać.")
                            continue
                        changes.setdefault(element, {}).setdefault(record_id, {})[key] = raw
            if not clean and not changes:
                return {"proposed": [], "errors": errors or ["Nie podano żadnej zmiany."]}
            proposed = await human.draft.propose(s, task, clean, changes)
            return {
                "status": "Czeka na zgodę człowieka. Nic jeszcze nie jest wpisane.",
                "proposed": proposed,
                "errors": errors,
            }

    async def read_tool(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            task = await _task_of_run(s, grant.run_id)
            if task is None:
                return "Zadanie nie czeka już na odpowiedź."
            step_run_id = (task.assistant or {}).get("excerpts")
            steps = [step_run_id] if step_run_id else []
            # ta sama maska co przy ``task_get``
            return await engine.excerpts.read(s, task.run_id or "", steps, args, clean=redact)

    return {
        READ: mcp_gateway.BuiltinTool(
            name=READ,
            description=(
                "Doczytuje dane wejściowe i wyniki wcześniejszych kroków, gdy `process_context` z task_get jest "
                "oznaczony jako skrócony. Jedno wywołanie zwraca porcję i podaje offset następnej."
            ),
            input_schema=engine.excerpts.INPUT_SCHEMA,
            handler=read_tool,
        ),
        GET: mcp_gateway.BuiltinTool(
            name=GET,
            description=(
                "Zadanie manualne, przy którym rozmawiasz: polecenie, pola formularza z obecnymi wartościami, "
                "rekordy do sprawdzenia i wyniki wcześniejszych kroków procesu."
            ),
            input_schema={"type": "object", "properties": {}},
            handler=get_tool,
            read_only=True,
        ),
        PROPOSE: mcp_gateway.BuiltinTool(
            name=PROPOSE,
            description=(
                "Proponuje zmiany w formularzu zadania. Nic nie zostaje wpisane, dopóki człowiek ich nie przyjmie "
                "w rozmowie (widzi listę: pole, było, będzie). "
                "`values`: klucz pola z task_get → wartość (liczba jako liczba, data jako RRRR-MM-DD, tak/nie jako "
                "true/false, wybór jako klucz albo etykieta opcji, wielokrotny wybór i tabela jako lista, w tabeli "
                "numery wierszy od 0, pusty tekst czyści pole). `records`: klucz elementu „Obiekt” → id rekordu → "
                "pole → wartość."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "values": {"type": "object", "description": "Klucz pola → wartość"},
                    "records": {
                        "type": "object",
                        "description": "Element → rekord → pole → wartość",
                    },
                },
            },
            handler=propose_tool,
            read_only=False,
        ),
    }
