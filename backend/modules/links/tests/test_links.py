# SPDX-License-Identifier: LicenseRef-ABPM
"""Rozwiązywanie adresów stron: obca osoba, brak uprawnienia, przebiegi próbne, poufność nazwy, skróty."""

from __future__ import annotations

import pytest
from sqlalchemy import JSON

from modules import identity, links
from modules.engine import ProcessRun
from modules.human import TaskResult
from modules.identity import sessions
from modules.processes import Process
from modules.runtime import AgentRun

PASSWORD = "Atrapa-Testowa#7x9-test"


def _process(owner: str, name: str, visibility: str = "private", **extra) -> Process:
    return Process(name=name, spec={"name": name}, owner_id=owner, visibility=visibility, **extra)


def _run(owner: str, process_id: str, **extra) -> ProcessRun:
    return ProcessRun(
        owner_id=owner,
        process_id=process_id,
        process_version=1,
        name="Urlopy",
        spec={"name": "Urlopy"},
        status="running",
        input="tajne dane sprawy",
        **extra,
    )


@pytest.fixture
async def world(client, container):
    """Kasia tworzy procesy, Jan to obcy wykonawca, Ola też jest autorką. Dane zmyślone."""
    agent = await client.post("/api/agents", json={"name": "Pomocnik", "role": "Pomoc"})
    assert agent.status_code == 201, agent.text
    obj = await client.post(
        "/api/objects",
        json={"name": "Klienci", "fields": [{"label": "Nazwa", "type": "text"}]},
    )
    assert obj.status_code == 201, obj.text
    secret = await client.post(
        "/api/objects",
        json={
            "name": "Kadry",
            "fields": [{"label": "Nazwisko", "type": "text", "confidential": True}],
        },
    )
    assert secret.status_code == 201, secret.text
    for made in (obj, secret):  # wspólne dane firmy, widoczne też dla Kasi
        r = await client.put(
            f"/api/sharing/object/{made.json()['id']}/visibility", json={"visibility": "public"}
        )
        assert r.status_code == 200, r.text
    records = {}
    for key, object_id, data in (
        ("record", obj.json()["id"], {"nazwa": "Zofia Żółć"}),
        ("secret_record", secret.json()["id"], {"nazwisko": "Tajna Osoba"}),
    ):
        r = await client.post(f"/api/objects/{object_id}/records", json={"data": data})
        assert r.status_code == 201, r.text
        records[key] = r.json()["id"]

    users, ids = {}, {"agent": agent.json()["id"], "object": obj.json()["id"], **records}
    async with container.db.sessionmaker() as s:
        for name, roles in (
            ("jan", ["executor"]),
            ("kasia", ["process_author"]),
            ("ola", ["process_author"]),
        ):
            user = await identity.service.create_user(s, name, name.title(), roles)
            await sessions.set_password(s, user, PASSWORD)
            users[name] = user.id
        private = _process(users["kasia"], "Urlopy")
        public = _process(users["kasia"], "Faktury", "public")
        s.add_all([private, public])
        await s.flush()
        live = _run(users["kasia"], private.id)
        trial = _run(users["kasia"], private.id, world_id="11111111-1111-1111-1111-111111111111")
        s.add_all([live, trial])
        await s.flush()
        runs = {}
        for key, context in (("agent_run", live.id), ("trial_agent_run", trial.id)):
            run = AgentRun(
                agent_id=ids["agent"],
                agent_version=1,
                prompt="tajne dane",
                workdir=key,
                session_id=key,
                status="succeeded",
                kind="process",
                context_ref=context,
                owner_id=users["kasia"],
            )
            s.add(run)
            await s.flush()
            runs[key] = run.id
        results = {}
        for key, run_id in (("result", live.id), ("trial_result", trial.id)):
            row = TaskResult(
                owner_id=users["kasia"],
                run_id=run_id,
                step_id="s1",
                process_name="Urlopy",
                title="Wniosek pana Tajnego",
                form={},
                values={},
            )
            s.add(row)
            await s.flush()
            results[key] = row.id
        await s.commit()
        ids.update(
            private=private.id, public=public.id, run=live.id, trial=trial.id, **runs, **results
        )
    container.settings.auth_enabled = True
    headers = {}
    for name in users:
        r = await client.post(
            "/api/auth/login", json={"username": name, "password": PASSWORD, "bearer": True}
        )
        headers[name] = {"Authorization": f"Bearer {r.json()['token']}"}
    client.cookies.clear()
    return headers, ids


async def _get(client, headers, kind: str, ref: str):
    return await client.get(f"/api/links/{kind}/{ref}", headers=headers)


async def test_owner_resolves_short_and_full_reference(client, world):
    headers, ids = world
    for ref in (ids["private"], ids["private"][:8]):
        r = await _get(client, headers["kasia"], "process", ref)
        assert r.status_code == 200, r.text
        assert r.json() == {
            "id": ids["private"],
            "kind": "process",
            "name": "Urlopy",
            "short": ids["private"][:8],
            "editable": True,
            "parents": {},
        }


async def test_public_element_of_someone_else_is_not_editable(client, world):
    headers, ids = world
    r = await _get(client, headers["ola"], "process", ids["public"][:8])
    assert r.status_code == 200
    assert r.json()["editable"] is False


async def test_missing_forbidden_and_ambiguous_look_the_same(client, world):
    headers, ids = world
    jan = headers["jan"]
    missing = await _get(client, jan, "process", "00000000")
    answers = [
        missing,
        await _get(client, jan, "process", ids["private"][:8]),  # cudzy prywatny
        await _get(client, jan, "process", ids["private"]),
        await _get(client, jan, "record", ids["record"][:8]),  # brak uprawnienia record.view
        await _get(client, jan, "object", ids["object"][:8]),
        await _get(client, jan, "user", ids["private"][:8]),
        await _get(client, jan, "nieznany", ids["private"][:8]),
        await _get(client, jan, "process", "zzzzzzzz"),
        await _get(client, jan, "process", ids["public"][:7]),  # skrót krótszy niż 8
    ]
    assert missing.status_code == 404
    assert {(r.status_code, r.text) for r in answers} == {(404, missing.text)}


async def test_anonymous_gets_no_answer(client, world):
    _, ids = world
    assert (await _get(client, {}, "process", ids["public"][:8])).status_code == 401


async def test_runs_are_visible_like_their_details(client, world):
    headers, ids = world
    for kind, key, name in (
        ("process_run", "run", "Urlopy"),
        ("agent_run", "agent_run", "Pomocnik"),
        ("result", "result", "Urlopy"),
    ):
        mine = await _get(client, headers["kasia"], kind, ids[key][:8])
        assert mine.status_code == 200, (kind, mine.text)
        # prywatnego agenta administratora Kasia nie widzi, więc jego nazwy nie dostaje
        assert mine.json()["name"] in (name, "")
        assert "tajne" not in mine.text.lower()
        assert (await _get(client, headers["jan"], kind, ids[key][:8])).status_code == 404


async def test_trial_runs_and_their_results_never_resolve(client, world, container):
    headers, ids = world
    async with container.db.sessionmaker() as s:
        admin = await identity.service.create_user(s, "szef", "Szef", ["administrator"])
        await sessions.set_password(s, admin, PASSWORD)
        await s.commit()
    r = await client.post(
        "/api/auth/login", json={"username": "szef", "password": PASSWORD, "bearer": True}
    )
    boss = {"Authorization": f"Bearer {r.json()['token']}"}
    client.cookies.clear()
    for headers_ in (headers["kasia"], boss):
        for kind, key in (
            ("process_run", "trial"),
            ("agent_run", "trial_agent_run"),
            ("result", "trial_result"),
        ):
            assert (await _get(client, headers_, kind, ids[key])).status_code == 404, kind


async def test_record_name_comes_only_from_a_title_field_that_is_not_confidential(client, world):
    headers, ids = world
    kasia = headers["kasia"]
    plain = (await _get(client, kasia, "record", ids["record"][:8])).json()
    assert plain["name"] == "Zofia Żółć"
    assert plain["parents"] == {"objectId": ids["object"]}
    hidden = await _get(client, kasia, "record", ids["secret_record"][:8])
    assert hidden.status_code == 200
    assert hidden.json()["name"] == ""
    assert "Tajna" not in hidden.text


async def test_short_reference_that_matches_two_visible_elements_is_refused(
    client, world, container
):
    headers, ids = world
    async with container.db.sessionmaker() as s:
        owner = (await s.get(Process, ids["private"])).owner_id
        stranger = (await s.get(Process, ids["private"])).owner_id
        for number, name in (("1", "Pierwszy"), ("2", "Drugi")):
            s.add(_process(owner, name, id=f"abcdef12-000{number}-4000-8000-000000000000"))
        await s.commit()
    assert stranger == owner
    assert (await _get(client, headers["kasia"], "process", "abcdef12")).status_code == 404
    one = await _get(client, headers["kasia"], "process", "abcdef120002")
    assert one.status_code == 200
    assert (one.json()["name"], one.json()["short"]) == ("Drugi", "abcdef120002")


async def test_someone_elses_private_element_does_not_make_a_short_reference_ambiguous(
    client, world, container
):
    headers, ids = world
    async with container.db.sessionmaker() as s:
        kasia = (await s.get(Process, ids["private"])).owner_id
        ola = (await identity.service.create_user(s, "iza", "Iza", ["executor"])).id
        s.add(_process(kasia, "Widoczny", id="bcdefa12-0001-4000-8000-000000000000"))
        s.add(_process(ola, "Cudzy", id="bcdefa12-0002-4000-8000-000000000000"))
        await s.commit()
    r = await _get(client, headers["kasia"], "process", "bcdefa12")
    assert r.status_code == 200
    assert (r.json()["name"], r.json()["short"]) == ("Widoczny", "bcdefa12")


async def test_names_for_many_references_skip_what_is_not_visible(client, world):
    headers, ids = world
    refs = [f"process:{ids['private']}", f"process:{ids['public']}", "process:00000000", "x:1"]
    r = await client.get("/api/links", params={"ref": refs}, headers=headers["jan"])
    assert r.status_code == 200
    assert list(r.json()["items"]) == [refs[1]]
    too_many = await client.get(
        "/api/links", params={"ref": ["process:00000000"] * 51}, headers=headers["jan"]
    )
    assert too_many.status_code == 422


def test_every_kind_has_a_string_identifier():
    for name, kind in links.KINDS.items():
        assert hasattr(kind.model, "id"), name


#: rodzaje bez własnej nazwy w adresie albo sprawdzone wyżej
_WITHOUT_NAME = {"conversation", "agent_run", "record"}


def _row(kind: str, model, values: dict):
    """Wiersz z zaślepkami dla wymaganych kolumn (tyle, ile trzeba, żeby endpoint mógł go pokazać)."""
    data = {}
    for column in model.__table__.columns:
        if column.name in values:
            data[column.name] = values[column.name]
        elif column.primary_key or column.nullable or column.default or column.server_default:
            continue
        elif isinstance(column.type, JSON):
            data[column.name] = {}
        else:
            python = column.type.python_type
            # PostgreSQL pilnuje długości VARCHAR(n), SQLite nie
            length = getattr(column.type, "length", None)
            data[column.name] = {str: f"w-{kind}"[:length], int: 1, bool: True}[python]
    return model(**data)


async def test_each_kind_resolves_for_the_administrator_with_its_name(client, container):
    obj = await client.post(
        "/api/objects", json={"name": "Sprzęt", "fields": [{"label": "Nazwa", "type": "text"}]}
    )
    assert obj.status_code == 201, obj.text
    me = (await client.get("/api/me")).json()["id"]
    rows = {}
    async with container.db.sessionmaker() as s:
        for name, kind in links.KINDS.items():
            if name in _WITHOUT_NAME or name == "object":
                continue
            values = {
                "owner_id": me,
                "object_id": obj.json()["id"],
                "child_object_id": obj.json()["id"],
                "name": f"Nazwa {name}",
                "title": f"Nazwa {name}",
                "label": f"Nazwa {name}",
                "display_name": f"Nazwa {name}",
                "process_name": f"Nazwa {name}",
                "visibility": "private",
            }
            columns = kind.model.__table__.columns
            if name == "quick_action":
                values["visibility"] = {}
            row = _row(name, kind.model, {k: v for k, v in values.items() if k in columns})
            s.add(row)
            await s.flush()
            rows[name] = row.id
        await s.commit()
    rows["object"] = obj.json()["id"]
    for name, item_id in rows.items():
        r = await client.get(f"/api/links/{name}/{item_id[:8]}")
        assert r.status_code == 200, (name, r.text)
        expected = "Sprzęt" if name == "object" else f"Nazwa {name}"
        assert r.json()["name"] == expected, name
