# SPDX-License-Identifier: LicenseRef-ABPM
"""Przeglądanie źródła i wybór pozycji: katalog, adres, Confluence, ostrzeżenie o uciętej liście."""

from __future__ import annotations

import httpx
import pytest

from modules.sources import confluence


async def _source(client, kind: str, value: str, **extra) -> str:
    r = await client.post(
        "/api/knowledge", json={"kind": kind, "title": "S", "value": value, **extra}
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _browse(client, kid: str, ref: str = "") -> list[dict]:
    r = await client.get(f"/api/knowledge/{kid}/browse", params={"ref": ref})
    assert r.status_code == 200, r.text
    return r.json()["items"]


async def _check(client, kid: str) -> dict:
    r = await client.post(f"/api/knowledge/{kid}/check")
    assert r.status_code == 200, r.text
    return r.json()


async def _titles(client, kid: str) -> list[str]:
    return sorted(
        d["title"] for d in (await client.get(f"/api/knowledge/{kid}/documents")).json()["items"]
    )


async def test_directory_selection_replaces_whole_directory(client, tmp_path):
    root = tmp_path / "root"
    (root / "docs").mkdir(parents=True)
    (root / "docs" / "a.md").write_text("alfa", "utf-8")
    (root / "b.md").write_text("beta", "utf-8")
    (tmp_path / "secret.md").write_text("tajne", "utf-8")
    kid = await _source(client, "dir", str(root))
    assert (await _check(client, kid))["documents"] == 2

    nodes = await _browse(client, kid)
    assert [(n["ref"], n["kind"]) for n in nodes] == [("docs", "folder"), ("b.md", "file")]
    assert [n["ref"] for n in await _browse(client, kid, "docs")] == ["docs/a.md"]
    assert (
        await client.get(f"/api/knowledge/{kid}/browse", params={"ref": ".."})
    ).status_code == 502
    outside = await client.post(f"/api/knowledge/{kid}/items", json={"refs": ["../secret.md"]})
    assert outside.status_code == 422

    added = await client.post(
        f"/api/knowledge/{kid}/items", json={"refs": ["docs"], "trails": {"docs": ["top"]}}
    )
    assert added.status_code == 201
    overview = await _check(client, kid)
    assert overview["items"][0]["trail"] == ["top"]
    assert [(i["ref"], i["title"], i["implicit"]) for i in overview["items"]] == [
        ("docs", "docs", False)
    ]
    assert await _titles(client, kid) == ["a.md"]
    assert [n["added"] for n in await _browse(client, kid)] == [True, False]

    # po usunięciu wyboru wraca cały katalog
    item = overview["items"][0]["id"]
    assert (await client.delete(f"/api/knowledge/{kid}/items/{item}")).status_code == 204
    assert (await _check(client, kid))["documents"] == 2


async def test_url_lists_links_of_same_server_only(client, container):
    def site(request: httpx.Request) -> httpx.Response:
        html = (
            '<a href="/guide">Poradnik</a> <a href="/guide#x">dalej</a>'
            '<a href="https://evil.test/x">obcy</a> <a href="/">tu</a>'
        )
        return httpx.Response(200, text=html, headers={"content-type": "text/html"})

    container.sources.env.http._transport = httpx.MockTransport(site)
    kid = await _source(client, "url", "https://docs.example.test/")
    nodes = await _browse(client, kid)
    assert [(n["ref"], n["title"]) for n in nodes] == [
        ("https://docs.example.test/guide", "Poradnik")
    ]
    foreign = await client.get(
        f"/api/knowledge/{kid}/browse", params={"ref": "https://evil.test/x"}
    )
    assert foreign.status_code == 502


@pytest.mark.parametrize(
    ("base", "cloud"),
    [("https://acme.atlassian.net/wiki", True), ("https://confluence.example.test", False)],
)
async def test_confluence_spaces_pages_and_children(client, container, base, cloud):
    def fake(request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/wiki")
        if path in ("/api/v2/spaces", "/rest/api/space"):
            return httpx.Response(
                200, json={"results": [{"id": "7", "key": "PAY", "name": "Płatności"}]}
            )
        if path in ("/api/v2/spaces/7/pages", "/rest/api/space/PAY/content/page"):
            return httpx.Response(200, json={"results": [{"id": "100", "title": "Payments"}]})
        if path in ("/api/v2/pages/100/children", "/rest/api/content/100/child/page"):
            return httpx.Response(200, json={"results": [{"id": "101", "title": "Refunds"}]})
        return httpx.Response(404)

    container.sources.env.http._transport = httpx.MockTransport(fake)
    kid = await _source(client, "url", base, config={"flavor": "cloud" if cloud else "datacenter"})
    [space] = await _browse(client, kid)
    assert (space["kind"], space["selectable"]) == ("space", False)
    assert space["ref"] == ("space:7" if cloud else "space:PAY")
    [page] = await _browse(client, kid, space["ref"])
    assert (page["title"], page["added"]) == ("Payments", False)
    assert [n["title"] for n in await _browse(client, kid, page["ref"])] == ["Refunds"]
    # ta sama strona wklejona inną postacią linku jest oznaczona jako dodana
    link = f"{base}/spaces/PAY/pages/100/Payments"
    assert (
        await client.post(f"/api/knowledge/{kid}/items", json={"refs": [link]})
    ).status_code == 201
    assert (await _browse(client, kid, space["ref"]))[0]["added"]


async def test_cut_page_list_is_reported(client, container, monkeypatch):
    monkeypatch.setattr(confluence, "MAX_PAGES", 2)

    def fake(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/read"):
            return httpx.Response(200, json={"restrictions": {}})
        if path.endswith("/child/page"):
            kids = [{"id": "101"}, {"id": "102"}] if "/100/" in path else []
            return httpx.Response(200, json={"results": kids})
        page_id = path.rsplit("/", 1)[-1]
        return httpx.Response(
            200,
            json={
                "id": page_id,
                "title": f"S{page_id}",
                "version": {"number": 1},
                "body": {"storage": {"value": "<p>x</p>"}},
            },
        )

    container.sources.env.http._transport = httpx.MockTransport(fake)
    base = "https://confluence.example.test"
    kid = await _source(client, "url", base, config={"flavor": "datacenter"})
    await client.post(
        f"/api/knowledge/{kid}/items",
        json={"refs": [f"{base}/pages/viewpage.action?pageId=100"], "include_children": True},
    )
    item = (await _check(client, kid))["items"][0]
    assert item["status"] == "ok" and "pierwsze 2 stron" in item["error"]
    assert item["documents"] == 2
