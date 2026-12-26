# SPDX-License-Identifier: LicenseRef-ABPM
"""Doczytywanie skróconych treści (``step_read``, ``task_read``): pełny tekst, tylko swój, przez bramkę MCP."""

from __future__ import annotations

import itertools
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlalchemy import func, select

from modules.chat.tests.test_task_assistant import Recorder, _call, _manual_task, _say
from modules.engine import protocol
from modules.engine.models import ExcerptText, StepExcerpt
from modules.engine.tests.test_engine import (
    _agent,
    _edge,
    _end,
    _process,
    _run,
    _start,
    _task,
)
from modules.runtime import AgentRun, ClaudeCliRuntime, RunOutcome, RunSpec, RuntimeEvent

LONG = "".join(f"wiersz {i:05d}\n" for i in range(2500)).strip()  # ok. 32 000 znaków
FAKE = Path(__file__).parents[2] / "runtime" / "tests" / "fake_claude.py"
READ = "mcp__abpm__step_read"


class Reading:
    """Wykonawca, który w trakcie przebiegu woła bramkę MCP tak jak CLI: token z pliku ``--mcp-config``."""

    name = "scripted"

    def __init__(self, client, reply: Callable[[str], str]) -> None:
        self.client, self.reply = client, reply
        self.specs: list[RunSpec] = []
        self.listed: list[list[str]] = []
        #: co przeczytał każdy przebieg: część → pełny tekst
        self.read: list[dict[str, str]] = []
        self.foreign: list[str] = []

    async def run(self, spec: RunSpec, on_event, cancel) -> RunOutcome:  # type: ignore[no-untyped-def]
        if spec.prompt.startswith("Napisz po polsku jedno krótkie zdanie"):
            return RunOutcome("succeeded", 0, result={"result": "Streszczenie"})
        self.specs.append(spec)
        await on_event(RuntimeEvent("session", {"session_id": spec.session_id}))
        names, read = [], {}
        if spec.mcp_config_file is not None and READ in spec.allowed_tools:
            config = json.loads(spec.mcp_config_file.read_text(encoding="utf-8"))
            headers = config["mcpServers"]["abpm"]["headers"]
            names = [t["name"] for t in (await self._rpc(headers, "tools/list"))["tools"]]
            listing = await self._tool(headers, {})
            for line in listing.splitlines()[1:]:
                part = line.split('part="', 1)[1].split('"', 1)[0]
                read[part] = await self._whole(headers, part)
            self.foreign.append(await self._tool(headers, {"part": "wynik:cudzy"}))
            await on_event(RuntimeEvent("tool_use", {"id": "t1", "name": READ, "input": {}}))
            await on_event(RuntimeEvent("tool_result", {"tool_use_id": "t1", "text": listing}))
        self.listed.append(names)
        self.read.append(read)
        text = self.reply(spec.prompt)
        if text == "FAIL":
            return RunOutcome("failed", 1, result={"result": text})
        return RunOutcome("succeeded", 0, result={"result": text})

    async def _rpc(self, headers: dict[str, str], method: str, **params: Any) -> Any:
        r = await self.client.post(
            "/api/mcp",
            headers=headers,
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        )
        assert r.status_code == 200, r.text
        return r.json()["result"]

    async def _tool(self, headers: dict[str, str], args: dict[str, Any]) -> str:
        result = await self._rpc(headers, "tools/call", name="step_read", arguments=args)
        assert not result["isError"]
        return result["content"][0]["text"]

    async def _whole(self, headers: dict[str, str], part: str) -> str:
        out, offset = "", 0
        while True:
            head, chunk = (await self._tool(headers, {"part": part, "offset": offset})).split(
                "\n\n", 1
            )
            out += chunk
            if "Następna porcja: offset=" not in head:
                return out
            offset = int(head.rsplit("offset=", 1)[1].rstrip("."))


def _linear(agent: str, *steps: dict) -> dict:
    ids = [s["id"] for s in steps] + ["end"]
    return {
        "name": "Duży",
        "pools": [{"id": "a", "agent_id": agent}],
        "steps": [*steps, _end()],
        "edges": [_edge(i, a, b) for i, (a, b) in enumerate(itertools.pairwise(ids), 1)],
        "start": ids[0],
    }


async def _count(container, model) -> int:
    async with container.db.sessionmaker() as s:
        return int(await s.scalar(select(func.count()).select_from(model)) or 0)


def _fake_call(data_dir: str, run_id: str) -> dict[str, Any]:
    workdir = next((Path(data_dir).resolve() / "runs").glob(f"{run_id}-*"))
    return json.loads((workdir / ".fake_call.json").read_text(encoding="utf-8"))


async def test_next_agent_reads_the_whole_clipped_result(client, container):
    fake = Reading(client, lambda p: LONG if "Twój krok: „Analiza”" in p else "Gotowe")
    container.runs.runtime = fake
    agent = await _agent(client, "Analityk")
    pid = await _process(client, _linear(agent, _task("analiza"), _task("raport"), _task("koniec")))
    run_id = await _start(client, container, pid, "Temat: budżet")
    assert (await _run(client, run_id))["status"] == "succeeded"

    first, second, _ = fake.specs
    assert READ not in first.allowed_tools and "skrócone" not in first.prompt
    assert f'part="wynik:analiza", offset={protocol.RESULT_LIMIT}' in second.prompt
    assert protocol.READ_RULE in second.prompt
    assert "wiersz 02499" not in second.prompt
    assert "step_read" in fake.listed[1]
    assert fake.read[1] == {"wynik:analiza": LONG} == fake.read[2]
    assert fake.foreign[0].startswith("Części do czytania:")
    # ten sam tekst dla dwóch kroków jest zapisany raz
    assert await _count(container, ExcerptText) == 1
    assert await _count(container, StepExcerpt) == 2

    async with container.db.sessionmaker() as s:
        labels = set(await s.scalars(select(AgentRun.taint).where(AgentRun.context_ref == run_id)))
    assert labels == {"trusted"}  # doczytanie nie zmienia pochodzenia
    async with container.db.sessionmaker() as s:
        run = await container.engine.get(s, run_id)
        assert not run.state.get("tools")  # step_read to nie odpowiedź usługi

    r = await client.post("/api/process-runs/delete", json={"ids": [run_id]})
    assert r.status_code == 200, r.text
    assert await _count(container, StepExcerpt) == 0 == await _count(container, ExcerptText)


async def test_input_previous_version_and_notes_are_readable_in_rework(client, container):
    note = "uwaga " * 1500
    answers = iter(
        [LONG, f"Recenzja\nWERDYKT: ODRZUCONE\n{note}", LONG + "\nv2", "Ok\nWERDYKT: OK"]
    )
    fake = Reading(client, lambda p: next(answers))
    container.runs.runtime = fake
    agent = await _agent(client, "Autor")
    spec = _linear(agent, _task("szkic"), _task("ocena"))
    spec["edges"].append(_edge(9, "ocena", "szkic", kind="rework"))
    pid = await _process(client, spec)
    text = "dane " * 2000
    run_id = await _start(client, container, pid, text)
    assert (await _run(client, run_id))["status"] == "succeeded"

    again, review = fake.read[2], fake.read[3]
    assert again["dane"].strip() == text.strip()
    assert again["poprzednia"] == LONG and again["uwagi"].endswith(note.strip())
    assert set(again) == {"dane", "poprzednia", "uwagi"}  # własny wynik to „poprzednia”
    assert review["wynik:szkic"] == LONG + "\nv2"  # świeża wersja, nie ta z pierwszego obiegu


async def test_resumed_session_keeps_the_reader(client, container):
    calls = {"n": 0}

    def reply(p: str) -> str:
        calls["n"] += 1
        return "FAIL" if calls["n"] == 1 else "Gotowe"

    fake = Reading(client, reply)
    container.runs.runtime = fake
    agent = await _agent(client, "Agent A")
    pid = await _process(client, _linear(agent, _task("praca")))
    run_id = await _start(client, container, pid, LONG)
    assert (await _run(client, run_id))["status"] == "failed"
    assert (await client.post(f"/api/process-runs/{run_id}/resume")).status_code == 200
    await container.engine.wait(run_id)
    assert fake.specs[1].resume and "skrócone" not in fake.specs[1].prompt
    assert fake.read[1] == {"dane": LONG}


async def test_gate_agent_can_read_what_it_decides_on(client, container):
    fake = Reading(client, lambda p: "1" if "Rozstrzygasz" in p else LONG)
    container.runs.runtime = fake
    agent = await _agent(client, "Sędzia")
    spec = {
        "name": "Bramka",
        "pools": [{"id": "a", "agent_id": agent}],
        "steps": [
            _task("analiza"),
            {"id": "g", "pool": "a", "kind": "gate", "title": "Którędy", "instructions": "Ok?"},
            _end(),
        ],
        "edges": [
            _edge(1, "analiza", "g"),
            _edge(2, "g", "end", condition="tak"),
            _edge(3, "g", "analiza"),
        ],
        "start": "analiza",
    }
    pid = await _process(client, spec)
    run_id = await _start(client, container, pid)
    assert (await _run(client, run_id))["status"] == "succeeded"
    assert fake.read[1] == {"wynik:analiza": LONG}


async def test_api_agent_without_tools_keeps_the_plain_cut(client, container):
    fake = Reading(client, lambda p: LONG if "Twój krok: „Analiza”" in p else "Gotowe")
    container.runs.runtime = fake
    r = await client.post(
        "/api/agents",
        json={
            "name": "Tłumacz",
            "runtime": "openai-compatible",
            "model": "maly",
            "memory_mode": "forget",
        },
    )
    assert r.status_code == 201, r.text
    async with container.db.sessionmaker() as s:
        can = await container.runs.can_use_tools(s, r.json()["id"])
    assert not can
    pid = await _process(client, _linear(r.json()["id"], _task("analiza"), _task("raport")))
    await _start(client, container, pid)
    assert fake.specs[1].prompt.count("\n…(skrócone)") == 1
    assert "step_read" not in fake.specs[1].prompt


async def test_task_assistant_reads_the_whole_context(client, container):
    runtime = Recorder()
    container.runs.runtime = runtime
    _, task = await _manual_task(client, container)
    conv = (await client.post(f"/api/tasks/{task['id']}/conversation")).json()
    await _say(client, container, conv["id"], "Pomóż")
    assert "mcp__abpm__task_read" not in runtime.specs[-1].allowed_tools  # krótki kontekst

    spec_id = (await client.get("/api/processes")).json()["items"][0]["id"]
    secret = LONG + "\nAuthorization: Bearer abcdefgh12345678"
    r = await client.post("/api/process-runs", json={"process_id": spec_id, "input": secret})
    await container.engine.wait(r.json()["id"])
    tasks = (await client.get("/api/tasks")).json()["items"]
    long_task = next(t for t in tasks if t["id"] != task["id"])
    conv = (await client.post(f"/api/tasks/{long_task['id']}/conversation")).json()
    run = await _say(client, container, conv["id"], "Pomóż")
    assert "mcp__abpm__task_read" in runtime.specs[-1].allowed_tools
    state = await _call(container, run, "task_get", {})
    assert 'task_read`: part="dane"' in state["process_context"]
    first = await _call(container, run, "task_read", {"part": "dane"})
    last = await _call(container, run, "task_read", {"part": "dane", "offset": 24_000})
    assert "wiersz 00000" in first and "wiersz 02499" in last
    assert "abcdefgh12345678" not in last  # ta sama maska co w ``task_get``


async def test_claude_cli_gets_the_tool_in_its_config(client, container, settings):
    container.runs.runtime = ClaudeCliRuntime([sys.executable, str(FAKE)])
    agent = await _agent(client, "Analityk")
    pid = await _process(client, _linear(agent, _task("raport")))
    run_id = await _start(client, container, pid, LONG)
    call = _fake_call(settings.data_dir, run_id)
    assert 'part="dane"' in call["prompt"]
    assert READ in " ".join(call["argv"])
    assert "abpm" in call["mcp"]["mcpServers"]


def test_fork_question_offers_reading_of_clipped_results():
    reader = protocol.Excerpts()
    prompt = protocol.fork_prompt(
        process="P",
        question="",
        results=[{"step_id": "a", "title": "Analiza", "text": "x" * (protocol.RESULT_LIMIT + 1)}],
        options=["tak"],
        reader=reader,
    )
    assert reader.parts and protocol.READ_RULE in prompt
