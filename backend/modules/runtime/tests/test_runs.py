# SPDX-License-Identifier: LicenseRef-ABPM
"""Uruchomienia przez API na atrapie Claude CLI (prawdziwe procesy, nagrany strumień)."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest
from sqlalchemy import select

from modules import mcp_gateway
from modules.audit import AuditLog
from modules.mcp_gateway import external, verify
from modules.runtime import AgentRun, ClaudeCliRuntime, RunSpec
from modules.settings import MAX_PARALLEL_RUNS
from modules.settings.registry import CLAUDE_CLI_PATH

FAKE = Path(__file__).with_name("fake_claude.py")
SPEC = {
    "openapi": "3.0.0",
    "info": {"title": "Demo"},
    "servers": [{"url": "https://httpbin.org"}],
    "paths": {"/uuid": {"get": {"operationId": "getUuid"}}},
}


@pytest.fixture
def fake_cli(container):
    container.runs.runtime = ClaudeCliRuntime([sys.executable, str(FAKE)])
    return container.runs


async def _agent(client, **extra) -> str:
    svc = (await client.post("/api/services", json={"source": {"text": json.dumps(SPEC)}})).json()
    # agent ma tylko skille: narzędzie usługi dostaje przez skill
    skill = await client.post(
        "/api/skills",
        json={
            "name": "Narzędzia testera",
            "tools": [{"service_id": svc["id"], "operation": "get_uuid"}],
            "builtin_tools": ["files_read"],
        },
    )
    assert skill.status_code == 201, skill.text
    body = {
        "name": "Tester",
        "role": "Tester",
        "skills": [skill.json()["id"]],
        **extra,
    }
    r = await client.post("/api/agents", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _run(client, runs, agent_id, prompt="Zrób to") -> dict:
    r = await client.post("/api/runs", json={"agent_id": agent_id, "prompt": prompt})
    assert r.status_code == 201, r.text
    await runs.wait(r.json()["id"])
    return (await client.get(f"/api/runs/{r.json()['id']}")).json()


def _call(container, run) -> dict:
    workdir = Path(container.settings.data_dir) / "runs" / run["id"]
    return json.loads((workdir / ".fake_call.json").read_text(encoding="utf-8"))


async def test_run_succeeds_with_isolated_cli_and_mcp_grant(client, container, fake_cli):
    agent = await _agent(client)
    run = await _run(client, fake_cli, agent)
    assert run["status"] == "succeeded", run
    assert run["result_text"].startswith("Otrzymany UUID") and run["cost_usd"] > 0
    assert run["model"] == "sonnet" and run["agent_version"] == 1 and run["runtime"] == "claude-cli"
    assert [e["kind"] for e in run["events"]] == [
        "session",
        "tool_use",
        "tool_result",
        "text",
        "result",
    ]

    call = _call(container, run)
    argv = call["argv"]
    assert call["prompt"] == "Zrób to" and call["mcp_config_outside_workdir"] is True
    assert Path(argv[argv.index("--mcp-config") + 1]).is_absolute()
    assert argv[argv.index("--allowedTools") + 1] == (
        "Read,Glob,Grep,mcp__abpm__demo__get_uuid,mcp__abpm__memory_search,mcp__abpm__memory_save,mcp__abpm__agent_runs_search"
    )
    assert "Jesteś agentem „Tester”" in call["system_prompt"]
    assert "--append-system-prompt" not in argv  # prompt systemowy z pliku, nie w wierszu poleceń
    # sekrety serwera nie trafiają do CLI, pliki z przepustką i promptem znikają po starcie
    assert not [k for k in call["env"] if k.upper().startswith("ABPM_")]
    assert "CLAUDE_CODE_SUBPROCESS_ENV_SCRUB" in call["env"]
    assert not list((Path(container.settings.data_dir) / "run-secrets").glob(f"{run['id']}*"))
    server = call["mcp"]["mcpServers"]["abpm"]
    assert server["url"].endswith("/api/mcp")
    token = server["headers"]["Authorization"].removeprefix("Bearer ")
    async with container.db.sessionmaker() as s:
        assert await verify(s, token) is None  # przepustka unieważniona po uruchomieniu
        actions = list(await s.scalars(select(AuditLog.action).where(AuditLog.run_id == run["id"])))
    assert "run.tool_call" in actions and "agent.run" in actions
    assert not list(
        (Path(container.settings.data_dir) / "run-secrets").glob("*.json")
    )  # plik MCP usunięty


def test_paths_are_absolute_even_with_relative_data_dir(container):
    from app.core.config import Settings
    from modules.runtime import RunManager

    manager = RunManager(
        container.db.sessionmaker, Settings(env="test", data_dir="./var"), container.services
    )
    assert manager.runs_dir.is_absolute() and manager.data_dir.is_absolute()


async def test_agent_without_tools_gets_no_mcp_server(client, container, fake_cli):
    agent = (
        await client.post("/api/agents", json={"name": "Pusty", "memory_mode": "forget"})
    ).json()["id"]
    run = await _run(client, fake_cli, agent)
    call = _call(container, run)
    assert call["mcp"] is None and "--allowedTools" not in call["argv"]
    assert call["argv"][call["argv"].index("--tools") + 1] == ""


async def test_skill_mcp_server_is_available_during_run(client, container, fake_cli, monkeypatch):
    # atrapa CLI nie odpowiada jak serwer MCP: nie czekamy pełnego limitu odkrywania narzędzi
    monkeypatch.setattr(external.discover_stdio, "__defaults__", (2.0,))
    server = await client.post(
        "/api/mcp/servers",
        json={
            "name": "Browser",
            "transport": "stdio",
            "command": sys.executable,
            "args": [str(FAKE)],
        },
    )
    assert server.status_code == 201, server.text
    skill = await client.post(
        "/api/skills", json={"name": "Browsing", "mcp_servers": [server.json()["id"]]}
    )
    assert skill.status_code == 201, skill.text
    agent = await _agent(client, skills=[skill.json()["id"]])

    run = await _run(client, fake_cli, agent)
    call = _call(container, run)

    assert call["mcp"]["mcpServers"]["browser"]["command"] == sys.executable
    allowed = call["argv"][call["argv"].index("--allowedTools") + 1]
    assert "mcp__browser" in allowed


async def test_external_mcp_config_is_ready_before_grant_locks_database(
    client, container, fake_cli, monkeypatch
):
    """Poświadczenie serwera MCP zapisuje audyt we własnej sesji. Po ``issue`` (flush) SQLite czekałby 30 s i padł."""
    from modules import mcp_gateway

    monkeypatch.setattr(external.discover_stdio, "__defaults__", (2.0,))
    server = await client.post(
        "/api/mcp/servers",
        json={"name": "Git", "transport": "stdio", "command": sys.executable, "args": [str(FAKE)]},
    )
    skill = await client.post(
        "/api/skills", json={"name": "Repo", "mcp_servers": [server.json()["id"]]}
    )
    agent = await _agent(client, skills=[skill.json()["id"]])
    order: list[str] = []
    for name in ("client_config", "issue"):
        original = getattr(mcp_gateway, name)

        def wrap(*args, _name=name, _original=original, **kwargs):
            order.append(_name)
            return _original(*args, **kwargs)

        monkeypatch.setattr(mcp_gateway, name, wrap)

    run = await _run(client, fake_cli, agent)

    assert run["status"] == "succeeded"
    assert order == ["client_config", "issue"]


async def test_failed_run_has_human_error_without_secrets(client, fake_cli):
    agent = await _agent(client)
    run = await _run(client, fake_cli, agent, "FAIL proszę")
    assert run["status"] == "failed"
    assert "Brak dostępu do API" in run["error"] and "sk-tajne" not in run["error"]


async def test_cancel_kills_process_quickly(client, fake_cli):
    agent = await _agent(client)
    r = await client.post("/api/runs", json={"agent_id": agent, "prompt": "SLEEP długo"})
    run_id = r.json()["id"]
    for _ in range(100):
        if (await client.get(f"/api/runs/{run_id}")).json()["status"] == "running":
            break
        await asyncio.sleep(0.05)
    assert (await client.post(f"/api/runs/{run_id}/cancel")).status_code == 202
    await asyncio.wait_for(fake_cli.wait(run_id), timeout=15)
    run = (await client.get(f"/api/runs/{run_id}")).json()
    assert run["status"] == "cancelled" and run["error"] == "Przerwano na prośbę użytkownika."
    assert (await client.post(f"/api/runs/{run_id}/cancel")).status_code == 409


async def test_parallel_limit_queues_runs(client, fake_cli):
    assert (
        await client.put(f"/api/settings/{MAX_PARALLEL_RUNS}", json={"value": 1})
    ).status_code == 200
    agent = await _agent(client)
    first = (await client.post("/api/runs", json={"agent_id": agent, "prompt": "SLEEP"})).json()[
        "id"
    ]
    second = (await client.post("/api/runs", json={"agent_id": agent, "prompt": "SLEEP"})).json()[
        "id"
    ]
    await asyncio.sleep(1.0)
    states = [(await client.get(f"/api/runs/{i}")).json()["status"] for i in (first, second)]
    assert states == ["running", "queued"]
    await client.post(f"/api/runs/{first}/cancel")
    await asyncio.wait_for(fake_cli.wait(first), timeout=15)
    await client.post(f"/api/runs/{second}/cancel")
    await asyncio.wait_for(fake_cli.wait(second), timeout=15)


async def test_timeout_stops_process(tmp_path):
    runtime = ClaudeCliRuntime([sys.executable, str(FAKE)])
    seen = []

    async def sink(e):
        seen.append(e.kind)

    spec = RunSpec(prompt="SLEEP", workdir=tmp_path, session_id="s", timeout_seconds=1.0)
    outcome = await asyncio.wait_for(runtime.run(spec, sink, asyncio.Event()), timeout=15)
    assert outcome.status == "timeout" and seen == ["session"]


async def test_live_stream_has_text_deltas_then_final_status(client, container, fake_cli):
    fake_cli.runtime.env = {"FAKE_DELAY": "0.02"}  # środowisko serwera nie przechodzi do CLI
    agent = await _agent(client)
    me = (await client.get("/api/me")).json()["id"]
    run = await fake_cli.start(agent_id=agent, prompt="Zrób", owner_id=me)
    kinds = []
    async for item in fake_cli.stream(run.id):
        kinds.append(item["kind"])
    assert "text_delta" in kinds and kinds[-1] == "status"
    assert kinds.index("tool_use") < kinds.index("text_delta")
    # po zakończeniu: SSE odtwarza zapisane zdarzenia i status
    r = await client.get(f"/api/runs/{run.id}/stream")
    lines = [json.loads(x[6:]) for x in r.text.split("\n\n") if x.startswith("data: ")]
    assert [x["kind"] for x in lines] == [
        "session",
        "tool_use",
        "tool_result",
        "text",
        "result",
        "status",
    ]
    assert lines[-1]["data"]["status"] == "succeeded"


async def test_cli_not_ready_fails_with_instruction(client, container, tmp_path):
    container.runs.runtime = None
    await client.put(
        f"/api/settings/{CLAUDE_CLI_PATH}", json={"value": str(tmp_path / "claude.exe")}
    )
    agent = await _agent(client)
    run = await _run(client, container.runs, agent)
    assert run["status"] == "failed" and "Ścieżka do Claude CLI" in run["error"]


async def test_recover_marks_interrupted_runs(client, container, fake_cli):
    agent = await _agent(client)
    async with container.db.sessionmaker() as s:
        s.add(
            AgentRun(
                agent_id=agent,
                agent_version=1,
                prompt="x",
                workdir="w",
                session_id="s",
                status="running",
                owner_id=(await client.get("/api/me")).json()["id"],
            )
        )
        await s.commit()
        row = await s.scalar(select(AgentRun))
        token = await mcp_gateway.issue(s, tools=[], run_id=row.id)
        await s.commit()
    secrets = Path(container.settings.data_dir) / "run-secrets"
    secrets.mkdir(parents=True, exist_ok=True)
    left = [secrets / f"{row.id}.json", secrets / f"{row.id}.prompt.md"]
    for f in left:
        f.write_text("{}", encoding="utf-8")
    assert await container.runs.recover() == 1
    async with container.db.sessionmaker() as s:
        row = await s.scalar(select(AgentRun))
        # przepustka przerwanego przebiegu przestaje działać, pliki z sekretami znikają
        assert await mcp_gateway.verify(s, token) is None
    assert row.status == "failed" and "ponownie uruchomiony" in row.error
    assert not any(f.exists() for f in left)


async def test_empty_prompt_and_unknown_agent(client, fake_cli):
    assert (
        await client.post("/api/runs", json={"agent_id": "nope", "prompt": "x"})
    ).status_code == 404
    agent = await _agent(client)
    assert (
        await client.post("/api/runs", json={"agent_id": agent, "prompt": "   "})
    ).status_code == 422


async def test_run_history_cursor_filters_and_event_pages(client, container):
    import sys
    from pathlib import Path

    from modules.runtime import ClaudeCliRuntime

    container.runs.runtime = ClaudeCliRuntime(
        [sys.executable, str(Path(__file__).parent / "fake_claude.py")]
    )
    agent = (
        await client.post("/api/agents", json={"name": "Historyk", "role": "Analityk"})
    ).json()["id"]
    ids = []
    for n in range(3):
        r = await client.post("/api/runs", json={"agent_id": agent, "prompt": f"zadanie {n}"})
        await container.runs.wait(r.json()["id"])
        ids.append(r.json()["id"])
    first = (await client.get("/api/runs", params={"agent_id": agent, "limit": 2})).json()
    assert len(first["items"]) == 2 and first["next_cursor"]
    last = (
        await client.get(
            "/api/runs", params={"agent_id": agent, "limit": 2, "cursor": first["next_cursor"]}
        )
    ).json()
    seen = [r["id"] for r in first["items"] + last["items"]]
    assert sorted(seen) == sorted(ids) and last["next_cursor"] is None
    assert first["items"][0]["duration_ms"] is not None
    done = (
        await client.get("/api/runs", params={"agent_id": agent, "status": "succeeded"})
    ).json()["items"]
    assert len(done) == 3
    assert (await client.get("/api/runs", params={"status": "failed", "agent_id": agent})).json()[
        "items"
    ] == []
    assert (await client.get("/api/runs", params={"cursor": "zly!"})).status_code == 400
    ev = (await client.get(f"/api/runs/{ids[0]}/events", params={"limit": 1})).json()
    assert len(ev["items"]) == 1 and ev["next_after"] == ev["items"][0]["seq"]
    rest = (
        await client.get(f"/api/runs/{ids[0]}/events", params={"after": ev["next_after"]})
    ).json()
    assert all(e["seq"] > ev["next_after"] for e in rest["items"])


async def test_delete_run_removes_history_entry_but_not_active(client, container, fake_cli):
    agent = await _agent(client)
    run = await _run(client, fake_cli, agent)
    assert (await client.delete(f"/api/runs/{run['id']}")).status_code == 204
    assert (await client.get(f"/api/runs/{run['id']}")).status_code == 404
    assert (await client.delete(f"/api/runs/{run['id']}")).status_code == 404
    async with container.runs.sessionmaker() as s:
        s.add(
            AgentRun(
                agent_id=agent,
                agent_version=1,
                status="running",
                prompt="x",
                workdir="w",
                session_id="s",
                owner_id=(await client.get(f"/api/agents/{agent}")).json()["owner_id"],
            )
        )
        await s.commit()
        active = (await s.scalars(select(AgentRun).where(AgentRun.status == "running"))).one()
    assert (await client.delete(f"/api/runs/{active.id}")).status_code == 409


async def test_agent_gets_persistent_home_shared_between_runs(client, container, fake_cli):
    agent = await _agent(client)
    first = await _run(client, fake_cli, agent)
    second = await _run(client, fake_cli, agent)
    home = Path(container.settings.data_dir).resolve() / "agents" / agent  # noqa: ASYNC240
    assert (
        (home / "wiedza").is_dir()
        and (home / "skrypty").is_dir()
        and (home / "INDEKS.md").is_file()
    )
    (home / "wiedza" / "notatka.md").write_text("zapamiętane", encoding="utf-8")
    for run in (first, second):
        call = _call(container, run)
        argv = call["argv"]
        dirs = [argv[i + 1] for i, a in enumerate(argv) if a == "--add-dir"]
        assert str(home) in dirs
        prompt = call["system_prompt"]
        assert "# Twój katalog" in prompt and str(home) in prompt
        assert "Skrypt, który może się znów przydać" not in prompt  # agent tylko czyta
    assert (home / "wiedza" / "notatka.md").read_text(encoding="utf-8") == "zapamiętane"


async def test_agent_home_hint_allows_saving_for_writers(container):
    from modules.runtime import agent_home

    home = agent_home.ensure(Path(container.settings.data_dir), "a-1")
    assert agent_home.applies(["Bash"]) and not agent_home.applies(["Grep", "Glob"])
    assert "zapisz w `skrypty/`" in agent_home.prompt_hint(home, ["Write", "Bash"])
    assert "zapisz" not in agent_home.prompt_hint(home, ["Read"])


async def test_signed_mcp_server_reaches_agent_only_through_relay(
    client, container, fake_cli, monkeypatch
):
    """Agent CLI nie dostaje kluczy ani adresu serwera, tylko przekaźnik XBPM z przepustką."""

    async def no_discovery(s, server, *, gateway):
        return server

    monkeypatch.setattr(external, "discover", no_discovery)
    cred = await client.post(
        "/api/credentials",
        json={
            "name": "Podpis",
            "kind": "sigv4",
            "secret": {"access_key_id": "AKTEST", "secret_access_key": "klucz-tajny"},
            "meta": {"region": "r1", "service": "demo"},
        },
    )
    server = await client.post(
        "/api/mcp/servers",
        json={
            "name": "Signed",
            "transport": "http",
            "url": "https://signed.example.com/mcp",
            "credential_id": cred.json()["id"],
        },
    )
    assert server.status_code == 201, server.text
    skill = await client.post(
        "/api/skills", json={"name": "Chmura", "mcp_servers": [server.json()["id"]]}
    )
    agent = await _agent(client, skills=[skill.json()["id"]])

    run = await _run(client, fake_cli, agent)

    assert run["status"] == "succeeded", run
    call = _call(container, run)
    entry = call["mcp"]["mcpServers"]["signed"]
    assert entry["url"].endswith("/api/mcp/relay")
    assert set(entry["headers"]) == {"Authorization", "x-abpm-relay"}
    text = json.dumps(call)
    assert "klucz-tajny" not in text and "AKTEST" not in text
    assert "mcp__signed" in call["argv"][call["argv"].index("--allowedTools") + 1]
