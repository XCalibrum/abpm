# SPDX-License-Identifier: LicenseRef-ABPM
"""Komendy lokalne: walidacja, wykonawca (program = interpreter Pythona), API i narzędzie agenta."""

from __future__ import annotations

import os
import sys

import pytest

from app import command_tools
from app.core.errors import DomainError
from modules import agents, local_commands
from modules.local_commands import browse
from modules.mcp_gateway import Grant


def spec(**changes):
    base = {
        "id": "echo",
        "name": "Echo",
        "description": "Powtarza tekst.",
        "executable": sys.executable,
        "args": ["-c", "import sys; print('ok', *sys.argv[1:])", "{word}"],
        "params": [{"name": "word", "pattern": "[a-z]{1,10}"}],
    }
    return {**base, **changes}


def test_spec_rejects_unknown_placeholder_and_bad_id():
    with pytest.raises(DomainError):
        local_commands.parse(spec(args=["{nope}"]))
    with pytest.raises(DomainError):
        local_commands.parse(spec(id="Zly Id"))


async def test_run_substitutes_params_without_shell():
    cmd = local_commands.parse(spec())
    result = await local_commands.run(cmd, {"word": "abc"})
    assert result.exit_code == 0 and result.output.strip() == "ok abc"


@pytest.mark.parametrize("value", ["a; rm -rf", "abc && x", "ABC", "-x", "a b", "$(x)", "a\nb"])
async def test_run_rejects_injection(value):
    cmd = local_commands.parse(spec())
    with pytest.raises(DomainError):
        await local_commands.run(cmd, {"word": value})


async def test_choices_default_and_missing():
    cmd = local_commands.parse(
        spec(params=[{"name": "word", "choices": ["x", "y"], "default": "y"}])
    )
    assert (await local_commands.run(cmd, {})).output.strip() == "ok y"
    with pytest.raises(DomainError):
        await local_commands.run(cmd, {"word": "z"})
    with pytest.raises(DomainError):
        await local_commands.run(local_commands.parse(spec()), {})


async def test_timeout_and_output_limit():
    slow = local_commands.parse(
        spec(args=["-c", "import time; time.sleep(5)"], params=[], timeout_s=1)
    )
    assert (await local_commands.run(slow, {})).timed_out
    loud = local_commands.parse(spec(args=["-c", "print('x' * 5000)"], params=[], max_output_kb=1))
    result = await local_commands.run(loud, {})
    assert result.truncated and len(result.output) <= 1024


async def test_environment_is_clean(monkeypatch):
    monkeypatch.setenv("ABPM_SECRET_KEY", "tajne")
    cmd = local_commands.parse(
        spec(
            args=[
                "-c",
                "import os; print(os.environ.get('ABPM_SECRET_KEY'), os.environ.get('X_OWN'))",
            ],
            params=[],
            env={"X_OWN": "tak"},
        )
    )
    assert (await local_commands.run(cmd, {})).output.strip() == "None tak"


async def test_missing_program_is_human_error():
    cmd = local_commands.parse(spec(executable="nie-ma-takiego-programu-xyz", params=[], args=[]))
    with pytest.raises(DomainError) as exc:
        await local_commands.run(cmd, {})
    assert "Nie znaleziono" in exc.value.message


async def test_api_admin_crud_and_public_view(client):
    assert (await client.post("/api/local-commands", json=spec())).status_code == 201
    assert (await client.post("/api/local-commands", json=spec())).status_code == 409
    listing = (await client.get("/api/local-commands")).json()
    assert listing["can_manage"] and listing["items"][0]["executable"] == sys.executable
    assert listing["total"] == 1
    assert (await client.get("/api/local-commands?q=zzz")).json()["total"] == 0
    assert (await client.get("/api/local-commands?ids=echo")).json()["total"] == 1
    test = await client.post("/api/local-commands/echo/test", json={"params": {"word": "xyz"}})
    assert test.json()["output"].strip() == "ok xyz"
    changed = await client.put("/api/local-commands/echo", json=spec(name="Echo 2"))
    assert changed.json()["name"] == "Echo 2"
    assert (await client.delete("/api/local-commands/echo")).status_code == 204
    assert (await client.get("/api/local-commands")).json()["items"] == []
    assert (await client.put("/api/local-commands/echo", json=spec())).status_code == 404


async def test_agent_tool_runs_only_with_skill_entry(client, container):
    await client.post("/api/local-commands", json=spec())
    r = await client.post("/api/agents", json={"name": "Admin", "role": "Operator"})
    skill = await client.post(
        "/api/skills", json={"name": "Komendy", "builtin_tools": ["cmd:echo"]}
    )
    assert skill.status_code == 201
    bad = await client.post("/api/skills", json={"name": "Zla", "builtin_tools": ["cmd:Zly Id"]})
    assert bad.status_code == 422
    agent_spec = {**r.json()["spec"], "skills": [skill.json()["id"]]}
    async with container.db.sessionmaker() as s:
        resolved = await agents.resolve(s, agents.AgentSpec.model_validate(agent_spec))
        assert command_tools.tools_for(resolved) == ["cmd_echo"]
        grant = Grant(
            id="g",
            run_id="r1",
            agent_id=r.json()["id"],
            user_id="u",
            tools=frozenset(),
            builtins=frozenset({"cmd_echo", "cmd_other"}),
        )
        tools = await command_tools.dynamic_tools(container.db.sessionmaker)(s, grant)
    assert set(tools) == {"cmd_echo"}
    out = await tools["cmd_echo"].handler(grant, {"word": "hej"})
    assert "Kod wyjścia: 0" in out and "ok hej" in out
    assert "Nie uruchomiono" in await tools["cmd_echo"].handler(grant, {"word": "ZLE!"})


async def test_skill_save_rejects_missing_or_disabled_command(client):
    missing = await client.post(
        "/api/skills", json={"name": "Brak", "builtin_tools": ["cmd:nie_ma"]}
    )
    assert missing.status_code == 422
    assert "nie istnieje albo jest wyłączona" in missing.text
    await client.post("/api/local-commands", json=spec(enabled=False))
    off = await client.post("/api/skills", json={"name": "Wyl", "builtin_tools": ["cmd:echo"]})
    assert off.status_code == 422


@pytest.mark.skipif(sys.platform != "win32", reason="rozszerzenia z PATHEXT są tylko na Windows")
def test_windows_skips_extensionless_script_next_to_cmd(tmp_path, monkeypatch):
    """Salesforce CLI ma w ``bin`` skrypt ``sf`` (dla bash) i ``sf.cmd``: uruchamia się tylko ``sf.cmd``."""
    from modules.local_commands.runner import _search_path

    (tmp_path / "sf").write_text("#!/usr/bin/env bash\n", encoding="utf-8")
    (tmp_path / "sf.cmd").write_text("@echo off\n", encoding="utf-8")
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv("PATHEXT", ".COM;.EXE;.BAT;.CMD")
    assert _search_path("sf") == str(tmp_path / "sf.cmd")
    assert _search_path("sf.cmd") == str(tmp_path / "sf.cmd")
    (tmp_path / "sf.cmd").unlink()
    assert _search_path("sf") is None


def test_browse_lists_folders_and_programs(tmp_path):
    (tmp_path / "sub").mkdir()
    program = tmp_path / ("tool.exe" if os.name == "nt" else "tool")
    program.write_text("x")
    program.chmod(0o755)
    (tmp_path / "notes.txt").write_text("x")
    out = browse.browse(str(tmp_path), "", 50, 0)
    assert [e["name"] for e in out["items"]] == ["sub", program.name]
    assert out["parent"] == str(tmp_path.parent)
    assert browse.browse(str(tmp_path), "too", 50, 0)["total"] == 1
    roots = browse.browse("", "", 50, 0)
    assert roots["parent"] is None and roots["items"]
    with pytest.raises(DomainError):
        browse.browse("sub", "", 50, 0)
