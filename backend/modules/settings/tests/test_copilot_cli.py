# SPDX-License-Identifier: LicenseRef-ABPM
"""Wykrywanie Copilot CLI i lista modeli na podstawionym runnerze (prawdziwe CLI nie jest uruchamiane)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from modules.settings import copilot_cli
from modules.settings.registry import REGISTRY

HELP = """Configuration Settings:

  `logLevel`: log level for CLI; defaults to "default".

  `model`: AI model to use for Copilot CLI; can be changed with /model command or --model flag option.
    - "claude-sonnet-5.5"
    - "gpt-6.1-sol"
    - "kimi-k3"

  `contextTier`: context window tier for tiered-pricing models.
    - "default"
"""


@pytest.fixture
def cli(tmp_path: Path) -> str:
    exe = tmp_path / "copilot.exe"
    exe.write_text("")
    return str(exe)


def runner_for(version: str = "GitHub Copilot CLI 1.0.103.\n", models: str = HELP):
    async def runner(args: list[str], timeout: float):
        if args[1] == "--version":
            return 0, version
        return 0, models

    return runner


def test_models_are_parsed_from_help_config_model_section_only():
    assert copilot_cli.parse_models(HELP) == ["claude-sonnet-5.5", "gpt-6.1-sol", "kimi-k3"]
    assert copilot_cli.parse_models("brak sekcji") == []


async def test_list_models_uses_the_cli(cli):
    assert await copilot_cli.list_models(cli, runner=runner_for()) == [
        "claude-sonnet-5.5",
        "gpt-6.1-sol",
        "kimi-k3",
    ]


async def test_fusion_is_added_when_help_mentions_it(cli):
    mentions = (
        HELP
        + "\n  `autoTier`: routing profile when the model is Auto (displayed as Copilot Fusion).\n"
    )
    assert (await copilot_cli.list_models(cli, runner=runner_for(models=mentions)))[0] == "fusion"
    assert "fusion" not in await copilot_cli.list_models(cli, runner=runner_for())


async def test_ready_with_token_in_environment(cli, monkeypatch):
    monkeypatch.setenv("COPILOT_GITHUB_TOKEN", "tkn")
    st = await copilot_cli.detect(cli, runner=runner_for())
    assert st.ready and st.version == "1.0.103" and st.path == cli and st.problem is None
    assert "tkn" not in json.dumps(st.to_dict())


async def test_ready_with_saved_account(cli, monkeypatch, tmp_path):
    for var in copilot_cli.TOKEN_VARS:
        monkeypatch.delenv(var, raising=False)
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.json").write_text(
        '// plik zarządzany automatycznie\n{"loggedInUsers": [{"login": "ktos"}]}', encoding="utf-8"
    )
    monkeypatch.setenv("COPILOT_HOME", str(home))
    assert (await copilot_cli.detect(cli, runner=runner_for())).ready


async def test_not_logged_in_tells_what_to_do(cli, monkeypatch, tmp_path):
    for var in copilot_cli.TOKEN_VARS:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("COPILOT_HOME", str(tmp_path / "pusto"))
    st = await copilot_cli.detect(cli, runner=runner_for())
    assert st.installed and not st.ready
    assert "copilot login" in (st.problem or "")


async def test_missing_install_and_bad_configured_path(tmp_path, monkeypatch):
    monkeypatch.setattr(copilot_cli.shutil, "which", lambda _: None)
    monkeypatch.setattr(copilot_cli, "_candidates", lambda: [])
    assert "Zainstaluj" in (await copilot_cli.detect("", runner=runner_for())).problem
    gone = await copilot_cli.detect(str(tmp_path / "copilot.exe"), runner=runner_for())
    assert not gone.installed and "Ścieżka do Copilot CLI" in gone.problem


def test_path_setting_accepts_only_copilot_executables():
    d = REGISTRY["runtime.copilot_cli_path"]
    assert d.check("") is None and d.check("C:/x/copilot.exe") is None
    assert d.check("C:/x/claude.exe") is not None and d.check("C:/Windows/cmd.exe") is not None
    assert REGISTRY["runtime.claude_cli_path"].check("C:/x/copilot.exe") is not None
