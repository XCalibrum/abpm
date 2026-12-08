# SPDX-License-Identifier: LicenseRef-ABPM
"""Wykrycie OpenHands SDK (Python z ``.venv-openhands``) bez uruchamiania prawdziwego venv."""

from __future__ import annotations

import sys

from modules.settings import openhands


def runner(code: int | None, out: str):
    calls: list[list[str]] = []

    async def run(args: list[str], timeout: float) -> tuple[int | None, str]:
        calls.append(args)
        return code, out

    return run, calls


async def test_ready_when_both_packages_match():
    run, calls = runner(0, "1.64.1 1.64.1\n")
    status = await openhands.detect(sys.executable, runner=run)
    assert status.ready and status.version == "1.64.1" and status.problem is None
    assert calls[0][:2] == [sys.executable, "-c"]


async def test_mismatched_versions_are_not_ready():
    run, _ = runner(0, "1.64.1 1.63.0")
    status = await openhands.detect(sys.executable, runner=run)
    assert not status.ready and "różnią się" in (status.problem or "")


async def test_missing_sdk_gives_install_hint():
    run, _ = runner(1, "ModuleNotFoundError")
    status = await openhands.detect(sys.executable, runner=run)
    assert not status.ready and "requirements.txt" in (status.problem or "")


async def test_wrong_configured_path():
    status = await openhands.detect("Z:/nie/ma/python.exe")
    assert not status.installed and "Python z OpenHands" in (status.problem or "")


async def test_status_endpoint(client):
    r = await client.get("/api/settings/openhands")
    assert r.status_code == 200
    assert set(r.json()) >= {"ready", "installed", "problem", "version"}
