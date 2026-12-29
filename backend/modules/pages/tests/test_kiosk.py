# SPDX-License-Identifier: LicenseRef-ABPM
"""Kiosk: parowanie kodem, token tylko na zgodę publiczną, odwołanie od razu, manifest i ikona."""

from __future__ import annotations

import base64
import struct
import zlib

import pytest
from sqlalchemy import select

from modules.audit import AuditLog
from modules.pages import devices, public_api
from modules.pages.tests.test_navigation import _page
from modules.pages.tests.test_public import _base, _fresh_limits, clinic  # noqa: F401


@pytest.fixture(autouse=True)
def _pair_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("_pair_ip", "_pair_all"):
        old = getattr(public_api, name)
        monkeypatch.setattr(public_api, name, type(old)(old.limit, old.window))


def _png(size: int = 512) -> str:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return (
            struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
        )

    head = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + b"\x10\x20\x30" * size for _ in range(size))
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head)
    data += chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    return base64.b64encode(data).decode()


async def _publish_consent(client, page_id: str, enabled: bool = False) -> None:
    state = (await client.get(f"{await _base(client, page_id)}/public")).json()
    pages = {
        p["id"]: {
            c["id"]: {"fp": c["fp"], "actions": c["actions"]}
            for c in p["components"]
            if not c["blocked"]
        }
        for p in state["pages"]
    }
    r = await client.put(
        f"{await _base(client, page_id)}/public", json={"enabled": enabled, "pages": pages}
    )
    assert r.status_code == 200, r.text


async def _room(client, clinic) -> str:  # noqa: F811
    components = [
        {"id": "tekst", "type": "markdown", "text": "Salka"},
        {"id": "zewn", "type": "button", "action": "url", "url": "https://example.com"},
        {
            "id": "lekarze",
            "type": "table",
            "object_id": clinic["doctor"],
            "columns": ["nazwisko"],
        },
    ]
    page = (await _page(client, "Salka", components))["id"]
    await _publish_consent(client, page)
    return page


async def _pair(client, page_id: str, name: str = "Recepcja") -> tuple[dict, str]:
    device = (
        await client.post(f"{await _base(client, page_id)}/devices", json={"name": name})
    ).json()
    client.cookies.clear()
    r = await client.post("/api/kiosk/pair", json={"code": device["code"].lower()})
    assert r.status_code == 200, r.text
    return device, r.json()["slug"]


async def test_paired_device_sees_only_the_consent(client, clinic) -> None:  # noqa: F811
    page = await _room(client, clinic)
    device, slug = await _pair(client, page)
    assert client.cookies.get(devices.COOKIE)

    view = (await client.get(f"/api/kiosk/{slug}")).json()
    assert view["device"]["name"] == "Recepcja"
    assert [c["id"] for c in view["page"]["components"]] == ["tekst", "lekarze"]
    data = await client.get(f"/api/kiosk/{slug}/pages/{page}/components/lekarze/data")
    assert data.status_code == 200
    assert [c["key"] for c in data.json()["columns"]] == ["nazwisko"]
    assert "600100200" not in data.text and "90010112345" not in data.text
    assert (await client.get(f"/api/kiosk/{slug}/frame")).status_code == 404
    session = await client.get(f"/api/kiosk/{slug}/session")
    assert session.status_code == 204
    cookie = session.headers["set-cookie"].lower()
    assert (
        "httponly" in cookie and "samesite=strict" in cookie and f"path=/api/kiosk/{slug}" in cookie
    )
    assert view["device"]["idle_seconds"] == 60
    assert device["slug"] == slug


async def test_code_works_once_and_expires(client, clinic, monkeypatch) -> None:  # noqa: F811
    page = await _room(client, clinic)
    device, _ = await _pair(client, page)
    again = await client.post("/api/kiosk/pair", json={"code": device["code"]})
    assert again.status_code == 404
    assert again.json()["error"]["code"] == "kiosk.bad_code"

    monkeypatch.setattr(devices, "CODE_TTL", -devices.CODE_TTL)
    late = (await client.post(f"{await _base(client, page)}/devices", json={"name": "Inny"})).json()
    r = await client.post("/api/kiosk/pair", json={"code": late["code"]})
    assert r.status_code == 404


async def test_pairing_is_rate_limited(client) -> None:
    codes = [
        (await client.post("/api/kiosk/pair", json={"code": "AAAAAAAA"})).status_code
        for _ in range(11)
    ]
    assert codes[:10] == [404] * 10
    assert codes[10] == 429


async def test_revocation_works_at_once_and_is_audited(client, container, clinic) -> None:  # noqa: F811
    page = await _room(client, clinic)
    device, slug = await _pair(client, page)
    url = f"/api/kiosk/{slug}/pages/{page}/components/lekarze/data"
    assert (await client.get(url)).status_code == 200

    r = await client.delete(f"{await _base(client, page)}/devices/{device['id']}")
    assert r.status_code == 204
    for path in (f"/api/kiosk/{slug}", url, f"/api/kiosk/{slug}/session"):
        gone = await client.get(path)
        assert gone.status_code == 401
        assert gone.json()["error"]["code"] == "kiosk.unpaired"

    async with container.db.sessionmaker() as s:
        actions = set(await s.scalars(select(AuditLog.action).where(AuditLog.target_id == page)))
    assert {"page.device_create", "page.device_pair", "page.device_revoke"} <= actions


async def test_token_of_one_page_does_not_open_another(client, clinic) -> None:  # noqa: F811
    first = await _room(client, clinic)
    other = (await _page(client, "Inna", [{"id": "t", "type": "markdown", "text": "x"}]))["id"]
    await _publish_consent(client, other)
    _, slug = await _pair(client, first)
    theirs = (await client.get(f"{await _base(client, other)}/devices")).json()["slug"]
    assert (await client.get(f"/api/kiosk/{theirs}")).status_code == 401
    assert (await client.get(f"/api/kiosk/{slug}/pages/{other}")).status_code == 404
    assert (await client.get(f"/api/public-pages/{slug}")).status_code == 404


async def test_page_without_consent_shows_nothing(client) -> None:
    page = (await _page(client, "Pusta", [{"id": "t", "type": "markdown", "text": "tajne"}]))["id"]
    _, slug = await _pair(client, page)
    r = await client.get(f"/api/kiosk/{slug}")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "kiosk.no_consent"
    assert "tajne" not in r.text


async def test_cross_site_write_with_device_cookie_is_rejected(client, clinic) -> None:  # noqa: F811
    page = await _room(client, clinic)
    _, slug = await _pair(client, page)
    r = await client.post(
        f"/api/kiosk/{slug}/pages/{page}/components/lekarze/form",
        json={"data": {}},
        headers={"sec-fetch-site": "same-site"},
    )
    assert r.status_code == 403


async def test_manifest_and_icon(client, clinic) -> None:  # noqa: F811
    page = await _room(client, clinic)
    slug = (await client.get(f"{await _base(client, page)}/devices")).json()["slug"]
    client.cookies.clear()
    r = await client.get(f"/api/kiosk/{slug}/manifest.webmanifest")
    assert r.headers["content-type"].startswith("application/manifest+json")
    body = r.json()
    assert body["name"] == "Salka"
    assert body["scope"] == body["start_url"] == f"/kiosk/{slug}/"
    assert body["display"] == "fullscreen"
    assert body["icons"][0]["src"] == "/icons/icon-192.png"

    for bad in (_png(64), base64.b64encode(b"<svg/>").decode(), "!!"):
        refused = await client.put(f"{await _base(client, page)}/app-icon", json={"png": bad})
        assert refused.status_code == 422, refused.text
    ok = await client.put(f"{await _base(client, page)}/app-icon", json={"png": _png()})
    assert ok.status_code == 200, ok.text
    body = (await client.get(f"/api/kiosk/{slug}/manifest.webmanifest")).json()
    assert body["icons"][0]["sizes"] == "512x512"
    icon = await client.get(body["icons"][0]["src"])
    assert icon.headers["content-type"] == "image/png"
    assert (await client.delete(f"{await _base(client, page)}/app-icon")).json() == {"icon": ""}


async def test_device_list_is_paged_and_searchable(client) -> None:
    page = (await _page(client, "Lista", [{"id": "t", "type": "markdown", "text": "x"}]))["id"]
    for name in ("Salka A", "Salka B", "Recepcja"):
        await client.post(f"{await _base(client, page)}/devices", json={"name": name})
    out = (await client.get(f"{await _base(client, page)}/devices?q=salka&limit=1")).json()
    assert out["total"] == 2
    assert [d["name"] for d in out["items"]] == ["Salka A"]
    assert "code" not in out["items"][0] and "token_hash" not in out["items"][0]
