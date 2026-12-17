# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations


async def _schedule(client, name: str = "Co 5 minut") -> dict:
    r = await client.post(
        "/api/trigger-services",
        json={
            "name": name,
            "kind": "schedule",
            "event_name": "jira-sprawdz",
            "config": {"cron": "*/5 * * * *"},
            "enabled": True,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_schedule_trigger_round_trip_is_disabled_after_import(client):
    svc = await _schedule(client)
    file = (await client.get(f"/api/transfer/trigger/{svc['id']}/export")).json()
    assert file["format"] == "abpm.trigger/1"
    assert file["kind"] == "schedule" and file["config"] == {"cron": "*/5 * * * *"}
    assert (await client.delete(f"/api/trigger-services/{svc['id']}")).status_code in (200, 204)

    made = await client.post("/api/transfer/trigger/import", json=file)
    assert made.status_code == 201, made.text
    got = (await client.get(f"/api/trigger-services/{made.json()['id']}")).json()
    assert got["name"] == "Co 5 minut" and got["enabled"] is False
    assert got["event_name"] == "jira-sprawdz"


async def test_webhook_export_has_no_token_and_imports_with_new_one(client):
    hook = await client.post(
        "/api/trigger-services",
        json={"name": "Hak", "kind": "webhook", "event_name": "x", "config": {}},
    )
    assert hook.status_code == 201, hook.text
    file = (await client.get(f"/api/transfer/trigger/{hook.json()['id']}/export")).json()
    assert "token_hash" not in file["config"] and "token_sealed" not in file["config"]
    assert (
        await client.post("/api/transfer/trigger/import", json={**file, "name": "Hak 2"})
    ).status_code == 201


async def test_package_with_trigger_and_guide_imports_in_order(client):
    agent = (
        await client.post("/api/agents", json={"name": "Senior", "role": "R", "skills": []})
    ).json()
    svc = await _schedule(client)
    guide = (
        await client.post(
            "/api/guides",
            json={
                "name": "Uruchom",
                "steps": [
                    {"kind": "create", "title": "Utwórz", "text": "x", "menu": "agents"},
                    {"kind": "talk", "title": "Pytaj", "agent_id": agent["id"], "prompt": "Hej"},
                ],
            },
        )
    ).json()
    made = await client.post(
        "/api/transfer/packages",
        json={
            "name": "Dev",
            "items": [
                {"kind": "guide", "id": guide["id"]},
                {"kind": "trigger", "id": svc["id"]},
                {"kind": "agent", "id": agent["id"]},
            ],
        },
    )
    assert made.status_code == 201, made.text
    pid = made.json()["id"]
    file = (await client.get(f"/api/transfer/packages/{pid}/download")).json()
    assert [e["kind"] for e in file["items"]] == ["agent", "trigger", "guide"]

    await client.delete(f"/api/guides/{guide['id']}")
    await client.delete(f"/api/trigger-services/{svc['id']}")
    await client.delete(f"/api/agents/{agent['id']}")
    done = await client.post("/api/transfer/packages/import", json=file)
    assert done.status_code == 201, done.text
    statuses = {r["kind"]: r["status"] for r in done.json()["results"]}
    assert statuses == {"agent": "created", "trigger": "created", "guide": "created"}
    again = (await client.get("/api/guides")).json()["items"]
    assert [g["name"] for g in again] == ["Uruchom"]
