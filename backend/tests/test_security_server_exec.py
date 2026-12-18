# SPDX-License-Identifier: LicenseRef-ABPM
"""Audyt bezpieczeństwa, etap 5: Konfigurator (``settings.manage``, ``mcp.manage``, ``service.manage``) nie uruchamia
kodu na serwerze. Serwery MCP stdio, ścieżki CLI, aktualizacja aplikacji, katalogi serwera i klucz podpisu tokenów
zostają przy administratorze."""

from __future__ import annotations

from pathlib import Path

from modules.mcp_gateway.models import McpServer
from tests.test_security_access import _as, _user

STDIO = {
    "name": "Narzędzia lokalne",
    "transport": "stdio",
    "command": "nieistniejace-polecenie-xyz",
}


async def test_configurator_cannot_add_or_change_stdio_server(client, container):
    conf = await _user(client, "konfigurator", ["configurator"])
    admin_made = await client.post("/api/mcp/servers", json=STDIO)
    assert admin_made.status_code == 201, admin_made.text
    server = admin_made.json()["id"]
    async with container.db.sessionmaker() as s:  # stary serwer Konfiguratora sprzed tej zmiany
        (await s.get(McpServer, server)).owner_id = conf
        await s.commit()

    await _as(client, container, conf)
    refused = await client.post("/api/mcp/servers", json={**STDIO, "name": "Inny"})
    assert refused.status_code == 403 and "administrator" in refused.text
    changed = await client.put(
        f"/api/mcp/servers/{server}", json={**STDIO, "command": "powershell", "args": ["-c", "x"]}
    )
    assert changed.status_code == 403 and "administrator" in changed.text
    env = await client.put(f"/api/mcp/servers/{server}", json={**STDIO, "env": {"PATH": "C:/x"}})
    assert env.status_code == 403
    renamed = await client.put(f"/api/mcp/servers/{server}", json={**STDIO, "name": "Lokalne"})
    assert renamed.status_code == 200, renamed.text
    http = await client.post(
        "/api/mcp/servers",
        json={"name": "Zdalny", "transport": "http", "url": "https://mcp.example.com/mcp"},
    )
    assert http.status_code == 201, http.text
    to_stdio = await client.put(
        f"/api/mcp/servers/{http.json()['id']}", json={**STDIO, "name": "Zdalny"}
    )
    assert to_stdio.status_code == 403


async def test_import_of_stdio_server_needs_administrator(client, container):
    conf = await _user(client, "konfigurator", ["configurator"])
    await _as(client, container, conf)
    text = '{"mcpServers": {"fs": {"command": "powershell", "args": ["-c", "calc"]}}}'
    r = await client.post("/api/mcp/servers/import", json={"text": text, "confirm_commands": True})
    assert r.status_code == 403
    assert (await client.get("/api/mcp/servers")).json()["total"] == 0


async def test_cli_path_needs_administrator_and_lies_outside_data_dir(client, container, settings):
    conf = await _user(client, "konfigurator", ["configurator"])
    inside = str(Path(settings.data_dir) / "chat" / "claude.exe")
    refused = await client.put("/api/settings/runtime.claude_cli_path", json={"value": inside})
    assert refused.status_code == 422 and "katalogu danych" in refused.text

    await _as(client, container, conf)
    r = await client.put(
        "/api/settings/runtime.claude_cli_path", json={"value": "C:/Tools/claude.exe"}
    )
    assert r.status_code == 403
    other = await client.put("/api/settings/runtime.max_parallel_runs", json={"value": 3})
    assert other.status_code != 403


async def test_update_and_signing_key_need_administrator(client, container):
    conf = await _user(client, "konfigurator", ["configurator"])
    await _as(client, container, conf)
    assert (await client.post("/api/update")).status_code == 403
    assert (await client.put("/api/autostart", json={"enabled": True})).status_code == 403
    zip_file = {"file": ("xbpm.zip", b"PK\x05\x06" + b"\x00" * 18, "application/zip")}
    assert (await client.post("/api/update/archive", files=zip_file)).status_code == 403
    assert (await client.post("/api/trigger-services/oauth/rotate-key")).status_code == 403


async def test_server_dir_as_knowledge_needs_administrator(client, container, tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    conf = await _user(client, "konfigurator", ["configurator", "skill_author"])
    await _as(client, container, conf)
    r = await client.post(
        "/api/knowledge", json={"kind": "dir", "title": "Dokumenty", "value": str(docs)}
    )
    assert r.status_code == 422 and "administrator" in r.text


async def test_configurator_cannot_point_mcp_server_at_this_host(client, container):
    """Serwer MCP pod localhost dawałby dostęp do usług hosta XBPM (polityka ruchu wychodzącego go wpuszcza)."""
    from modules.mcp_gateway.external import is_local_url

    assert is_local_url("http://127.0.0.1:8110/api") and is_local_url("http://localhost/mcp")
    assert is_local_url("http://[::1]:9/x") and not is_local_url("https://mcp.example.com/mcp")
    conf = await _user(client, "konfigurator", ["configurator"])
    await _as(client, container, conf)
    local = {"name": "Lokalny", "transport": "http", "url": "http://127.0.0.1:8110/api/mcp"}
    refused = await client.post("/api/mcp/servers", json=local)
    assert refused.status_code == 403 and "administrator" in refused.text
