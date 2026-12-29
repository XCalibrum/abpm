# SPDX-License-Identifier: LicenseRef-ABPM
"""Klocki wizytówki (baner, kafle, pytania, menu, stopka), tła sekcji, linki, zdjęcia gościa i przenoszenie."""

from __future__ import annotations

import pytest

from modules.pages import public_api
from modules.pages.spec import Component, safe_link
from modules.pages.tests.test_apps import PNG
from modules.pages.tests.test_navigation import _page
from modules.pages.tests.test_public import _enable, _fresh_limits, _preview

__all__ = ["_fresh_limits"]


@pytest.mark.parametrize(
    "link",
    [
        "",
        "#cennik",
        "page:abc-123",
        "https://x.example",
        "http://x.example/a?b=1",
        "mailto:a@b.pl",
        "tel:+48123456789",
    ],
)
def test_safe_link_accepts_allowed_targets(link: str) -> None:
    assert safe_link(link)


@pytest.mark.parametrize(
    "link",
    [
        "javascript:alert(1)",
        "data:text/html,x",
        "/pobierz",
        "//zlo.example",
        "#A B",
        "mailto:",
        "tel:abc",
        "page:../x",
        "https://a b",
        "ftp://x",
    ],
)
def test_safe_link_refuses_everything_else(link: str) -> None:
    assert not safe_link(link)


def test_site_fields_stay_only_where_they_work() -> None:
    hero = Component(
        id="b", type="hero", background="dark", anchor="x", items=[{"title": "A"}, {"title": "B"}]
    )
    assert (hero.background, hero.anchor) == ("none", "")
    assert [i.id for i in hero.items] == ["i1", "i2"]
    note = Component(id="t", type="markdown", text="x", items=[{"title": "A"}], accent="y")
    assert (note.items, note.accent) == ([], "")
    with pytest.raises(ValueError):
        Component(id="f", type="faq", items=[{"id": "a"}, {"id": "a"}])


def test_points_stay_only_on_hero_and_cards() -> None:
    points = ["A", ""]
    hero = Component(id="b", type="hero", points=points)
    cards = Component(id="k", type="cards", items=[{"title": "A", "points": points}])
    assert hero.points == ["A"]
    assert cards.items[0].points == ["A"]
    assert Component(id="t", type="markdown", text="x", points=points).points == []


async def test_bad_link_is_refused_on_save(client) -> None:
    r = await client.post(
        "/api/pages",
        json={
            "name": "Zła",
            "components": [
                {"id": "m", "type": "navbar", "items": [{"title": "x", "link": "javascript:1"}]}
            ],
        },
    )
    assert r.status_code == 422, r.text
    r = await client.post(
        "/api/pages",
        json={
            "name": "Brak strony",
            "components": [
                {"id": "m", "type": "footer", "items": [{"title": "x", "link": "page:nie-ma"}]}
            ],
        },
    )
    assert r.status_code == 422 and "pages.page_missing" in r.text


async def _site(client) -> tuple[str, str, str]:
    image = await client.post("/api/images", files={"file": ("logo.png", PNG, "image/png")})
    assert image.status_code == 201, image.text
    logo = image.json()["id"]
    sub = await _page(client, "Cennik", [{"id": "t", "type": "markdown", "text": "Ceny"}])
    root = await _page(
        client,
        "Start",
        [
            {
                "id": "menu",
                "type": "navbar",
                "title": "Firma",
                "image_id": logo,
                "items": [{"title": "Cennik", "link": f"page:{sub['id']}"}],
            },
            {
                "id": "s",
                "type": "section",
                "title": "Góra",
                "background": "image",
                "image_id": logo,
                "anchor": "gora",
                "hide_title": True,
                "layout_columns": 1,
            },
            {
                "id": "baner",
                "type": "hero",
                "title": "Witaj",
                "items": [{"title": "Napisz", "link": "mailto:biuro@firma.example"}],
            },
            {"id": "kafle", "type": "cards", "items": [{"title": "A", "image_id": logo}]},
        ],
    )
    return root["id"], sub["id"], logo


async def test_guest_sees_site_blocks_after_consent_and_their_images(client) -> None:
    root, sub, logo = await _site(client)
    state = await _preview(client, root)
    assert [p["id"] for p in state["pages"]] == [root, sub]
    token = await _enable(client, root)
    view = (await client.get(f"/api/public-pages/{token}")).json()
    assert [c["type"] for c in view["page"]["components"]] == [
        "navbar",
        "section",
        "hero",
        "cards",
    ]
    assert view["nav"]["targets"] == {sub: "Cennik"}
    ok = await client.get(f"/api/public-pages/{token}/pages/{root}/images/{logo}")
    assert ok.status_code == 200 and ok.content == PNG
    other = await client.post("/api/images", files={"file": ("x.png", PNG + b"1", "image/png")})
    for page, image in ((root, other.json()["id"]), (sub, logo)):
        r = await client.get(f"/api/public-pages/{token}/pages/{page}/images/{image}")
        assert r.status_code == 404, r.text


async def test_link_to_page_not_shared_is_removed(client) -> None:
    root, _sub, _logo = await _site(client)
    token = await _enable(client, root, pages=[root])
    view = (await client.get(f"/api/public-pages/{token}")).json()
    assert view["page"]["components"][0]["items"][0]["link"] == ""


async def test_changed_link_needs_new_consent_but_text_does_not(client) -> None:
    root, _sub, _logo = await _site(client)
    token = await _enable(client, root)
    page = (await client.get(f"/api/pages/{root}?draft=true")).json()
    body = {"name": page["name"], "components": page["components"]}
    body["components"][3]["items"][0]["title"] = "Inny tytuł"
    body["components"][2]["items"][0]["link"] = "https://inny.example"
    assert (await client.put(f"/api/pages/{root}", json=body)).status_code == 200
    await client.post(f"/api/pages/{root}/publish", json={})
    view = (await client.get(f"/api/public-pages/{token}")).json()
    assert [c["id"] for c in view["page"]["components"]] == ["menu", "s", "kafle"]


def test_kiosk_drops_external_links() -> None:
    view = {
        "page": {
            "components": [
                {
                    "type": "footer",
                    "items": [
                        {"link": "https://x.example"},
                        {"link": "#a"},
                        {"link": "page:1"},
                        {"link": "mailto:a@b.pl"},
                    ],
                }
            ]
        }
    }
    public_api._kiosk_only(view)
    assert [i["link"] for i in view["page"]["components"][0]["items"]] == ["", "#a", "page:1", ""]


async def test_export_carries_images_and_page_links(client) -> None:
    root, sub, logo = await _site(client)
    out = (await client.get(f"/api/pages/{root}/export")).json()
    assert list(out["images"]) == [logo]
    assert out["components"][0]["items"][0]["link"] == "page-name:Cennik"
    for page_id in (root, sub):
        await client.delete(f"/api/pages/{page_id}")
    await client.delete(f"/api/images/{logo}")
    again = await client.post("/api/pages/import", json=out)
    assert again.status_code == 201, again.text
    made = (await client.get(f"/api/pages/{again.json()['id']}?draft=true")).json()
    new_logo = made["components"][0]["image_id"]
    assert new_logo != logo
    assert made["components"][3]["items"][0]["image_id"] == new_logo
    assert (await client.get(f"/api/images/{new_logo}/file")).content == PNG
