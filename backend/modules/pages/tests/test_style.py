# SPDX-License-Identifier: LicenseRef-ABPM
"""Komponent „Style”: oczyszczanie CSS (ataki), zawężanie, wersja opublikowana, agent od stylów."""

from __future__ import annotations

import json
import re
import sys

import pytest

from modules import identity, mcp_gateway
from modules.pages.spec import Component, PageSpec
from modules.pages.style import MAX_CSS, clean
from modules.pages.tests.test_pages import FAKE_CLI, _act_as
from modules.runtime import ClaudeCliRuntime

SCOPE = '[data-xpage="p1"]'

ATTACKS = [
    '@import "https://zly.example/a.css";',
    "@import url(https://zly.example/a.css);",
    "@IMPORT 'a.css';",
    "@\\69mport 'a.css';",
    "@charset 'utf-8';",
    "@namespace svg url(http://www.w3.org/2000/svg);",
    "@font-face { font-family: a; src: url(https://zly.example/f) }",
    "a { background: url(https://zly.example/x) }",
    'a { background: url("//zly.example/x") }',
    "a { background: URL( 'x' ) }",
    "a { background: u\\72l(https://zly.example/x) }",
    "a { background: \\75\\72\\6c (https://zly.example/x) }",
    "a { background: u/**/rl(https://zly.example/x) }",
    'a { background-image: image-set("https://zly.example/x" 1x) }',
    'a { background-image: -webkit-image-set("x.png" 1x) }',
    'a { background-image: image("x.png") }',
    "a { background-image: cross-fade(url(x), url(y)) }",
    "a { --x: url(https://zly.example/x) }",
    "a { color: var(--a, url(x)) }",
    "a { cursor: url(x), auto }",
    "a { list-style: url(x) }",
    "a { content: element(#x) }",
    "a { width: expression(alert(1)) }",
    "a { behavior: url(x) }",
    "a { -moz-binding: url(x) }",
    "a { position: fixed }",
    "a { position: FIXED !important }",
    "a { position: f\\69xed }",
    "a { position: sticky }",
    "a { position: -webkit-sticky }",
    "a { position: var(--p) }",
    "a { z-index: 2147483647 }",
    "a { z-index: -999999 }",
    "a { z-index: calc(9999) }",
    "a { z-index: var(--z) }",
    "a { z-index: 1e9 }",
    "~ nav { display: none }",
    "> nav { display: none }",
    "+ nav { display: none }",
    "body ~ * { display: none }",
    "html + body { display: none }",
    ":root ~ div { display: none }",
    ".xpage ~ header { display: none }",
    ".dark ~ nav { display: none }",
    ":host { color: red }",
    "a:scope { color: red }",
    "svg|a { color: red }",
    "& nav { color: red }",
    "a { } } nav { display: none",
    "</style><script>alert(1)</script>",
    'a { content: "</style><script>alert(1)</script>" }',
    'a[title="</style>"] { color: red }',
    "a { font-family: '</style>' }",
    "@media screen { @import 'x'; a { position: fixed } }",
    "@supports (display: grid) { a { background: url(x) } }",
    "@media (min-width: url(x)) { a { color: red } }",
    "@keyframes x { from { background: url(x) } to { position: fixed } }",
    "a { color: red; { position: fixed } }",
    "a { nav { display: none } }",
    "a { background: url(x }",
    'a { content: "niedomknięte }\n b { position: fixed }',
]


@pytest.mark.parametrize("attack", ATTACKS)
def test_attack_leaves_nothing_dangerous(attack):
    out = clean(attack, "p1").css
    low = out.lower()
    for bad in ("@import", "@font-face", "@charset", "@namespace", "url(", "image-set", "image("):
        assert bad not in low, out
    for bad in ("fixed", "sticky", "expression", "behavior", "-moz-binding", "element(", "<"):
        assert bad not in low, out
    assert not re.search(r"z-index:\s*(?!auto)[^;]*(\d{4,}|var|calc)", low), out
    # każdy selektor zaczyna się od kontenera strony (najwyżej po motywie)
    for line in out.splitlines():
        if line.endswith("{") and not line.strip().startswith(("@", "from", "to")):
            for selector in line[:-1].strip().split(", "):
                assert selector.removeprefix(".dark ").startswith(SCOPE), out
                assert not selector.removeprefix(".dark ")[len(SCOPE) :].startswith((" ~", " +"))


def test_good_css_survives_and_is_scoped():
    css = """
    body { background: linear-gradient(90deg, rgb(var(--bg)), rgb(var(--accent) / 0.2)) }
    .xp-card, .xp-block[data-type="kpi"] > h2:hover { border-radius: 12px !important; --x: 4px }
    .dark .xp-card { color: #fff }
    :root.dark .xp-tile { color: #eee }
    html body > .xp-section { position: relative; z-index: 5 }
    @media (max-width: 600px) { .xp-card { padding: 4px } }
    @keyframes wejscie { from { opacity: 0 } to { opacity: 1 } }
    .xp-tile { animation: wejscie 0.3s ease }
    """
    stored = clean(css)
    assert stored.dropped == 0
    assert clean(stored.css).css == stored.css  # zapis jest stały
    out = clean(stored.css, "p1").css
    assert f"{SCOPE} {{" in out
    assert f'{SCOPE} .xp-card, {SCOPE} .xp-block[data-type="kpi"] > h2:hover' in out
    assert f".dark {SCOPE} .xp-card" in out and f".dark {SCOPE} .xp-tile" in out
    assert f"{SCOPE} > .xp-section" in out
    assert "@media (max-width: 600px)" in out
    assert "@keyframes xp-p1-wejscie" in out and "animation: xp-p1-wejscie 0.3s ease" in out


def test_limits():
    with pytest.raises(ValueError):
        clean("a" * (MAX_CSS + 1))
    assert clean("a { width: " + "calc(" * 3000 + "1px" + ")" * 3000 + " }").css == ""
    many = clean(".a { color: red }\n" * 500)
    assert many.css.count("{") == 400 and many.dropped == 100


def test_component_is_cleaned_on_save_and_only_once_per_page():
    c = Component(id="s", type="style", css="a{position:fixed;color:red}")
    assert "fixed" not in c.css and "color: red" in c.css
    assert Component(id="t", type="markdown", text="x", css="a{color:red}").css == ""
    with pytest.raises(ValueError):
        PageSpec(
            name="Dwa", components=[{"id": "a", "type": "style"}, {"id": "b", "type": "style"}]
        )


def _spec(name: str, css: str | None = None, **extra) -> dict:
    components = [{"id": "t", "type": "markdown", "text": "Cześć"}]
    if css is not None:
        components.append({"id": "s", "type": "style", "css": css})
    return {"name": name, "components": components, **extra}


async def _page(client, body: dict) -> dict:
    r = await client.post("/api/pages", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def _style(client, page: dict) -> str:
    return (await client.get(f"/api/pages/{page['id']}/style")).json()["css"]


async def test_published_version_and_access(client, container):
    page = await _page(client, _spec("Cennik", ".xp-card { color: red }"))
    other = await _page(client, _spec("Osobne", ".xp-tile { color: blue }"))
    scope = f'[data-xpage="{page["id"]}"] .xp-card'
    assert scope in await _style(client, page)
    assert "red" not in await _style(client, other)

    # szkic nie wychodzi do oglądających przed publikacją
    r = await client.put(
        f"/api/pages/{page['id']}",
        json=_spec("Cennik", ".xp-card { color: green }"),
        headers={"x-test-draft": "1"},
    )
    assert r.status_code == 200 and r.json()["has_unpublished_changes"]
    assert "red" in await _style(client, page) and "green" not in await _style(client, page)
    await client.post(f"/api/pages/{page['id']}/publish", json={})
    assert "green" in await _style(client, page)

    # oglądający nie dostaje elementu „Style”, a CSS tylko zawężony i tylko z dostępem
    user = (await client.post("/api/users", json={"username": "ola", "roles": ["auditor"]})).json()
    await client.put(f"/api/pages/{page['id']}/shares", json={"users": [user["id"]], "roles": []})
    await _act_as(client, container, user["id"])
    assert (await client.get(f"/api/pages/{other['id']}/style")).status_code == 404
    assert "green" in await _style(client, page)
    denied = await client.post("/api/pages/style/preview", json={"css": "a{}"})
    assert denied.status_code == 403
    r = await client.post("/api/pages/style/generate", json={"prompt": "x"})
    assert r.status_code == 403
    client._transport.app.state.identity_stub_principal = None
    viewed = (await client.get(f"/api/pages/{page['id']}")).json()
    assert [c["type"] for c in viewed["components"]] == ["markdown"]

    exported = (await client.get(f"/api/pages/{page['id']}/export")).json()
    assert any(c.get("css", "").startswith(".xp-card") for c in exported["components"])
    imported = await client.post("/api/pages/import", json={**exported, "name": "Kopia"})
    assert imported.status_code == 201, imported.text

    restored = await client.post(f"/api/pages/{page['id']}/versions/1/restore")
    assert "color: red" in restored.json()["components"][1]["css"]


async def test_stored_css_is_cleaned_again_when_served(client, container):
    """Zapis w bazie z pominięciem walidacji (np. stara wersja) i tak nie wyjdzie niebezpieczny."""
    from modules.pages.models import Page

    page = await _page(client, _spec("Stara", ".xp-card { color: red }"))
    async with container.db.sessionmaker() as s:
        row = await s.get(Page, page["id"])
        row.published_components = [
            {"id": "s", "type": "style", "css": "nav{position:fixed} ~ a{color:red} a{color:red}"}
        ]
        await s.commit()
    css = await _style(client, page)
    assert "fixed" not in css and "~" not in css and f'[data-xpage="{page["id"]}"] a' in css


async def test_preview_scopes_draft(client):
    r = await client.post(
        "/api/pages/style/preview",
        json={"css": "a { position: fixed; color: blue }"},
    )
    out = r.json()
    assert out["dropped"] == 1
    assert '[data-xpage="preview"] a' in out["css"] and "blue" in out["css"]
    too_big = await client.post("/api/pages/style/preview", json={"css": "a" * (MAX_CSS + 1)})
    assert too_big.status_code == 422


async def test_agent_generates_and_answer_is_untrusted(client, container):
    container.runs.runtime = ClaudeCliRuntime([sys.executable, str(FAKE_CLI)])
    body = {"prompt": "zaokrąglone karty", "elements": [{"id": "k", "type": "kpi"}]}
    r = await client.post("/api/pages/style/generate", json=body)
    assert r.status_code == 200, r.text
    assert "border-radius: 16px" in r.json()["css"] and r.json()["dropped"] == 0

    r = await client.post("/api/pages/style/generate", json={"prompt": "ATAK"})
    out = r.json()
    assert out["dropped"] > 0 and "border-radius" in out["css"]
    for bad in ("@import", "url(", "fixed", "<", "zly.example"):
        assert bad not in out["css"]

    r = await client.post("/api/pages/style/generate", json={"prompt": "BEZ_STYLU"})
    assert r.status_code >= 400 and r.json()["error"]["code"] == "pages.style_empty"


async def test_agent_uses_its_own_settings(client, container):
    async with container.db.sessionmaker() as s:
        assist = await container.runs.assist_choice(s, "style")
        assert assist == await container.runs.assist_choice(s, "assist")
    for key, value in (("pages.style_runtime", "claude-cli"), ("pages.style_model", "opus")):
        assert (await client.put(f"/api/settings/{key}", json={"value": value})).status_code == 200
    async with container.db.sessionmaker() as s:
        assert await container.runs.assist_choice(s, "style") == ("claude-cli", "opus")


async def test_builder_sets_style(client, container):
    page = await _page(client, _spec("Dla budowniczego"))
    async with container.db.sessionmaker() as s:
        uid = (await identity.resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=["builder_set_page_style"],
            run_id="run-styl",
            agent_id="agent-styl",
            user_id=uid,
        )
        await s.commit()

    async def call(**arguments):
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "builder_set_page_style", "arguments": arguments},
        }
        r = await client.post("/api/mcp", json=body, headers={"Authorization": f"Bearer {token}"})
        result = r.json()["result"]
        assert not result["isError"], result
        return json.loads(result["content"][0]["text"])

    out = await call(id=page["id"], css="a{color:red;position:fixed}")
    assert out["dropped"] == 1 and "fixed" not in out["css"]
    saved = (await client.get(f"/api/pages/{page['id']}?draft=true")).json()["components"]
    assert [c["type"] for c in saved] == ["markdown", "style"]
    await call(id=page["id"], css="")
    saved = (await client.get(f"/api/pages/{page['id']}?draft=true")).json()["components"]
    assert [c["type"] for c in saved] == ["markdown"]  # pusty arkusz usuwa własne style
    await call(id=page["id"], css="")
    saved = (await client.get(f"/api/pages/{page['id']}?draft=true")).json()["components"]
    assert [c["type"] for c in saved] == ["markdown"]


def test_page_look_only_when_system_style_off() -> None:
    off = Component(id="s", type="style", system_off=True, look="neon")
    assert (off.system_off, off.look) == (True, "neon")
    # bez wyłączenia stylu systemowego własny wybór nie zostaje
    assert Component(id="s", type="style", look="neon").look == ""
    other = Component(id="m", type="markdown", text="a", system_off=True, look="neon")
    assert (other.system_off, other.look) == (False, "")
    with pytest.raises(ValueError):
        Component(id="s", type="style", system_off=True, look="disco")


async def test_served_look_comes_from_settings_unless_page_turns_it_off(client):
    plain = await _page(client, _spec("Systemowa"))
    own = _spec("Własna")
    own["components"].append({"id": "s", "type": "style", "system_off": True, "look": "sketch"})
    own = await _page(client, own)

    async def look(page: dict) -> str:
        return (await client.get(f"/api/pages/{page['id']}/style")).json()["look"]

    assert (await look(plain), await look(own)) == ("plain", "sketch")
    assert (
        await client.put("/api/settings/ui.page_style", json={"value": "neon"})
    ).status_code == 200
    assert (await look(plain), await look(own)) == ("neon", "sketch")
    preview = await client.post("/api/pages/style/preview", json={"css": ""})
    assert preview.json()["system_look"] == "neon"
