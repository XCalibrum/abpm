# SPDX-License-Identifier: LicenseRef-ABPM
"""Krok „Skrypt”: liczy bez agenta, błąd i limit czasu kończą krok błędem."""

from __future__ import annotations

import pytest

from app.core import script
from app.core.errors import DomainError
from modules.engine.tests.test_engine import _edge, _end, _process, _run, _start

VAT = """def main(data):
    netto = float(data["netto"])
    vat = round(netto * 0.23, 2)
    return {"vat": vat, "text": "VAT: %s zł, brutto: %s zł" % (vat, round(netto + vat, 2))}
"""


def _spec(code: str) -> dict:
    step = {
        "id": "vat",
        "pool": "system",
        "kind": "script",
        "title": "Policz VAT",
        "script": code,
        "script_inputs": {"netto": "const:200"},
    }
    return {
        "name": "VAT",
        "start": "vat",
        "pools": [{"id": "system", "system": True}],
        "steps": [step, _end("system")],
        "edges": [_edge(1, "vat", "end")],
    }


async def test_script_step_computes_without_an_agent(client, container, agent_reply):
    asked: list[str] = []
    agent_reply(lambda p: asked.append(p) or "nie powinno paść")
    pid = await _process(client, _spec(VAT))
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "succeeded", run
    assert run["steps"][0]["output"] == "VAT: 46.0 zł, brutto: 246.0 zł"
    assert asked == []


async def test_script_error_fails_the_step(client, container):
    pid = await _process(client, _spec("def main(data):\n    return data['brak']\n"))
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "failed" and "Błąd skryptu" in run["steps"][0]["note"], run


async def test_broken_script_blocks_the_process(client):
    pid = (await client.post("/api/processes", json={"name": "X"})).json()["id"]
    r = await client.put(f"/api/processes/{pid}", json=_spec("def main(data)\n    return 1"))
    assert r.status_code == 200 and not r.json()["ready"]


@pytest.mark.parametrize(
    "code",
    [
        "load('os', 'path')\ndef main(data):\n    return 1",
        "def main(data):\n    return open('x').read()",
    ],
)
async def test_script_cannot_reach_outside(code):
    with pytest.raises(DomainError):
        await script.run_script(code, {})


async def test_endless_script_is_killed():
    endless = "def main(data):\n    for a in range(100000000):\n        for b in range(100000000):\n            pass\n"
    with pytest.raises(DomainError) as caught:
        await script.run_script(endless, {}, timeout=2)
    assert caught.value.code == "script.timeout"
