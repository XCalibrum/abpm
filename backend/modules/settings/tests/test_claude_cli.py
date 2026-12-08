# SPDX-License-Identifier: LicenseRef-ABPM
"""Wykrywanie Claude CLI na podstawionym runnerze (prawdziwe CLI nie jest uruchamiane)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from modules.settings import claude_cli

LOGGED_IN = json.dumps(
    {"loggedIn": True, "authMethod": "claude.ai", "subscriptionType": "max", "email": "x@y.z"}
)


def fake_runner(answers: dict[str, tuple[int | None, str]]):
    calls: list[list[str]] = []

    async def runner(args: list[str], timeout: float):
        calls.append(args)
        key = "version" if args[1] == "--version" else "auth"
        return answers[key]

    return runner, calls


@pytest.fixture
def cli(tmp_path: Path) -> str:
    exe = tmp_path / "claude.exe"
    exe.write_text("")
    return str(exe)


async def test_ready_when_installed_and_logged_in(cli):
    runner, calls = fake_runner({"version": (0, "2.1.330 (Claude Code)\n"), "auth": (0, LOGGED_IN)})
    st = await claude_cli.detect(cli, runner=runner)
    assert st.ready and st.version == "2.1.330" and st.path == cli
    assert st.auth_method == "claude.ai" and st.subscription == "max" and st.problem is None
    assert "email" not in st.to_dict()  # dane konta nie wychodzą poza CLI
    assert calls == [[cli, "--version"], [cli, "auth", "status", "--json"]]


async def test_not_logged_in_tells_what_to_do(cli):
    runner, _ = fake_runner(
        {"version": (0, "2.1.330 (Claude Code)"), "auth": (1, '{"loggedIn": false}')}
    )
    st = await claude_cli.detect(cli, runner=runner)
    assert st.installed and not st.logged_in and not st.ready
    assert "claude login" in (st.problem or "")


async def test_garbage_auth_output_means_not_logged_in(cli):
    runner, _ = fake_runner({"version": (0, "2.1.330"), "auth": (0, "not json")})
    st = await claude_cli.detect(cli, runner=runner)
    assert st.installed and not st.logged_in


async def test_cli_that_does_not_respond_is_reported(cli):
    runner, _ = fake_runner({"version": (None, ""), "auth": (0, LOGGED_IN)})
    st = await claude_cli.detect(cli, runner=runner)
    assert not st.installed and "claude --version" in (st.problem or "")


async def test_cli_failure_reports_cause(cli):
    runner, _ = fake_runner(
        {"version": (None, "PermissionError: [WinError 5] Odmowa dostępu"), "auth": (0, "")}
    )
    st = await claude_cli.detect(cli, runner=runner)
    assert "Przyczyna: PermissionError" in (st.problem or "")


def test_run_sync_returns_exception_and_stderr(tmp_path):
    code, out = claude_cli._run_sync([str(tmp_path / "brak.exe")], 5)
    assert code is None and "Error" in out


async def test_missing_configured_path_is_reported(tmp_path):
    st = await claude_cli.detect(str(tmp_path / "claude.exe"))
    assert not st.installed and "Ścieżka do Claude CLI" in (st.problem or "")


async def test_not_installed_suggests_installation(monkeypatch):
    monkeypatch.setattr(claude_cli.shutil, "which", lambda _: None)
    monkeypatch.setattr(claude_cli, "_default_candidates", lambda: [])
    st = await claude_cli.detect("")
    assert not st.installed and "Zainstaluj Claude CLI" in (st.problem or "")


async def test_status_endpoint_uses_configured_path(client, monkeypatch, cli):
    seen: list[str] = []

    async def fake_detect(configured: str = "", **_):
        seen.append(configured)
        return claude_cli.CliStatus(
            installed=True, path=configured, version="2.1.330", logged_in=True
        )

    monkeypatch.setattr(claude_cli, "detect", fake_detect)
    assert (
        await client.put("/api/settings/runtime.claude_cli_path", json={"value": cli})
    ).status_code == 200
    body = (await client.get("/api/settings/claude-cli")).json()
    assert seen == [cli] and body["ready"] is True and body["version"] == "2.1.330"
