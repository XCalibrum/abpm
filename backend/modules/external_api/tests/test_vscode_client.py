# SPDX-License-Identifier: LicenseRef-ABPM
"""Rozszerzenie VS Code: klient ``xbpm-vscode``, kroki przebiegu i pobranie pliku wyniku."""

from __future__ import annotations

import pytest

from modules.engine.tests.test_engine import _agent, _process, _start, _task
from modules.engine.tests.test_parallel import _parallel, _settle
from modules.external_api import api as ext_api
from modules.external_api.tests.helpers import auth_body, bearer, enable, exchange, process
from modules.runtime import RunOutcome, RunSpec, RuntimeEvent
from tests.test_security_access import _as, _user

VSCODE = "xbpm-vscode"
CONTENT = b"<script>alert(1)</script>"
ANSWER = "Gotowe, password=Tajne123!"


class Writer:
    """Agent, który zostawia plik i link w wyniku."""

    name = "writer"

    async def run(self, spec: RunSpec, on_event, cancel) -> RunOutcome:  # type: ignore[no-untyped-def]
        if spec.prompt.startswith("Napisz po polsku jedno krótkie zdanie"):
            return RunOutcome("succeeded", 0, result={"result": "Streszczenie"})
        await on_event(RuntimeEvent("session", {"session_id": spec.session_id}))
        spec.workdir.mkdir(parents=True, exist_ok=True)
        (spec.workdir / "raport.html").write_bytes(CONTENT)
        return RunOutcome("succeeded", 0, result={"result": f"{ANSWER} https://example.com/raport"})


@pytest.fixture(autouse=True)
def writer(container) -> None:
    container.runs.runtime = Writer()


async def _login(client, scope: str = "processes.read runs.start runs.read"):
    r = await client.post("/api/ext/oauth/authorize", json=auth_body(client_id=VSCODE, scope=scope))
    assert r.status_code == 200, r.text
    code = r.json()["redirect"].split("code=")[1].split("&")[0]
    token = await exchange(client, code, client_id=VSCODE)
    assert token.status_code == 200, token.text
    return dict(token.json())


async def _finished_run(client, container, tokens) -> dict:
    pid = await process(client, "Raport", [{"kind": "desktop", "input_key": "tekst"}])
    r = await client.post(
        "/api/ext/v1/runs", json={"process_id": pid, "text": "x"}, headers=bearer(tokens)
    )
    assert r.status_code == 201, r.text
    await container.engine.wait(r.json()["id"])
    detail = await client.get(f"/api/ext/v1/runs/{r.json()['id']}", headers=bearer(tokens))
    assert detail.status_code == 200, detail.text
    return dict(detail.json())


def _file(run: dict) -> dict:
    return next(a for a in run["artifacts"] if a["kind"] == "file")


def _url(run: dict, artifact_id: str) -> str:
    return f"/api/ext/v1/runs/{run['id']}/artifacts/{artifact_id}"


async def test_vscode_has_own_name_on_consent_and_behaves_like_desktop(client, container):
    await enable(client)
    body = auth_body(client_id=VSCODE)
    asked = await client.post("/api/ext/oauth/request", json=body)
    assert asked.json()["client"] == {"id": VSCODE, "name": "XBPM w VS Code"}
    tokens = await _login(client)
    me = (await client.get("/api/ext/v1/me", headers=bearer(tokens))).json()
    assert me["client"] == VSCODE and set(me["features"]) == {
        "tasks",
        "files",
        "agents",
        "pilot",
        "tester",
    }
    grants = (await client.get("/api/ext/grants")).json()["items"]
    assert [g["name"] for g in grants] == ["XBPM w VS Code"]
    run = await _finished_run(client, container, tokens)
    assert run["status"] == "succeeded"
    listed = (await client.get("/api/ext/v1/processes", headers=bearer(tokens))).json()["items"]
    assert [p["name"] for p in listed] == ["Raport"]


async def test_vscode_redirect_must_be_loopback(client):
    await enable(client)
    for uri in ("https://example.com/callback", "http://localhost:5000/callback"):
        r = await client.post(
            "/api/ext/oauth/authorize", json=auth_body(client_id=VSCODE, redirect_uri=uri)
        )
        assert r.status_code == 400 and r.json()["error"]["code"] == "ext.bad_client", uri


async def test_run_lists_steps_and_files_can_be_downloaded(client, container):
    await enable(client)
    tokens = await _login(client)
    run = await _finished_run(client, container, tokens)
    step = run["steps"][0]
    assert step["title"] == "Odpowiedź" and step["status"] == "done"
    assert step["agent"] == "Agent Raport" and step["branch"] is None and not step["voided"]
    assert "Gotowe" in step["output"] and "Tajne123" not in step["output"]
    assert step["started_at"] and step["finished_at"]
    link = next(a for a in run["artifacts"] if a["kind"] == "link")
    assert link["url"] == "https://example.com/raport"
    found = _file(run)
    assert found["name"] == "raport.html" and found["size"] == len(CONTENT)
    assert step["files"] == [found["id"]]
    r = await client.get(_url(run, found["id"]), headers=bearer(tokens))
    assert r.status_code == 200 and r.content == CONTENT
    assert r.headers["content-type"] == "application/octet-stream"
    assert r.headers["content-disposition"] == 'attachment; filename="raport.html"'
    assert r.headers["x-content-type-options"] == "nosniff"
    # link to nie plik
    assert (await client.get(_url(run, link["id"]), headers=bearer(tokens))).status_code == 404


async def test_file_is_served_only_under_its_own_run(client, container):
    await enable(client)
    tokens = await _login(client)
    first = await _finished_run(client, container, tokens)
    second = await client.post(
        "/api/ext/v1/runs",
        json={"process_id": first["process_id"], "text": "y"},
        headers=bearer(tokens),
    )
    await container.engine.wait(second.json()["id"])
    r = await client.get(_url(second.json(), _file(first)["id"]), headers=bearer(tokens))
    assert r.status_code == 404


async def test_foreign_run_steps_and_files_are_hidden(client, container):
    await enable(client)
    ann = await _user(client, "ania", ["process_author"])
    bob = await _user(client, "bartek", ["process_author"])
    await _as(client, container, ann)
    mine = await _login(client)
    run = await _finished_run(client, container, mine)
    url = _url(run, _file(run)["id"])
    await _as(client, container, bob)
    other = await _login(client)
    r = await client.get(f"/api/ext/v1/runs/{run['id']}", headers=bearer(other))
    assert r.status_code == 404
    assert (await client.get(url, headers=bearer(other))).status_code == 404


async def test_file_needs_runs_read_scope(client, container):
    await enable(client)
    tokens = await _login(client)
    run = await _finished_run(client, container, tokens)
    url = _url(run, _file(run)["id"])
    narrow = await _login(client, scope="processes.read")
    r = await client.get(url, headers=bearer(narrow))
    assert r.status_code == 403 and "insufficient_scope" in r.headers["www-authenticate"]
    assert (await client.get(url)).status_code == 401


async def test_file_passes_the_bridge_only_when_allowed(client, container):
    await enable(client)
    tokens = await _login(client)
    run = await _finished_run(client, container, tokens)
    path = _url(run, _file(run)["id"]).replace("/api/", "/api/bridge/")
    assert (await client.get(path, headers=bearer(tokens))).status_code == 404
    await enable(client, **{"triggers.bridge_enabled": True, "external_api.bridge": True})
    r = await client.get(path, headers=bearer(tokens))
    assert r.status_code == 200 and r.content == CONTENT


async def test_long_step_output_is_cut(client, container, monkeypatch):
    monkeypatch.setattr(ext_api, "STEP_TEXT", 10)
    await enable(client)
    run = await _finished_run(client, container, await _login(client))
    assert len(run["steps"][0]["output"]) == 10 and run["steps"][0]["output"].endswith("…")


async def test_parallel_branch_steps_and_files_are_listed(client, container):
    await enable(client)
    tokens = await _login(client)
    agent = await _agent(client, "Analityk")
    spec = _parallel(agent, _task("lewa"), _task("prawa"))
    spec["channels"] = [{"kind": "desktop"}]
    pid = await _process(client, spec)
    run_id = await _start(client, container, pid)
    await _settle(container)
    run = (await client.get(f"/api/ext/v1/runs/{run_id}", headers=bearer(tokens))).json()
    branches = {st["branch"] for st in run["steps"] if st["branch"]}
    assert len(branches) == 2, run["steps"]
    in_branch = next(st for st in run["steps"] if st["branch"] and st["files"])
    r = await client.get(_url(run, in_branch["files"][0]), headers=bearer(tokens))
    assert r.status_code == 200 and r.content == CONTENT


async def test_run_shows_knowledge_behind_the_result(client, container):
    await enable(client)
    tokens = await _login(client)
    run = await _finished_run(client, container, tokens)
    url = f"/api/ext/v1/runs/{run['id']}/knowledge"
    empty = await client.get(url, headers=bearer(tokens))
    assert empty.status_code == 200 and empty.json() == {"documents": [], "relations": []}
    body = {"kind": "text", "title": "Zasady", "value": "# A\nb"}
    kid = (await client.post("/api/knowledge", json=body)).json()["id"]
    for relation in (
        {"kind": "process_run", "value": run["id"]},
        {"kind": "link", "value": "https://example.com/niezwiazane"},
    ):
        r = await client.post(f"/api/knowledge/{kid}/relations", json=relation)
        assert r.status_code == 201, r.text
    found = (await client.get(url, headers=bearer(tokens))).json()["relations"]
    assert [(x["kind"], x["title"]) for x in found] == [("process_run", "Raport")]
    assert found[0]["source"] == "Zasady"
    assert found[0]["url"].endswith(f"/runs/{run['id']}")
    missing = "/api/ext/v1/runs/nie-ma/knowledge"
    assert (await client.get(missing, headers=bearer(tokens))).status_code == 404
    assert (await client.get(url)).status_code == 401
