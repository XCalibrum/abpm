# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations


async def _know(client, title: str) -> dict:
    r = await client.post("/api/knowledge", json={"kind": "text", "title": title, "value": "treść"})
    assert r.status_code == 201, r.text
    return r.json()


async def _skill(client, name: str, knowledge: list[str]) -> dict:
    r = await client.post(
        "/api/skills", json={"name": name, "instructions": "x", "knowledge": knowledge}
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_skill_and_agent_round_trip_remaps_references_by_name(client):
    know = await _know(client, "Regulamin")
    skill = await _skill(client, "Analiza", [know["id"]])
    agent = (
        await client.post(
            "/api/agents", json={"name": "Analityk", "role": "R", "skills": [skill["id"]]}
        )
    ).json()

    skill_file = (await client.get(f"/api/transfer/skill/{skill['id']}/export")).json()
    agent_file = (await client.get(f"/api/transfer/agent/{agent['id']}/export")).json()
    assert skill_file["format"] == "abpm.skill/1"
    assert skill_file["refs"] == [{"id": know["id"], "kind": "knowledge", "name": "Regulamin"}]
    assert agent_file["refs"] == [{"id": skill["id"], "kind": "skill", "name": "Analiza"}]

    # „druga instalacja”: usuwamy agenta, skill i wiedzę, żeby identyfikatory były nowe
    assert (await client.delete(f"/api/agents/{agent['id']}")).status_code in (200, 204)
    assert (await client.delete(f"/api/skills/{skill['id']}")).status_code in (200, 204)

    missing = await client.post("/api/transfer/agent/import", json=agent_file)
    assert missing.status_code == 422
    assert "Brakuje skilla „Analiza”" in missing.json()["error"]["issues"][0]["message"]

    new_skill = await client.post("/api/transfer/skill/import", json=skill_file)
    assert new_skill.status_code == 201, new_skill.text
    assert new_skill.json()["id"] != skill["id"]
    created = await client.post("/api/transfer/agent/import", json=agent_file)
    assert created.status_code == 201, created.text
    detail = (await client.get(f"/api/agents/{created.json()['id']}")).json()
    assert detail["spec"]["skills"] == [new_skill.json()["id"]]


async def test_import_rejects_wrong_format_unknown_kind_and_duplicates(client):
    know = await _know(client, "Wiedza")
    file = (await client.get(f"/api/transfer/knowledge/{know['id']}/export")).json()
    assert (
        await client.post("/api/transfer/knowledge/import", json=file)
    ).status_code == 201  # tytuły wiedzy mogą się powtarzać
    assert (await client.post("/api/transfer/skill/import", json=file)).status_code == 422
    assert (await client.post("/api/transfer/nic/import", json=file)).status_code == 404
    assert (await client.get(f"/api/transfer/nic/{know['id']}/export")).status_code == 404


async def test_process_and_service_round_trip(client):
    agent = (await client.post("/api/agents", json={"name": "Wykonawca", "role": "R"})).json()
    spec = {
        "name": "Proces A",
        "pools": [{"id": "p1", "name": "Wykonawca", "agent_id": agent["id"]}],
        "steps": [{"id": "s1", "pool": "p1", "kind": "task", "title": "Zrób"}],
    }
    pr = await client.post("/api/processes", json=spec)
    assert pr.status_code == 201, pr.text
    process = pr.json()
    assert (await client.put(f"/api/processes/{process['id']}", json=spec)).status_code == 200
    file = (await client.get(f"/api/transfer/process/{process['id']}/export")).json()
    assert file["refs"] == [{"id": agent["id"], "kind": "agent", "name": "Wykonawca"}]
    assert (await client.delete(f"/api/processes/{process['id']}")).status_code in (200, 204)
    again = await client.post("/api/transfer/process/import", json=file)
    assert again.status_code == 201, again.text

    svc = await client.post(
        "/api/services", json={"name": "Ręczna", "base_url": "https://example.com/api"}
    )
    assert svc.status_code == 201, svc.text
    sfile = (await client.get(f"/api/transfer/service/{svc.json()['id']}/export")).json()
    assert sfile["name"] == "Ręczna" and sfile["refs"] == []
    assert (await client.post("/api/transfer/service/import", json=sfile)).status_code == 409
    assert (await client.delete(f"/api/services/{svc.json()['id']}")).status_code in (200, 204)
    ok = await client.post("/api/transfer/service/import", json=sfile)
    assert ok.status_code == 201, ok.text
    assert ok.json()["name"] == "Ręczna"


async def test_sub_agents_are_exported_as_references_and_remapped_on_import(client):
    worker = (await client.post("/api/agents", json={"name": "Pracownik"})).json()
    boss = (
        await client.post(
            "/api/agents",
            json={
                "name": "Szef",
                "sub_agents": [{"agent_id": worker["id"], "hint": "Do liczenia"}],
            },
        )
    ).json()
    boss_file = (await client.get(f"/api/transfer/agent/{boss['id']}/export")).json()
    assert boss_file["refs"] == [{"id": worker["id"], "kind": "agent", "name": "Pracownik"}]

    assert (await client.delete(f"/api/agents/{boss['id']}")).status_code == 204
    assert (await client.delete(f"/api/agents/{worker['id']}")).status_code == 204
    missing = await client.post("/api/transfer/agent/import", json=boss_file)
    assert missing.status_code == 422
    assert "Brakuje agenta „Pracownik”" in missing.json()["error"]["issues"][0]["message"]

    new_worker = await client.post(
        "/api/transfer/agent/import",
        json={"format": "abpm.agent/1", "name": "Pracownik", "refs": []},
    )
    assert new_worker.status_code == 201, new_worker.text
    created = await client.post("/api/transfer/agent/import", json=boss_file)
    assert created.status_code == 201, created.text
    detail = (await client.get(f"/api/agents/{created.json()['id']}")).json()
    assert detail["spec"]["sub_agents"] == [
        {"agent_id": new_worker.json()["id"], "hint": "Do liczenia"}
    ]


async def test_bundle_finds_object_by_old_api_name(client):
    one = {
        "format": "abpm.bundle/1",
        "objects": [
            {
                "name": "Klient",
                "key": "customer",
                "fields": [{"key": "nr", "label": "Nr", "unique": True}],
            }
        ],
    }
    assert (await client.post("/api/transfer/bundle/import", json=one)).status_code == 201
    obj = (await client.get("/api/objects")).json()["items"][0]
    renamed = await client.put(
        f"/api/objects/{obj['id']}",
        json={
            "name": "Klient",
            "key": "client",
            "fields": [{"key": "nr", "label": "Nr", "unique": True}],
        },
    )
    assert renamed.status_code == 200, renamed.text
    old = {**one, "records": [{"object": "customer", "key": "nr", "data": {"nr": "1"}}]}
    again = await client.post("/api/transfer/bundle/import", json=old)
    assert again.status_code == 201, again.text
    assert again.json()["skipped"] == ["Klient"]
    assert len((await client.get("/api/objects")).json()["items"]) == 1
    rows = (await client.get(f"/api/objects/{obj['id']}/records")).json()
    assert rows["total"] == 1


async def test_bundle_page_marks_failed_related_row_with_run_and_retry(client):
    bundle = {
        "format": "abpm.bundle/1",
        "objects": [
            {
                "name": "Zamówienie",
                "key": "zam",
                "fields": [{"key": "numer", "label": "Numer", "unique": True}],
            },
            {
                "name": "Wysyłka",
                "key": "wys",
                "fields": [
                    {"key": "numer", "label": "Numer"},
                    {"key": "status", "label": "Status"},
                    {"key": "przebieg", "label": "Przebieg"},
                ],
            },
        ],
        "pages": [
            {
                "name": "Podgląd zamówienia",
                "components": [
                    {
                        "id": "zam",
                        "type": "record",
                        "title": "Zamówienie",
                        "object_key": "zam",
                        "param": "numer",
                        "key_field": "numer",
                        "columns": ["numer"],
                        "related": [
                            {
                                "title": "Wysyłki",
                                "object_key": "wys",
                                "match_field": "numer",
                                "source_field": "numer",
                                "columns": ["status"],
                                "run_field": "przebieg",
                                "retry_field": "status",
                                "retry_value": "Błąd",
                            }
                        ],
                    }
                ],
            }
        ],
    }
    r = await client.post("/api/transfer/bundle/import", json=bundle)
    assert r.status_code == 201, r.text
    again = await client.post("/api/transfer/bundle/import", json=bundle)
    assert again.json()["created"] == [] and len(again.json()["skipped"]) == 3
    objs = {o["key"]: o["id"] for o in (await client.get("/api/objects")).json()["items"]}
    for key, data in (
        ("zam", {"numer": "Z1"}),
        ("wys", {"numer": "Z1", "status": "Błąd", "przebieg": "run-1"}),
        ("wys", {"numer": "Z1", "status": "Sukces", "przebieg": "run-2"}),
    ):
        made = await client.post(f"/api/objects/{objs[key]}/records", json={"data": data})
        assert made.status_code == 201, made.text
    page = (await client.get("/api/pages")).json()["items"][0]
    data = await client.get(
        f"/api/pages/{page['id']}/components/zam/data", params={"params": '{"numer": "Z1"}'}
    )
    rows = data.json()["related"][0]["rows"]
    failed = [row for row in rows if row.get("_retry")]
    assert len(failed) == 1 and failed[0]["_run"] == "run-1"


async def test_mcp_server_round_trip_keeps_credential_name_without_secrets(client, container):
    import httpx

    from app.core.outbound import HttpFactory

    container.services.http = HttpFactory(
        transport=httpx.MockTransport(lambda r: httpx.Response(404))
    )
    cred = (
        await client.post(
            "/api/credentials",
            json={"name": "Token wiki", "kind": "bearer", "secret": {"token": "tajne-55"}},
        )
    ).json()
    folder = (await client.post("/api/folders", json={"name": "Zdalne", "scope": "mcp"})).json()
    srv = (
        await client.post(
            "/api/mcp/servers",
            json={
                "name": "Lokalny",
                "transport": "stdio",
                "command": "nie-ma-takiego-polecenia-abpm",
                "env": {"KLUCZ": "tajne-66"},
            },
        )
    ).json()
    await client.patch(f"/api/mcp/servers/{srv['id']}/meta", json={"folder_id": folder["id"]})
    http = (
        await client.post(
            "/api/mcp/servers",
            json={
                "name": "Wiki",
                "transport": "http",
                "url": "https://mcp.example.com/mcp",
                "credential_id": cred["id"],
            },
        )
    ).json()
    stdio_file = (await client.get(f"/api/transfer/mcp/{srv['id']}/export")).json()
    http_file = (await client.get(f"/api/transfer/mcp/{http['id']}/export")).json()
    assert stdio_file["format"] == "abpm.mcp/1" and stdio_file["env_names"] == ["KLUCZ"]
    assert stdio_file["folder"] == "Zdalne" and "tajne" not in str(stdio_file)
    assert http_file["refs"] == [{"id": cred["id"], "kind": "credential", "name": "Token wiki"}]

    for x in (srv, http):
        assert (await client.delete(f"/api/mcp/servers/{x['id']}")).status_code == 204
    made = await client.post("/api/transfer/mcp/import", json=stdio_file)
    assert made.status_code == 201, made.text
    again = await client.post("/api/transfer/mcp/import", json=http_file)
    assert again.status_code == 201, again.text
    items = {x["name"]: x for x in (await client.get("/api/mcp/servers")).json()["items"]}
    assert items["Lokalny"]["folder_id"] == folder["id"]
    assert items["Lokalny"]["env_names"] == ["KLUCZ"] and items["Lokalny"]["discovered_at"] is None
    assert items["Wiki"]["credential_id"] == cred["id"]
    assert (await client.post("/api/transfer/mcp/import", json=http_file)).status_code == 409


async def test_writable_dir_keeps_its_flag_in_export_and_import(client, tmp_path):
    project = tmp_path / "projekt"
    project.mkdir()
    body = {"kind": "dir", "title": "Projekt", "value": str(project), "config": {"writable": True}}
    know = await client.post("/api/knowledge", json=body)
    assert know.status_code == 201, know.text
    exported = (await client.get(f"/api/transfer/knowledge/{know.json()['id']}/export")).json()
    assert exported["config"]["writable"] is True
    plain = (await _know(client, "Bez ustawień"))["id"]
    assert (await client.get(f"/api/transfer/knowledge/{plain}/export")).json()["config"] is None
    assert (await client.delete(f"/api/knowledge/{know.json()['id']}")).status_code == 204
    again = await client.post("/api/transfer/knowledge/import", json=exported)
    assert again.status_code == 201, again.text
    assert (await client.get(f"/api/knowledge/{again.json()['id']}")).json()["config"][
        "writable"
    ] is True
