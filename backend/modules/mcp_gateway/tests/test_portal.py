# SPDX-License-Identifier: LicenseRef-ABPM
"""Katalog gotowych paczek z portalu: bufor, praca bez internetu, min_version, podgląd i instalacja z portalu."""

from __future__ import annotations

import json

import httpx
import pytest

from app.core import local_dirs
from app.core.errors import ValidationFailed
from app.core.outbound import HttpFactory
from modules.mcp_gateway import packages, portal

PACK = {
    "slug": "moj-pakiet",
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


def entry(slug, **over):
    base = {
        "slug": slug,
        "kind": "mcp",
        "name": {"pl": f"Paczka {slug}", "en": f"Pack {slug}"},
        "description": {"pl": "Opis.", "en": "Description."},
        "category": "dev",
        "version": "1.0.0",
        "pack_url": f"https://xbpm.pl/packs/{slug}/pack.json",
    }
    return {**base, **over}


@pytest.fixture
def portal_env(container, tmp_path, monkeypatch):
    monkeypatch.setattr(local_dirs._config, "data_dir", tmp_path)
    state = {
        "items": [entry("moj-pakiet", featured=True), entry("nowa", min_version="99.0.0")],
        "down": False,
        "calls": 0,
    }

    def handler(request: httpx.Request) -> httpx.Response:
        state["calls"] += 1
        if state["down"]:
            return httpx.Response(503)
        if request.url.path.endswith("catalog.json"):
            return httpx.Response(
                200, json={"format": portal.CATALOG_FORMAT, "items": state["items"]}
            )
        return httpx.Response(200, json={"format": packages.PACKAGE_FORMAT, "package": PACK})

    container.services.http = HttpFactory(transport=httpx.MockTransport(handler))
    return state


async def online(client, value=True):
    r = await client.put("/api/settings/packs.online", json={"value": value})
    assert r.status_code == 200, r.text


async def test_offline_by_default_does_not_touch_network(client, portal_env):
    body = (await client.get("/api/mcp/portal")).json()
    assert body["items"] == [] and body["online"] is False and body["error"]
    assert portal_env["calls"] == 0


async def test_lists_caches_and_keeps_last_copy_on_portal_error(client, portal_env):
    await online(client)
    body = (await client.get("/api/mcp/portal")).json()
    assert [i["slug"] for i in body["items"]] == ["moj-pakiet", "nowa"]  # polecane pierwsze
    assert body["items"][0]["name"] == "Paczka moj-pakiet"
    assert body["items"][1]["supported"] is False
    await client.get("/api/mcp/portal")
    assert portal_env["calls"] == 1  # drugi odczyt z bufora
    portal_env["down"] = True
    body = (await client.get("/api/mcp/portal?refresh=true")).json()
    assert body["total"] == 2 and "503" in body["error"]  # ostatnia kopia zostaje
    await online(client, False)
    body = (await client.get("/api/mcp/portal?lang=en")).json()
    assert body["total"] == 2 and body["items"][0]["name"] == "Pack moj-pakiet"


async def test_detail_of_one_pack(client, portal_env):
    await online(client)
    body = (await client.get("/api/mcp/portal/moj-pakiet?lang=en")).json()
    assert body["slug"] == "moj-pakiet" and body["name"] == "Pack moj-pakiet"
    assert (await client.get("/api/mcp/portal/nie-ma")).status_code == 404


async def test_kind_filter_accepts_a_list(client, portal_env):
    await online(client)
    assert (await client.get("/api/mcp/portal?kind=agent")).json()["total"] == 0
    assert (await client.get("/api/mcp/portal?kind=agent,mcp")).json()["total"] == 2


async def test_search_letter_and_paging(client, portal_env):
    await online(client)
    body = (await client.get("/api/mcp/portal?q=NOWA")).json()
    assert [i["slug"] for i in body["items"]] == ["nowa"]
    body = (await client.get("/api/mcp/portal?letter=P&limit=1&offset=1")).json()
    assert body["total"] == 2 and len(body["items"]) == 1 and body["letters"] == {"P": 2}


async def test_preview_and_install_from_portal_and_min_version(client, portal_env):
    await online(client)
    prev = await client.post("/api/mcp/portal/moj-pakiet/preview")
    assert prev.status_code == 200 and prev.json()["items"][0]["slug"] == "moj-pakiet"
    assert (
        await client.get("/api/mcp/packages/moj-pakiet")
    ).status_code == 404  # podgląd nie zapisuje
    done = await client.post("/api/mcp/portal/moj-pakiet/install", json={})
    assert done.status_code == 201, done.text
    assert (await client.get("/api/mcp/packages/moj-pakiet")).status_code == 200
    old = await client.post("/api/mcp/portal/nowa/preview")
    assert old.status_code == 502 and "99.0.0" in old.json()["error"]["message"]
    assert (await client.post("/api/mcp/portal/brak/preview")).status_code == 404


async def test_raw_pack_for_sharing_and_min_version(client, portal_env):
    await online(client)
    raw = await client.get("/api/mcp/portal/moj-pakiet/pack")
    assert raw.status_code == 200 and raw.json()["format"] == packages.PACKAGE_FORMAT
    old = await client.get("/api/mcp/portal/nowa/pack")
    assert old.status_code == 502 and "99.0.0" in old.json()["error"]["message"]


def test_single_kind_file_is_wrapped_into_a_package():
    item = entry("serwer-x", min_version="0.1.8")
    single = {"format": "abpm.mcp/1", "name": "Serwer X", "transport": "http"}
    wrapped = portal.wrap(single, item)
    assert wrapped["format"] == "abpm.package/1" and wrapped["min_version"] == "0.1.8"
    assert wrapped["items"] == [{"kind": "mcp", "name": "Serwer X", "file": single}]
    pkg = {"format": "abpm.package/1", "items": []}
    assert portal.wrap(pkg, item) is pkg
    assert (
        portal.wrap({"format": packages.PACKAGE_FORMAT, "package": {}}, item)["format"]
        == packages.PACKAGE_FORMAT
    )


def test_registry_versions_are_normalized_and_one_bad_item_is_skipped():
    """Rejestr zapisuje wersje jak „1.0”, a jedna zła pozycja nie może psuć całego katalogu."""
    items = portal.parse_catalog(
        {
            "format": portal.CATALOG_FORMAT,
            "items": [
                entry("dobra", version="1.0", min_version="0.1"),
                entry("zla", pack_url="http://a.pl/p.json"),
                entry("druga", version="2"),
            ],
        }
    )
    assert [(i["slug"], i["version"], i["min_version"]) for i in items] == [
        ("dobra", "1.0.0", "0.1.0"),
        ("druga", "2.0.0", None),
    ]
    assert portal.supported({"min_version": "0.1.0"})


def test_rejects_secrets_http_urls_and_unknown_fields():
    assert not portal.parse_catalog(
        {"format": portal.CATALOG_FORMAT, "items": [entry("xx", pack_url="http://a.pl/p.json")]}
    )
    assert not portal.parse_catalog(
        {"format": portal.CATALOG_FORMAT, "items": [entry("xx", extra=1)]}
    )
    with pytest.raises(ValidationFailed):
        portal.parse_catalog(
            {
                "format": portal.CATALOG_FORMAT,
                "items": [entry("xx", description={"pl": "sk-" + "a" * 30})],
            }
        )
    items = portal.parse_catalog(
        {"format": portal.CATALOG_FORMAT, "items": [entry("xx"), entry("xx")]}
    )
    assert len(items) == 1
    assert json.dumps(items)
