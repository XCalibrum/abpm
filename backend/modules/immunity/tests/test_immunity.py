# SPDX-License-Identifier: LicenseRef-ABPM
"""Obserwator narzędzi i raport: co powstaje, czego nie ma i kto to widzi (dane zmyślone)."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import func, select, update

from app.core.db import utcnow
from app.core.taint import CLEAN, OWN_DATA, foreign, sources_to_json
from modules import identity
from modules.engine import ProcessRun, StepRun
from modules.identity import sessions
from modules.immunity import TaintFinding, Watch
from modules.processes import Process
from modules.runtime import AgentRun, RunOutcome, RuntimeEvent
from modules.services import ToolShape

PASSWORD = "Atrapa-Testowa#7x9-test"
WEB = foreign("web", "a.example")
SEND = ToolShape(name="send_email", title="Wyślij e-mail")
ARGS = {"to": "x@example.com", "body": "treść"}


@pytest.fixture
async def world(client, container):
    """Przebieg procesu Oli z krokiem agenta, gałąź, sub-agent i rozmowa. Jan to obcy, Ewa to audytor."""
    agent_id = (await client.post("/api/agents", json={"name": "Kupiec"})).json()["id"]
    async with container.db.sessionmaker() as s:
        users = {}
        for name, role in (("ola", "executor"), ("jan", "executor"), ("ewa", "auditor")):
            user = await identity.service.create_user(s, name, name, [role])
            await sessions.set_password(s, user, PASSWORD)
            users[name] = user.id
        process = Process(name="Zakupy", spec={"name": "Zakupy"}, owner_id=users["ola"])
        s.add(process)
        await s.flush()

        def process_run(**extra) -> ProcessRun:
            return ProcessRun(
                owner_id=users["ola"],
                process_id=process.id,
                process_version=1,
                name="Zakupy",
                spec={"name": "Zakupy"},
                status="succeeded",
                **extra,
            )

        run = process_run(state={"taint": {"_input": WEB.to_dict(), "kup": WEB.to_dict()}})
        s.add(run)
        await s.flush()
        branch = process_run(parent_run_id=run.id, branch_name="B")
        step = StepRun(run_id=run.id, seq=1, step_id="kup", title="Kup towar", kind="agent")
        s.add_all([branch, step])
        await s.flush()

        def agent_run(**extra) -> AgentRun:
            return AgentRun(
                agent_id=agent_id,
                agent_version=1,
                prompt="kup",
                workdir="w",
                session_id="s",
                status="succeeded",
                owner_id=users["ola"],
                **extra,
            )

        dirty = {"taint": "foreign", "taint_sources": sources_to_json(WEB.sources)}
        main = agent_run(kind="process", context_ref=run.id, conversation_id=step.id, **dirty)
        chat = agent_run(kind="chat", taint="trusted")
        s.add_all([main, chat])
        await s.flush()
        sub = agent_run(kind="delegation", parent_run_id=main.id, depth=1, **dirty)
        s.add(sub)
        await s.commit()
        return {
            "process": process.id,
            "run": run.id,
            "branch": branch.id,
            "step": step.id,
            "agent": main.id,
            "chat": chat.id,
            "sub": sub.id,
        }


@pytest.fixture
def watch(container) -> Watch:
    return container.services.watch


async def _findings(container) -> list[TaintFinding]:
    async with container.db.sessionmaker() as s:
        return list(await s.scalars(select(TaintFinding).order_by(TaintFinding.created_at)))


async def _get(client, path: str, **kw) -> dict:
    r = await client.get(path, **kw)
    assert r.status_code == 200, r.text
    return r.json()


async def test_foreign_agent_controls_recipient(container, world, watch):
    await watch.agent_call(world["agent"], SEND, ARGS, "gateway")
    [f] = await _findings(container)
    assert (f.process_run_id, f.process_id, f.step_id) == (world["run"], world["process"], "kup")
    assert (f.tool, f.argument, f.kind, f.via) == ("send_email", "to", "recipient", "gateway")
    assert f.value == "x@example.com" and f.sources == [{"kind": "web", "name": "a.example"}]


async def test_clean_agent_leaves_no_finding_until_it_reads_foreign_data(container, world, watch):
    chat = world["chat"]
    await watch.agent_call(chat, SEND, ARGS, "gateway")
    await watch.agent_read(chat, OWN_DATA)
    await watch.agent_call(chat, SEND, ARGS, "gateway")
    assert await _findings(container) == []
    await watch.agent_read(chat, WEB)
    await watch.agent_read(chat, CLEAN)  # czyste dane niczego nie poprawiają
    await watch.agent_call(chat, SEND, ARGS, "gateway")
    [f] = await _findings(container)
    assert f.process_run_id is None and f.agent_run_id == chat


async def test_step_marks_each_argument_separately(container, world, watch):
    args = {"body": {"to": "a@example.com", "cc": "b@example.com"}}
    marks = {"body.to": WEB.seen_by_human(), "body.cc": CLEAN}
    await watch.step_call(world["run"], world["step"], SEND, args, marks)
    [f] = await _findings(container)
    assert (f.argument, f.via, f.agent_run_id, f.confirmed) == ("body.to", "step", None, True)


async def test_value_is_redacted_and_cut(container, world, watch):
    token = "ghp_" + "a" * 36
    url = f"https://a.example/{token}/" + "x" * 400
    await watch.agent_call(world["agent"], ToolShape(name="WebFetch"), {"url": url}, "cli")
    [f] = await _findings(container)
    assert "ghp_" not in f.value and len(f.value) <= 201


async def test_builtin_results(container, world, watch):
    async def label() -> tuple[str | None, list]:
        async with container.db.sessionmaker() as s:
            run = await s.get(AgentRun, world["chat"])
            return run.taint, run.taint_sources or []

    await watch.builtin_read(world["chat"], "memory_search", {"items": []})
    assert await label() == ("internal", [])
    found = {"wyniki": [{"title": "Cennik"}, {"title": "Cennik"}]}
    await watch.builtin_read(world["chat"], "knowledge_search", found)
    assert await label() == ("foreign", [{"kind": "knowledge", "name": "Cennik"}])


async def test_delegation_passes_the_label_to_the_parent(container, world, watch):
    async with container.db.sessionmaker() as s:
        await s.execute(
            update(AgentRun)
            .where(AgentRun.id == world["agent"])
            .values(taint="trusted", taint_sources=None)
        )
        await s.commit()
    await watch.builtin_read(world["agent"], "delegate_to_agent", "gotowe")
    async with container.db.sessionmaker() as s:
        assert (await s.get(AgentRun, world["agent"])).taint == "foreign"


async def test_errors_of_the_watch_stay_inside(container, world):
    def broken():
        raise RuntimeError("baza zajęta")

    w = Watch(broken)
    await w.agent_call(world["agent"], SEND, ARGS, "gateway")
    await w.step_call(world["run"], world["step"], SEND, ARGS, {"to": WEB})
    await w.agent_read(world["agent"], WEB)
    await w.builtin_read(world["agent"], "knowledge_read", {"title": "x"})
    assert await _findings(container) == []


async def test_report_groups_calls_and_counts_runs(client, container, world, watch):
    for _ in range(2):
        await watch.agent_call(world["agent"], SEND, ARGS, "gateway")
    await watch.step_call(world["branch"], world["step"], SEND, ARGS, {"to": WEB})
    await watch.agent_call(world["agent"], ToolShape(name="Bash"), {"command": "ls"}, "cli")
    out = await _get(client, "/api/immunity/report")
    assert out["total"] == 3
    top = out["items"][0]
    assert (top["process_name"], top["step_title"], top["tool"]) == (
        "Zakupy",
        "Kup towar",
        "send_email",
    )
    assert (top["calls"], top["runs"], top["argument"]) == (2, 1, "to")
    page = await _get(client, "/api/immunity/report?limit=1&offset=1")
    assert page["total"] == 3 and len(page["items"]) == 1
    async with container.db.sessionmaker() as s:
        await s.execute(update(TaintFinding).values(created_at=utcnow() - timedelta(days=40)))
        await s.commit()
    assert (await _get(client, "/api/immunity/report?days=30"))["total"] == 0
    assert (await _get(client, "/api/immunity/report?days=60"))["total"] == 3


async def test_run_views_cover_branches_and_sub_agents(client, container, world, watch):
    await watch.agent_call(world["agent"], SEND, ARGS, "gateway")
    await watch.agent_call(world["sub"], SEND, ARGS, "gateway")
    await watch.step_call(world["branch"], world["step"], SEND, ARGS, {"to": WEB})
    process = await _get(client, f"/api/process-runs/{world['run']}/taint")
    assert process["total"] == 3 and process["labels"]["kup"]["label"] == "foreign"
    assert process["items"][1]["step_title"] == "Kup towar"  # sub-agent dziedziczy krok
    agent = await _get(client, f"/api/runs/{world['agent']}/taint")
    assert agent["total"] == 2 and agent["label"]["label"] == "foreign"


async def test_deleting_a_run_deletes_its_findings(client, container, world, watch):
    await watch.agent_call(world["agent"], SEND, ARGS, "gateway")
    await watch.step_call(world["branch"], world["step"], SEND, ARGS, {"to": WEB})
    assert (await client.delete(f"/api/process-runs/{world['run']}")).status_code == 204
    async with container.db.sessionmaker() as s:
        assert await s.scalar(select(func.count()).select_from(TaintFinding)) == 0


async def test_report_shows_only_runs_the_person_may_open(client, container, world, watch):
    await watch.agent_call(world["agent"], SEND, ARGS, "gateway")
    await watch.agent_read(world["chat"], WEB)
    await watch.agent_call(world["chat"], SEND, ARGS, "gateway")
    container.settings.auth_enabled = True
    runs = [f"/api/process-runs/{world['run']}/taint", f"/api/runs/{world['agent']}/taint"]
    for path in ["/api/immunity/report", *runs]:
        assert (await client.get(path)).status_code == 401
    for who, total, status in (("jan", 0, 404), ("ola", 2, 200), ("ewa", 2, 200)):
        r = await client.post(
            "/api/auth/login", json={"username": who, "password": PASSWORD, "bearer": True}
        )
        headers = {"Authorization": f"Bearer {r.json()['token']}"}
        client.cookies.clear()
        out = await _get(client, "/api/immunity/report", headers=headers)
        assert (out["total"], len(out["items"])) == (total, total), who
        for path in runs:
            assert (await client.get(path, headers=headers)).status_code == status, (who, path)
    container.settings.auth_enabled = False
    for path in ("/api/process-runs/brak/taint", "/api/runs/brak/taint"):
        assert (await client.get(path)).status_code == 404


async def test_agent_that_browsed_the_web_controls_the_next_tool(client, container):
    """Cały przebieg agenta: WebFetch w strumieniu zdarzeń brudzi przebieg, a potem polecenie jest obserwacją."""

    class Browsing:
        name = "scripted"

        async def run(self, spec, on_event, cancel):
            await on_event(RuntimeEvent("session", {"session_id": spec.session_id}))
            for name, args in (
                ("Bash", {"command": "ls"}),
                ("WebFetch", {"url": "https://a.example/oferta"}),
                ("Bash", {"command": "echo gotowe"}),
            ):
                await on_event(RuntimeEvent("tool_use", {"id": name, "name": name, "input": args}))
            return RunOutcome("succeeded", 0, result={"result": "ok"})

    container.runs.runtime = Browsing()
    agent = (await client.post("/api/agents", json={"name": "Badacz"})).json()
    run = await container.runs.start(
        agent_id=agent["id"], prompt="Sprawdź ofertę", owner_id=agent["owner_id"]
    )
    await container.runs.wait(run.id)
    [f] = await _findings(container)
    assert (f.tool, f.value, f.via) == ("Bash", "echo gotowe", "cli")
    async with container.db.sessionmaker() as s:
        assert (await s.get(AgentRun, run.id)).taint == "foreign"
