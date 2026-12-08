# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import httpx
import pytest

from modules.sources.confluence import decode_tiny, parse_link


class FakeConfluence:
    """Atrapa REST obu wariantów: drzewo stron, wersje, ograniczenia."""

    def __init__(self) -> None:
        self.pages: dict[str, dict] = {
            "100": {
                "title": "Payments",
                "version": 1,
                "parent": None,
                "html": "<h2>Timeout</h2><p>30 s</p>",
            },
            "101": {
                "title": "Refunds",
                "version": 1,
                "parent": "100",
                "html": "<p>manual refunds</p>",
            },
            "102": {
                "title": "Secret",
                "version": 1,
                "parent": "100",
                "html": "<p>confidential salary</p>",
            },
        }
        self.restricted: set[str] = {"102"}
        self.fetched: list[str] = []
        self.auth: set[str] = set()

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.auth.add(request.headers.get("authorization", ""))
        path = request.url.path.removeprefix("/wiki")
        parts = [p for p in path.split("/") if p]
        if parts[-2:] == ["byOperation", "read"]:
            page_id = parts[3]
            users = [{"id": "x"}] if page_id in self.restricted else []
            return httpx.Response(200, json={"restrictions": {"user": {"results": users}}})
        if parts[:3] == ["api", "v2", "spaces"]:
            return httpx.Response(200, json={"key": "PAY"})
        if parts == ["api", "v2", "pages"]:
            ids = request.url.params.get_list("id")
            return httpx.Response(
                200,
                json={
                    "results": [
                        {"id": i, "version": {"number": self.pages[i]["version"]}}
                        for i in ids
                        if i in self.pages
                    ]
                },
            )
        cloud = parts[:3] == ["api", "v2", "pages"]
        page_id = parts[3]
        if page_id not in self.pages:
            return httpx.Response(404)
        page = self.pages[page_id]
        if parts[-1] == "ancestors":
            parent = page["parent"]
            return httpx.Response(200, json={"results": [{"id": parent}] if parent else []})
        if parts[-1] == "children" or parts[-2:] == ["child", "page"]:
            kids = [{"id": i} for i, p in self.pages.items() if p["parent"] == page_id]
            return httpx.Response(200, json={"results": kids})
        if parts[-1] == "labels":
            return httpx.Response(200, json={"results": [{"name": "payments"}]})
        expand = request.url.params.get("expand", "")
        if expand == "ancestors":
            parent = page["parent"]
            return httpx.Response(200, json={"ancestors": [{"id": parent}] if parent else []})
        if not cloud and expand == "version":
            return httpx.Response(200, json={"version": {"number": page["version"]}})
        self.fetched.append(page_id)
        return httpx.Response(
            200,
            json={
                "id": page_id,
                "title": page["title"],
                "spaceId": "7",
                "space": {"key": "PAY"},
                "version": {
                    "number": page["version"],
                    "createdAt": "2026-12-01T10:00:00Z",
                    "when": "2026-12-01T10:00:00Z",
                    "by": {"displayName": "Anna"},
                },
                "body": {"storage": {"value": page["html"]}},
                "_links": {"webui": f"/spaces/PAY/pages/{page_id}"},
            },
        )


def test_links_of_both_variants_are_recognised():
    assert parse_link("https://a.atlassian.net/wiki/spaces/K/pages/123/Tytul")[0] == "123"
    assert parse_link("https://c.firma.pl/pages/viewpage.action?pageId=77")[0] == "77"
    assert parse_link("https://c.firma.pl/display/K/Moja+strona") == (None, ("K", "Moja strona"))
    assert parse_link("https://c.firma.pl/spaces/K/overview") == (None, None)
    # 3735928559 = 0xDEADBEEF zapisane od najmłodszego bajtu
    assert decode_tiny("776t3g") == "3735928559"


@pytest.mark.parametrize(
    ("base", "link"),
    [
        (
            "https://acme.atlassian.net/wiki",
            "https://acme.atlassian.net/wiki/spaces/PAY/pages/100/Payments",
        ),
        (
            "https://confluence.example.test",
            "https://confluence.example.test/pages/viewpage.action?pageId=100",
        ),
    ],
)
async def test_page_with_children_is_indexed_without_restricted_and_only_changes_refetched(
    client, container, base, link
):
    fake = FakeConfluence()
    container.sources.env.http._transport = httpx.MockTransport(fake)
    r = await client.post(
        "/api/knowledge",
        json={
            "kind": "url",
            "title": "Docs",
            "value": base,
            "config": {"flavor": "cloud" if "atlassian" in base else "datacenter"},
        },
    )
    assert r.status_code == 201, r.text
    kid = r.json()["id"]
    foreign = await client.post(
        f"/api/knowledge/{kid}/items", json={"refs": ["https://evil.test/spaces/X/pages/1"]}
    )
    assert foreign.status_code == 422 and "spoza adresu" in foreign.text
    r = await client.post(
        f"/api/knowledge/{kid}/items", json={"refs": [link], "include_children": True}
    )
    assert r.status_code == 201, r.text

    async def check() -> dict:
        resp = await client.post(f"/api/knowledge/{kid}/check")
        assert resp.status_code == 200, resp.text
        return resp.json()

    async def search(query: str) -> list[dict]:
        resp = await client.post(f"/api/knowledge/{kid}/search", json={"query": query})
        return resp.json()["items"]

    overview = await check()
    item = overview["items"][0]
    assert item["status"] == "ok" and item["title"] == "Payments" and item["documents"] == 2
    assert "ograniczeniami: 1" in item["error"]
    assert not await search("salary")
    hit = (await search("timeout"))[0]
    assert "/spaces/PAY/pages/100#" in hit["url"] and "30 s" in hit["text"]

    fake.fetched.clear()
    await check()
    assert fake.fetched == []  # bez zmiany wersji nic nie pobieramy

    fake.pages["101"] |= {"version": 2, "html": "<p>automatic refunds</p>"}
    await check()
    assert fake.fetched == ["101"]
    assert "automatic" in (await search("refunds"))[0]["text"]

    # ograniczenie dodane bez zmiany wersji też usuwa treść
    fake.restricted.add("101")
    await check()
    assert not await search("refunds")

    del fake.pages["100"]
    overview = await check()
    assert overview["items"][0]["status"] == "gone" and overview["documents"] == 0
