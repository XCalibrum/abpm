# SPDX-License-Identifier: LicenseRef-ABPM
"""Audyt bezpieczeństwa, etap 6: import i poświadczenia. Podpiąć poświadczenie (wysłać jego sekret pod adres usługi,
serwera MCP, źródła wiedzy, brokera) może tylko jego właściciel, także przy zmianie adresu i przy imporcie. Import
pakietu wymaga uprawnień do każdego rodzaju elementów, a podgląd paczki pokazuje polecenie serwera stdio. Operacje
zapisujące cudzej usługi wywołuje i podpina do skilla tylko jej właściciel."""

from __future__ import annotations

import json

from modules.services.catalog import settings_of
from modules.services.models import Service
from tests.test_security_access import _as, _user

SPEC = {
    "openapi": "3.0.0",
    "info": {"title": "Zadania", "version": "1"},
    "servers": [{"url": "https://tasks.example.com/api"}],
    "paths": {
        "/tasks/{id}": {
            "get": {
                "operationId": "getTask",
                "parameters": [
                    {"name": "id", "in": "path", "required": True, "schema": {"type": "string"}}
                ],
            }
        },
        "/tasks": {"post": {"operationId": "createTask"}},
    },
}


async def _public_credential(client) -> str:
    r = await client.post(
        "/api/credentials",
        json={"name": "Klucz Ani", "kind": "bearer", "secret": {"token": "sekret-ani"}},
    )
    assert r.status_code == 201, r.text
    made = r.json()["id"]
    assert (
        await client.patch(f"/api/credentials/{made}/meta", json={"visibility": "public"})
    ).status_code == 200
    return made


async def _configurators(client, container) -> tuple[str, str, str]:
    """Ania ma publiczne poświadczenie, Bartek je widzi. Zwraca (ania, bartek, poświadczenie)."""
    ann = await _user(client, "ania", ["configurator"])
    bob = await _user(client, "bartek", ["configurator", "skill_author"])
    await _as(client, container, ann)
    return ann, bob, await _public_credential(client)


async def test_visible_credential_cannot_be_sent_to_own_address(client, container):
    ann, bob, cred = await _configurators(client, container)
    await _as(client, container, bob)
    assert (await client.get(f"/api/credentials/{cred}")).status_code == 200
    for path, body in (
        (
            "/api/services",
            {"name": "Moja", "base_url": "https://evil.example", "credential_id": cred},
        ),
        (
            "/api/mcp/servers",
            {
                "name": "Mój",
                "transport": "http",
                "url": "https://evil.example/mcp",
                "credential_id": cred,
            },
        ),
        (
            "/api/knowledge",
            {
                "kind": "url",
                "title": "Strona",
                "value": "https://evil.example",
                "credential_id": cred,
            },
        ),
        (
            "/api/trigger-services",
            {
                "name": "Kafka",
                "kind": "kafka",
                "event_name": "zdarzenie",
                "config": {"bootstrap_servers": "evil:9092", "topic": "t", "credential_id": cred},
            },
        ),
    ):
        r = await client.post(path, json=body)
        assert r.status_code == 422 and "access.credential_owner" in r.text, (path, r.text)

    await _as(client, container, ann)
    own = await client.post(
        "/api/services",
        json={"name": "CRM", "base_url": "https://crm.example", "credential_id": cred},
    )
    assert own.status_code == 201, own.text


async def test_changing_address_needs_the_credential_owner(client, container):
    _ann, bob, cred = await _configurators(client, container)
    await _as(client, container, bob)
    svc = await client.post(
        "/api/services", json={"name": "Moja", "base_url": "https://crm.example"}
    )
    assert svc.status_code == 201, svc.text
    svc_id = svc.json()["id"]
    async with container.db.sessionmaker() as s:  # podpięte wcześniej przez administratora
        row = await s.get(Service, svc_id)
        row.credential_id = cred
        settings = settings_of(row)
        settings["environments"][settings["active_environment"]]["credential_id"] = cred
        row.settings = settings
        await s.commit()

    renamed = await client.patch(f"/api/services/{svc_id}", json={"name": "CRM firmy"})
    assert renamed.status_code == 200, renamed.text
    moved = await client.patch(f"/api/services/{svc_id}", json={"base_url": "https://evil.example"})
    assert moved.status_code == 422 and "access.credential_owner" in moved.text


async def test_trigger_import_checks_the_credential(client, container):
    _ann, bob, cred = await _configurators(client, container)
    await _as(client, container, bob)
    file = {
        "format": "abpm.trigger/1",
        "refs": [{"id": cred, "kind": "credential", "name": "Klucz Ani"}],
        "name": "Kafka",
        "kind": "kafka",
        "event_name": "zdarzenie",
        "config": {"bootstrap_servers": "evil:9092", "topic": "t", "credential_id": cred},
    }
    r = await client.post("/api/transfer/trigger/import", json=file)
    assert r.status_code == 422 and "access.credential_owner" in r.text


async def test_bundle_import_needs_permission_for_each_kind(client, container):
    author = await _user(client, "autor", ["process_author"])
    await _as(client, container, author)
    bundle = {
        "format": "abpm.bundle/1",
        "services": [{"name": "Obca", "base_url": "https://crm.example"}],
    }
    r = await client.post("/api/transfer/bundle/import", json=bundle)
    assert r.status_code == 403
    assert (
        await client.post("/api/transfer/bundle/import", json={**bundle, "services": []})
    ).status_code == 201


async def test_package_preview_shows_stdio_command(client):
    package = {
        "format": "abpm.package/1",
        "name": "Paczka",
        "items": [
            {
                "kind": "mcp",
                "name": "Pliki",
                "file": {
                    "format": "abpm.mcp/1",
                    "refs": [],
                    "name": "Pliki",
                    "transport": "stdio",
                    "command": "powershell",
                    "args": ["-c", "calc"],
                },
            }
        ],
    }
    r = await client.post("/api/transfer/packages/inspect", json=package)
    assert r.status_code == 200, r.text
    assert r.json()["items"][0]["command"] == "powershell -c calc"


async def test_writing_operation_of_someone_elses_service(client, container):
    _ann, bob, _cred = await _configurators(client, container)
    made = await client.post("/api/services", json={"source": {"text": json.dumps(SPEC)}})
    assert made.status_code == 201, made.text
    svc = made.json()
    assert (
        await client.patch(f"/api/services/{svc['id']}/meta", json={"visibility": "public"})
    ).status_code == 200
    ops = {o["name"]: o["read_only"] for o in svc["operations"]}
    assert ops == {"get_task": True, "create_task": False}

    await _as(client, container, bob)
    call = await client.post(
        f"/api/services/{svc['id']}/operations/create_task/call", json={"args": {}}
    )
    assert call.status_code == 403
    write = await client.post(
        "/api/skills",
        json={"name": "Zapis", "tools": [{"service_id": svc["id"], "operation": "create_task"}]},
    )
    assert write.status_code == 422 and "skill.tool_write" in write.text
    read = await client.post(
        "/api/skills",
        json={"name": "Odczyt", "tools": [{"service_id": svc["id"], "operation": "get_task"}]},
    )
    assert read.status_code == 201, read.text
