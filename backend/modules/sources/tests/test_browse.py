# SPDX-License-Identifier: LicenseRef-ABPM
"""Przeglądanie źródła i wybór pozycji: katalog i adres."""

from __future__ import annotations

import httpx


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
