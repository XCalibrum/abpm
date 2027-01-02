# SPDX-License-Identifier: LicenseRef-ABPM
"""Pulpit: zadania rozstrzygane w aplikacji i pliki w prompcie (obie funkcje włącza administrator)."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.db import utcnow
from modules import files, forms, human, identity
from modules.audit.models import AuditLog
from modules.external_api.tests.helpers import bearer, enable, login, process
from modules.identity import resolve_principal
from modules.runtime import RunOutcome, RunSpec, RuntimeEvent

ALL = "processes.read runs.start runs.read tasks.read tasks.decide files.write"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40


class Echo:
    name = "echo"

    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def run(self, spec: RunSpec, on_event, cancel) -> RunOutcome:  # type: ignore[no-untyped-def]
        if spec.prompt.startswith("Napisz po polsku jedno krótkie zdanie"):
            return RunOutcome("succeeded", 0, result={"result": "Streszczenie"})
        self.prompts.append(spec.prompt)
        await on_event(RuntimeEvent("session", {"session_id": spec.session_id}))
        return RunOutcome("succeeded", 0, result={"result": "Gotowa odpowiedź"})


@pytest.fixture
def echo(container) -> Echo:
    fake = Echo()
    container.runs.runtime = fake
    return fake


async def _task(container, **over):
    async with container.db.sessionmaker() as s:
        me = await resolve_principal(s)
        task = await human.create(
            s,
            owner_id=me.user_id,
            run_id=over.pop("run_id", "r1"),
            step_id=over.pop("step_id", "ok"),
            kind=over.pop("kind", "approval"),
            title=over.pop("title", "Zatwierdź ofertę"),
            **over,
        )
        await s.commit()
        return task.id


async def test_features_are_off_until_administrator_turns_them_on(client, container):
    await enable(client)
    tokens = await login(client, scope=ALL)
    me = (await client.get("/api/ext/v1/me", headers=bearer(tokens))).json()
    assert me["features"] == {
        "tasks": False,
        "files": False,
        "agents": False,
        "pilot": False,
        "tester": False,
    }
    assert me["season"] == "none"
    assert me["look"] == "sea"
    r = await client.put("/api/settings/ui.season", json={"value": "christmas"})
    assert r.status_code == 200, r.text
    me = (await client.get("/api/ext/v1/me", headers=bearer(tokens))).json()
    assert me["season"] == "christmas"
    tid = await _task(container)
    r = await client.get(f"/api/ext/v1/tasks/{tid}", headers=bearer(tokens))
    assert r.status_code == 404
    r = await client.post(
        f"/api/ext/v1/tasks/{tid}/decision", json={"decision": "approve"}, headers=bearer(tokens)
    )
    assert r.status_code == 404
    r = await client.post(
        "/api/ext/v1/files", files={"file": ("a.png", PNG, "image/png")}, headers=bearer(tokens)
    )
    assert r.status_code == 404
    await enable(client, **{"external_api.desktop.tasks": True})
    me = (await client.get("/api/ext/v1/me", headers=bearer(tokens))).json()
    assert me["features"] == {
        "tasks": True,
        "files": False,
        "agents": False,
        "pilot": False,
        "tester": False,
    }


async def test_task_detail_shows_markdown_with_own_file_links(client, container):
    await enable(client, **{"external_api.desktop.tasks": True})
    async with container.db.sessionmaker() as s:
        stored = await files.save(s, PNG, "wykres.png", "image/png", created_by="agent")
        await s.commit()
        fid = stored.id
    body = (
        f"| A | B |\n|---|---|\n| 1 | 2 |\n\n![wykres](/api/files/{fid})\n\n[XBPM](https://xbpm.pl)"
    )
    tid = await _task(container, body=body)
    tokens = await login(client, scope=ALL)
    d = (await client.get(f"/api/ext/v1/tasks/{tid}", headers=bearer(tokens))).json()
    assert d["kind"] == "approval" and d["inline"] and d["can_decide"] and d["needs_reason"]
    assert f"![wykres](/api/ext/v1/files/{fid})" in d["body"] and "| A | B |" in d["body"]
    # obraz z treści zadania pobiera ten, kto widzi zadanie
    r = await client.get(f"/api/ext/v1/files/{fid}", headers=bearer(tokens))
    assert r.status_code == 200 and r.content == PNG and r.headers["content-type"] == "image/png"
    assert r.headers["x-content-type-options"] == "nosniff"
    # plik niewskazany w żadnym zadaniu to 404
    async with container.db.sessionmaker() as s:
        other = await files.save(s, PNG, "obcy.png", "image/png", created_by="ktos-inny")
        await s.commit()
        other_id = other.id
    r = await client.get(f"/api/ext/v1/files/{other_id}", headers=bearer(tokens))
    assert r.status_code == 404


async def test_decide_approve_reject_and_answer(client, container):
    await enable(client, **{"external_api.desktop.tasks": True})
    ok = await _task(container, run_id="r1")
    no = await _task(container, run_id="r2", step_id="no")
    ask = await _task(container, run_id="r3", step_id="ask", kind="question", title="Pytanie")
    manual = await _task(
        container,
        run_id="r4",
        step_id="m",
        kind="manual",
        title="Formularz",
        form=forms.Form.model_validate(
            {"sections": [{"fields": [{"key": "o", "label": "Rekordy", "type": "object"}]}]}
        ),
    )
    tokens = await login(client, scope=ALL)
    h = bearer(tokens)
    post = lambda tid, **b: client.post(f"/api/ext/v1/tasks/{tid}/decision", json=b, headers=h)  # noqa: E731

    assert (await post(ok, decision="approve")).json()["status"] == "done"
    assert (await post(ok, decision="approve")).status_code == 409  # drugi raz nie przejdzie
    r = await post(no, decision="reject")
    assert r.status_code == 422  # odrzucenie wymaga uwag
    assert (await post(no, decision="reject", text="Zła kwota")).json()["status"] == "done"
    assert (await post(ask, text="Tak, 12 szt.")).json()["status"] == "done"
    r = await post(manual, decision="approve")
    assert r.status_code == 409 and r.json()["error"]["code"] == "ext.task_not_inline"
    async with container.db.sessionmaker() as s:
        row = await s.get(human.HumanTask, no)
        assert row.response.pop("by")  # kto rozstrzygnął
        assert row.response == {"decision": "reject", "text": "Zła kwota"}
        actions = set(await s.scalars(select(AuditLog.action)))
    assert "ext.task_decide" in actions


async def test_decision_needs_its_own_scope(client, container):
    await enable(client, **{"external_api.desktop.tasks": True})
    tid = await _task(container)
    tokens = await login(client, scope="processes.read tasks.read")
    r = await client.post(
        f"/api/ext/v1/tasks/{tid}/decision", json={"decision": "approve"}, headers=bearer(tokens)
    )
    assert r.status_code == 403 and r.json()["error"]["code"] == "ext.scope"


async def test_uploaded_files_reach_the_agent_working_directory(client, container, echo):
    await enable(client, **{"external_api.desktop.files": True})
    pid = await process(
        client, "Opisz załącznik", [{"kind": "desktop", "input_key": "tekst", "show_result": True}]
    )
    tokens = await login(client, scope=ALL)
    h = bearer(tokens)
    up = await client.post(
        "/api/ext/v1/files", files={"file": ("zdjęcie.png", PNG, "image/png")}, headers=h
    )
    assert up.status_code == 201, up.text
    ref = up.json()
    assert ref["name"] == "zdjęcie.png" and ref["size"] == len(PNG)
    # cudzy plik nie może być dołączony
    async with container.db.sessionmaker() as s:
        foreign = await files.save(s, PNG, "x.png", "image/png", created_by="ktos-inny")
        await s.commit()
        foreign_id = foreign.id
    r = await client.post(
        "/api/ext/v1/runs", json={"process_id": pid, "text": "t", "files": [foreign_id]}, headers=h
    )
    assert r.status_code == 404
    r = await client.post(
        "/api/ext/v1/runs",
        json={"process_id": pid, "text": "Co to?", "files": [ref["id"]]},
        headers=h,
    )
    assert r.status_code == 201, r.text
    run_id = r.json()["id"]
    await container.engine.wait(run_id)
    assert "attachments/zdjęcie.png" in echo.prompts[0]
    written = list(container.runs.runs_dir.glob("*/attachments/zdjęcie.png"))
    assert len(written) == 1 and written[0].read_bytes() == PNG
    async with container.db.sessionmaker() as s:
        actions = set(await s.scalars(select(AuditLog.action)))
    assert "ext.file_upload" in actions


async def test_upload_rejects_empty_and_too_big(client):
    await enable(client, **{"external_api.desktop.files": True})
    tokens = await login(client, scope=ALL)
    h = bearer(tokens)
    r = await client.post(
        "/api/ext/v1/files", files={"file": ("a.txt", b"", "text/plain")}, headers=h
    )
    assert r.status_code == 422
    big = b"0" * (files.MAX_FILE_BYTES + 1)
    r = await client.post(
        "/api/ext/v1/files", files={"file": ("b.bin", big, "application/octet-stream")}, headers=h
    )
    assert r.status_code == 422


FORM = {
    "sections": [
        {
            "fields": [
                {"key": "info", "label": "Opis", "type": "info", "value": "Uzupełnij **dane**"},
                {"key": "kwota", "label": "Kwota", "type": "number", "required": True},
                {"key": "uwagi", "label": "Uwagi", "type": "textarea", "required": False},
                {
                    "key": "dzial",
                    "label": "Dział",
                    "type": "choice",
                    "options": [{"key": "it", "label": "IT"}, {"key": "hr", "label": "Kadry"}],
                },
                {
                    "key": "poz",
                    "label": "Pozycje",
                    "type": "table",
                    "select": "many",
                    "columns": [{"key": "nazwa", "label": "Nazwa"}],
                },
            ]
        }
    ]
}


async def test_manual_task_form_is_filled_in_the_app(client, container):
    await enable(client, **{"external_api.desktop.tasks": True})
    tid = await _task(
        container,
        kind="manual",
        title="Wypełnij",
        form=forms.Form.model_validate(FORM),
        prefill={"poz": [{"nazwa": "A"}, {"nazwa": "B"}], "kwota": 5},
    )
    tokens = await login(client, scope=ALL)
    h = bearer(tokens)
    d = (await client.get(f"/api/ext/v1/tasks/{tid}", headers=h)).json()
    assert d["inline"] and d["form"]["values"]["kwota"] == 5
    kinds = {f["key"]: f["type"] for f in d["form"]["fields"]}
    assert kinds == {
        "info": "info",
        "kwota": "number",
        "uwagi": "textarea",
        "dzial": "choice",
        "poz": "table",
    }
    bad = await client.post(
        f"/api/ext/v1/tasks/{tid}/decision", json={"values": {"kwota": 7}}, headers=h
    )
    assert bad.status_code == 422  # dział jest wymagany
    ok = await client.post(
        f"/api/ext/v1/tasks/{tid}/decision",
        json={"values": {"kwota": 7, "dzial": "it", "poz": [1]}},
        headers=h,
    )
    assert ok.status_code == 200, ok.text
    async with container.db.sessionmaker() as s:
        row = await s.get(human.HumanTask, tid)
        assert row.response["values"]["poz"] == [{"nazwa": "B"}]
        assert row.response["values"]["kwota"] == 7


async def test_form_with_object_field_stays_in_xbpm(client, container):
    await enable(client, **{"external_api.desktop.tasks": True})
    form = {"sections": [{"fields": [{"key": "o", "label": "Rekordy", "type": "object"}]}]}
    tid = await _task(
        container, kind="manual", title="Obiekt", form=forms.Form.model_validate(form)
    )
    tokens = await login(client, scope=ALL)
    d = (await client.get(f"/api/ext/v1/tasks/{tid}", headers=bearer(tokens))).json()
    assert d["inline"] is False and d["form"] is None
    r = await client.post(
        f"/api/ext/v1/tasks/{tid}/decision", json={"values": {}}, headers=bearer(tokens)
    )
    assert r.status_code == 409


async def test_task_stream_reports_the_set_of_open_tasks(client, container, monkeypatch):
    """Strumień zaczyna od ``ready`` i aktualnego zbioru zadań, kończy się ``timeout`` (tu skrócony)."""
    from modules.external_api import router as ext_router

    monkeypatch.setattr(ext_router, "TASK_POLL", 0.05)
    monkeypatch.setattr(ext_router, "SSE_SECONDS", 0.3)
    await enable(client, **{"external_api.desktop.tasks": True})
    first = await _task(container, run_id="r1")
    tokens = await login(client, scope=ALL)
    r = await client.get("/api/ext/v1/tasks/events", headers=bearer(tokens))
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    names = [ln.split(":", 1)[1].strip() for ln in r.text.splitlines() if ln.startswith("event:")]
    assert names[:2] == ["ready", "tasks"] and names[-1] == "timeout"
    assert first in r.text


async def test_repair_tasks_are_decided_in_the_app(client, container, monkeypatch):
    monkeypatch.setattr("modules.human.service.VALIDATORS", {})  # sprawy naprawy z testu nie ma
    monkeypatch.setattr(
        container, "task_listeners", []
    )  # sprawa naprawy z testu nie istnieje, silnik jej nie wznowi
    await enable(client, **{"external_api.desktop.tasks": True})
    plain = await _task(
        container,
        kind="repair",
        title="Wznów proces",
        form=forms.Form.model_validate({"sections": []}),
        prefill={"$repair": {"case": "c", "kind": "step"}},
        run_id="r1",
    )
    proc = await _task(
        container,
        kind="repair_process",
        title="Zmień proces",
        form=forms.Form.model_validate({"sections": []}),
        prefill={
            "$repair": {
                "modes": ["run", "apply", "zle"],
                "changes": [{"title": "Krok A", "before": "x", "after": "y"}],
            }
        },
        run_id="r2",
        step_id="b",
    )
    tokens = await login(client, scope=ALL)
    h = bearer(tokens)
    d = (await client.get(f"/api/ext/v1/tasks/{plain}", headers=h)).json()
    assert d["inline"] and d["form"] is None and d["repair"] and d["can_decide"]
    p = (await client.get(f"/api/ext/v1/tasks/{proc}", headers=h)).json()
    assert p["modes"] == ["run", "apply"] and "Krok A" in p["body"] and "będzie: y" in p["body"]
    post = lambda tid, **b: client.post(f"/api/ext/v1/tasks/{tid}/decision", json=b, headers=h)  # noqa: E731
    assert (await post(plain, decision="reject", text="Nie warto")).status_code == 200
    assert (await post(proc, decision="approve")).status_code == 422  # trzeba wybrać sposób
    r = await post(proc, decision="approve", values={"mode": "apply"})
    assert r.status_code == 200, r.text


async def test_ack_task_is_listed_as_notification_and_closed_in_the_app(client, container):
    await enable(client, **{"external_api.desktop.tasks": True})
    tid = await _task(
        container,
        kind="ack",
        title="Przerwa serwisowa",
        body="**Serwer** stoi o 18. [Szczegóły](https://example.com)",
        notify=True,
    )
    tokens = await login(client, scope=ALL)
    h = bearer(tokens)
    [item] = (await client.get("/api/ext/v1/tasks", headers=h)).json()["items"]
    assert item["kind"] == "ack" and item["notify"] is True
    assert item["summary"] == "Serwer stoi o 18. Szczegóły"
    detail = (await client.get(f"/api/ext/v1/tasks/{tid}", headers=h)).json()
    assert detail["inline"] and detail["notify"] and detail["allow_reject"] is False
    r = await client.post(
        f"/api/ext/v1/tasks/{tid}/decision", json={"decision": "reject"}, headers=h
    )
    assert r.status_code == 422
    r = await client.post(
        f"/api/ext/v1/tasks/{tid}/decision", json={"decision": "approve"}, headers=h
    )
    assert r.json()["status"] == "done"
    assert (await client.get("/api/ext/v1/tasks", headers=h)).json()["items"] == []


async def test_task_stream_sends_new_tasks_with_notification_fields(client, container, monkeypatch):
    from modules.external_api import api as ext_api
    from modules.external_api import router as ext_router

    monkeypatch.setattr(ext_router, "TASK_POLL", 0.05)
    monkeypatch.setattr(ext_router, "SSE_SECONDS", 0.4)
    await enable(client, **{"external_api.desktop.tasks": True})
    original = ext_api.open_task_ids
    calls = {"n": 0}

    async def later(s, p):
        calls["n"] += 1
        if calls["n"] == 2:
            await _task(container, kind="ack", title="Nowe", body="Treść", notify=True)
        return await original(s, p)

    monkeypatch.setattr(ext_api, "open_task_ids", later)
    tokens = await login(client, scope=ALL)
    r = await client.get("/api/ext/v1/tasks/events", headers=bearer(tokens))
    events = [ln for ln in r.text.splitlines() if ln.startswith("data:") and '"new"' in ln]
    assert events and '"notify": true' in events[0] and '"title": "Nowe"' in events[0]


async def test_claim_from_the_app(client, container):
    await enable(client)
    tokens = await login(client, scope=ALL)
    h = bearer(tokens)
    tid = await _task(container)
    url = f"/api/ext/v1/tasks/{tid}/claim"
    assert (await client.post(url, headers=h)).status_code == 404  # funkcja wyłączona
    await enable(client, **{"external_api.desktop.tasks": True})

    r = await client.post(url, headers=h)
    assert r.status_code == 200, r.text
    mine = r.json()["claim"]
    assert mine["mine"] is True and mine["name"] and mine["since"]
    again = await client.post(url, json={}, headers=h)
    assert again.json()["claim"]["since"] == mine["since"]
    assert (await client.get("/api/ext/v1/tasks", headers=h)).json()["items"][0]["claim"] == mine
    assert (await client.get(f"/api/ext/v1/tasks/{tid}", headers=h)).json()["claim"] == mine

    r = await client.delete(url, headers=h)
    assert r.status_code == 200 and r.json() == {"id": tid, "claim": None}
    items = (await client.get("/api/ext/v1/tasks", headers=h)).json()["items"]
    assert items[0]["claim"] is None
    async with container.db.sessionmaker() as s:
        actions = [a.action for a in await s.scalars(select(AuditLog))]
    assert actions.count("ext.task_claim") == 1 and actions.count("ext.task_release") == 1


async def test_claim_held_by_someone_else(client, container):
    await enable(client, **{"external_api.desktop.tasks": True})
    tokens = await login(client, scope=ALL)
    h = bearer(tokens)
    tid = await _task(container)
    async with container.db.sessionmaker() as s:
        s.add(identity.User(id="jan", username="jan", display_name="Jan"))
        await s.flush()
        task = await s.get(human.HumanTask, tid)
        task.claimed_by, task.claimed_at, task.claim_seen_at = "jan", utcnow(), utcnow()
        await s.commit()
    url = f"/api/ext/v1/tasks/{tid}/claim"
    r = await client.post(url, headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "human.claimed"
    seen = (await client.get(f"/api/ext/v1/tasks/{tid}", headers=h)).json()["claim"]
    assert seen["user_id"] == "jan" and seen["name"] == "Jan" and seen["mine"] is False
    r = await client.post(url, json={"take_from": "jan"}, headers=h)
    assert r.status_code == 200 and r.json()["claim"]["mine"] is True


async def test_claim_renew_never_takes_the_task_again(client, container):
    await enable(client, **{"external_api.desktop.tasks": True})
    h = bearer(await login(client, scope=ALL))
    tid = await _task(container)
    url = f"/api/ext/v1/tasks/{tid}/claim"
    assert (await client.post(f"{url}/renew")).status_code == 401
    # wolne zadanie: puls niczego nie bierze
    assert (await client.post(f"{url}/renew", headers=h)).json() == {"id": tid, "claim": None}

    mine = (await client.post(url, headers=h)).json()["claim"]
    async with container.db.sessionmaker() as s:
        task = await s.get(human.HumanTask, tid)
        task.claim_seen_at = utcnow() - timedelta(minutes=20)
        await s.commit()
    assert (await client.post(f"{url}/renew", headers=h)).json()["claim"] == mine
    async with container.db.sessionmaker() as s:
        task = await s.get(human.HumanTask, tid)
        assert task.claim_seen_at > utcnow() - timedelta(minutes=1)

    await client.delete(url, headers=h)
    r = await client.post(f"{url}/renew", headers=h)
    assert r.status_code == 200 and r.json()["claim"] is None
    async with container.db.sessionmaker() as s:
        assert (await s.get(human.HumanTask, tid)).claimed_by is None


async def test_task_detail_says_whether_more_than_one_person_can_decide(client, container):
    await enable(client, **{"external_api.desktop.tasks": True})
    h = bearer(await login(client, scope=ALL))
    tid = await _task(container)
    url = f"/api/ext/v1/tasks/{tid}"
    async with container.db.sessionmaker() as s:
        task = await s.get(human.HumanTask, tid)
        task.assignees = {"user_ids": [task.owner_id]}
        await s.commit()
    assert (await client.get(url, headers=h)).json()["shared"] is False
    async with container.db.sessionmaker() as s:
        s.add(identity.User(id="jan", username="jan", display_name="Jan"))
        task = await s.get(human.HumanTask, tid)
        task.assignees = {"user_ids": [task.owner_id, "jan"]}
        await s.commit()
    assert (await client.get(url, headers=h)).json()["shared"] is True


async def test_claim_messages_follow_the_language_of_the_app(client, container):
    await enable(client, **{"external_api.desktop.tasks": True})
    h = bearer(await login(client, scope=ALL))
    tid = await _task(container)
    async with container.db.sessionmaker() as s:
        s.add(identity.User(id="jan", username="jan", display_name="Jan"))
        await s.flush()
        task = await s.get(human.HumanTask, tid)
        task.claimed_by, task.claimed_at, task.claim_seen_at = "jan", utcnow(), utcnow()
        await s.commit()
    url = f"/api/ext/v1/tasks/{tid}"
    calls = [(f"{url}/claim", None), (f"{url}/decision", {"decision": "approve"})]
    for path, body in calls:
        for lang, expected in (
            ({}, "Zadanie ma teraz: Jan."),
            ({"Accept-Language": "*"}, "Zadanie ma teraz: Jan."),
            ({"Accept-Language": "en-GB,en;q=0.9"}, "Jan has this task now."),
        ):
            r = await client.post(path, json=body, headers={**h, **lang})
            err = r.json()["error"]
            assert r.status_code == 409 and err["code"] == "human.claimed"
            assert err["message"].startswith(expected) and "XBPM" not in err["message"]
    async with container.db.sessionmaker() as s:
        (await s.get(human.HumanTask, tid)).status = "done"
        await s.commit()
    r = await client.post(f"{url}/claim", headers={**h, "Accept-Language": "en"})
    assert r.status_code == 409 and r.json()["error"] == {
        "code": "human.closed",
        "message": "This task is already closed.",
        "issues": [],
    }


async def test_claim_needs_token_scope_and_own_task(client, container):
    await enable(client, **{"external_api.desktop.tasks": True})
    tid = await _task(container)
    url = f"/api/ext/v1/tasks/{tid}/claim"
    for call in (client.post, client.delete):
        assert (await call(url)).status_code == 401
    reader = await login(client, scope="tasks.read")
    for call in (client.post, client.delete):
        assert (await call(url, headers=bearer(reader))).status_code == 403
    tokens = await login(client, scope=ALL)
    r = await client.post("/api/ext/v1/tasks/nie-ma/claim", headers=bearer(tokens))
    assert r.status_code == 404
