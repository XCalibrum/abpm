# SPDX-License-Identifier: LicenseRef-ABPM
"""Katalog pakietów MCP: 100 aplikacji, lista, instalacja z wykryciem narzędzi, import i eksport bez sekretów."""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from app.core.outbound import HttpFactory
from modules.audit import AuditLog
from modules.mcp_gateway import McpServer, package_data, packages

FAKE = Path(__file__).with_name("fake_stdio_server.py")
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40


@pytest.fixture
def remote(container):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "down.example.com":
            return httpx.Response(500, text="boom")
        body = json.loads(request.content)
        if "id" not in body:
            return httpx.Response(202)
        result = (
            {"tools": [{"name": "search"}, {"name": "read"}]}
            if body["method"] == "tools/list"
            else {}
        )
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": result})

    container.services.http = HttpFactory(transport=httpx.MockTransport(handler))


def doc(slug="moj-pakiet", **over):
    base = {
        "slug": slug,
        "name": "Mój pakiet",
        "provider": "Firma",
        "description": "Pakiet próbny.",
        "version": "1.0.0",
        "group": "other",
        "transport": {"kind": "http", "url": "https://mcp.example.com/mcp", "args": [], "env": []},
        "credential": {"kind": "bearer"},
        "guide": {"name": "Dostęp", "summary": "Jak ustawić.", "steps": ["Krok."]},
        "readiness": "ready",
    }
    return {**base, **over}


def file_of(*docs):
    if len(docs) == 1:
        return {"format": packages.PACKAGE_FORMAT, "package": docs[0]}
    return {"format": packages.CATALOG_FORMAT, "packages": list(docs)}


async def add(client, *docs):
    r = await client.post("/api/mcp/packages/import", json={"document": file_of(*docs)})
    assert r.status_code == 201, r.text
    return r.json()


async def test_catalog_has_50_unique_packages_with_guides_icons_and_sources(client):
    docs = packages.builtin_docs()
    assert len(docs) == 50 == len(package_data.APPS)
    assert len({d["slug"] for d in docs}) == 50
    for d in docs:
        packages.parse_doc(d)  # każdy dokument przechodzi własną walidację
        assert d["icon"]["kind"] == "monogram" and d["icon"]["color"]
        assert d["guide"]["steps"] or d["credential"]["kind"] == "none"
        assert d["source"]["checked_at"] and d["version"]
        assert d["credential"]["kind"] in package_data.AUTH
        text = json.dumps(d, ensure_ascii=False)
        assert "—" not in text and "; " not in text
    body = (await client.get("/api/mcp/packages?limit=100")).json()
    assert body["total"] == 50 and len(body["items"]) == 50


async def test_all_builtin_packages_have_a_remote_address(client):
    ready = (await client.get("/api/mcp/packages?readiness=ready&limit=100")).json()
    names = {x["slug"] for x in ready["items"]}
    assert {"github", "notion", "slack", "stripe"} <= names and ready["total"] == 50
    assert all(d["transport"] for d in packages.builtin_docs())


async def test_package_without_transport_installs_from_given_address(client, remote):
    await add(
        client,
        doc("bez-adresu", transport=None, readiness="catalog", credential={"kind": "none"}),
    )
    r = await client.post("/api/mcp/packages/bez-adresu/install", json={})
    assert r.status_code == 422 and r.json()["error"]["issues"][0]["path"] == "url"
    r = await client.post("/api/mcp/packages/bez-adresu/install", json={"url": "ftp://x"})
    assert r.status_code == 422 and r.json()["error"]["issues"][0]["path"] == "url"
    r = await client.post(
        "/api/mcp/packages/bez-adresu/install", json={"url": "https://mcp.example.com/mcp"}
    )
    assert r.status_code == 201, r.text
    assert [t["name"] for t in r.json()["tools"]] == ["search", "read"]


async def test_list_search_alphabet_paging_sorting_and_filters(client):
    r = (await client.get("/api/mcp/packages?q=google&limit=100")).json()
    assert r["total"] >= 9 and all(
        "google" in x["name"].lower() or "google" in x["provider"].lower() for x in r["items"]
    )
    page1 = (await client.get("/api/mcp/packages?limit=10&offset=0")).json()
    page2 = (await client.get("/api/mcp/packages?limit=10&offset=10")).json()
    assert len(page1["items"]) == 10 and not {x["slug"] for x in page1["items"]} & {
        x["slug"] for x in page2["items"]
    }
    assert [x["name"] for x in page1["items"]] == sorted(
        (x["name"] for x in page1["items"]), key=str.lower
    )
    g = (await client.get("/api/mcp/packages?letter=G&limit=100")).json()
    assert g["total"] and all(x["name"].upper().startswith("G") for x in g["items"])
    assert g["letters"]["G"] == g["total"] and sum(g["letters"].values()) == 50
    o = (await client.get("/api/mcp/packages?letter=O&limit=100")).json()
    assert any(x["name"] == "OpenWeatherMap" for x in o["items"])
    by_kind = (await client.get("/api/mcp/packages?credential_kind=oauth2&limit=100")).json()
    assert by_kind["total"] and {x["credential_kind"] for x in by_kind["items"]} == {"oauth2"}
    by_provider = (await client.get("/api/mcp/packages?provider=Atlassian&limit=100")).json()
    assert {x["name"] for x in by_provider["items"]} == {"Jira Software", "Trello", "Jira"}
    desc = (await client.get("/api/mcp/packages?sort=name&desc=true&limit=3")).json()
    assert desc["items"][0]["name"] > desc["items"][-1]["name"]
    assert (
        "Google" in by_provider["groups"].values() and "oauth2" in by_provider["credential_kinds"]
    )


async def test_package_detail_has_guide_oauth_and_provider_link(client):
    body = (await client.get("/api/mcp/packages/gmail")).json()
    guide = body["guide"]
    assert set(guide) >= {
        "name",
        "summary",
        "steps",
        "credential_fields",
        "oauth",
        "provider_setup",
        "verification",
        "common_errors",
    }
    assert "https://www.googleapis.com/auth/gmail.send" in guide["oauth"]["scopes"]
    assert (
        "ekran zgody" in guide["oauth"]["consent_screen"].lower()
        and "7 dni" in guide["oauth"]["refresh"]
    )
    assert guide["provider_setup"].startswith("https://")
    assert (await client.get("/api/mcp/packages/nie-ma")).status_code == 404


async def test_install_http_needs_credential_and_keeps_server_after_discovery(client, remote):
    await add(client, doc())
    r = await client.post("/api/mcp/packages/moj-pakiet/install", json={})
    assert r.status_code == 422 and r.json()["error"]["issues"][0]["code"] == "mcp.credential"
    cred = (
        await client.post(
            "/api/credentials",
            json={"name": "Token próbny", "kind": "bearer", "secret": {"token": "t-1"}},
        )
    ).json()["id"]
    r = await client.post("/api/mcp/packages/moj-pakiet/install", json={"credential_id": cred})
    assert r.status_code == 201, r.text
    assert [t["name"] for t in r.json()["tools"]] == ["search", "read"]
    detail = (await client.get("/api/mcp/packages/moj-pakiet")).json()
    assert detail["installed"][0]["tools"] == 2 and detail["tools_count"] == 2
    listed = (await client.get("/api/mcp/packages?installed=yes")).json()
    assert [x["slug"] for x in listed["items"]] == ["moj-pakiet"]
    # kolizja nazwy jest obsłużona przed zapisem
    again = await client.post("/api/mcp/packages/moj-pakiet/install", json={"credential_id": cred})
    assert again.status_code == 409
    assert (await client.delete("/api/mcp/packages/moj-pakiet/install")).status_code == 204
    assert (await client.get("/api/mcp/packages?installed=yes")).json()["total"] == 0


async def test_failed_discovery_leaves_nothing_installed(client, container, remote):
    bad = doc(
        "zepsuty",
        name="Zepsuty",
        transport={"kind": "http", "url": "https://down.example.com/mcp", "args": [], "env": []},
        credential={"kind": "none"},
    )
    await add(client, bad)
    r = await client.post("/api/mcp/packages/zepsuty/install", json={})
    assert r.status_code == 400 and r.json()["error"]["code"] == "mcp.package_discovery_failed"
    async with container.db.sessionmaker() as s:
        assert (await s.scalars(select(McpServer))).all() == []
        failed = (
            await s.scalars(select(AuditLog).where(AuditLog.action == "mcp_package.install"))
        ).all()
    assert [a.outcome for a in failed] == ["failure"]


async def test_stdio_install_requires_confirmation_and_env_and_hides_values(client):
    stdio = doc(
        "lokalny",
        name="Lokalny",
        transport={
            "kind": "stdio",
            "command": sys.executable,
            "args": [str(FAKE)],
            "env": [{"name": "FAKE_TOKEN", "label": "Token", "required": True}],
        },
        credential={"kind": "none"},
    )
    await add(client, stdio)
    r = await client.post(
        "/api/mcp/packages/lokalny/install", json={"env": {"FAKE_TOKEN": "sekret-xyz"}}
    )
    assert r.status_code == 422 and r.json()["error"]["issues"][0]["code"] == "mcp.confirm_commands"
    r = await client.post("/api/mcp/packages/lokalny/install", json={"confirm_commands": True})
    assert r.status_code == 422 and r.json()["error"]["issues"][0]["code"] == "mcp.env_required"
    r = await client.post(
        "/api/mcp/packages/lokalny/install",
        json={"env": {"FAKE_TOKEN": "sekret-xyz", "INNA": "x"}, "confirm_commands": True},
    )
    assert r.status_code == 422 and r.json()["error"]["issues"][0]["code"] == "mcp.env"
    r = await client.post(
        "/api/mcp/packages/lokalny/install",
        json={"env": {"FAKE_TOKEN": "sekret-xyz"}, "confirm_commands": True},
    )
    assert r.status_code == 201, r.text
    assert r.json()["env_names"] == [
        "FAKE_TOKEN"
    ]  # atrapa serwera sama odsyła wartość w opisie narzędzia
    assert "sekret-xyz" not in json.dumps((await client.get("/api/mcp/packages/lokalny")).json())


async def test_export_has_no_secrets_and_round_trips(client):
    r = await client.get("/api/mcp/packages/github/export")
    out = r.json()
    assert out["format"] == packages.PACKAGE_FORMAT and out["package"]["slug"] == "github"
    cat = (await client.get("/api/mcp/packages/export")).json()
    assert cat["format"] == packages.CATALOG_FORMAT and len(cat["packages"]) == 50
    custom = doc(
        "pelny",
        icon={"kind": "image", "media_type": "image/png", "data": base64.b64encode(PNG).decode()},
    )
    await add(client, custom)
    exported = (await client.get("/api/mcp/packages/pelny/export")).json()
    assert exported["package"]["icon"]["media_type"] == "image/png"
    await client.delete(
        "/api/mcp/packages/pelny/install"
    )  # nic nie zainstalowano: 404, bez wpływu na dane
    preview = (
        await client.post("/api/mcp/packages/import/preview", json={"document": exported})
    ).json()
    assert preview["items"][0]["collision"] == "custom"


async def test_import_preview_collisions_and_choices(client):
    r = (
        await client.post(
            "/api/mcp/packages/import/preview",
            json={"document": file_of(doc("github"), doc("nowy"))},
        )
    ).json()
    assert {i["slug"]: i["collision"] for i in r["items"]} == {"github": "builtin", "nowy": None}
    assert (await client.get("/api/mcp/packages?q=nowy")).json()[
        "total"
    ] == 0  # podgląd niczego nie zapisał
    skipped = await add(client, doc("github"), doc("nowy"))
    assert {i["slug"]: i["result"] for i in skipped["items"]} == {
        "github": "skipped",
        "nowy": "created",
    }
    renamed = (
        await client.post(
            "/api/mcp/packages/import",
            json={"document": file_of(doc("nowy")), "on_conflict": "rename"},
        )
    ).json()
    assert renamed["items"] == [{"slug": "nowy-2", "result": "created"}]
    bad = await client.post(
        "/api/mcp/packages/import", json={"document": file_of(doc("nowy")), "on_conflict": "zastap"}
    )
    assert bad.status_code == 422


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"env_value": "x"}, "mcp.package"),
        ({"description": "token sk-abcdefghijklmnopqrstuvwxyz123456"}, "mcp.package_secret"),
        ({"description": "ghp_abcdefghijklmnopqrstuvwxyz0123456789"}, "mcp.package_secret"),
        ({"slug": "Zły Slug"}, "mcp.package"),
        ({"readiness": "ready", "transport": None}, "mcp.package"),
        ({"icon": {"kind": "image", "media_type": "image/svg+xml", "data": "AAAA"}}, "mcp.package"),
        (
            {
                "icon": {
                    "kind": "image",
                    "media_type": "image/png",
                    "data": base64.b64encode(b"nie png").decode(),
                }
            },
            "mcp.package",
        ),
        (
            {
                "icon": {
                    "kind": "image",
                    "media_type": "image/png",
                    "data": base64.b64encode(PNG + b"0" * 70000).decode(),
                }
            },
            "mcp.package",
        ),
    ],
)
async def test_import_rejects_secrets_unknown_fields_and_bad_icons(client, change, code):
    r = await client.post(
        "/api/mcp/packages/import/preview", json={"document": file_of(doc(**change))}
    )
    assert r.status_code == 422, r.text
    assert code in {i["code"] for i in r.json()["error"]["issues"]}


async def test_import_blocks_private_http_address_and_unknown_format(client):
    internal = doc(
        "wew",
        transport={"kind": "http", "url": "http://169.254.169.254/mcp", "args": [], "env": []},
    )
    r = (
        await client.post("/api/mcp/packages/import/preview", json={"document": file_of(internal)})
    ).json()
    assert r["items"][0]["error"]
    res = await add(client, internal)
    assert res["items"][0]["result"] == "failed"
    bad = await client.post("/api/mcp/packages/import/preview", json={"document": {"format": "x"}})
    assert bad.status_code == 422


async def test_stdio_preview_shows_command_without_running_it(client):
    boom = doc(
        "po-imporcie",
        transport={
            "kind": "stdio",
            "command": "nie-ma-takiego-polecenia",
            "args": ["-x"],
            "env": [],
        },
        credential={"kind": "none"},
    )
    r = (
        await client.post("/api/mcp/packages/import/preview", json={"document": file_of(boom)})
    ).json()
    assert r["items"][0]["command"] == "nie-ma-takiego-polecenia -x"


async def test_agent_google_package_lists_servers_and_reports_missing_transports(client):
    body = (await client.get("/api/mcp/agent-packages/agent-google")).json()
    assert [x["slug"] for x in body["servers"]] == package_data.AGENT_GOOGLE_MCP and len(
        body["servers"]
    ) == 8
    assert body["system_prompt"] and body["rules"] and body["examples"]
    assert body["installable"] is True and body["missing_transports"] == []
    assert len((await client.get("/api/mcp/agent-packages")).json()["items"]) == 1
    assert (await client.get("/api/mcp/agent-packages/brak")).status_code == 404


def test_only_really_verified_servers_carry_a_verification_date():
    docs = {d["slug"]: d for d in packages.builtin_docs()}
    verified = {s for s, d in docs.items() if d["source"]["verified_at"]}
    assert verified == set(package_data.VERIFIED)
    assert all(docs[s]["readiness"] == "ready" for s in verified)
    assert docs["mongodb"]["source"]["verified_at"] is None
