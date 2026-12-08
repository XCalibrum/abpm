# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from modules.artifacts import Artifact, extract_links
from modules.runtime import ClaudeCliRuntime

FAKE = Path(__file__).parents[2] / "runtime" / "tests" / "fake_claude.py"


@pytest.fixture
def fake_cli(container):
    container.runs.runtime = ClaudeCliRuntime([sys.executable, str(FAKE)])
    return container.runs


async def _run(client, runs, prompt):
    agent = (await client.post("/api/agents", json={"name": "Autor"})).json()["id"]
    r = await client.post("/api/runs", json={"agent_id": agent, "prompt": prompt})
    await runs.wait(r.json()["id"])
    return r.json()["id"]


async def test_files_created_by_agent_become_downloadable_artifacts(client, container, fake_cli):
    run_id = await _run(client, fake_cli, "FILE: przygotuj raport")
    items = (await client.get(f"/api/runs/{run_id}/artifacts")).json()["items"]
    files = [a for a in items if a["kind"] == "file"]
    assert [(a["name"], a["location"]) for a in files] == [
        ("raport.md", "raport.md")
    ]  # bez ukrytych plików
    r = await client.get(f"/api/artifacts/{files[0]['id']}/download")
    assert r.status_code == 200 and r.text.startswith("# Raport")
    assert r.headers["content-disposition"].startswith("attachment")


async def test_run_without_outputs_has_no_artifacts(client, fake_cli):
    run_id = await _run(client, fake_cli, "Tylko odpowiedz")
    assert (await client.get(f"/api/runs/{run_id}/artifacts")).json()["items"] == []


async def test_download_refuses_paths_outside_workdir(client, container, fake_cli):
    run_id = await _run(client, fake_cli, "Tylko odpowiedz")
    async with container.db.sessionmaker() as s:
        bad = Artifact(run_id=run_id, kind="file", name="x", location="../../secret.key")
        link = Artifact(run_id=run_id, kind="link", name="l", location="https://example.com")
        s.add_all([bad, link])
        await s.commit()
    assert (await client.get(f"/api/artifacts/{bad.id}/download")).status_code == 404
    assert (await client.get(f"/api/artifacts/{link.id}/download")).status_code == 404


def test_links_are_extracted_without_trailing_punctuation_and_deduplicated():
    text = "Zobacz https://jira.example.com/browse/ABC-1. Oraz **https://wiki.example.com/x**, i znowu https://jira.example.com/browse/ABC-1"
    assert extract_links(text) == [
        "https://jira.example.com/browse/ABC-1",
        "https://wiki.example.com/x",
    ]
