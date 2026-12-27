# SPDX-License-Identifier: LicenseRef-ABPM
"""Rozwidlenie agenta (``fork_self``): kopie działają równolegle, znają sesję rodzica i nie dublują jego śladów."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from sqlalchemy import select

from app.core.errors import DomainError
from modules import mcp_gateway
from modules.runtime import AgentRun, RunOutcome, RunSpec, delegation
from modules.runtime.cli import build_argv
from modules.runtime.tests.test_delegation import _agent, _run
from modules.settings import FORK_ENABLED, MAX_DELEGATIONS, MAX_PARALLEL_RUNS


class Forking:
    """``FORK a;b;c`` woła ``fork_self``. Kopia odpowiada swoją częścią. Część ``PADA`` kończy błędem, ``ROZDWÓJ``
    próbuje rozdwoić się jeszcze raz, a ``CZEKAJ`` trwa do przerwania."""

    name = "scripted"

    def __init__(self, container: Any) -> None:
        self.container = container
        self.specs: list[tuple[str, RunSpec]] = []
        self.active = self.peak = 0
        #: tyle kopii czeka na siebie, więc równoległość nie zależy od szybkości maszyny i bazy
        self.together = 1

    async def _fork(self, run_id: str, tasks: list[str]) -> str:
        tool = delegation.builtins(self.container.runs)[delegation.FORK]
        grant = mcp_gateway.Grant("g", run_id, None, None, frozenset(), frozenset())
        try:
            return await tool.handler(grant, {"tasks": tasks})
        except DomainError as exc:
            return f"BŁĄD: {exc.message}"

    async def run(self, spec: RunSpec, on_event: Any, cancel: asyncio.Event) -> RunOutcome:
        async with self.container.db.sessionmaker() as s:
            run = await s.scalar(select(AgentRun).where(AgentRun.session_id == spec.session_id))
            assert run is not None
            run_id = run.id
        self.specs.append((run_id, spec))
        spec.workdir.mkdir(parents=True, exist_ok=True)  # prawdziwy wykonawca robi to sam
        if spec.prompt.startswith("FORK "):
            text = await self._fork(run_id, spec.prompt.removeprefix("FORK ").split(";"))
        else:
            part = spec.prompt.split("Twoja część: ")[-1]
            self.active += 1
            self.peak = max(self.peak, self.active)
            try:
                if part.startswith("CZEKAJ"):
                    await cancel.wait()
                    return RunOutcome(status="cancelled", exit_code=-1)
                while self.peak < self.together:
                    await asyncio.sleep(0.01)
                await asyncio.sleep(0.05)
                if part.startswith("PADA"):
                    return RunOutcome(status="failed", exit_code=1, result={"result": "Awaria"})
                if part.startswith("PLIK"):
                    (spec.workdir / "kopia.txt").write_text("x", encoding="utf-8")
                if part.startswith("ROZDWÓJ"):
                    text = await self._fork(run_id, ["jeszcze"])
                else:
                    text = f"zrobione: {part}"
            finally:
                self.active -= 1
        return RunOutcome(
            status="succeeded",
            exit_code=0,
            result={"result": text, "cost_usd": 0.01, "num_turns": 1},
        )


async def _setup(client, container, *, enabled: bool = True, parallel: int = 5) -> Forking:
    rt = Forking(container)
    container.runs.runtime = rt
    for key, value in ((FORK_ENABLED, enabled), (MAX_PARALLEL_RUNS, parallel)):
        r = await client.put(f"/api/settings/{key}", json={"value": value})
        assert r.status_code == 200, r.text
    return rt


def test_argv_forks_parent_session(tmp_path: Path):
    spec = RunSpec(prompt="x", workdir=tmp_path, session_id="kopia", fork_from="rodzic")
    argv = build_argv(["claude"], spec)
    assert argv[-5:] == ["--resume", "rodzic", "--fork-session", "--session-id", "kopia"]


async def test_copies_run_together_and_return_results_in_order(client, container):
    rt = await _setup(client, container)
    rt.together = 3
    agent = await _agent(client, "Analityk")
    run = await asyncio.wait_for(_run(client, rt, agent, "FORK a;PLIK b;c"), timeout=30)
    assert run["status"] == "succeeded", run
    text = run["result_text"]
    assert text.index("zrobione: a") < text.index("zrobione: PLIK b") < text.index("zrobione: c")
    assert rt.peak == 3
    parent_spec = rt.specs[0][1]
    for _, spec in rt.specs[1:]:
        assert (
            spec.fork_from == parent_spec.session_id and spec.session_id != parent_spec.session_id
        )
        assert spec.workdir == parent_spec.workdir
        assert spec.system_prompt == parent_spec.system_prompt
        assert spec.allowed_tools == parent_spec.allowed_tools
    assert "mcp__abpm__fork_self" in parent_spec.allowed_tools
    assert run["sub_agents"]["runs"] == 3
    # plik kopii należy do rodzica i nie powtarza się przy kopiach
    mine = (await client.get(f"/api/runs/{run['id']}/artifacts")).json()["items"]
    assert [a["name"] for a in mine] == ["kopia.txt"]
    children = (await client.get(f"/api/runs/{run['id']}/delegations")).json()["items"]
    assert len(children) == 3 and all(c["fork"] for c in children)
    for child in children:
        assert (await client.get(f"/api/runs/{child['id']}/artifacts")).json()["items"] == []


async def test_more_parts_than_free_slots_start_in_waves(client, container):
    rt = await _setup(client, container, parallel=2)
    rt.together = 2
    agent = await _agent(client, "Analityk")
    run = await asyncio.wait_for(_run(client, rt, agent, "FORK a;b;c;d;e"), timeout=30)
    assert rt.peak == 2
    assert all(f"zrobione: {part}" in run["result_text"] for part in "abcde")


async def test_failed_part_is_named_and_copy_cannot_fork(client, container):
    rt = await _setup(client, container)
    agent = await _agent(client, "Analityk")
    run = await asyncio.wait_for(_run(client, rt, agent, "FORK PADA;ROZDWÓJ"), timeout=30)
    assert "BŁĄD (failed)" in run["result_text"]
    assert "Jesteś już kopią" in run["result_text"]


async def test_disabled_by_default_and_limited(client, container):
    rt = await _setup(client, container, enabled=False)
    agent = await _agent(client, "Analityk")
    run = await _run(client, rt, agent, "FORK a")
    assert "wyłączona" in run["result_text"]
    assert "mcp__abpm__fork_self" not in rt.specs[0][1].allowed_tools
    await client.put(f"/api/settings/{FORK_ENABLED}", json={"value": True})
    await client.put(f"/api/settings/{MAX_DELEGATIONS}", json={"value": 2})
    run = await _run(client, rt, agent, "FORK a;b;c")
    assert "Limit zleceń" in run["result_text"] and run["sub_agents"]["runs"] == 0


async def test_cancel_stops_copies_and_starts_no_more(client, container):
    rt = await _setup(client, container, parallel=2)
    agent = await _agent(client, "Analityk")
    r = await client.post("/api/runs", json={"agent_id": agent, "prompt": "FORK CZEKAJ;CZEKAJ;c"})
    run_id = r.json()["id"]
    for _ in range(200):
        if rt.active == 2:
            break
        await asyncio.sleep(0.02)
    assert rt.active == 2
    assert (await client.post(f"/api/runs/{run_id}/cancel")).status_code < 300
    await asyncio.wait_for(container.runs.wait(run_id), timeout=20)
    assert len(rt.specs) == 3  # rodzic i dwie kopie, trzecia nie ruszyła
    children = (await client.get(f"/api/runs/{run_id}/delegations")).json()["items"]
    assert [c["status"] for c in children] == ["cancelled", "cancelled"]
