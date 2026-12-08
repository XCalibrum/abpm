# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import asyncio
import copy
import json
from collections.abc import Callable
from datetime import timedelta

import pytest
from sqlalchemy import update

from app.core.db import utcnow
from modules.engine import ProcessRun, protocol
from modules.runtime import RunOutcome, RunSpec, RuntimeEvent


async def _pub(client, pid: str) -> None:
    """Publikuje szkic (przebiegi i wyzwalacze działają tylko na opublikowanej wersji); bez błędu, gdy nie ma zmian."""
    await client.post(f"/api/processes/{pid}/publish", json={})


class Scripted:
    """Atrapa wykonawcy agenta: odpowiedź = funkcja polecenia; zapisuje polecenia."""

    name = "scripted"

    def __init__(self, reply: Callable[[str], str]) -> None:
        self.reply = reply
        self.prompts: list[str] = []
        self.specs: list[RunSpec] = []

    async def run(self, spec: RunSpec, on_event, cancel) -> RunOutcome:  # type: ignore[no-untyped-def]
        if spec.prompt.startswith(
            "Napisz po polsku jedno krótkie zdanie"
        ):  # streszczenie danych wejściowych
            return RunOutcome("succeeded", 0, result={"result": "Streszczenie"})
        self.prompts.append(spec.prompt)
        self.specs.append(spec)
        await on_event(
            RuntimeEvent("session", {"session_id": spec.session_id})
        )  # CLI założyło sesję
        text = self.reply(spec.prompt)
        if text.startswith("FAIL"):
            return RunOutcome("failed", 1, result={"result": text})
        return RunOutcome("succeeded", 0, result={"result": text})


@pytest.fixture
def agent_reply(container):
    def install(reply: Callable[[str], str]) -> Scripted:
        fake = Scripted(reply)
        container.runs.runtime = fake
        return fake

    return install


async def _agent(client, name: str) -> str:
    r = await client.post("/api/agents", json={"name": name, "role": name})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _process(client, spec: dict) -> str:
    pid = (await client.post("/api/processes", json={"name": spec["name"]})).json()["id"]
    r = await client.put(f"/api/processes/{pid}", json=spec)
    await _pub(client, pid)
    assert r.status_code == 200, r.text
    assert r.json()["ready"], r.json()["issues"]
    return pid


def _task(sid: str, pool: str = "a", **extra) -> dict:
    return {"id": sid, "pool": pool, "kind": "task", "title": sid.capitalize(), **extra}


def _end(pool: str = "a") -> dict:
    return {"id": "end", "pool": pool, "kind": "end", "title": "Koniec"}


def _edge(i: int, source: str, target: str, **extra) -> dict:
    return {"id": f"e{i}", "source": source, "target": target, **extra}


async def _start(client, container, pid: str, text: str = "") -> str:
    r = await client.post("/api/process-runs", json={"process_id": pid, "input": text})
    assert r.status_code == 201, r.text
    run_id = r.json()["id"]
    await container.engine.wait(run_id)
    return run_id


async def _run(client, run_id: str) -> dict:
    return (await client.get(f"/api/process-runs/{run_id}")).json()


async def _complete(client, container, task: dict, run_id: str, **body) -> dict:
    r = await client.post(f"/api/tasks/{task['id']}/complete", json=body)
    assert r.status_code == 200, r.text
    await container.engine.wait(run_id)
    return r.json()


async def test_linear_process_passes_results_to_next_agent(client, container, agent_reply):
    fake = agent_reply(lambda p: "Wynik analizy: 42" if "Twój krok: „Analiza”" in p else "Gotowe")
    agent = await _agent(client, "Analityk")
    pid = await _process(
        client,
        {
            "name": "Liniowy",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("analiza", instructions="Zbadaj"), _task("raport"), _end()],
            "edges": [_edge(1, "analiza", "raport"), _edge(2, "raport", "end")],
            "start": "analiza",
        },
    )
    run_id = await _start(client, container, pid, "Temat: budżet")
    run = await _run(client, run_id)
    assert run["status"] == "succeeded" and run["result"] == "Gotowe"
    assert [s["title"] for s in run["steps"]] == ["Analiza", "Raport", "Koniec"]
    assert "Temat: budżet" in fake.prompts[0] and "Zbadaj" in fake.prompts[0]
    assert "Wynik analizy: 42" in fake.prompts[1]  # kolejny agent widzi wynik poprzedniego
    assert run["steps"][0]["agent"]["name"] == "Analityk"


async def test_process_with_issues_cannot_start(client, container, agent_reply):
    agent_reply(lambda p: "x")
    pid = (await client.post("/api/processes", json={"name": "Pusty"})).json()["id"]
    r = await client.post("/api/process-runs", json={"process_id": pid})
    assert r.status_code == 409 and r.json()["error"]["code"] == "processes.not_published"


async def test_agent_question_waits_for_human_and_resumes_session(client, container, agent_reply):
    def reply(p: str) -> str:
        return (
            "Dokończone z budżetem 10"
            if "Odpowiedź człowieka" in p
            else "Mam wstęp.\nPYTANIE: Jaki budżet?"
        )

    fake = agent_reply(reply)
    agent = await _agent(client, "BA")
    pid = await _process(
        client,
        {
            "name": "Pytanie",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("analiza", ask_human=True), _end()],
            "edges": [_edge(1, "analiza", "end")],
            "start": "analiza",
        },
    )
    run_id = await _start(client, container, pid)
    run = await _run(client, run_id)
    assert run["status"] == "waiting_human"
    [task] = run["tasks"]
    assert task["kind"] == "question" and task["body"] == "Jaki budżet?"
    empty = await client.post(f"/api/tasks/{task['id']}/complete", json={"text": " "})
    assert empty.status_code == 422
    await _complete(client, container, task, run_id, text="10 tys.")
    run = await _run(client, run_id)
    assert run["status"] == "succeeded" and run["result"] == "Dokończone z budżetem 10"
    assert "10 tys." in fake.prompts[1]
    again = await client.post(f"/api/tasks/{task['id']}/complete", json={"text": "x"})
    assert again.status_code == 409


async def test_human_rejection_returns_notes_then_approval_moves_on(client, container, agent_reply):
    n = {"v": 0}

    def reply(p: str) -> str:
        n["v"] += 1
        return f"Wersja {n['v']}"

    fake = agent_reply(reply)
    agent = await _agent(client, "Dev")
    pid = await _process(
        client,
        {
            "name": "Akceptacja",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("kod", approval=True), _end()],
            "edges": [_edge(1, "kod", "end")],
            "start": "kod",
        },
    )
    run_id = await _start(client, container, pid)
    [task] = (await _run(client, run_id))["tasks"]
    assert task["kind"] == "approval" and task["body"] == "Wersja 1"
    no_notes = await client.post(f"/api/tasks/{task['id']}/complete", json={"decision": "reject"})
    assert no_notes.status_code == 422
    await _complete(client, container, task, run_id, decision="reject", text="Dodaj testy")
    assert "Dodaj testy" in fake.prompts[1] and "Wersja 1" in fake.prompts[1]
    [task2] = (await _run(client, run_id))["tasks"]
    assert task2["body"] == "Wersja 2"
    await _complete(client, container, task2, run_id, decision="approve")
    run = await _run(client, run_id)
    assert run["status"] == "succeeded" and run["result"] == "Wersja 2"
    assert [s["status"] for s in run["steps"]][:2] == ["rejected", "done"]


async def test_reviewer_agent_sends_work_back_via_rework_edge(client, container, agent_reply):
    calls = {"review": 0}

    def reply(p: str) -> str:
        if "Twój krok: „Recenzja”" in p:
            calls["review"] += 1
            return (
                "Za mało.\nWERDYKT: ODRZUCONE brak testów"
                if calls["review"] == 1
                else "Dobrze.\nWERDYKT: OK"
            )
        return "Kod v2" if "brak testów" in p else "Kod v1"

    fake = agent_reply(reply)
    dev, rev = await _agent(client, "Dev"), await _agent(client, "Rec")
    pid = await _process(
        client,
        {
            "name": "Recenzja",
            "pools": [{"id": "a", "agent_id": dev}, {"id": "r", "agent_id": rev}],
            "steps": [_task("kod"), _task("recenzja", "r"), _end("r")],
            "edges": [
                _edge(1, "kod", "recenzja"),
                _edge(2, "recenzja", "end"),
                _edge(3, "recenzja", "kod", kind="rework"),
            ],
            "start": "kod",
        },
    )
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "succeeded"
    titles = [s["title"] for s in run["steps"]]
    assert titles == ["Kod", "Recenzja", "Kod", "Recenzja", "Koniec"]
    assert "brak testów" in fake.prompts[2] and "Kod v1" in fake.prompts[2]
    assert "WERDYKT" in fake.prompts[1]  # recenzent zna umowę


async def test_exhausted_rounds_hand_decision_to_human(client, container, agent_reply):
    agent_reply(lambda p: "Zawsze źle")
    agent = await _agent(client, "Dev")
    pid = await _process(
        client,
        {
            "name": "Limit",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("kod", approval=True, max_rounds=1), _end()],
            "edges": [_edge(1, "kod", "end")],
            "start": "kod",
        },
    )
    run_id = await _start(client, container, pid)
    [t1] = (await _run(client, run_id))["tasks"]
    await _complete(client, container, t1, run_id, decision="reject", text="Popraw")
    [t2] = (await _run(client, run_id))["tasks"]
    await _complete(client, container, t2, run_id, decision="reject", text="Nadal źle")
    [final] = (await _run(client, run_id))["tasks"]
    assert final["final"] and "Limit poprawek" in final["body"]
    await _complete(client, container, final, run_id, decision="reject")
    run = await _run(client, run_id)
    assert run["status"] == "failed" and "zatrzymany" in run["error"]
    assert run["tasks"] == []


async def test_manual_task_collects_form_and_feeds_next_step(client, container, agent_reply):
    fake = agent_reply(lambda p: "Przyjęto")
    agent = await _agent(client, "Księgowy")
    form = {
        "sections": [
            {
                "fields": [
                    {"label": "Kwota", "type": "number"},
                    {"label": "Typ", "type": "choice", "options": ["A", "B"]},
                ]
            }
        ]
    }
    pid = await _process(
        client,
        {
            "name": "Manualny",
            "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
            "steps": [
                {
                    "id": "dane",
                    "pool": "system",
                    "kind": "manual",
                    "title": "Dane",
                    "instructions": "Uzupełnij",
                    "form": form,
                },
                _task("zapisz"),
                _end(),
            ],
            "edges": [_edge(1, "dane", "zapisz"), _edge(2, "zapisz", "end")],
            "start": "dane",
        },
    )
    run_id = await _start(client, container, pid)
    run = await _run(client, run_id)
    [task] = run["tasks"]
    assert task["kind"] == "manual" and task["body"] == "Uzupełnij"
    assert [f["key"] for f in task["form"]["sections"][0]["fields"]] == ["kwota", "typ"]
    bad = await client.post(f"/api/tasks/{task['id']}/complete", json={"values": {"kwota": "abc"}})
    assert bad.status_code == 422 and len(bad.json()["error"]["issues"]) == 2
    await _complete(client, container, task, run_id, values={"kwota": "12,5", "typ": "B"})
    run = await _run(client, run_id)
    assert run["status"] == "succeeded"
    assert "- Kwota: 12.5" in fake.prompts[0] and "- Typ: B" in fake.prompts[0]


async def test_gate_agent_picks_branch(client, container, agent_reply):
    def reply(p: str) -> str:
        return "2" if "Którą drogą" in p or "Możliwe drogi" in p else "ok"

    fake = agent_reply(reply)
    agent = await _agent(client, "Agent A")
    pid = await _process(
        client,
        {
            "name": "Bramka",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [
                {
                    "id": "g",
                    "pool": "a",
                    "kind": "gate",
                    "title": "Wybór",
                    "instructions": "Co dalej?",
                },
                _task("tak"),
                _task("nie"),
                _end(),
            ],
            "edges": [
                _edge(1, "g", "tak", condition="pilne"),
                _edge(2, "g", "nie", condition="zwykłe"),
                _edge(3, "tak", "end"),
                _edge(4, "nie", "end"),
            ],
            "start": "g",
        },
    )
    run = await _run(client, await _start(client, container, pid))
    assert [s["title"] for s in run["steps"]] == ["Wybór", "Nie", "Koniec"]
    assert run["steps"][0]["note"] == "zwykłe" and "1. pilne" in fake.prompts[0]


async def test_wait_resumes_after_time(client, container, agent_reply):
    agent_reply(lambda p: "po czekaniu")
    agent = await _agent(client, "Agent A")
    pid = await _process(
        client,
        {
            "name": "Czekanie",
            "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
            "steps": [
                {"id": "w", "pool": "system", "kind": "wait", "title": "Chwila", "wait_minutes": 5},
                _task("potem"),
                _end(),
            ],
            "edges": [_edge(1, "w", "potem"), _edge(2, "potem", "end")],
            "start": "w",
        },
    )
    run_id = await _start(client, container, pid)
    assert (await _run(client, run_id))["status"] == "waiting_time"
    assert await container.engine.tick() == 0  # za wcześnie
    async with container.db.sessionmaker() as s:
        await s.execute(update(ProcessRun).values(wake_at=utcnow() - timedelta(seconds=1)))
        await s.commit()
    assert await container.engine.tick() == 1
    await container.engine.wait(run_id)
    assert (await _run(client, run_id))["status"] == "succeeded"


async def test_step_failure_goes_to_error_path(client, container, agent_reply):
    seen: list[str] = []

    def reply(p: str) -> str:
        seen.append(p)
        return "FAIL" if "Twój krok: „Ryzyko”" in p else "Obsłużone"

    agent_reply(reply)
    a, b = await _agent(client, "Agent A"), await _agent(client, "Agent B")
    pid = await _process(
        client,
        {
            "name": "Błąd",
            "pools": [{"id": "a", "agent_id": a}, {"id": "err", "agent_id": b, "error": True}],
            "steps": [
                _task("ryzyko"),
                _end(),
                _task("napraw", "err"),
                _end("err") | {"id": "end2"},
            ],
            "edges": [_edge(1, "ryzyko", "end"), _edge(2, "napraw", "end2")],
            "start": "ryzyko",
        },
    )
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "succeeded" and run["handled_error"]["step"] == "ryzyko"
    assert run["steps"][0]["status"] == "failed"
    assert "Błąd w kroku „Ryzyko”" in seen[1]


async def test_failure_without_error_path_fails_run_with_message(client, container, agent_reply):
    agent_reply(lambda p: "FAIL")
    agent = await _agent(client, "Agent A")
    pid = await _process(
        client,
        {
            "name": "Upadek",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("x"), _end()],
            "edges": [_edge(1, "x", "end")],
            "start": "x",
        },
    )
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "failed" and run["error"]


async def test_cancel_closes_waiting_tasks(client, container, agent_reply):
    agent_reply(lambda p: "Pytanie\nPYTANIE: Co dalej?")
    agent = await _agent(client, "Agent A")
    pid = await _process(
        client,
        {
            "name": "Przerwanie",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("x", ask_human=True), _end()],
            "edges": [_edge(1, "x", "end")],
            "start": "x",
        },
    )
    run_id = await _start(client, container, pid)
    [task] = (await _run(client, run_id))["tasks"]
    r = await client.post(f"/api/process-runs/{run_id}/cancel")
    assert r.status_code == 200 and r.json()["status"] == "cancelled" and r.json()["tasks"] == []
    done = await client.post(f"/api/tasks/{task['id']}/complete", json={"text": "x"})
    assert done.status_code == 409
    again = await client.post(f"/api/process-runs/{run_id}/cancel")
    assert again.status_code == 409


async def test_run_keeps_snapshot_when_process_changes(client, container, agent_reply):
    agent_reply(lambda p: "Pytanie\nPYTANIE: ?")
    agent = await _agent(client, "Agent A")
    spec = {
        "name": "Migawka",
        "pools": [{"id": "a", "agent_id": agent}],
        "steps": [_task("x", ask_human=True), _end()],
        "edges": [_edge(1, "x", "end")],
        "start": "x",
    }
    pid = await _process(client, spec)
    run_id = await _start(client, container, pid)
    started = (await _run(client, run_id))["process_version"]
    await client.put(
        f"/api/processes/{pid}", json={**spec, "steps": [_task("x", title="Inny"), _end()]}
    )
    run = await _run(client, run_id)
    assert run["process_version"] == started and run["steps"][0]["title"] == "X"
    page = (await client.get(f"/api/process-runs?process_id={pid}")).json()
    listing = page["items"]
    assert [i["id"] for i in listing] == [run_id] and listing[0]["current_title"] == "X"
    assert page["total"] == 1
    other = (await client.get("/api/process-runs?status=succeeded,failed&q=migawka")).json()
    assert other == {"items": [], "total": 0}
    hit = (
        await client.get("/api/process-runs?status=waiting_human&q=MIGAW&limit=1&offset=0")
    ).json()
    assert hit["total"] == 1 and len(hit["items"]) == 1
    # szukanie obejmuje też tytuły kroków i działa na wiele słów (każde musi pasować)
    both = (await client.get("/api/process-runs?q=migawka%20x")).json()
    assert both["total"] == 1
    assert (await client.get("/api/process-runs?q=migawka%20nieistniejace")).json()["total"] == 0


async def _failing_then_ok(client, container, agent_reply):
    calls = {"n": 0}

    def reply(p: str) -> str:
        calls["n"] += 1
        return "FAIL" if calls["n"] == 1 else "Dokończone"

    fake = agent_reply(reply)
    agent = await _agent(client, "Agent A")
    pid = await _process(
        client,
        {
            "name": "Wznowienie",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("praca", instructions="Zmień kod"), _end()],
            "edges": [_edge(1, "praca", "end")],
            "start": "praca",
        },
    )
    run_id = await _start(client, container, pid, "Zrób zmianę")
    assert (await _run(client, run_id))["status"] == "failed"
    return fake, run_id


async def test_failed_run_resumes_the_step_in_the_same_agent_session(
    client, container, agent_reply
):
    fake, run_id = await _failing_then_ok(client, container, agent_reply)
    r = await client.post(f"/api/process-runs/{run_id}/resume")
    assert r.status_code == 200 and r.json()["status"] == "running"
    await container.engine.wait(run_id)
    run = await _run(client, run_id)
    assert run["status"] == "succeeded" and run["error"] is None
    first, second = fake.specs
    assert second.resume is True and second.session_id == first.session_id
    assert second.workdir == first.workdir
    assert (
        "dokończ krok" in second.prompt and "Zmień kod" not in second.prompt
    )  # sesja pamięta zadanie
    assert [s["status"] for s in run["steps"]][:2] == ["failed", "done"]


async def test_resume_is_refused_for_finished_or_running_runs(client, container, agent_reply):
    agent_reply(lambda p: "ok")
    agent = await _agent(client, "Agent A")
    pid = await _process(
        client,
        {
            "name": "Gotowy",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("x"), _end()],
            "edges": [_edge(1, "x", "end")],
            "start": "x",
        },
    )
    run_id = await _start(client, container, pid)
    assert (await client.post(f"/api/process-runs/{run_id}/resume")).status_code == 409


async def test_restart_recovery_resumes_running_runs_and_gives_up_after_limit(
    client, container, agent_reply
):
    fake, run_id = await _failing_then_ok(client, container, agent_reply)
    # symulacja restartu serwera w trakcie pracy agenta: przebieg „w toku”, uruchomienie agenta przerwane
    async with container.db.sessionmaker() as s:
        await s.execute(update(ProcessRun).values(status="running", error=None, finished_at=None))
        await s.commit()
    assert await container.engine.recover() == 1
    await container.engine.wait(run_id)
    run = await _run(client, run_id)
    assert run["status"] == "succeeded"
    assert fake.specs[1].resume is True and "restart serwera" in fake.specs[1].prompt
    # po limicie prób bez postępu przebieg kończy się błędem
    async with container.db.sessionmaker() as s:
        row = await s.get(ProcessRun, run_id)
        assert row is not None
        row.status, row.state = "running", {**row.state, "restarts": 10}
        await s.commit()
    await container.engine.recover()
    assert (await _run(client, run_id))["status"] == "failed"


async def test_run_summary_is_given_by_human_or_generated_by_ai(client, container, agent_reply):
    agent_reply(lambda p: "ok")
    agent = await _agent(client, "Agent A")
    pid = await _process(
        client,
        {
            "name": "Podsumowanie",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("x"), _end()],
            "edges": [_edge(1, "x", "end")],
            "start": "x",
        },
    )
    own = await client.post(
        "/api/process-runs", json={"process_id": pid, "input": "Długi opis", "summary": "Moje"}
    )
    assert own.json()["summary"] == "Moje"
    auto = await client.post("/api/process-runs", json={"process_id": pid, "input": "Długi opis"})
    run_id = auto.json()["id"]
    await container.engine.wait(run_id)
    for _ in range(50):
        if (await _run(client, run_id))["summary"]:
            break
        await asyncio.sleep(0.05)
    assert (await _run(client, run_id))["summary"] == "Streszczenie"


async def _child_pair(client, agent: str, *, child_name: str = "Dziecko", **sub_extra):
    child = await _process(
        client,
        {
            "name": child_name,
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("praca", instructions="Zrób to"), _end()],
            "edges": [_edge(1, "praca", "end")],
            "start": "praca",
        },
    )
    parent = await _process(
        client,
        {
            "name": "Rodzic",
            "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
            "steps": [
                _task("przygotuj"),
                {
                    "id": "sub",
                    "pool": "system",
                    "kind": "subprocess",
                    "title": "Podproces",
                    "process_id": child,
                    **sub_extra,
                },
                _task("podsumuj"),
                _end(),
            ],
            "edges": [
                _edge(1, "przygotuj", "sub"),
                _edge(2, "sub", "podsumuj"),
                _edge(3, "podsumuj", "end"),
            ],
            "start": "przygotuj",
        },
    )
    return parent, child


async def _child_run(client, name: str = "Dziecko") -> dict:
    items = (await client.get("/api/process-runs")).json()["items"]
    return next(r for r in items if r["name"] == name)


async def test_subprocess_result_flows_to_parent_next_step(client, container, agent_reply):
    fake = agent_reply(lambda p: "Wynik podprocesu: 7" if "Zrób to" in p else "Gotowe")
    agent = await _agent(client, "Analityk")
    parent, _ = await _child_pair(client, agent, instructions="Dane od rodzica")
    run_id = await _start(client, container, parent, "Start")
    child = await _child_run(client)
    await container.engine.wait(child["id"])
    await container.engine.wait(run_id)
    run = await _run(client, run_id)
    assert run["status"] == "succeeded"
    assert "Dane od rodzica" in (await _run(client, child["id"]))["input"]
    assert any("Wynik podprocesu: 7" in p for p in fake.prompts[2:])  # kolejny krok widzi wynik


CHILD_INPUTS = {
    "sections": [
        {
            "fields": [
                {"label": "Klient", "type": "text", "required": True, "help": "Nazwa firmy"},
                {"label": "Kwota", "type": "number", "required": False, "help": "Kwota w PLN"},
            ]
        }
    ]
}


async def _helper_pair(client, agent: str, **sub_extra):
    child = await _process(
        client,
        {
            "name": "Pomocniczy",
            "trigger": {"kind": "process"},
            "inputs": CHILD_INPUTS,
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("praca", instructions="Zrób to"), _end()],
            "edges": [_edge(1, "praca", "end")],
            "start": "praca",
        },
    )
    parent = await _process(
        client,
        {
            "name": "Rodzic",
            "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
            "steps": [
                _task("przygotuj"),
                {
                    "id": "sub",
                    "pool": "system",
                    "kind": "subprocess",
                    "title": "Podproces",
                    "process_id": child,
                    **sub_extra,
                },
                _end(),
            ],
            "edges": [_edge(1, "przygotuj", "sub"), _edge(2, "sub", "end")],
            "start": "przygotuj",
        },
    )
    return parent, child


def _params_reply(answer: str):
    def reply(p: str) -> str:
        if "Zbuduj wartości parametrów" in p:
            return answer
        return "Klient Acme zamówił za 1200 zł" if "Przygotuj" in p else "Gotowe"

    return reply


async def test_subprocess_params_from_sources_and_ai_hint(client, container, agent_reply):
    fake = agent_reply(_params_reply('{"kwota": 1200}'))
    agent = await _agent(client, "Analityk")
    parent, _ = await _helper_pair(
        client, agent, param_map={"klient": "const:Acme", "kwota": "ask:kwota z poprzedniego kroku"}
    )
    run_id = await _start(client, container, parent)
    child = await _child_run(client, "Pomocniczy")
    await container.engine.wait(child["id"])
    await container.engine.wait(run_id)
    assert (await _run(client, run_id))["status"] == "succeeded"
    child_input = (await _run(client, child["id"]))["input"]
    assert "Acme" in child_input and "1200" in child_input
    ask = next(p for p in fake.prompts if "Zbuduj wartości parametrów" in p)
    assert "kwota: Kwota" in ask and "Kwota w PLN" in ask and "kwota z poprzedniego kroku" in ask
    assert "klient:" not in ask  # parametr ze źródła nie trafia do AI
    assert "Jesteś agentem „Analityk”" in ask


async def test_subprocess_params_from_prompt_only(client, container, agent_reply):
    agent_reply(_params_reply('Oto:\n```json\n{"klient": "Beta", "kwota": 5}\n```'))
    agent = await _agent(client, "Analityk")
    parent, _ = await _helper_pair(client, agent, param_prompt="Przekaż dane klienta")
    run_id = await _start(client, container, parent)
    child = await _child_run(client, "Pomocniczy")
    await container.engine.wait(child["id"])
    await container.engine.wait(run_id)
    assert (await _run(client, run_id))["status"] == "succeeded"
    assert "Beta" in (await _run(client, child["id"]))["input"]


async def test_subprocess_bad_ai_params_fail_step(client, container, agent_reply):
    agent_reply(_params_reply("nie wiem"))
    agent = await _agent(client, "Analityk")
    parent, _ = await _helper_pair(client, agent, param_prompt="Przekaż dane klienta")
    run = await _run(client, await _start(client, container, parent))
    assert run["status"] == "failed" and "parametrów podprocesu" in (run["error"] or "")


async def test_process_only_cannot_be_started_by_hand_and_params_are_validated(client, container):
    agent = await _agent(client, "Analityk")
    parent, child = await _helper_pair(client, agent, param_map={"klient": "const:Acme"})
    r = await client.post("/api/process-runs", json={"process_id": child, "input": ""})
    assert r.status_code == 409 and r.json()["error"]["code"] == "engine.process_only"
    spec = (await client.get(f"/api/processes/{parent}")).json()["spec"]
    sub = next(s for s in spec["steps"] if s["id"] == "sub")
    sub["param_map"] = {"stare": "const:x"}
    codes = {
        i["code"]
        for i in (await client.put(f"/api/processes/{parent}", json=spec)).json()["issues"]
    }
    assert {"processes.subprocess_params_changed", "processes.subprocess_params_missing"} <= codes


async def test_subprocess_in_agent_pool_runs_the_same(client, container, agent_reply):
    agent_reply(lambda p: "Wynik podprocesu: 7" if "Zrób to" in p else "Gotowe")
    agent = await _agent(client, "Analityk")
    parent, _ = await _child_pair(client, agent)
    spec = (await client.get(f"/api/processes/{parent}")).json()["spec"]
    for st in spec["steps"]:
        if st["id"] == "sub":
            st["pool"] = "a"  # bloczek w torze agenta: tylko układ
    spec["pools"] = [p for p in spec["pools"] if not p.get("system")]
    r = await client.put(f"/api/processes/{parent}", json=spec)
    assert r.json()["ready"], r.json()["issues"]
    await _pub(client, parent)
    run_id = await _start(client, container, parent)
    await container.engine.wait((await _child_run(client))["id"])
    await container.engine.wait(run_id)
    assert (await _run(client, run_id))["status"] == "succeeded"


async def test_subprocess_failure_fails_parent_step(client, container, agent_reply):
    agent_reply(lambda p: "FAIL boom" if "Zrób to" in p else "ok")
    agent = await _agent(client, "Analityk")
    parent, _ = await _child_pair(client, agent)
    run_id = await _start(client, container, parent)
    await container.engine.wait((await _child_run(client))["id"])
    await container.engine.wait(run_id)
    run = await _run(client, run_id)
    assert run["status"] == "failed" and "Podproces" in (run["error"] or "")


async def test_cancelling_parent_cancels_subprocess_waiting_for_human(
    client, container, agent_reply
):
    agent_reply(lambda p: "ok")
    agent = await _agent(client, "Analityk")
    child = await _process(
        client,
        {
            "name": "Dziecko",
            "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
            "steps": [
                {
                    "id": "m",
                    "pool": "system",
                    "kind": "manual",
                    "title": "Formularz",
                    "form": {"sections": [{"fields": [{"label": "A", "type": "text"}]}]},
                },
                _end(),
            ],
            "edges": [_edge(1, "m", "end")],
            "start": "m",
        },
    )
    parent = await _process(
        client,
        {
            "name": "Rodzic",
            "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
            "steps": [
                {
                    "id": "sub",
                    "pool": "system",
                    "kind": "subprocess",
                    "title": "Pod",
                    "process_id": child,
                },
                _task("potem"),
                _end(),
            ],
            "edges": [_edge(1, "sub", "potem"), _edge(2, "potem", "end")],
            "start": "sub",
        },
    )
    run_id = await _start(client, container, parent)
    await container.engine.wait((await _child_run(client))["id"])
    assert (await _run(client, run_id))["status"] == "waiting_time"  # rodzic czeka na podproces
    assert (await _child_run(client))["status"] == "waiting_human"
    assert (await client.post(f"/api/process-runs/{run_id}/cancel")).status_code == 200
    assert (await _child_run(client))["status"] == "cancelled"


async def _waiting_parent(client, container, sub_extra: dict) -> str:
    agent = await _agent(client, "Analityk")
    child = await _process(
        client,
        {
            "name": "Dziecko",
            "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
            "steps": [
                {
                    "id": "m",
                    "pool": "system",
                    "kind": "manual",
                    "title": "Formularz",
                    "form": {"sections": [{"fields": [{"label": "A", "type": "text"}]}]},
                },
                _end(),
            ],
            "edges": [_edge(1, "m", "end")],
            "start": "m",
        },
    )
    parent = await _process(
        client,
        {
            "name": "Rodzic",
            "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
            "steps": [
                {
                    "id": "sub",
                    "pool": "system",
                    "kind": "subprocess",
                    "title": "Pod",
                    "process_id": child,
                    **sub_extra,
                },
                _end(),
            ],
            "edges": [_edge(1, "sub", "end")],
            "start": "sub",
        },
    )
    run_id = await _start(client, container, parent)
    await container.engine.wait((await _child_run(client))["id"])
    return run_id


async def test_subprocess_without_limit_waits_indefinitely(client, container, agent_reply):
    agent_reply(lambda p: "ok")
    run_id = await _waiting_parent(client, container, {})
    async with container.db.sessionmaker() as s:
        run = await s.get(ProcessRun, run_id)
        assert run is not None and run.wake_at is None and run.status == "waiting_time"
    assert await container.engine.tick() == 0
    assert (await _run(client, run_id))["status"] == "waiting_time"


async def test_subprocess_with_limit_fails_after_timeout(client, container, agent_reply):
    agent_reply(lambda p: "ok")
    run_id = await _waiting_parent(client, container, {"timeout_minutes": 1})
    past = utcnow() - timedelta(seconds=1)
    async with container.db.sessionmaker() as s:
        row = await s.get(ProcessRun, run_id)
        assert row is not None
        state = copy.deepcopy(row.state)
        state["pending"]["deadline"] = past.isoformat()
        row.state, row.wake_at = state, past
        await s.commit()
    assert await container.engine.tick() == 1
    await container.engine.wait(run_id)
    run = await _run(client, run_id)
    assert run["status"] == "failed" and "czasie" in (run["error"] or "")


async def test_subprocess_cycle_and_self_call_are_rejected(client, container, agent_reply):
    agent = await _agent(client, "Analityk")
    parent, child = await _child_pair(client, agent)
    # dziecko wołające rodzica → cykl
    r = await client.get(f"/api/processes/{child}")
    spec = r.json()["spec"] if "spec" in r.json() else r.json()
    spec["pools"].append(
        {"id": "system", "name": "", "system": True, "agent_id": None, "error": False}
    )
    spec["steps"].insert(
        0,
        {
            "id": "wolaj",
            "pool": "system",
            "kind": "subprocess",
            "title": "W górę",
            "process_id": parent,
        },
    )
    spec["edges"].append(_edge(9, "wolaj", "praca"))
    spec["start"] = "wolaj"
    spec.pop("id", None)
    put = await client.put(
        f"/api/processes/{child}",
        json={
            k: spec[k]
            for k in ("name", "description", "pools", "steps", "edges", "start", "trigger")
            if k in spec
        },
    )
    assert put.status_code == 200, put.text
    codes = {i["code"] for i in put.json()["issues"]}
    assert "processes.subprocess_cycle" in codes and not put.json()["ready"]
    selfcall = dict(
        spec, steps=[dict(s, process_id=child) if s["id"] == "wolaj" else s for s in spec["steps"]]
    )
    put = await client.put(
        f"/api/processes/{child}",
        json={
            k: selfcall[k]
            for k in ("name", "description", "pools", "steps", "edges", "start", "trigger")
            if k in selfcall
        },
    )
    assert "processes.subprocess_self" in {i["code"] for i in put.json()["issues"]}


async def test_delete_runs_only_finished_and_removes_dependents(client, container, agent_reply):
    agent_reply(lambda p: "ok")
    agent = await _agent(client, "Analityk")
    done_pid = await _process(
        client,
        {
            "name": "Krótki",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("a1"), _end()],
            "edges": [_edge(1, "a1", "end")],
            "start": "a1",
        },
    )
    finished = await _start(client, container, done_pid)
    assert (await _run(client, finished))["status"] == "succeeded"
    waiting_pid = await _process(
        client,
        {
            "name": "Czeka",
            "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
            "steps": [
                {"id": "w", "pool": "system", "kind": "wait", "title": "Czekaj", "wait_minutes": 5},
                _end(),
            ],
            "edges": [_edge(1, "w", "end")],
            "start": "w",
        },
    )
    active = await _start(client, container, waiting_pid)
    assert (await _run(client, active))["status"] == "waiting_time"
    r = await client.post("/api/process-runs/delete", json={"ids": [finished, active]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "engine.run_active"
    assert (
        await client.get(f"/api/process-runs/{finished}")
    ).status_code == 200  # nic nie usunięto
    assert (await client.delete(f"/api/process-runs/{active}")).status_code == 409
    assert (await client.delete(f"/api/process-runs/{finished}")).status_code == 204
    assert (await client.get(f"/api/process-runs/{finished}")).status_code == 404
    assert (await client.delete(f"/api/process-runs/{finished}")).status_code == 404
    await client.post(f"/api/process-runs/{active}/cancel")
    r = await client.post("/api/process-runs/delete", json={"ids": [active]})
    assert r.status_code == 200 and r.json()["deleted"] == [active]


async def test_run_detail_has_step_metrics_and_totals_match(client, container):
    class Metered(Scripted):
        async def run(self, spec, on_event, cancel):  # type: ignore[no-untyped-def]
            out = await super().run(spec, on_event, cancel)
            if out.result and out.result.get("result") != "Streszczenie":
                out.result.update(
                    {
                        "cost_usd": 0.01,
                        "num_turns": 2,
                        "usage": {"input_tokens": 500, "output_tokens": 200},
                    }
                )
            return out

    container.runs.runtime = Metered(lambda p: "ok")
    agent = await _agent(client, "Analityk")
    pid = await _process(
        client,
        {
            "name": "Metryki",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("a1"), _task("a2"), _end()],
            "edges": [_edge(1, "a1", "a2"), _edge(2, "a2", "end")],
            "start": "a1",
        },
    )
    run = await _run(client, await _start(client, container, pid))
    agent_steps = [s for s in run["steps"] if s["kind"] == "task"]
    assert all(
        s["metrics"]["input_tokens"] == 500 and s["metrics"]["num_turns"] == 2 for s in agent_steps
    )
    assert run["metrics"]["input_tokens"] == 1000 and run["metrics"]["output_tokens"] == 400
    assert run["metrics"]["cost_usd"] == pytest.approx(0.02)
    end = next(s for s in run["steps"] if s["kind"] == "end")
    assert "input_tokens" not in end["metrics"]  # brak pomiaru ≠ zero
    agg = (await client.get("/api/runs/metrics", params={"agent_id": agent})).json()
    assert agg["runs"] == 2 and agg["input_tokens"] == 1000


async def _review_process(client, agent: str, fields: list[dict], **form_extra) -> str:
    return await _process(
        client,
        {
            "name": "Akceptacja",
            "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
            "steps": [
                _task("zbierz"),
                {
                    "id": "podglad",
                    "pool": "system",
                    "kind": "review",
                    "title": "Sprawdź dane",
                    "form": {"sections": [{"fields": fields}], **form_extra},
                },
                _end(),
            ],
            "edges": [_edge(1, "zbierz", "podglad"), _edge(2, "podglad", "end")],
            "start": "zbierz",
        },
    )


async def test_review_prefills_from_previous_steps_and_asks_human_when_unsure(
    client, container, agent_reply
):
    def reply(p: str) -> str:
        if "Pole: Kategoria" in p:
            return "BRAK"
        if "Pole: Pilność" in p:
            return "Wysoka"
        return "Raport: https://example.com/raport.pdf kwota 120,5"

    agent_reply(reply)
    agent = await _agent(client, "Analityk")
    pid = await _review_process(
        client,
        agent,
        [
            {
                "label": "Raport",
                "type": "textarea",
                "source": "step",
                "step": "zbierz",
                "part": "summary",
                "editable": False,
            },
            {"label": "Adres", "type": "text", "source": "step", "step": "zbierz", "part": "link"},
            {
                "label": "Stała",
                "type": "text",
                "source": "const",
                "value": "Z góry",
                "editable": False,
            },
            {"label": "Wstęp", "type": "info", "ai": True, "prompt": "Podsumuj raport"},
            {
                "label": "Kategoria",
                "type": "choice",
                "options": ["A", "B"],
                "ai": True,
                "source": "step",
                "step": "zbierz",
            },
            {
                "label": "Pilność",
                "type": "choice",
                "options": ["Wysoka", "Niska"],
                "ai": True,
                "source": "step",
                "step": "zbierz",
            },
        ],
    )
    run_id = await _start(client, container, pid)
    tasks = (await client.get("/api/tasks")).json()["items"]
    task = next(t for t in tasks if t["kind"] == "review")
    assert task["prefill"]["adres"] == "https://example.com/raport.pdf"
    assert task["prefill"]["stala"] == "Z góry" and task["prefill"]["pilnosc"] == "Wysoka"
    assert task["undecided"] == ["kategoria"]  # AI nie miało pewności — „wymaga decyzji”
    assert "Raport:" in task["prefill"]["wstep"]  # tekst informacyjny wygenerowany przez AI
    # wymagane pole bez decyzji człowieka nie przejdzie
    r = await client.post(
        f"/api/tasks/{task['id']}/complete", json={"decision": "approve", "values": {}}
    )
    assert r.status_code == 422
    # pole tylko do odczytu: próba zmiany jest ignorowana, wartość pochodzi z serwera
    r = await client.post(
        f"/api/tasks/{task['id']}/complete",
        json={"decision": "approve", "values": {"stala": "Podmiana", "kategoria": "B"}},
    )
    assert r.status_code == 200, r.text
    await container.engine.wait(run_id)
    run = await _run(client, run_id)
    assert run["status"] == "succeeded"
    review = next(s for s in run["steps"] if s["kind"] == "review")
    assert "Stała: Z góry" in review["output"] and "Kategoria: B" in review["output"]


async def test_system_pool_ai_uses_model_from_settings(client, container, agent_reply):
    fake = agent_reply(lambda p: "A" if "Pole: Kategoria" in p else "Raport")
    agent = await _agent(client, "Analityk")
    await client.put("/api/settings/runtime.assist_model", json={"value": "sonnet"})
    field = {
        "label": "Kategoria",
        "type": "choice",
        "options": ["A", "B"],
        "ai": True,
        "source": "step",
        "step": "zbierz",
    }
    pid = await _review_process(client, agent, [field])

    def fill_model() -> str | None:
        return next(x.model for x in reversed(fake.specs) if "Pole: Kategoria" in x.prompt)

    await _start(client, container, pid)
    assert fill_model() == "sonnet"  # bez wyboru: model Asystenta AI
    put = await client.put("/api/settings/processes.system_runtime", json={"value": "claude-cli"})
    assert put.status_code == 200, put.text
    await client.put("/api/settings/processes.system_model", json={"value": "opus"})
    await _start(client, container, pid)
    assert fill_model() == "opus"  # pool systemowy: własny wykonawca i model
    await client.post("/api/forms/assist-text", json={"instruction": "Popraw", "text": "x"})
    assert fake.specs[-1].model == "sonnet"  # asystent pól zostaje przy swoim modelu


async def test_review_reject_requires_notes_and_fails_step(client, container, agent_reply):
    agent_reply(lambda p: "Dane")
    agent = await _agent(client, "Analityk")
    pid = await _review_process(
        client,
        agent,
        [{"label": "Dane", "type": "text", "source": "step", "step": "zbierz", "part": "summary"}],
        read_only=True,
    )
    run_id = await _start(client, container, pid)
    task = next(
        t for t in (await client.get("/api/tasks")).json()["items"] if t["kind"] == "review"
    )
    assert (
        await client.post(f"/api/tasks/{task['id']}/complete", json={"decision": "reject"})
    ).status_code == 422
    r = await client.post(
        f"/api/tasks/{task['id']}/complete", json={"decision": "reject", "text": "Błędne"}
    )
    assert r.status_code == 200
    await container.engine.wait(run_id)
    run = await _run(client, run_id)
    assert run["status"] == "failed" and "Błędne" in (run["error"] or "")


async def test_review_source_must_point_to_existing_step(client, agent_reply):
    agent = await _agent(client, "Analityk")
    pid = (await client.post("/api/processes", json={"name": "Zły"})).json()["id"]
    spec = {
        "name": "Zły",
        "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
        "steps": [
            {
                "id": "p",
                "pool": "system",
                "kind": "review",
                "title": "P",
                "form": {
                    "sections": [
                        {
                            "fields": [
                                {"label": "X", "type": "text", "source": "step", "step": "nie_ma"}
                            ]
                        }
                    ]
                },
            },
            _end(),
        ],
        "edges": [_edge(1, "p", "end")],
        "start": "p",
    }
    r = await client.put(f"/api/processes/{pid}", json=spec)
    await _pub(client, pid)
    assert "processes.review_source" in {i["code"] for i in r.json()["issues"]}


async def test_process_inputs_are_validated_and_reach_agents(client, container, agent_reply):
    fake = agent_reply(lambda p: "ok")
    agent = await _agent(client, "Analityk")
    pid = (await client.post("/api/processes", json={"name": "Z parametrami"})).json()["id"]
    spec = {
        "name": "Z parametrami",
        "pools": [{"id": "a", "agent_id": agent}],
        "steps": [_task("k1"), _end()],
        "edges": [_edge(1, "k1", "end")],
        "start": "k1",
        "inputs": {
            "sections": [
                {
                    "fields": [
                        {"label": "Klient", "type": "text", "required": True},
                        {"label": "Kwota", "type": "number", "required": False},
                    ]
                }
            ]
        },
        "trigger": {"kind": "event", "event": "co_rano", "params": {"klient": "ACME"}},
    }
    r = await client.put(f"/api/processes/{pid}", json=spec)
    await _pub(client, pid)
    assert r.status_code == 200 and r.json()["ready"], r.text
    bad = await client.post("/api/process-runs", json={"process_id": pid, "values": {}})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "engine.bad_inputs"
    ok = await client.post(
        "/api/process-runs",
        json={"process_id": pid, "input": "Zadanie", "values": {"klient": "ACME", "kwota": "12,5"}},
    )
    assert ok.status_code == 201, ok.text
    await container.engine.wait(ok.json()["id"])
    assert (
        "Klient: ACME" in fake.prompts[0]
        and "Kwota: 12.5" in fake.prompts[0]
        and "Zadanie" in fake.prompts[0]
    )
    # parametr startu wskazujący nieistniejący parametr procesu blokuje uruchomienie
    spec["trigger"]["params"] = {"nie_ma": "x"}
    r = await client.put(f"/api/processes/{pid}", json=spec)
    await _pub(client, pid)
    assert "processes.trigger_param" in {i["code"] for i in r.json()["issues"]}


async def test_saved_process_with_legacy_public_key_still_loads(client, agent_reply):
    agent_reply(lambda p: "ok")
    agent = await _agent(client, "Przyjmujący")
    pid = (await client.post("/api/processes", json={"name": "Stary formularz"})).json()["id"]
    spec = {
        "name": "Stary formularz",
        "pools": [{"id": "a", "agent_id": agent}],
        "steps": [_task("k1"), _end()],
        "edges": [_edge(1, "k1", "end")],
        "start": "k1",
        "public": {"enabled": True, "slug": "zgloszenie", "success": "Dziękujemy"},
    }
    r = await client.put(f"/api/processes/{pid}", json=spec)
    assert r.status_code == 200 and "public" not in r.json()["spec"], r.text
    assert (await client.get("/api/public/processes/zgloszenie")).status_code == 404


async def test_manual_and_chat_start_record_source(client, container, agent_reply):
    agent_reply(lambda p: "ok")
    agent = await _agent(client, "Analityk")
    pid = await _process(
        client,
        {
            "name": "Zródło",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("k1"), _end()],
            "edges": [_edge(1, "k1", "end")],
            "start": "k1",
        },
    )
    chat = await client.post("/api/process-runs", json={"process_id": pid, "source": "chat"})
    assert chat.json()["source"]["kind"] == "chat"
    manual = await client.post("/api/process-runs", json={"process_id": pid})
    assert manual.json()["source"]["kind"] == "manual"
    for r in (chat, manual):
        await container.engine.wait(r.json()["id"])


async def test_review_reject_goes_back_with_reason_and_editable_values(
    client, container, agent_reply
):
    fake = agent_reply(lambda p: "Dane v2" if "Zły adres" in p else "Dane v1")
    agent = await _agent(client, "Analityk")
    pid = await _process(
        client,
        {
            "name": "Akceptacja",
            "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
            "steps": [
                _task("zbierz"),
                {
                    "id": "podglad",
                    "pool": "system",
                    "kind": "review",
                    "title": "Sprawdź dane",
                    "form": {
                        "sections": [
                            {
                                "fields": [
                                    {
                                        "label": "Dane",
                                        "type": "text",
                                        "source": "step",
                                        "step": "zbierz",
                                        "editable": False,
                                    },
                                    {"label": "Wskazówka", "type": "text", "required": False},
                                ]
                            }
                        ]
                    },
                },
                _end(),
            ],
            "edges": [
                _edge(1, "zbierz", "podglad"),
                _edge(2, "podglad", "end"),
                _edge(3, "podglad", "zbierz", kind="rework"),
            ],
            "start": "zbierz",
        },
    )
    run_id = await _start(client, container, pid)
    task = next(
        t for t in (await client.get("/api/tasks")).json()["items"] if t["kind"] == "review"
    )
    assert task["allow_reject"] is True
    r = await client.post(
        f"/api/tasks/{task['id']}/complete",
        json={
            "decision": "reject",
            "text": "Zły adres",
            "values": {"wskazowka": "Użyj ulicy Długiej"},
        },
    )
    assert r.status_code == 200
    await container.engine.wait(run_id)
    assert "Zły adres" in fake.prompts[1] and "Wskazówka: Użyj ulicy Długiej" in fake.prompts[1]
    task2 = next(
        t for t in (await client.get("/api/tasks")).json()["items"] if t["kind"] == "review"
    )
    assert task2["id"] != task["id"] and task2["prefill"]["dane"] == "Dane v2"


async def test_review_without_reject_has_single_way_forward(client, container, agent_reply):
    agent_reply(lambda p: "Dane")
    agent = await _agent(client, "Analityk")
    pid = await _process(
        client,
        {
            "name": "Info",
            "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
            "steps": [
                _task("zbierz"),
                {
                    "id": "podglad",
                    "pool": "system",
                    "kind": "review",
                    "title": "Przeczytaj",
                    "allow_reject": False,
                    "form": {
                        "read_only": True,
                        "sections": [
                            {
                                "fields": [
                                    {
                                        "label": "Dane",
                                        "type": "text",
                                        "source": "step",
                                        "step": "zbierz",
                                    }
                                ]
                            }
                        ],
                    },
                },
                _end(),
            ],
            "edges": [_edge(1, "zbierz", "podglad"), _edge(2, "podglad", "end")],
            "start": "zbierz",
        },
    )
    run_id = await _start(client, container, pid)
    task = next(
        t for t in (await client.get("/api/tasks")).json()["items"] if t["kind"] == "review"
    )
    assert task["allow_reject"] is False
    assert (
        await client.post(
            f"/api/tasks/{task['id']}/complete", json={"decision": "reject", "text": "x"}
        )
    ).status_code == 422
    assert (await client.post(f"/api/tasks/{task['id']}/complete", json={})).status_code == 200
    await container.engine.wait(run_id)
    assert (await _run(client, run_id))["status"] == "succeeded"


async def test_step_error_edge_beats_pool_error_path(client, container, agent_reply):
    seen: list[str] = []

    def reply(p: str) -> str:
        seen.append(p)
        return "FAIL" if "Twój krok: „Ryzyko”" in p else "Obsłużone"

    agent_reply(reply)
    a, b = await _agent(client, "Agent A"), await _agent(client, "Agent B")
    pid = await _process(
        client,
        {
            "name": "Przewód błędu",
            "pools": [{"id": "a", "agent_id": a}, {"id": "err", "agent_id": b, "error": True}],
            "steps": [
                _task("ryzyko"),
                _task("lokalna"),
                _end(),
                _task("pool_err", "err"),
                _end("err") | {"id": "end2"},
            ],
            "edges": [
                _edge(1, "ryzyko", "end"),
                _edge(2, "lokalna", "end"),
                _edge(3, "ryzyko", "lokalna", kind="error"),
                _edge(4, "pool_err", "end2"),
            ],
            "start": "ryzyko",
        },
    )
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "succeeded" and run["handled_error"]["step"] == "ryzyko"
    titles = [s["title"] for s in run["steps"]]
    assert "Lokalna" in titles and "Pool_err" not in titles
    assert "Błąd w kroku „Ryzyko”" in seen[1]


async def test_error_edge_loop_is_limited_by_max_rounds(client, container, agent_reply):
    agent_reply(lambda p: "FAIL" if "Twój krok: „Ryzyko”" in p else "ok")
    agent = await _agent(client, "Agent A")
    pid = await _process(
        client,
        {
            "name": "Pętla błędów",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("ryzyko", max_rounds=2), _task("napraw"), _end()],
            "edges": [
                _edge(1, "ryzyko", "end"),
                _edge(2, "napraw", "ryzyko"),
                _edge(3, "ryzyko", "napraw", kind="error"),
            ],
            "start": "ryzyko",
        },
    )
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "failed"
    assert [s["title"] for s in run["steps"]].count("Ryzyko") == 3


async def test_review_after_error_edge_shows_system_data(client, container, agent_reply):
    agent_reply(lambda p: "FAIL" if "Twój krok: „Ryzyko”" in p else "ok")
    agent = await _agent(client, "Agent A")
    fields = [
        {"label": "Co się stało", "type": "text", "source": "system", "part": "error_message"},
        {"label": "Gdzie", "type": "text", "source": "system", "part": "error_step"},
        {"label": "Proces", "type": "text", "source": "system", "part": "process_name"},
        {"label": "Link", "type": "text", "source": "system", "part": "run_link"},
    ]
    pid = await _process(
        client,
        {
            "name": "Z błędem",
            "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
            "steps": [
                _task("ryzyko"),
                {
                    "id": "info",
                    "pool": "system",
                    "kind": "review",
                    "title": "Błąd",
                    "allow_reject": False,
                    "form": {"read_only": True, "sections": [{"fields": fields}]},
                },
                _end(),
            ],
            "edges": [
                _edge(1, "ryzyko", "end"),
                _edge(2, "ryzyko", "info", kind="error"),
                _edge(3, "info", "end"),
            ],
            "start": "ryzyko",
        },
    )
    run_id = await _start(client, container, pid)
    task = next(
        t for t in (await client.get("/api/tasks")).json()["items"] if t["kind"] == "review"
    )
    pre = task["prefill"]
    assert pre["gdzie"] == "Ryzyko" and pre["proces"] == "Z błędem"
    assert pre["co_sie_stalo"] and pre["link"] == f"/runs/{run_id}"


async def _error_handler_setup(client, container, agent_reply, handler_fails: bool = False):
    seen: list[str] = []

    def reply(p: str) -> str:
        seen.append(p)
        if "Twój krok: „Ryzyko”" in p:
            return "FAIL boom"
        return "FAIL obsługa" if handler_fails and "Twój krok: „Powiadom”" in p else "Powiadomiono"

    agent_reply(reply)
    agent = await _agent(client, "Agent A")
    handler = await _process(
        client,
        {
            "name": "Obsługa błędów",
            "inputs": {
                "sections": [
                    {
                        "fields": [
                            {"label": "error_message", "type": "text", "required": False},
                            {"label": "process_name", "type": "text", "required": False},
                        ]
                    }
                ]
            },
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("powiadom"), _end()],
            "edges": [_edge(1, "powiadom", "end")],
            "start": "powiadom",
        },
    )
    failing = await _process(
        client,
        {
            "name": "Zawodny",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("ryzyko"), _end()],
            "edges": [_edge(1, "ryzyko", "end")],
            "start": "ryzyko",
        },
    )
    r = await client.put(
        "/api/settings/processes.default_error_process_id", json={"value": handler}
    )
    assert r.status_code == 200, r.text
    return failing, seen


async def _runs_named(client, name: str) -> list[dict]:
    items = (await client.get("/api/process-runs")).json()["items"]
    return [r for r in items if r["name"] == name]


async def test_default_error_process_starts_with_error_data(client, container, agent_reply):
    failing, seen = await _error_handler_setup(client, container, agent_reply)
    run = await _run(client, await _start(client, container, failing))
    assert run["status"] == "failed"
    (handler_run,) = await _runs_named(client, "Obsługa błędów")
    await container.engine.wait(handler_run["id"])
    detail = await _run(client, handler_run["id"])
    assert detail["status"] == "succeeded"
    assert detail["source"]["kind"] == "error" and "Zawodny" in detail["source"]["label"]
    assert any(
        "error_message: " in p and "boom" in p and "process_name: Zawodny" in p for p in seen
    )
    assert any(f"run_id: {run['id']}" in p for p in seen)  # parametr bez pola trafia do wejścia


async def test_error_handler_failure_does_not_loop(client, container, agent_reply):
    failing, _ = await _error_handler_setup(client, container, agent_reply, handler_fails=True)
    await _start(client, container, failing)
    (handler_run,) = await _runs_named(client, "Obsługa błędów")
    await container.engine.wait(handler_run["id"])
    assert (await _run(client, handler_run["id"]))["status"] == "failed"
    assert len(await _runs_named(client, "Obsługa błędów")) == 1
    assert len((await client.get("/api/process-runs")).json()["items"]) == 2


async def test_missing_error_process_is_plain_failure_with_audit(client, container, agent_reply):
    failing, _ = await _error_handler_setup(client, container, agent_reply)
    assert (
        await client.put(
            "/api/settings/processes.default_error_process_id", json={"value": "nie-ma"}
        )
    ).status_code == 200
    run = await _run(client, await _start(client, container, failing))
    assert run["status"] == "failed" and not await _runs_named(client, "Obsługa błędów")


async def _set_error_handling(client, pid: str, **fields) -> dict:
    spec = (await client.get(f"/api/processes/{pid}")).json()["spec"]
    r = await client.put(f"/api/processes/{pid}", json={**spec, **fields})
    assert r.status_code == 200, r.text
    await _pub(client, pid)
    return r.json()


async def test_process_error_handler_overrides_default(client, container, agent_reply):
    failing, _ = await _error_handler_setup(client, container, agent_reply)
    agent = await _agent(client, "Agent B")
    own = await _process(
        client,
        {
            "name": "Własna obsługa",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("powiadom"), _end()],
            "edges": [_edge(1, "powiadom", "end")],
            "start": "powiadom",
        },
    )
    body = await _set_error_handling(
        client, failing, error_handling="process", error_process_id=own
    )
    assert body["ready"], body["issues"]
    await _start(client, container, failing)
    (own_run,) = await _runs_named(client, "Własna obsługa")
    await container.engine.wait(own_run["id"])
    assert (await _run(client, own_run["id"]))["source"]["kind"] == "error"
    assert not await _runs_named(client, "Obsługa błędów")


async def test_process_error_handling_none_starts_nothing(client, container, agent_reply):
    failing, _ = await _error_handler_setup(client, container, agent_reply)
    await _set_error_handling(client, failing, error_handling="none")
    run = await _run(client, await _start(client, container, failing))
    assert run["status"] == "failed"
    assert len((await client.get("/api/process-runs")).json()["items"]) == 1


async def test_process_error_handler_validation(client, container, agent_reply):
    failing, _ = await _error_handler_setup(client, container, agent_reply)
    spec = (await client.get(f"/api/processes/{failing}")).json()["spec"]
    r = await client.put(f"/api/processes/{failing}", json={**spec, "error_handling": "process"})
    assert "processes.error_process_missing" in {i["code"] for i in r.json()["issues"]}
    r = await client.put(
        f"/api/processes/{failing}",
        json={**spec, "error_handling": "process", "error_process_id": failing},
    )
    assert "processes.error_process_self" in {i["code"] for i in r.json()["issues"]}
    draft = (await client.post("/api/processes", json={"name": "Szkic"})).json()["id"]
    r = await client.put(
        f"/api/processes/{failing}",
        json={**spec, "error_handling": "process", "error_process_id": draft},
    )
    assert "processes.error_process_unpublished" in {i["code"] for i in r.json()["issues"]}


def _jira_process(agent: str) -> dict:
    table = {
        "label": "Zadania",
        "type": "table",
        "source": "step",
        "step": "zbierz",
        "part": "table",
        "select": "one",
        "columns": [{"label": "Klucz"}, {"label": "Tytuł"}],
    }
    chosen = {
        "label": "Wybrane",
        "type": "text",
        "source": "step",
        "step": "wybierz",
        "part": "field",
        "field": "zadania",
        "editable": False,
    }
    more = {"label": "Dodatkowe", "type": "textarea", "required": False}
    return {
        "name": "Zadania z Jiry",
        "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
        "steps": [
            _task("zbierz"),
            {
                "id": "g",
                "pool": "a",
                "kind": "gate",
                "title": "Są zadania?",
                "instructions": "Czy tabela ma wiersze?",
            },
            {
                "id": "wybierz",
                "pool": "system",
                "kind": "manual",
                "title": "Wybierz",
                "form": {"sections": [{"fields": [table]}]},
            },
            {
                "id": "info",
                "pool": "system",
                "kind": "manual",
                "title": "Szczegóły",
                "form": {"sections": [{"fields": [chosen, more]}]},
            },
            _task("koduj"),
            _end(),
        ],
        "edges": [
            _edge(1, "zbierz", "g"),
            _edge(2, "g", "wybierz", condition="są zadania"),
            _edge(3, "g", "end", condition="brak zadań"),
            _edge(4, "wybierz", "info"),
            _edge(5, "info", "koduj"),
            _edge(6, "koduj", "end"),
        ],
        "start": "zbierz",
    }


async def _open_task(client, kind: str = "manual") -> dict:
    items = (await client.get("/api/tasks")).json()["items"]
    return next(t for t in items if t["kind"] == kind)


async def test_scenario_jira_table_select_row_two_screens_then_code(client, container, agent_reply):
    rows = [
        {"klucz": "KEY-1", "tytul": "Pierwsze"},
        {"klucz": "KEY-2", "tytul": "Drugie"},
    ]
    block = "```abpm-table\n" + json.dumps(rows) + "\n```"

    def reply(p: str) -> str:
        if "Rozstrzygasz" in p:
            return "1" if "KEY-1" in p else "2"
        if "Twój krok: „Koduj”" in p:
            return "MR: https://git.example/mr/7"
        return f"Znalazłem 2 zadania\n{block}"

    fake = agent_reply(reply)
    agent = await _agent(client, "Analityk")
    pid = await _process(client, _jira_process(agent))
    run_id = await _start(client, container, pid)
    first = await _open_task(client)
    assert first["prefill"]["zadania"] == rows and first["title"] == "Wybierz"
    # wiersze pochodzą z danych zadania: nieistniejący numer = 422, wybór bez numeru też
    bad = await client.post(f"/api/tasks/{first['id']}/complete", json={"values": {"zadania": [5]}})
    assert bad.status_code == 422
    none = await client.post(f"/api/tasks/{first['id']}/complete", json={"values": {"zadania": []}})
    assert none.status_code == 422
    ok = await client.post(f"/api/tasks/{first['id']}/complete", json={"values": {"zadania": [1]}})
    assert ok.status_code == 200
    await container.engine.wait(run_id)
    second = await _open_task(client)
    assert second["title"] == "Szczegóły" and "KEY-2" in second["prefill"]["wybrane"]
    assert "KEY-1" not in second["prefill"]["wybrane"]
    done = await client.post(
        f"/api/tasks/{second['id']}/complete", json={"values": {"dodatkowe": "Użyj gałęzi dev"}}
    )
    assert done.status_code == 200
    await container.engine.wait(run_id)
    run = await _run(client, run_id)
    assert run["status"] == "succeeded"
    coding = next(p for p in fake.prompts if "Twój krok: „Koduj”" in p)
    assert "KEY-2" in coding and "Użyj gałęzi dev" in coding
    assert "MR: https://git.example/mr/7" in run["result"]


async def test_scenario_jira_empty_table_ends_without_human_tasks(client, container, agent_reply):
    agent_reply(lambda p: "2" if "Rozstrzygasz" in p else "Nic nowego\n```abpm-table\n[]\n```")
    agent = await _agent(client, "Analityk")
    pid = await _process(client, _jira_process(agent))
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "succeeded"
    assert not (await client.get("/api/tasks")).json()["items"]


async def test_required_table_with_invalid_json_fails_step(client, container, agent_reply):
    agent_reply(lambda p: "0" if "Rozstrzygasz" in p else "Oto lista\n```abpm-table\n{zepsute\n```")
    agent = await _agent(client, "Analityk")
    spec = _jira_process(agent)
    spec["edges"][1] = _edge(2, "g", "wybierz")  # bez warunku
    spec["edges"][2] = _edge(3, "g", "end", condition="inaczej")
    pid = await _process(client, spec)
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "failed" and "tabeli" in (run["error"] or "")


async def test_review_result_is_saved_as_form_with_sources_and_table_contract(
    client, container, agent_reply
):
    rows = [{"waluta": "USD", "kurs": "3,98"}, {"waluta": "EUR", "kurs": "4,31"}]
    block = "```abpm-table\n" + json.dumps(rows) + "\n```"
    fake = agent_reply(lambda p: f"Kursy z NBP\n{block}")
    agent = await _agent(client, "Analityk")
    table = {
        "label": "Kursy walut",
        "type": "table",
        "source": "step",
        "step": "zbierz",
        "part": "table",
        "select": "none",
        "columns": [{"label": "Waluta"}, {"label": "Kurs"}],
    }
    summary = {
        "label": "Podsumowanie",
        "type": "textarea",
        "source": "step",
        "step": "zbierz",
        "part": "summary",
        "editable": False,
    }
    pid = await _review_process(client, agent, [table, summary], read_only=True)
    spec = (await client.get(f"/api/processes/{pid}")).json()["spec"]
    spec["steps"][1]["allow_reject"] = False
    assert (await client.put(f"/api/processes/{pid}", json=spec)).status_code == 200
    run_id = await _start(client, container, pid)
    # agent dostał wymóg zwrócenia tabeli o kolumnach z formularza podglądu
    assert any("```abpm-table" in p and "`waluta`" in p and "`kurs`" in p for p in fake.prompts)
    assert (await client.get("/api/results")).json()[
        "total"
    ] == 0  # zapis dopiero po zakończeniu kroku
    task = await _open_task(client, "review")
    await _complete(
        client, container, task, run_id, decision="approve", values={"kursy_walut": rows}
    )

    listing = (await client.get("/api/results")).json()
    assert listing["total"] == 1 and listing["unread"] == 1
    item = listing["items"][0]
    [folder] = listing["folders"]
    assert folder["name"] == item["process_name"]
    assert folder["count"] == 1 and folder["unread"] == 1 and folder["last"]
    assert item["title"] == "Sprawdź dane" and item["read"] is False
    detail = (await client.get(f"/api/results/{item['id']}")).json()
    assert detail["values"]["kursy_walut"] == {"rows": rows, "selected": []}
    by_key = {s["key"]: s for s in detail["sources"]}
    assert (
        by_key["kursy_walut"]["step_title"] == "Zbierz"
        or by_key["kursy_walut"]["step_id"] == "zbierz"
    )
    assert by_key["kursy_walut"]["part"] == "table"
    assert any(f["type"] == "table" for f in detail["form"]["sections"][0]["fields"])
    assert (await client.get("/api/results?q=sprawd")).json()["total"] == 1
    assert (await client.get("/api/results?q=nic")).json()["total"] == 0
    assert (await client.post(f"/api/results/{item['id']}/read")).status_code == 204
    after = (await client.get("/api/results")).json()
    assert after["unread"] == 0 and after["items"][0]["read"] is True
    assert (await client.get("/api/results/nie-ma")).status_code == 404


def test_strip_table_removes_block_from_summary():
    text = 'Wstęp\n```abpm-table\n[{"a": 1}]\n```\nKoniec'
    assert protocol.strip_table(text) == "Wstęp\n\nKoniec"
    assert protocol.strip_table("bez tabeli") == "bez tabeli"


async def test_suggest_form_from_ai_validates_and_cleans_unknown_steps(
    client, container, agent_reply
):
    reply = {
        "read_only": True,
        "sections": [
            {
                "title": "",
                "columns": 2,
                "fields": [
                    {
                        "label": "Kursy",
                        "type": "table",
                        "source": "step",
                        "step": "zbierz",
                        "part": "table",
                        "select": "none",
                        "columns": [{"label": "Waluta"}, {"label": "Kurs"}],
                    },
                    {
                        "label": "Opis",
                        "type": "textarea",
                        "source": "step",
                        "step": "nie-ma",
                        "part": "summary",
                    },
                ],
            }
        ],
    }
    fake = agent_reply(lambda p: "Oto widok:\n```json\n" + json.dumps(reply) + "\n```")
    agent = await _agent(client, "Analityk")
    pid = await _review_process(client, agent, [{"label": "x", "type": "text"}])
    spec = (await client.get(f"/api/processes/{pid}")).json()["spec"]
    r = await client.post(
        "/api/process-runs/suggest-form", json={"process": spec, "step_id": "podglad"}
    )
    assert r.status_code == 200, r.text
    fields = r.json()["form"]["sections"][0]["fields"]
    assert fields[0]["type"] == "table" and fields[0]["step"] == "zbierz"
    assert fields[1]["source"] == "manual" and fields[1]["step"] == ""
    assert any("Widok dotyczy kroku" in p and "zbierz" in p for p in fake.prompts)
    bad = await client.post(
        "/api/process-runs/suggest-form", json={"process": spec, "step_id": "zbierz"}
    )
    assert bad.status_code == 404
    agent_reply(lambda p: "nie umiem")
    r = await client.post(
        "/api/process-runs/suggest-form", json={"process": spec, "step_id": "podglad"}
    )
    assert r.status_code == 422 and "AI nie zwróciła" in r.json()["error"]["message"]


async def test_review_const_table_shows_rows_from_definition(client, container, agent_reply):
    agent_reply(lambda p: "Gotowe")
    agent = await _agent(client, "Analityk")
    table = {
        "label": "Słownik",
        "type": "table",
        "source": "const",
        "select": "none",
        "columns": [{"label": "Kod", "key": "kod"}, {"label": "Opis", "key": "opis"}],
        "rows": [{"kod": "A", "opis": "Pierwszy"}, {"kod": "B", "opis": "Drugi"}],
    }
    pid = await _review_process(client, agent, [table], read_only=True)
    await _start(client, container, pid)
    task = await _open_task(client, "review")
    assert task["prefill"]["slownik"] == table["rows"]


async def test_cancel_during_ai_fill_keeps_run_cancelled(client, container, agent_reply):
    """AI wypełnia pole bez otwartej transakcji, więc anulowanie przechodzi i nie zostaje nadpisane."""
    fake = agent_reply(lambda p: "Dane")
    agent = await _agent(client, "Analityk")
    field = {"label": "Kategoria", "type": "text", "ai": True, "source": "step", "step": "zbierz"}
    pid = await _review_process(client, agent, [field])
    asked, release = asyncio.Event(), asyncio.Event()
    run_inner = fake.run

    async def slow(spec, on_event, cancel):
        if "Pole: Kategoria" in spec.prompt:
            asked.set()
            await release.wait()
        return await run_inner(spec, on_event, cancel)

    fake.run = slow
    r = await client.post("/api/process-runs", json={"process_id": pid, "input": ""})
    run_id = r.json()["id"]
    await asyncio.wait_for(asked.wait(), 20)
    cancelled = await asyncio.wait_for(client.post(f"/api/process-runs/{run_id}/cancel"), 10)
    assert cancelled.status_code == 200, cancelled.text
    release.set()
    await container.engine.wait(run_id)
    assert (await _run(client, run_id))["status"] == "cancelled"
    assert (await client.get("/api/tasks")).json()["items"] == []
