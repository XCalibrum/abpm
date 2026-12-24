# SPDX-License-Identifier: LicenseRef-ABPM
"""Doktor procesów: próg przebiegów, materiał bez AI, diagnoza i zmiana wyłącznie w szkicu."""

from __future__ import annotations

import json

from modules.engine.tests.test_engine import _agent, _edge, _end, _process, _task


async def _ready(client, container, runs: int = 2) -> str:
    r = await client.put("/api/settings/processes.doctor_after_runs", json={"value": runs})
    assert r.status_code == 200, r.text
    agent = await _agent(client, "Kursant")
    spec = {
        "name": "Kursy",
        "start": "a",
        "pools": [{"id": "a", "agent_id": agent}],
        "steps": [_task("a"), _end()],
        "edges": [_edge(1, "a", "end")],
    }
    pid = await _process(client, spec)
    for _ in range(runs):
        run = await client.post("/api/process-runs", json={"process_id": pid})
        assert run.status_code == 201, run.text
        await container.engine.wait(run.json()["id"])
    return pid


def _diagnosis(**extra):
    base = {"verdict": "improve", "summary": "Można krócej.", "findings": ["Zawsze to samo"]}
    return json.dumps({**base, **extra})


async def test_threshold_material_diagnosis_and_apply_to_draft(client, container, agent_reply):
    seen: list[str] = []

    def reply(prompt: str) -> str:
        if "Doktorem procesów" not in prompt:
            return "Kurs euro 4,30"
        seen.append(prompt)
        return _diagnosis(ops=[{"op": "step_text", "step": "a", "text": "Pobierz tylko kurs EUR."}])

    agent_reply(reply)
    pid = await _ready(client, container)
    assert (await client.get("/api/repair/doctor")).json()["items"] == [pid]

    r = await client.post(f"/api/repair/doctor/{pid}/analyse")
    assert r.status_code == 200, r.text
    await container.repair.wait()
    view = (await client.get(f"/api/repair/doctor/{pid}")).json()
    case = view["case"]
    assert view["runs"] == 2 and case["status"] == "awaiting"
    assert case["proposal"]["verdict"] == "improve"
    assert case["proposal"]["changes"][0]["after"] == "Pobierz tylko kurs EUR."
    [step] = case["proposal"]["stats"]["steps"]
    assert step["step"] == "a" and step["entries"] == 2 and step["same_path_percent"] == 100
    assert "Kurs euro 4,30" in seen[0]
    # sprawa Doktora nie miesza się z listą napraw
    assert (await client.get("/api/repair/cases?no_run=true")).json()["items"] == []

    ok = await client.post(f"/api/repair/doctor/{pid}/apply")
    assert ok.status_code == 200, ok.text
    detail = (await client.get(f"/api/processes/{pid}")).json()
    assert detail["spec"]["steps"][0]["instructions"] == "Pobierz tylko kurs EUR."
    assert detail["published_version"] == 1 and detail["has_unpublished_changes"]
    assert (await client.get("/api/repair/doctor")).json()["items"] == []
    assert (await client.post(f"/api/repair/doctor/{pid}/apply")).status_code == 409


async def test_system_steps_need_agent_and_unknown_answer_means_not_enough(
    client, container, agent_reply
):
    answers = [
        "to nie jest JSON",
        "to nie jest JSON",
        _diagnosis(verdict="system_steps", plan=["Usługa"]),
    ]
    agent_reply(lambda p: answers.pop(0) if "Doktorem procesów" in p else "gotowe")
    pid = await _ready(client, container)

    await client.post(f"/api/repair/doctor/{pid}/analyse")
    await container.repair.wait()
    case = (await client.get(f"/api/repair/doctor/{pid}")).json()["case"]
    assert case["proposal"]["verdict"] == "not_enough"
    assert (await client.post(f"/api/repair/doctor/{pid}/apply")).status_code == 409

    await client.post(f"/api/repair/doctor/{pid}/analyse")
    await container.repair.wait()
    blocked = await client.post(f"/api/repair/doctor/{pid}/apply")
    assert blocked.status_code == 409 and "Ustawieniach" in blocked.text
    assert (await client.post(f"/api/repair/doctor/{pid}/dismiss")).status_code == 200
    assert (await client.get("/api/repair/doctor")).json()["items"] == []


async def test_below_threshold_or_switched_off(client, container, agent_reply):
    agent_reply(lambda p: "gotowe")
    pid = await _ready(client, container, runs=1)
    await client.put("/api/settings/processes.doctor_after_runs", json={"value": 5})
    assert (await client.get("/api/repair/doctor")).json()["items"] == []
    assert (await client.post(f"/api/repair/doctor/{pid}/analyse")).status_code == 409
    await client.put("/api/settings/processes.doctor_after_runs", json={"value": 0})
    assert (await client.get("/api/repair/doctor")).json()["items"] == []


async def test_new_instructions_are_checked_on_history_without_touching_the_process(
    client, container, agent_reply
):
    replays: list[str] = []

    def reply(prompt: str) -> str:
        if "Doktorem procesów" in prompt:
            return _diagnosis(ops=[{"op": "step_text", "step": "a", "text": "Tylko kurs EUR."}])
        if "na próbę" in prompt:
            replays.append(prompt)
            return "Kurs euro 4,30" if len(replays) == 1 else "BRAK DANYCH"
        if "Porównaj pary" in prompt:
            return json.dumps({"items": [{"n": 1, "same": True}, {"n": 2, "note": "brak kursu"}]})
        return "Kurs euro 4,30"

    agent_reply(reply)
    pid = await _ready(client, container)
    assert (await client.post(f"/api/repair/doctor/{pid}/verify")).status_code == 409
    await client.post(f"/api/repair/doctor/{pid}/analyse")
    await container.repair.wait()
    runs_before = (await client.get("/api/process-runs")).json()

    r = await client.post(f"/api/repair/doctor/{pid}/verify")
    assert r.status_code == 200, r.text
    await container.repair.wait()
    check = (await client.get(f"/api/repair/doctor/{pid}")).json()["case"]["proposal"]["check"]
    assert check["status"] == "done" and (check["same"], check["total"]) == (1, 2)
    assert check["cases"][1]["note"] == "brak kursu" and check["cases"][1]["now"] == "BRAK DANYCH"
    assert len(replays) == 2 and "Tylko kurs EUR." in replays[0]
    assert (await client.get("/api/process-runs")).json() == runs_before
    detail = (await client.get(f"/api/processes/{pid}")).json()
    assert not detail["has_unpublished_changes"]
