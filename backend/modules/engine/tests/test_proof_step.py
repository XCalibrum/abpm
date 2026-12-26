# SPDX-License-Identifier: LicenseRef-ABPM
"""Krok „Wynik z dowodem”: zasada w poleceniu, jedna poprawka, oznaczenie wyniku, restart, limity i brak zmian bez pola."""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import select, update

from app.core.db import utcnow
from modules.engine import ProcessRun, protocol
from modules.engine.models import StepRun
from modules.engine.tests.test_engine import (
    _agent,
    _complete,
    _edge,
    _end,
    _process,
    _run,
    _start,
    _task,
)
from modules.mcp_gateway import McpGrant
from modules.proof import RULE
from modules.runtime import AgentRun, ClaudeCliRuntime, RunEvent, RunOutcome, RuntimeEvent
from modules.runtime.limits import LimitExceeded

FAKE = Path(__file__).parents[2] / "runtime" / "tests" / "fake_claude.py"
ROWS = {"data": {"items": [{"total": 1240.5}, {"total": 2479.5}], "token": "tajne-haslo-1"}}
GOOD = (
    "Razem 3 720,00 zł.\n```abpm-proof\n"
    '{"claims":[{"id":"c1","kind":"calc","from":["t1:items[*].total"],"expr":"sum(s1)","value":"3 720,00"}]}\n```'
)
FIX = "[XBPM: sprawdzenie"


class Tooled:
    """Atrapa wykonawcy, która przed pierwszą odpowiedzią „woła” narzędzie. ``reply`` zwraca tekst albo wyjątek."""

    name = "scripted"

    def __init__(self, reply, tool: str = json.dumps(ROWS)) -> None:
        self.reply, self.tool = reply, tool
        self.prompts: list[str] = []
        self.specs: list = []

    async def run(self, spec, on_event, cancel) -> RunOutcome:
        if spec.prompt.startswith("Napisz po polsku jedno krótkie zdanie"):
            return RunOutcome("succeeded", 0, result={"result": "Streszczenie"})
        self.prompts.append(spec.prompt)
        self.specs.append(spec)
        await on_event(RuntimeEvent("session", {"session_id": spec.session_id}))
        if not spec.resume and self.tool:
            use = {"id": "u1", "name": "mcp__abpm__faktury", "input": {}}
            await on_event(RuntimeEvent("tool_use", use))
            text = f"[t1]\n\n{self.tool}" if RULE in spec.prompt else self.tool
            got = {"tool_use_id": "u1", "is_error": False, "text": text}
            await on_event(RuntimeEvent("tool_result", got))
        text = self.reply(spec.prompt)
        if text.startswith("FAIL"):
            return RunOutcome("failed", 1, result={"result": text})
        usage = {"input_tokens": 1000, "output_tokens": 100}
        return RunOutcome("succeeded", 0, result={"result": text, "usage": usage})


@pytest.fixture
def tooled(container):
    def install(reply, **extra) -> Tooled:
        container.runs.runtime = Tooled(reply, **extra)
        return container.runs.runtime

    return install


async def _one(client, *, end: bool = True, **extra) -> str:
    agent = await _agent(client, "Księgowy")
    return await _process(
        client,
        {
            "name": "Zaległości",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("suma", **extra), _end()],
            "edges": [_edge(1, "suma", "end")],
            "start": "suma",
        },
    )


async def test_computed_value_with_proof_passes_without_fix(client, container, tooled):
    fake = tooled(lambda p: GOOD)
    run = await _run(client, await _start(client, container, await _one(client, proof=True)))
    assert run["status"] == "succeeded" and run["result"] == "Razem 3 720,00 zł."
    assert len(fake.prompts) == 1 and RULE in fake.prompts[0]
    proof = run["steps"][0]["proof"]
    assert proof == {
        "confirmed": 1,
        "unchecked": 0,
        "unproven_count": 0,
        "unproven": [],
        "fix": "none",
    }


async def test_missing_proof_gets_one_fix_in_the_same_session(client, container, tooled):
    rows = {"data": {"items": ROWS["data"]["items"]}}
    fake = tooled(
        lambda p: GOOD if p.startswith(FIX) else "Razem 3 720,00 zł.", tool=json.dumps(rows)
    )
    run = await _run(client, await _start(client, container, await _one(client, proof=True)))
    assert len(fake.prompts) == 2 and "3 720,00" in fake.prompts[1]
    assert fake.specs[1].resume and fake.specs[1].session_id == fake.specs[0].session_id
    step = run["steps"][0]
    assert step["proof"]["fix"] == "done" and step["proof"]["unproven"] == []
    assert run["result"] == "Razem 3 720,00 zł." and run["status"] == "succeeded"
    # koszt kroku obejmuje oba uruchomienia, a dane narzędzi z pierwszego nie giną
    assert step["metrics"]["input_tokens"] == 2000 and step["metrics"]["tool_calls"] == 1
    async with container.db.sessionmaker() as s:
        row = await s.get(ProcessRun, run["id"])
        assert row.state["tools"]["suma"][0]["response"]["items"][0]["total"] == 1240.5
        assert not row.state.get("proof_fix", {}).get("suma")


async def test_unproven_value_goes_on_with_a_mark(client, container, tooled):
    fake = tooled(lambda p: "Razem 9 999,00 zł.")
    agent = await _agent(client, "Księgowy")
    pid = await _process(
        client,
        {
            "name": "Dwa kroki",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("suma", proof=True), _task("pismo", proof=True), _end()],
            "edges": [_edge(1, "suma", "pismo"), _edge(2, "pismo", "end")],
            "start": "suma",
        },
    )
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "succeeded"  # sprawdzanie nigdy nie zatrzymuje procesu
    first, second = run["steps"][0]["proof"], run["steps"][1]["proof"]
    assert first["fix"] == "rejected" and first["unproven"] == [
        {"text": "9 999,00", "reason": "not_in_sources"}
    ]
    # wartość przepisana z poprzedniego kroku nie staje się przez to potwierdzona, a agent nie ma czego poprawiać
    assert second["unproven"] == [{"text": "9 999,00", "reason": "inherited"}]
    assert second["fix"] == "none" and len(fake.prompts) == 3
    assert "Niepotwierdzone w źródle: 9 999,00" in fake.prompts[2]
    assert run["result"] == "Razem 9 999,00 zł."
    timeline = (await client.get(f"/api/process-runs/{run['id']}/timeline")).json()["events"]
    assert [e["proof"] for e in timeline[:2]] == [first, second]


async def test_fix_that_lost_the_result_is_rejected(client, container, tooled):
    long = "Raport zaległości klienta za listopad: razem 9 999,00 zł."
    tooled(lambda p: "Poprawione." if p.startswith(FIX) else long)
    run = await _run(client, await _start(client, container, await _one(client, proof=True)))
    assert run["result"] == long and run["steps"][0]["proof"]["fix"] == "rejected"


async def test_failed_fix_keeps_first_result(client, container, tooled):
    fake = tooled(lambda p: "FAIL: awaria" if p.startswith(FIX) else "Razem 9 999,00 zł.")
    run = await _run(client, await _start(client, container, await _one(client, proof=True)))
    assert run["status"] == "succeeded" and run["result"] == "Razem 9 999,00 zł."
    assert run["steps"][0]["proof"]["fix"] == "failed" and len(fake.prompts) == 2


async def test_fix_respects_token_limit(client, container, tooled, monkeypatch):
    fake = tooled(lambda p: "Razem 9 999,00 zł.")
    pid = await _one(client, proof=True)
    from modules.runtime import limits

    asked = []

    async def ensure(s, **kw):
        asked.append(kw["kind"])
        if len([k for k in asked if k == "process"]) > 1:
            raise LimitExceeded("Limit tokenów wyczerpany.")

    monkeypatch.setattr(limits, "ensure_within", ensure)
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "succeeded" and len(fake.prompts) == 1
    proof = run["steps"][0]["proof"]
    assert proof["fix"] == "failed" and "Limit" in proof["fix_error"]


async def test_fix_usage_is_counted_like_every_run(client, container, tooled):
    tooled(lambda p: "Razem 9 999,00 zł.")
    await _start(client, container, await _one(client, proof=True))
    async with container.db.sessionmaker() as s:
        runs = list(await s.scalars(select(AgentRun).where(AgentRun.kind == "process")))
    assert [r.tokens for r in runs] == [1100, 1100]


async def test_restart_during_fix_repeats_it_only_once(client, container, tooled):
    """Serwer padł w trakcie poprawki: po wznowieniu wraca ta sama poprawka i nie ma następnej."""
    fake = tooled(lambda p: "Razem 9 999,00 zł.")
    run_id = await _start(client, container, await _one(client, proof=True))
    async with container.db.sessionmaker() as s:
        run = await s.get(ProcessRun, run_id)
        first = await s.scalar(select(AgentRun).order_by(AgentRun.created_at).limit(1))
        rec = await s.scalar(select(StepRun).where(StepRun.step_id == "suma"))
        rec.status, rec.proof = "running", None
        await s.execute(update(StepRun).where(StepRun.step_id == "end").values(voided=True))
        run.state = {
            **run.state,
            "results": [],
            "pending": {"phase": "agent", "record": rec.id, "asked": 0},
            "proof_fix": {"suma": {"run": first.id, "prompt": f"{FIX} od nowa]"}},
        }
        run.status, run.current_step, run.finished_at = "running", "suma", None
        run.lease_until = utcnow() - timedelta(seconds=5)
        await s.commit()
    fake.prompts.clear()
    fake.reply = lambda p: GOOD
    assert await container.engine.recover() == 1
    await container.engine.wait(run_id)
    run = await _run(client, run_id)
    assert run["status"] == "succeeded" and run["result"] == "Razem 3 720,00 zł."
    assert len(fake.prompts) == 1 and FIX in fake.prompts[0] and "przerwane" in fake.prompts[0]
    assert fake.specs[-1].resume and fake.specs[-1].session_id == first.session_id
    last = [x for x in run["steps"] if x["step_id"] == "suma"][-1]
    assert last["proof"]["fix"] == "done"


async def test_cancel_during_fix_stops_the_run(client, container, tooled):
    fake = tooled(lambda p: "Razem 9 999,00 zł.")
    pid = await _one(client, proof=True)
    original = fake.run

    async def run(spec, on_event, cancel):
        if not spec.prompt.startswith(FIX):
            return await original(spec, on_event, cancel)
        while True:  # silnik zapisuje uruchomienie poprawki tuż po jego starcie
            async with container.db.sessionmaker() as s:
                row = await s.scalar(select(ProcessRun))
                last = await s.scalar(select(AgentRun).order_by(AgentRun.created_at.desc()))
            if (row.state["pending"] or {}).get("agent_run") == last.id:
                break
            await asyncio.sleep(0.02)
        r = await client.post(f"/api/process-runs/{row.id}/cancel")
        assert r.status_code == 200, r.text
        await cancel.wait()
        return RunOutcome("cancelled", None)

    fake.run = run
    run_id = await _start(client, container, pid)
    found = await _run(client, run_id)
    assert found["status"] == "cancelled" and found["result"] == ""


async def test_question_is_not_checked_and_answer_uses_earlier_tools(client, container, tooled):
    fake = tooled(
        lambda p: GOOD if "Odpowiedź człowieka" in p else "PYTANIE: Który z 4 321 klientów?"
    )
    pid = await _one(client, proof=True, ask_human=True)
    run_id = await _start(client, container, pid)
    run = await _run(client, run_id)
    assert run["status"] == "waiting_human" and len(fake.prompts) == 1
    await _complete(client, container, run["tasks"][0], run_id, text="Ten drugi")
    run = await _run(client, run_id)
    assert run["status"] == "succeeded" and run["steps"][0]["proof"]["confirmed"] == 1
    assert len(fake.prompts) == 2


async def test_approval_shows_the_mark_and_rework_does_not_confirm_old_value(
    client, container, tooled
):
    fake = tooled(lambda p: "Razem 9 999,00 zł.")
    run_id = await _start(client, container, await _one(client, proof=True, approval=True))
    task = (await _run(client, run_id))["tasks"][0]
    assert task["body"] == "Razem 9 999,00 zł.\n\nNiepotwierdzone w źródle: 9 999,00"
    await _complete(client, container, task, run_id, decision="reject", text="Sprawdź")
    run = await _run(client, run_id)
    # poprzednia wersja jest w poleceniu, ale to nie źródło
    assert "9 999,00" in fake.prompts[2]
    last = [x for x in run["steps"] if x["step_id"] == "suma"][-1]
    assert [u["text"] for u in last["proof"]["unproven"]] == ["9 999,00"]
    task = next(t for t in run["tasks"] if t["status"] == "open")
    await _complete(client, container, task, run_id, decision="approve")
    assert (await _run(client, run_id))["result"] == "Razem 9 999,00 zł."


async def test_reviewer_verdict_survives_proof_block(client, container, tooled):
    tooled(lambda p: f"{GOOD}\nWERDYKT: OK" if "drugi" in p.lower() else GOOD)
    agent = await _agent(client, "Kontroler")
    pid = await _process(
        client,
        {
            "name": "Kontrola",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("pierwszy", proof=True), _task("drugi", proof=True), _end()],
            "edges": [
                _edge(1, "pierwszy", "drugi"),
                _edge(2, "drugi", "end"),
                _edge(3, "drugi", "pierwszy", kind="rework"),
            ],
            "start": "pierwszy",
        },
    )
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "succeeded"
    assert run["steps"][1]["note"] == "OK" and "abpm-proof" not in json.dumps(run["steps"])


async def test_large_result_is_kept_whole_and_secrets_stay_masked(client, container, tooled):
    big = {"data": {**ROWS["data"], "opis": "x" * 90_000}}
    fake = tooled(lambda p: GOOD, tool=json.dumps(big))
    run = await _run(client, await _start(client, container, await _one(client, proof=True)))
    assert run["steps"][0]["proof"]["unproven"] == [] and len(fake.prompts) == 1
    async with container.db.sessionmaker() as s:
        found = list(await s.scalars(select(RunEvent).where(RunEvent.kind == "tool_result")))
    assert found[0].data["ref"] == "t1" and len(found[0].data["text"]) > 90_000
    assert "tajne-haslo-1" not in json.dumps(found[0].data)
    assert "tajne-haslo-1" not in json.dumps(run)


async def test_cut_result_gives_no_alarm(client, container, tooled):
    cut = {"data": {**ROWS["data"], "opis": "x" * 90_000}}
    fake = tooled(lambda p: "Razem 9 999,00 zł.", tool=json.dumps(cut)[:80_000] + "…(obcięto)")
    run = await _run(client, await _start(client, container, await _one(client, proof=True)))
    proof = run["steps"][0]["proof"]
    assert proof["unproven"] == [] and proof["unchecked"] == 1 and len(fake.prompts) == 1


async def test_broken_check_never_stops_the_process(client, container, tooled, monkeypatch):
    from modules import proof

    async def boom(*_a, **_k):
        raise RuntimeError("awaria")

    monkeypatch.setattr(proof, "check_run", boom)
    tooled(lambda p: "Razem 9 999,00 zł.")
    run = await _run(client, await _start(client, container, await _one(client, proof=True)))
    assert run["status"] == "succeeded" and run["steps"][0]["proof"] == {"failed": True}


async def test_step_without_the_field_works_exactly_as_before(client, container, tooled):
    """Polecenie znak w znak ze wzorca sprzed pola, wyniki narzędzi bez numerów, stan i zdarzenia bez śladów."""
    fake = tooled(lambda p: "Razem 9 999,00 zł.\n```abpm-proof\n{}\n```", tool="[t7]\ntreść")
    run_id = await _start(client, container, await _one(client, instructions="Policz"), "Wejście")
    assert fake.prompts == [
        "Proces „Zaległości”, Twój krok: „Suma”.\n\nWskazówki do tego kroku:\nPolicz\n\n"
        "Dane wejściowe procesu:\nWejście"
    ]
    assert len(fake.specs) == 1
    async with container.db.sessionmaker() as s:
        grants = list(await s.scalars(select(McpGrant)))
        events = list(await s.scalars(select(RunEvent).where(RunEvent.kind == "tool_result")))
        run = await s.get(ProcessRun, run_id)
        rec = await s.scalar(select(StepRun).where(StepRun.step_id == "suma"))
    assert grants and all(g.result_no is None for g in grants)
    assert [e.data for e in events] == [
        {"tool_use_id": "u1", "is_error": False, "text": "[t7]\ntreść"}
    ]
    assert rec.proof is None and rec.output == "Razem 9 999,00 zł.\n```abpm-proof\n{}\n```"
    assert run.state["results"] == [{"step": "suma", "title": "Suma", "text": rec.output}]
    assert "proof_fix" not in run.state


def test_prompt_without_the_field_is_identical():
    base = {
        "process": "P",
        "title": "K",
        "focus": "F",
        "input_text": "W",
        "results": [{"title": "A", "text": "x"}],
        "previous": "",
        "notes": "",
        "can_ask": True,
        "reviewer": True,
    }
    plain = protocol.step_prompt(**base)
    assert plain == protocol.step_prompt(**base, proof=False)
    assert "### A\nx" in plain and RULE not in plain
    assert protocol.step_prompt(**base, proof=True) == f"{plain}\n- {RULE}"


async def test_whole_path_on_fake_claude_cli(client, container):
    """Prawdziwy proces CLI (atrapa): numer z wyniku narzędzia, brak dowodu, poprawka przez ``--resume``."""
    container.runs.runtime = ClaudeCliRuntime([sys.executable, str(FAKE)])
    pid = await _one(client, proof=True, instructions="INVOICES")
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "succeeded", run
    assert run["result"] == "Faktury na 1 240,50 zł i 2 479,50 zł, razem 3 720,00 zł."
    assert run["steps"][0]["proof"]["fix"] == "done"
    assert run["steps"][0]["proof"]["confirmed"] == 3
    async with container.db.sessionmaker() as s:
        runs = list(await s.scalars(select(AgentRun).order_by(AgentRun.created_at)))
        found = await s.scalar(select(RunEvent).where(RunEvent.kind == "tool_result"))
    assert [r.resumed for r in runs] == [False, True] and runs[0].session_id == runs[1].session_id
    assert found.data["ref"] == "t1" and json.loads(found.data["text"])["data"]["items"]


async def test_fix_has_no_writing_tools(client, container, tooled):
    """Pierwsza tura mogła wysłać mail, a poprawka dotyczy tylko tekstu, więc nie może wysłać go drugi raz."""
    fake = tooled(lambda p: GOOD if p.startswith(FIX) else "Razem 3 720,00 zł.")
    skill = await client.post(
        "/api/skills",
        json={
            "name": "Poczta",
            "builtin_tools": ["mail", "files_write", "library"],
        },
    )
    assert skill.status_code in (200, 201), skill.text
    agent = await client.post(
        "/api/agents",
        json={"name": "Listonosz", "role": "Listonosz", "skills": [skill.json()["id"]]},
    )
    assert agent.status_code in (200, 201), agent.text
    pid = await _process(
        client,
        {
            "name": "Mail",
            "pools": [{"id": "a", "agent_id": agent.json()["id"]}],
            "steps": [_task("suma", proof=True), _end()],
            "edges": [_edge(1, "suma", "end")],
            "start": "suma",
        },
    )
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "succeeded", run
    first, fix = (" ".join(spec.allowed_tools) for spec in fake.specs)
    assert "send_email" in first and "Write" in first and "library_save" in first
    assert not any(name in fix for name in ("send_email", "Write", "library_save"))
    assert "library_read" in fix
