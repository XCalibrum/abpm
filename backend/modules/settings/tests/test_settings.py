# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

from modules import audit
from modules.settings import DEFAULT_MODEL, MAX_PARALLEL_RUNS, REGISTRY, get_def
from modules.settings.registry import CLAUDE_CLI_PATH


def test_registry_validates_types_ranges_and_cli_path():
    model = get_def(DEFAULT_MODEL)
    assert model is not None and model.default == "sonnet"
    assert model.check("opus") is None and model.check("gpt") and model.check(1)
    parallel = get_def(MAX_PARALLEL_RUNS)
    assert parallel is not None and parallel.check(3) is None and parallel.check(100) is None
    assert (
        parallel.check(0) and parallel.check(101) and parallel.check(True) and parallel.check("2")
    )
    path = get_def(CLAUDE_CLI_PATH)
    assert path is not None and path.check("") is None
    assert path.check(r"C:\Users\x\.local\bin\claude.exe") is None
    assert path.check("/usr/local/bin/claude") is None
    assert path.check(r"C:\Windows\System32\cmd.exe")  # inny program — odrzucony
    assert path.check("/bin/sh") and path.check(5)


async def test_list_returns_defaults_with_advanced_flags(client):
    items = (await client.get("/api/settings")).json()["items"]
    by_key = {i["key"]: i for i in items}
    assert set(by_key) == set(REGISTRY)
    assert by_key[DEFAULT_MODEL]["value"] == "sonnet" and by_key[DEFAULT_MODEL]["advanced"] is False
    assert by_key[DEFAULT_MODEL]["choices"] == ["sonnet", "opus", "haiku"]
    assert by_key[MAX_PARALLEL_RUNS]["advanced"] is True


async def test_octopus_look_per_runtime_has_defaults_and_validates(client):
    items = {i["key"]: i for i in (await client.get("/api/settings")).json()["items"]}
    for rt in ("claude-cli", "copilot-cli", "cursor-cli", "openai-compatible"):
        assert items[f"ui.octopus.{rt}.accessory"]["value"] == "none"
        assert items[f"ui.octopus.{rt}.eyes"]["value"] == "normal"
    ok = await client.put(
        "/api/settings/ui.octopus.copilot-cli.accessory", json={"value": "glasses"}
    )
    assert ok.status_code == 200 and ok.json()["value"] == "glasses"
    bad = await client.put("/api/settings/ui.octopus.copilot-cli.eyes", json={"value": "laser"})
    assert bad.status_code == 422


async def test_put_changes_value_and_audits(client, container):
    r = await client.put(f"/api/settings/{DEFAULT_MODEL}", json={"value": "opus"})
    assert r.status_code == 200, r.text
    assert r.json()["value"] == "opus" and r.json()["updated_by"] == "admin"
    items = (await client.get("/api/settings")).json()["items"]
    assert next(i for i in items if i["key"] == DEFAULT_MODEL)["value"] == "opus"
    async with container.db.sessionmaker() as s:
        rows, total = await audit.query(s, audit.AuditQuery(action="settings.update"))
    assert total == 1 and rows[0].data == {
        "key": DEFAULT_MODEL,
        "before": "sonnet",
        "after": "opus",
    }


async def test_put_rejects_invalid_value_and_unknown_key_with_human_message(client):
    r = await client.put(f"/api/settings/{MAX_PARALLEL_RUNS}", json={"value": 101})
    assert r.status_code == 422
    assert r.json()["error"]["message"].startswith("Ta wartość nie jest dozwolona.")
    r = await client.put("/api/settings/nie.ma", json={"value": 1})
    assert r.status_code == 404 and r.json()["error"]["code"] == "settings.unknown_key"


async def test_look_is_a_system_setting_visible_without_login(client):
    assert (await client.get("/api/settings/public")).json() == {
        "look": "sea",
        "photo": False,
        "page_photo": False,
        "canvas_photo": False,
        "canvas": "standard",
        "page_style": "plain",
        "direction": "vertical",
        "logo": "",
        "season": "none",
        "theme": "light",
    }
    assert (await client.put("/api/settings/ui.look", json={"value": "neuro"})).status_code == 200
    assert (await client.get("/api/settings/public")).json() == {
        "look": "neuro",
        "photo": False,
        "page_photo": False,
        "canvas_photo": False,
        "canvas": "standard",
        "page_style": "plain",
        "direction": "vertical",
        "logo": "",
        "season": "none",
        "theme": "light",
    }
    assert (await client.put("/api/settings/ui.look", json={"value": "disco"})).status_code == 422
    assert (
        await client.put("/api/settings/ui.look", json={"value": "penguins"})
    ).status_code == 200


async def test_canvas_style_is_public_and_validated(client):
    assert (
        await client.put("/api/settings/ui.canvas_style", json={"value": "neurolink"})
    ).status_code == 200
    assert (await client.get("/api/settings/public")).json()["canvas"] == "neurolink"
    assert (
        await client.put("/api/settings/ui.canvas_style", json={"value": "disco"})
    ).status_code == 422


async def test_canvas_direction_is_public_and_validated(client):
    ok = await client.put("/api/settings/ui.canvas_direction", json={"value": "horizontal"})
    assert ok.status_code == 200
    assert (await client.get("/api/settings/public")).json()["direction"] == "horizontal"
    bad = await client.put("/api/settings/ui.canvas_direction", json={"value": "diagonal"})
    assert bad.status_code == 422


async def test_logo_is_public_setting(client):
    assert (await client.put("/api/settings/ui.logo", json={"value": "img123"})).status_code == 200
    assert (await client.get("/api/settings/public")).json()["logo"] == "img123"


async def test_season_theme_public_and_validated(client) -> None:
    pub = await client.get("/api/settings/public")
    assert pub.json()["season"] == "none"
    ok = await client.put("/api/settings/ui.season", json={"value": "christmas"})
    assert ok.status_code == 200
    assert (await client.get("/api/settings/public")).json()["season"] == "christmas"
    bad = await client.put("/api/settings/ui.season", json={"value": "carnival"})
    assert bad.status_code == 422
