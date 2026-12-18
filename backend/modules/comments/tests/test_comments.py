# SPDX-License-Identifier: LicenseRef-ABPM
"""Komentarze: dostęp jak do elementu, edycja tylko autora, oczyszczanie HTML, eksport i import."""

from __future__ import annotations

import pytest

from modules import identity
from modules.comments.sanitize import clean
from modules.identity import sessions

PASSWORD = "Atrapa-Testowa#7x9-test"


@pytest.fixture
async def users(client, container):
    ids = {}
    async with container.db.sessionmaker() as s:
        for name in ("ola", "jan", "ewa"):
            user = await identity.service.create_user(
                s, name, name.title(), ["configurator", "skill_author"]
            )
            await sessions.set_password(s, user, PASSWORD)
            ids[name] = user.id
        await s.commit()
    container.settings.auth_enabled = True
    out = []
    for name in ("ola", "jan", "ewa"):
        r = await client.post(
            "/api/auth/login", json={"username": name, "password": PASSWORD, "bearer": True}
        )
        out.append({"Authorization": f"Bearer {r.json()['token']}"})
    client.cookies.clear()
    return out[0], out[1], out[2], ids


async def _knowledge(client, ola):
    r = await client.post(
        "/api/knowledge", headers=ola, json={"kind": "text", "title": "Regulamin", "value": "x"}
    )
    return r.json()["id"]


def test_clean_keeps_basic_markup_and_drops_the_rest():
    html = (
        '<p onclick="x()">Hej <b>tu</b></p><script>alert(1)</script>'
        '<a href="javascript:alert(1)">zły</a><a href="https://a.pl/x?y=1&z=2">dobry</a><img src=x>'
    )
    out = clean(html)
    assert "script" not in out and "alert" not in out.replace("zły", "")
    assert "onclick" not in out and "javascript" not in out and "<img" not in out
    assert '<a href="https://a.pl/x?y=1&amp;z=2"' in out
    assert out.startswith("<p>Hej <b>tu</b></p>")


async def test_comments_follow_access_and_only_author_changes(client, users):
    ola, jan, ewa, ids = users
    kid = await _knowledge(client, ola)
    base = f"/api/comments/knowledge/{kid}"
    assert (await client.get(base, headers=jan)).status_code == 404
    assert (await client.post(base, headers=jan, json={"body": "<p>x</p>"})).status_code == 404

    mine = await client.post(base, headers=ola, json={"body": "<p>Pierwszy <i>wpis</i></p>"})
    assert mine.status_code == 201 and mine.json()["mine"] is True
    cid = mine.json()["id"]

    await client.put(
        f"/api/sharing/knowledge/{kid}/users", headers=ola, json={"user_ids": [ids["jan"]]}
    )
    seen = (await client.get(base, headers=jan)).json()
    assert [c["author"] for c in seen] == ["Ola"] and seen[0]["mine"] is False
    assert (await client.get(base, headers=ewa)).status_code == 404

    reply = await client.post(base, headers=jan, json={"body": "<p>Odpowiedź</p>"})
    assert reply.status_code == 201
    assert (
        await client.put(f"{base}/{cid}", headers=jan, json={"body": "<p>x</p>"})
    ).status_code == 403
    assert (await client.delete(f"{base}/{cid}", headers=jan)).status_code == 403

    edited = await client.put(f"{base}/{cid}", headers=ola, json={"body": "<p>Zmieniony</p>"})
    assert edited.json()["body"] == "<p>Zmieniony</p>" and edited.json()["edited_at"]
    assert (await client.delete(f"{base}/{cid}", headers=ola)).status_code == 204
    assert [c["author"] for c in (await client.get(base, headers=ola)).json()] == ["Jan"]


async def test_empty_comment_is_rejected(client, users):
    ola, *_ = users
    kid = await _knowledge(client, ola)
    r = await client.post(
        f"/api/comments/knowledge/{kid}",
        headers=ola,
        json={"body": "<p> <br> </p><script>x</script>"},
    )
    assert r.status_code == 422


async def test_export_and_import_with_comments(client, users):
    ola, *_ = users
    kid = await _knowledge(client, ola)
    await client.post(f"/api/comments/knowledge/{kid}", headers=ola, json={"body": "<p>Uwaga</p>"})

    plain = (await client.get(f"/api/transfer/knowledge/{kid}/export", headers=ola)).json()
    assert "comments" not in plain
    full = (
        await client.get(f"/api/transfer/knowledge/{kid}/export?comments=true", headers=ola)
    ).json()
    assert [c["body"] for c in full["comments"]] == ["<p>Uwaga</p>"]

    full["title"] = "Regulamin kopia"
    made = await client.post("/api/transfer/knowledge/import", headers=ola, json=full)
    assert made.status_code == 201
    got = (await client.get(f"/api/comments/knowledge/{made.json()['id']}", headers=ola)).json()
    assert [c["author"] for c in got] == ["Ola"] and got[0]["body"] == "<p>Uwaga</p>"


async def test_package_carries_comments_only_when_asked(client, users):
    ola, *_ = users
    kid = await _knowledge(client, ola)
    await client.post(
        f"/api/comments/knowledge/{kid}", headers=ola, json={"body": "<p>Do paczki</p>"}
    )
    without = await client.post(
        "/api/transfer/packages",
        headers=ola,
        json={"name": "A", "items": [{"kind": "knowledge", "id": kid}]},
    )
    with_c = await client.post(
        "/api/transfer/packages",
        headers=ola,
        json={"name": "B", "items": [{"kind": "knowledge", "id": kid, "comments": True}]},
    )
    assert without.json()["items"][0]["comments"] == 0
    assert with_c.json()["items"][0]["comments"] == 1
    dl = (
        await client.get(f"/api/transfer/packages/{with_c.json()['id']}/download", headers=ola)
    ).json()
    dl["items"][0]["name"] = dl["items"][0]["file"]["title"] = "Z paczki"
    inspected = (await client.post("/api/transfer/packages/inspect", headers=ola, json=dl)).json()
    assert inspected["items"][0]["comments"] == 1
    res = await client.post("/api/transfer/packages/import", headers=ola, json=dl)
    assert res.json()["results"][0]["status"] == "created"


async def test_result_name_note_and_comments_are_for_the_owner_only(client, container, users):
    from modules.human import TaskResult

    ola, jan, _ewa, ids = users
    async with container.db.sessionmaker() as s:
        row = TaskResult(owner_id=ids["ola"], run_id="r1", step_id="s1", title="Akceptacja")
        s.add(row)
        await s.commit()
        rid = row.id

    r = await client.put(
        f"/api/results/{rid}",
        headers=ola,
        json={"name": "  Zamówienie   Kowalski ", "note": "Do sprawdzenia w piątek"},
    )
    assert r.status_code == 200
    assert r.json()["custom_name"] == "Zamówienie Kowalski"
    assert r.json()["custom_note"] == "Do sprawdzenia w piątek"
    listed = (await client.get("/api/results?q=kowalski", headers=ola)).json()
    assert [i["id"] for i in listed["items"]] == [rid]

    made = await client.post(
        f"/api/comments/result/{rid}", headers=ola, json={"body": "<p>Uwaga</p>"}
    )
    assert made.status_code == 201
    assert len((await client.get(f"/api/comments/result/{rid}", headers=ola)).json()) == 1

    assert (
        await client.put(f"/api/results/{rid}", headers=jan, json={"name": "x"})
    ).status_code == 404
    assert (await client.get(f"/api/comments/result/{rid}", headers=jan)).status_code == 404
