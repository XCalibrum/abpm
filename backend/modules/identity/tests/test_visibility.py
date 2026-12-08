# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

from modules.identity import principal_for
from modules.identity.models import User


async def _user(client, name: str, roles: list[str]) -> str:
    r = await client.post("/api/users", json={"username": name, "roles": roles})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _as(client, container, user_id: str) -> None:
    async with container.db.sessionmaker() as s:
        user = await s.get(User, user_id)
        client._transport.app.state.identity_stub_principal = await principal_for(s, user)


async def _admin(client, container) -> None:
    async with container.db.sessionmaker() as s:
        from modules.identity import resolve_principal

        client._transport.app.state.identity_stub_principal = await resolve_principal(s)


async def _agent(client, name: str) -> dict:
    r = await client.post("/api/agents", json={"name": name, "role": "Analityk"})
    assert r.status_code == 201, r.text
    return r.json()


async def test_private_resource_is_invisible_public_is_read_only_and_copy_is_owned(
    client, container
):
    ann = await _user(client, "ania", ["process_author"])
    bob = await _user(client, "bartek", ["process_author"])
    await _as(client, container, ann)
    agent = await _agent(client, "Agent Ani")
    assert agent["visibility"] == "private" and agent["owner_id"] == ann
    await _as(client, container, bob)
    assert (await client.get(f"/api/agents/{agent['id']}")).status_code == 404  # cudzy prywatny
    assert all(a["id"] != agent["id"] for a in (await client.get("/api/agents")).json()["items"])
    assert (await client.post(f"/api/agents/{agent['id']}/duplicate")).status_code == 404
    await _as(client, container, ann)
    pub = await client.patch(
        f"/api/agents/{agent['id']}/meta",
        json={"visibility": "public", "tags": [" Finanse ", "finanse", "A  B"]},
    )
    assert pub.json()["visibility"] == "public" and pub.json()["tags"] == ["finanse", "a b"]
    await _as(client, container, bob)
    assert (await client.get(f"/api/agents/{agent['id']}")).status_code == 200
    assert (
        await client.put(f"/api/agents/{agent['id']}", json={"name": "Agent Ani", "role": "Inny"})
    ).status_code == 403
    assert (await client.delete(f"/api/agents/{agent['id']}")).status_code == 403
    assert (
        await client.patch(f"/api/agents/{agent['id']}/meta", json={"visibility": "private"})
    ).status_code == 403
    mine = (await client.get("/api/agents", params={"scope": "mine"})).json()["items"]
    pub_list = (await client.get("/api/agents", params={"scope": "public"})).json()["items"]
    assert mine == [] and [a["id"] for a in pub_list] == [agent["id"]]
    copy = await client.post(f"/api/agents/{agent['id']}/duplicate")
    assert copy.status_code == 201
    body = copy.json()
    assert body["owner_id"] == bob and body["visibility"] == "private" and body["id"] != agent["id"]
    assert (
        await client.put(f"/api/agents/{body['id']}", json={**body["spec"], "role": "Moja"})
    ).status_code == 200


async def test_admin_sees_everything_and_publication_checks_dependencies(client, container):
    ann = await _user(client, "ania", ["process_author"])
    await _as(client, container, ann)
    agent = await _agent(client, "Prywatny agent")
    proc = (await client.post("/api/processes", json={"name": "Proces Ani"})).json()
    spec = {
        "name": "Proces Ani",
        "pools": [{"id": "a", "agent_id": agent["id"]}],
        "steps": [
            {"id": "k1", "pool": "a", "kind": "task", "title": "K"},
            {"id": "end", "pool": "a", "kind": "end", "title": "Koniec"},
        ],
        "edges": [{"id": "e1", "source": "k1", "target": "end"}],
        "start": "k1",
    }
    assert (await client.put(f"/api/processes/{proc['id']}", json=spec)).status_code == 200
    # publiczny proces z prywatnym agentem — inni nie mogliby go uruchomić
    blocked = await client.patch(f"/api/processes/{proc['id']}/meta", json={"visibility": "public"})
    assert blocked.status_code == 409 and "Prywatny agent" in blocked.json()["error"]["message"]
    assert (
        await client.patch(f"/api/agents/{agent['id']}/meta", json={"visibility": "public"})
    ).status_code == 200
    ok = await client.patch(f"/api/processes/{proc['id']}/meta", json={"visibility": "public"})
    assert ok.status_code == 200 and ok.json()["visibility"] == "public"
    # inny użytkownik uruchamia publiczny proces, ale nie edytuje go
    bob = await _user_as_admin(client, container, "bartek", ["executor"])
    await _as(client, container, bob)
    assert (await client.put(f"/api/processes/{proc['id']}", json=spec)).status_code == 403
    # administrator widzi wszystko, także prywatne
    await _admin(client, container)
    await _as(client, container, ann)
    await client.patch(f"/api/agents/{agent['id']}/meta", json={"visibility": "private"})
    await _admin(client, container)
    assert (await client.get(f"/api/agents/{agent['id']}")).status_code == 200


async def _user_as_admin(client, container, name, roles) -> str:
    await _admin(client, container)
    return await _user(client, name, roles)


async def test_folders_hierarchy_tags_and_delete_keeps_resources(client, container):
    root = (
        await client.post("/api/folders", json={"scope": "agents", "name": "  Finanse   2026 "})
    ).json()
    assert root["name"] == "Finanse 2026"
    sub = (
        await client.post(
            "/api/folders", json={"scope": "agents", "name": "Faktury", "parent_id": root["id"]}
        )
    ).json()
    assert (
        await client.post(
            "/api/folders", json={"scope": "agents", "name": "Faktury", "parent_id": root["id"]}
        )
    ).status_code == 409
    assert (
        await client.post("/api/folders", json={"scope": "agents", "name": "   "})
    ).status_code == 422
    agent = await _agent(client, "Księgowy")
    moved = await client.patch(f"/api/agents/{agent['id']}/meta", json={"folder_id": sub["id"]})
    assert moved.json()["folder_id"] == sub["id"]
    in_folder = (await client.get("/api/agents", params={"folder_id": sub["id"]})).json()["items"]
    assert [a["id"] for a in in_folder] == [agent["id"]]
    assert (await client.get("/api/agents", params={"folder_id": "root"})).json()["items"] == []
    # usunięcie niepustego folderu przenosi zawartość piętro wyżej (agent do folderu nadrzędnego)
    assert (await client.delete(f"/api/folders/{sub['id']}")).status_code == 204
    again = (await client.get(f"/api/agents/{agent['id']}")).json()
    assert again["folder_id"] == root["id"]
    await client.patch(f"/api/agents/{agent['id']}/meta", json={"clear_folder": True})
    ids = {f["id"] for f in (await client.get("/api/folders")).json()["items"]}
    assert ids == {root["id"]}
    # cudzy folder nie jest dostępny
    ann = await _user(client, "ania", ["process_author"])
    await _as(client, container, ann)
    assert (await client.delete(f"/api/folders/{root['id']}")).status_code == 404
    assert (
        await client.patch(f"/api/agents/{agent['id']}/meta", json={"folder_id": root["id"]})
    ).status_code == 404


async def test_skills_and_knowledge_visibility_filters_and_pagination(client, container):
    ann = await _user(client, "ania", ["skill_author"])
    bob = await _user(client, "bartek", ["skill_author"])
    await _as(client, container, ann)
    skill = (
        await client.post("/api/skills", json={"name": "Skill Ani", "instructions": "x"})
    ).json()
    know = (
        await client.post(
            "/api/knowledge", json={"kind": "text", "title": "Wiedza Ani", "value": "treść"}
        )
    ).json()
    assert skill["visibility"] == "private" and know["owner_id"] == ann
    await _as(client, container, bob)
    assert (await client.get(f"/api/skills/{skill['id']}")).status_code == 404
    assert (await client.get("/api/skills")).json() == {"items": [], "total": 0}
    assert (await client.get(f"/api/knowledge/{know['id']}")).status_code == 404
    await _as(client, container, ann)
    assert (
        await client.patch(
            f"/api/skills/{skill['id']}/meta", json={"visibility": "public", "tags": ["Finanse"]}
        )
    ).json()["tags"] == ["finanse"]
    assert (
        await client.patch(f"/api/knowledge/{know['id']}/meta", json={"visibility": "public"})
    ).status_code == 200
    await _as(client, container, bob)
    page = (await client.get("/api/skills", params={"scope": "public", "tag": "finanse"})).json()
    assert [s["id"] for s in page["items"]] == [skill["id"]] and page["total"] == 1
    assert (await client.get("/api/skills", params={"q": "nie ma"})).json()["total"] == 0
    assert (
        await client.get(f"/api/knowledge/{know['id']}")
    ).status_code == 200  # publiczna: odczyt
    edit = await client.put(
        f"/api/skills/{skill['id']}", json={"name": "Skill Ani", "instructions": "y"}
    )
    assert edit.status_code == 403  # ale nie edycja
    assert (await client.delete(f"/api/knowledge/{know['id']}")).status_code == 403
    mine = (await client.get("/api/knowledge", params={"scope": "mine"})).json()
    assert mine["items"] == []
    # paginacja: limit i offset z łączną liczbą
    await _as(client, container, ann)
    for n in range(3):
        await client.post("/api/skills", json={"name": f"Skill {n}", "instructions": "x"})
    first = (await client.get("/api/skills", params={"limit": 2})).json()
    rest = (await client.get("/api/skills", params={"limit": 2, "offset": 2})).json()
    assert (
        first["total"] == rest["total"] == 4
        and len(first["items"]) == 2
        and len(rest["items"]) == 2
    )
    assert not {s["id"] for s in first["items"]} & {s["id"] for s in rest["items"]}


async def test_folder_move_rename_cycle_and_name_clash(client):
    a = (await client.post("/api/folders", json={"scope": "agents", "name": "A"})).json()
    b = (
        await client.post(
            "/api/folders", json={"scope": "agents", "name": "B", "parent_id": a["id"]}
        )
    ).json()
    c = (
        await client.post(
            "/api/folders", json={"scope": "agents", "name": "C", "parent_id": b["id"]}
        )
    ).json()
    # do własnego potomka — cykl
    r = await client.put(f"/api/folders/{a['id']}", json={"parent_id": c["id"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "folders.cycle"
    assert (
        await client.put(f"/api/folders/{a['id']}", json={"parent_id": a["id"]})
    ).status_code == 409
    # przeniesienie C do katalogu głównego i zmiana nazwy
    moved = (
        await client.put(f"/api/folders/{c['id']}", json={"to_root": True, "name": "C2"})
    ).json()
    assert moved["parent_id"] is None and moved["name"] == "C2"
    # B pod C2; kolizja nazw w miejscu docelowym
    assert (await client.put(f"/api/folders/{b['id']}", json={"parent_id": c["id"]})).json()[
        "parent_id"
    ] == c["id"]
    clash = (await client.post("/api/folders", json={"scope": "agents", "name": "B"})).json()
    assert (
        await client.put(f"/api/folders/{clash['id']}", json={"parent_id": c["id"]})
    ).status_code == 409


async def test_each_resource_type_has_its_own_folder_tree(client):
    agents_dir = (
        await client.post("/api/folders", json={"name": "Wspólna", "scope": "agents"})
    ).json()
    procs_dir = (
        await client.post("/api/folders", json={"name": "Wspólna", "scope": "processes"})
    ).json()
    assert (
        agents_dir["scope"] == "agents" and procs_dir["scope"] == "processes"
    )  # ta sama nazwa w korzeniu — osobne drzewa
    assert [
        f["id"]
        for f in (await client.get("/api/folders", params={"scope": "agents"})).json()["items"]
    ] == [agents_dir["id"]]
    # podfolder tylko w drzewie rodzica; folder agentów nie przyjmie procesu i odwrotnie
    bad = await client.post(
        "/api/folders", json={"name": "X", "scope": "processes", "parent_id": agents_dir["id"]}
    )
    assert bad.status_code == 404
    proc = (await client.post("/api/processes", json={"name": "Proces"})).json()
    r = await client.patch(
        f"/api/processes/{proc['id']}/meta", json={"folder_id": agents_dir["id"]}
    )
    assert r.status_code == 404
    ok = await client.patch(
        f"/api/processes/{proc['id']}/meta", json={"folder_id": procs_dir["id"]}
    )
    assert ok.status_code == 200
    moved = await client.put(
        f"/api/folders/{procs_dir['id']}", json={"parent_id": agents_dir["id"]}
    )
    assert moved.status_code == 404  # nie można przenieść między drzewami
    assert (
        await client.post("/api/folders", json={"name": "Zły", "scope": "nic"})
    ).status_code == 422


async def test_deleting_folder_moves_subfolders_up_and_reports_name_clash(client, container):
    top = (await client.post("/api/folders", json={"name": "Góra", "scope": "agents"})).json()
    mid = (
        await client.post(
            "/api/folders", json={"name": "Środek", "scope": "agents", "parent_id": top["id"]}
        )
    ).json()
    leaf = (
        await client.post(
            "/api/folders", json={"name": "Liść", "scope": "agents", "parent_id": mid["id"]}
        )
    ).json()
    assert (await client.delete(f"/api/folders/{mid['id']}")).status_code == 204
    folders = {f["id"]: f for f in (await client.get("/api/folders")).json()["items"]}
    assert mid["id"] not in folders and folders[leaf["id"]]["parent_id"] == top["id"]
    # kolizja nazwy w folderze docelowym: nic się nie zmienia, komunikat mówi co zrobić
    mid2 = (
        await client.post(
            "/api/folders", json={"name": "Drugi", "scope": "agents", "parent_id": top["id"]}
        )
    ).json()
    await client.post(
        "/api/folders", json={"name": "Liść", "scope": "agents", "parent_id": mid2["id"]}
    )
    r = await client.delete(f"/api/folders/{mid2['id']}")
    assert r.status_code == 409 and "Zmień nazwę" in r.json()["error"]["message"]
