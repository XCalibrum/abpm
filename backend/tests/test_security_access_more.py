# SPDX-License-Identifier: LicenseRef-ABPM
"""Kontrola dostępu po audycie bezpieczeństwa, etap 4: ikony, sprawy napraw, zadania z osobami wskazanymi, listy
„używane przez”, dane z XBPM w skillach, przebiegi rekordu."""

from __future__ import annotations

import pytest

from modules import engine, human, processes
from modules.engine import links
from modules.identity import principal_for
from modules.identity.models import User
from modules.repair.models import RepairCase
from tests.test_security_access import _as, _private_agent, _user

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


@pytest.fixture
async def ann_and_bob(client, container):
    ann = await _user(client, "ania", ["process_author"])
    bob = await _user(client, "bartek", ["process_author"])
    return ann, bob


async def _principal(container, user_id: str):
    async with container.db.sessionmaker() as s:
        return await principal_for(s, await s.get(User, user_id))


async def test_only_editor_changes_element_icon(client, container, ann_and_bob):
    ann, bob = ann_and_bob
    agent = await _private_agent(client, container, ann)
    icon = {"icon": ("i.png", PNG, "image/png")}
    assert (await client.put(f"/api/icons/agent/{agent}", files=icon)).status_code == 200
    await _as(client, container, bob)
    assert (await client.put(f"/api/icons/agent/{agent}", files=icon)).status_code == 404
    assert (await client.delete(f"/api/icons/agent/{agent}")).status_code == 404
    await _as(client, container, ann)
    await client.patch(f"/api/agents/{agent}/meta", json={"visibility": "public"})
    await _as(client, container, bob)
    assert (await client.put(f"/api/icons/agent/{agent}", files=icon)).status_code == 403
    assert (await client.put(f"/api/icons/user/{ann}", files=icon)).status_code == 403
    assert (await client.put(f"/api/icons/user/{bob}", files=icon)).status_code == 200
    assert (await client.put("/api/icons/unknown_kind/x1", files=icon)).status_code == 404


async def test_repair_cases_follow_process_visibility(client, container, ann_and_bob):
    ann, bob = ann_and_bob
    await _as(client, container, ann)
    proc = (await client.post("/api/processes", json={"name": "Proces Ani"})).json()
    async with container.db.sessionmaker() as s:
        case = RepairCase(
            kind="start",
            process_id=proc["id"],
            process_name="Proces Ani",
            fingerprint="f1",
            error="NIP 123 odrzucony",
            owner_id=ann,
        )
        s.add(case)
        await s.commit()
        case_id = case.id
    assert [c["id"] for c in (await client.get("/api/repair/cases")).json()["items"]] == [case_id]
    await _as(client, container, bob)
    assert (await client.get("/api/repair/cases")).json()["items"] == []
    assert (await client.get(f"/api/repair/cases/{case_id}")).status_code == 404


def test_task_with_named_people_is_decided_only_by_them():
    task = human.HumanTask(kind="approval", assignees={"user_ids": ["u1"], "group_ids": ["g1"]})
    named = type(
        "P", (), {"user_id": "u1", "group_ids": frozenset(), "can": lambda self, p: False}
    )()
    in_group = type(
        "P", (), {"user_id": "u2", "group_ids": frozenset({"g1"}), "can": lambda self, p: False}
    )()
    other = type(
        "P", (), {"user_id": "u3", "group_ids": frozenset(), "can": lambda self, p: False}
    )()
    assert human.can_decide(task, named) and human.can_decide(task, in_group)
    assert not human.can_decide(task, other)
    assert human.can_decide(human.HumanTask(kind="approval", assignees={}), other)


async def test_usage_lists_hide_private_elements_of_others(client, container):
    ann = await _user(client, "ania", ["agent_author"])
    bob = await _user(client, "bartek", ["agent_author"])
    await _as(client, container, bob)
    skill = (await client.post("/api/skills", json={"name": "Skill Bartka"})).json()
    await client.patch(f"/api/skills/{skill['id']}/meta", json={"visibility": "public"})
    await _as(client, container, ann)
    agent = (
        await client.post(
            "/api/agents", json={"name": "Tajny agent Ani", "role": "x", "skills": [skill["id"]]}
        )
    ).json()
    assert agent.get("id"), agent
    seen = (await client.get(f"/api/skills/{skill['id']}")).json()
    assert seen["used_by"] == ["Tajny agent Ani"]
    await _as(client, container, bob)
    hidden = (await client.get(f"/api/skills/{skill['id']}")).json()
    assert hidden["used_by"] == [] and hidden["used_by_agents"] == []
    gone = await client.delete(f"/api/skills/{skill['id']}")
    assert gone.status_code == 409 and "Tajny" not in gone.text


async def test_skill_data_access_needs_object_permission(client, container):
    author = await _user(client, "sylwia", ["skill_author"])
    await _as(client, container, author)
    data = {"enabled": True, "objects": []}
    r = await client.post("/api/skills", json={"name": "Dane", "abpm_data": data})
    assert (
        r.status_code == 422 and r.json()["error"]["issues"][0]["code"] == "agents.data_forbidden"
    )
    plain = await client.post("/api/skills", json={"name": "Bez danych"})
    assert plain.status_code == 201
    await _as(client, container, None)
    granted = await client.post("/api/skills", json={"name": "Dane", "abpm_data": data})
    assert granted.status_code == 201


async def test_record_runs_only_of_visible_processes(client, container, ann_and_bob):
    ann, bob = ann_and_bob
    await _as(client, container, ann)
    proc = (await client.post("/api/processes", json={"name": "Proces Ani"})).json()
    async with container.db.sessionmaker() as s:
        row = await processes.get(s, proc["id"])
        run = engine.ProcessRun(
            process_id=row.id, process_version=1, name=row.name, spec=row.spec, owner_id=ann
        )
        s.add(run)
        await s.flush()
        s.add(links.RunRecord(run_id=run.id, object_id="o1", record_id="r1", role="input"))
        await s.commit()
    for user, expected in ((ann, 1), (bob, 0)):
        async with container.db.sessionmaker() as s:
            viewer = await _principal(container, user)
            found = await links.for_record(s, "o1", "r1", viewer=viewer)
        assert len(found) == expected
