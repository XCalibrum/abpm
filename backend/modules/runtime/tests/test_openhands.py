# SPDX-License-Identifier: LicenseRef-ABPM
"""Agent ``openai-compatible`` przez OpenHands: atrapa procesu roboczego (prawdziwe procesy)."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest
from sqlalchemy import select

from modules import settings
from modules.audit import AuditLog
from modules.mcp_gateway import verify
from modules.runtime.cli import RunOutcome, RunSpec
from modules.runtime.openhands import (
    OpenHandsParser,
    OpenHandsRuntime,
    api_key_and_headers,
    sdk_tools,
)
from modules.settings import CliStatus

FAKE = Path(__file__).with_name("fake_openhands.py")
READY = CliStatus(installed=True, path=sys.executable, version="1.64.1", logged_in=True)


@pytest.fixture
async def openhands(client, container, monkeypatch):
    async def detect(configured: str = "") -> CliStatus:
        return READY

    monkeypatch.setattr(settings, "detect_openhands", detect)
    monkeypatch.setattr(settings, "OPENHANDS_WORKER", FAKE)
    for key, value in (
        ("runtime.openai_base_url", "http://127.0.0.1:11434/v1"),
        ("runtime.openai_default_model", "qwen3"),
    ):
        r = await client.put(f"/api/settings/{key}", json={"value": value})
        assert r.status_code == 200, r.text
    return container.runs


async def _agent(client, **extra) -> str:
    skill = await client.post(
        "/api/skills", json={"name": "Pliki i polecenia", "builtin_tools": ["files_read", "shell"]}
    )
    assert skill.status_code == 201, skill.text
    body = {
        "name": "Lokalny",
        "runtime": "openai-compatible",
        "skills": [skill.json()["id"]],
        **extra,
    }
    r = await client.post("/api/agents", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _start(client, agent_id, prompt="Zrób to") -> str:
    r = await client.post("/api/runs", json={"agent_id": agent_id, "prompt": prompt})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _get(client, run_id) -> dict:
    return (await client.get(f"/api/runs/{run_id}")).json()


def _call(container, run) -> dict:
    workdir = Path(container.settings.data_dir) / "runs" / run["id"]
    return json.loads((workdir / ".fake_call.json").read_text(encoding="utf-8"))


async def test_run_goes_through_openhands_worker(client, container, openhands):
    agent = await _agent(client)
    run_id = await _start(client, agent)
    await openhands.wait(run_id)
    run = await _get(client, run_id)
    assert run["status"] == "succeeded", run
    assert run["runtime"] == "openai-compatible" and run["runtime_version"] == "OpenHands 1.64.1"
    assert run["model"] == "qwen3" and run["cost_usd"] is None and run["num_turns"] == 2
    assert [e["kind"] for e in run["events"]] == [
        "session",
        "tool_use",
        "tool_result",
        "text",
        "result",
    ]
    call = _call(container, run)
    job = call["job"]
    assert call["prompt"] == "Zrób to" and call["job_outside_workdir"] is True
    assert job["base_url"] == "http://127.0.0.1:11434/v1" and job["model"] == "qwen3"
    assert job["tools"] == ["file_editor", "glob", "grep", "terminal"] and job["writable"] is False
    assert "Jesteś agentem „Lokalny”" in job["system_prompt"]
    assert job["sessions_dir"].endswith(str(Path("sessions") / "openhands"))
    server = job["mcp_servers"]["abpm"]
    assert server["url"].endswith("/api/mcp")
    token = server["headers"]["Authorization"].removeprefix("Bearer ")
    assert "mcp__abpm__memory_search" in job["allowed_tools"]
    async with container.db.sessionmaker() as s:
        assert await verify(s, token) is None  # przepustka unieważniona
        actions = list(await s.scalars(select(AuditLog.action).where(AuditLog.run_id == run_id)))
    assert "run.tool_call" in actions and "agent.run" in actions
    assert not list((Path(container.settings.data_dir) / "run-secrets").glob("*.json"))


async def test_worker_failure_is_reported(client, container, openhands):
    agent = await _agent(client)
    run_id = await _start(client, agent, "FAIL proszę")
    await openhands.wait(run_id)
    run = await _get(client, run_id)
    assert run["status"] == "failed"
    assert "Brak połączenia" in run["error"]


async def test_not_ready_gives_install_hint(client, container, openhands, monkeypatch):
    async def missing(configured: str = "") -> CliStatus:
        return CliStatus(installed=False, problem="Zainstaluj OpenHands na serwerze XBPM.")

    monkeypatch.setattr(settings, "detect_openhands", missing)
    agent = await _agent(client)
    run_id = await _start(client, agent)
    await openhands.wait(run_id)
    run = await _get(client, run_id)
    assert run["status"] == "failed"
    assert "Zainstaluj OpenHands" in run["error"]


async def test_cancel_kills_worker(client, container, openhands):
    agent = await _agent(client)
    run_id = await _start(client, agent, "SLEEP")
    for _ in range(100):
        run = await _get(client, run_id)
        if run["events"]:
            break
        await asyncio.sleep(0.1)
    r = await client.post(f"/api/runs/{run_id}/cancel")
    assert r.status_code in (200, 202, 204), r.text
    await openhands.wait(run_id)
    run = await _get(client, run_id)
    assert run["status"] == "cancelled"
    assert not list((Path(container.settings.data_dir) / "run-secrets").glob("*.json"))


async def test_resume_reuses_conversation(tmp_path):
    rt = OpenHandsRuntime(
        sys.executable,
        FAKE,
        base_url="http://x/v1",
        headers={"Authorization": "Bearer sk-1", "X-Org": "o"},
        secrets_dir=tmp_path / "secrets",
        sessions_dir=tmp_path / "sessions",
    )
    events = []

    async def sink(event):
        events.append(event)

    first = RunSpec(prompt="pierwsza", workdir=tmp_path / "w", session_id="s1", model="m")
    second = RunSpec(
        prompt="druga", workdir=tmp_path / "w", session_id="s1", model="m", resume=True
    )
    assert (await rt.run(first, sink, asyncio.Event())).status == "succeeded"
    job = json.loads((tmp_path / "w" / ".fake_call.json").read_text(encoding="utf-8"))["job"]
    assert job["api_key"] == "sk-1" and job["extra_headers"] == {"X-Org": "o"}
    outcome = await rt.run(second, sink, asyncio.Event())
    assert outcome.result is not None and "pierwsza" in outcome.result["result"]
    assert not list((tmp_path / "secrets").glob("*.json"))


def test_parser_keeps_only_known_kinds():
    parser = OpenHandsParser()
    assert parser.feed("log SDK") == []
    assert parser.feed('{"kind": "state", "data": {}}') == []
    [event] = parser.feed('{"kind": "text", "data": {"text": "a"}}')
    assert event.kind == "text" and event.data == {"text": "a"}


def test_tool_groups_and_credentials_map():
    assert sdk_tools(["Read", "Glob", "Grep", "Write", "Edit", "Bash", "WebFetch"]) == [
        "file_editor",
        "glob",
        "grep",
        "terminal",
    ]
    assert api_key_and_headers({"api-key": "k"}) == ("", {"api-key": "k"})


class _PlainRuntime:
    name = "openai-compatible"

    def __init__(self) -> None:
        self.specs: list = []

    async def run(self, spec, on_event, cancel):
        self.specs.append(spec)
        return RunOutcome("succeeded", None)


async def test_agent_without_tools_uses_plain_chat(client, container, openhands, monkeypatch):
    plain = _PlainRuntime()

    async def api_runtime(_s):
        return plain

    monkeypatch.setattr(container.runs, "_api_runtime", api_runtime)
    agent = (
        await client.post(
            "/api/agents",
            json={"name": "Tłumacz", "runtime": "openai-compatible", "memory_mode": "forget"},
        )
    ).json()["id"]
    run_id = await _start(client, agent)
    await openhands.wait(run_id)
    run = await _get(client, run_id)
    assert run["runtime_version"] == "API zgodne z OpenAI", run
    assert len(plain.specs) == 1 and not plain.specs[0].builtin_tools
    # agent z narzędziami nadal idzie przez OpenHands
    run_id = await _start(client, await _agent(client))
    await openhands.wait(run_id)
    assert (await _get(client, run_id))["runtime_version"] == "OpenHands 1.64.1"
    assert len(plain.specs) == 1
