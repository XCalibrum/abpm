# SPDX-License-Identifier: LicenseRef-ABPM
"""Grupa narzędzi ``graphics``: wspólny styl w prompcie i bezpieczny podgląd obrazów z wyników."""

from __future__ import annotations

from pathlib import Path

from app import graphics
from modules import agents, settings
from modules.artifacts import router as artifacts_router
from modules.artifacts import service as artifacts_service


async def _resolved(client, container, groups):
    r = await client.post("/api/agents", json={"name": "Grafik"})
    skill = await client.post("/api/skills", json={"name": "Rysowanie", "builtin_tools": groups})
    spec = {**r.json()["spec"], "skills": [skill.json()["id"]]}
    assert (await client.put(f"/api/agents/{r.json()['id']}", json=spec)).status_code == 200
    async with container.db.sessionmaker() as s:
        return await agents.resolve(s, agents.AgentSpec.model_validate(spec))


async def test_prompt_carries_company_style_only_for_graphics_group(client, container):
    plain = await _resolved(client, container, ["files_read"])
    async with container.db.sessionmaker() as s:
        assert await graphics.prompt_for(s, plain, "r") == ""
    await client.put(
        "/api/settings/agents.graphics_style", json={"value": "Tylko odcienie zieleni."}
    )
    drawing = await _resolved_other(client, container)
    async with container.db.sessionmaker() as s:
        text = await graphics.prompt_for(s, drawing, "r")
    assert "SVG" in text and "Tylko odcienie zieleni." in text
    assert "Write" in drawing.allowed_builtin_tools()


async def _resolved_other(client, container):
    r = await client.post("/api/agents", json={"name": "Grafik 2"})
    skill = await client.post(
        "/api/skills", json={"name": "Rysowanie 2", "builtin_tools": ["graphics"]}
    )
    spec = {**r.json()["spec"], "skills": [skill.json()["id"]]}
    assert (await client.put(f"/api/agents/{r.json()['id']}", json=spec)).status_code == 200
    async with container.db.sessionmaker() as s:
        return await agents.resolve(s, agents.AgentSpec.model_validate(spec))


async def test_graphics_style_setting_has_default_and_limit(client):
    items = {i["key"]: i for i in (await client.get("/api/settings")).json()["items"]}
    assert "Paleta" in items[settings.GRAPHICS_STYLE]["value"]
    too_long = await client.put("/api/settings/agents.graphics_style", json={"value": "x" * 4001})
    assert too_long.status_code == 422


async def test_preview_serves_only_images_with_locked_down_headers(
    client, monkeypatch, tmp_path: Path
):
    svg = tmp_path / "wykres.svg"
    svg.write_text(
        "<svg xmlns='http://www.w3.org/2000/svg' width='10' height='10'/>", encoding="utf-8"
    )
    page = tmp_path / "strona.html"
    page.write_text("<script>alert(1)</script>", encoding="utf-8")

    async def fake_path(s, runs_dir, artifact_id):
        path = svg if artifact_id == "img" else page
        return path, path.name

    async def visible(
        s, p, artifact_id
    ):  # dostęp do przebiegu ma osobny test (engine/test_run_visibility)
        return None

    monkeypatch.setattr(artifacts_service, "file_path", fake_path)
    monkeypatch.setattr(artifacts_router, "_visible_artifact", visible)
    ok = await client.get("/api/artifacts/img/preview")
    assert ok.status_code == 200 and ok.headers["content-type"].startswith("image/svg+xml")
    assert "sandbox" in ok.headers["content-security-policy"]
    assert ok.headers["x-content-type-options"] == "nosniff"
    assert (await client.get("/api/artifacts/doc/preview")).status_code == 404
