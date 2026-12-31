# SPDX-License-Identifier: LicenseRef-ABPM
"""Klocek dodatku na stronie: paleta, wybór, prawa zapisującego, otwarcie dla oglądającego i gościa."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Any

CODE = """
from fastapi import APIRouter

def create(host):
    router = APIRouter()
    router.public_api = APIRouter()
    items = {"a1": "Recepcja", "b2": "Cudza"}

    async def choices(s, actor, *, q, ids, limit, offset):
        found = [{"id": k, "name": v} for k, v in items.items() if k == "a1"]
        return {"items": found, "total": len(found)}

    async def allowed(s, actor, ident):
        return ident == "a1"

    async def opened(s, ident):
        return "t" * 24 if ident in items else None

    router.page_blocks = {"talk": {"label": {"pl": "Rozmowa", "en": "Talk"}, "choices": choices,
                                   "allowed": allowed, "open": opened}}

    @router.get("/pages/{ident}")
    async def used(ident: str):
        async with host.session() as s:
            return await host.pages_with(s, "talk", ident)

    return router
"""


async def install(client: Any, settings: Any, tmp_path: Path, *, public: bool = True) -> None:
    settings.data_dir = str(tmp_path / "var")
    out = io.BytesIO()
    manifest = {
        "id": "demo",
        "name": "Demo",
        "version": "1.0.0",
        "api_version": 1,
        "module": "demo_blocks",
        "public": public,
    }
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("addon.json", json.dumps(manifest))
        z.writestr("python/demo_blocks/__init__.py", CODE)
        z.writestr("web/public.js", "export const mount = () => {};")
    r = await client.post("/api/addons/upload", content=out.getvalue())
    assert r.status_code == 200, r.text


def page(item: str = "a1", **extra: Any) -> dict[str, Any]:
    block = {"id": "rozmowa", "type": "addon", "addon_id": "demo", "block": "talk", "item_id": item}
    return {"name": "Kontakt", "components": [{**block, **extra}]}


async def test_block_on_a_page(client: Any, settings: Any, tmp_path: Path) -> None:
    assert (await client.get("/api/pages/addon-blocks")).json() == []
    await install(client, settings, tmp_path)
    blocks = (await client.get("/api/pages/addon-blocks")).json()
    assert [(b["addon_id"], b["block"], b["label"]["pl"]) for b in blocks] == [
        ("demo", "talk", "Rozmowa")
    ]
    found = await client.get("/api/pages/addon-blocks/demo/talk/choices")
    assert found.json()["items"] == [{"id": "a1", "name": "Recepcja"}]
    assert (await client.get("/api/pages/addon-blocks/demo/inny/choices")).status_code == 404

    # elementu, którego zapisujący nie może pokazać, nie da się wskazać
    refused = await client.post("/api/pages", json=page("b2"))
    assert refused.status_code == 422 and "pages.addon_missing" in refused.text

    made = await client.post("/api/pages", json=page())
    assert made.status_code == 201, made.text
    ident = made.json()["id"]
    opened = await client.get(f"/api/pages/{ident}/components/rozmowa/block")
    assert opened.json() == {"addon_id": "demo", "token": "t" * 24}
    assert (await client.get(f"/api/pages/{ident}/components/inny/block")).status_code == 404
    assert (await client.get("/api/x/demo/pages/a1")).json() == [{"id": ident, "name": "Kontakt"}]

    # wyłączony dodatek: znika z palety, strona dalej się zapisuje, a klocek mówi, że go nie ma
    assert (await client.post("/api/addons/demo/disable")).status_code == 200
    assert (await client.get("/api/pages/addon-blocks")).json() == []
    kept = await client.put(f"/api/pages/{ident}", json=page(title="Porozmawiaj"))
    assert kept.status_code == 200, kept.text
    assert (await client.get(f"/api/pages/{ident}/components/rozmowa/block")).status_code >= 400


async def test_addon_without_public_page_has_no_blocks(
    client: Any, settings: Any, tmp_path: Path
) -> None:
    await install(client, settings, tmp_path, public=False)
    assert (await client.get("/api/pages/addon-blocks")).json() == []
    assert (await client.post("/api/pages", json=page())).status_code == 422


async def test_block_for_a_guest_needs_consent(client: Any, settings: Any, tmp_path: Path) -> None:
    await install(client, settings, tmp_path)
    ident = (await client.post("/api/pages", json=page())).json()["id"]
    path = "components/rozmowa/block"

    body = {"name": "Kontakt", "kind": "page", "config": {"page_id": ident}}
    service = (await client.post("/api/trigger-services", json=body)).json()["id"]
    public = f"/api/trigger-services/{service}/public"
    row = (await client.get(public)).json()["pages"][0]["components"][0]
    assert row["blocked"] == "" and row["static"] is False

    async def publish(shown: dict[str, Any]) -> str:
        r = await client.put(public, json={"enabled": True, "pages": {ident: shown}})
        assert r.status_code == 200, r.text
        return str(r.json()["path"]).rsplit("/", 1)[1]

    closed = await publish({})
    assert (await client.get(f"/api/public-pages/{closed}/pages/{ident}/{path}")).status_code == 404

    token = await publish({"rozmowa": {"fp": row["fp"], "actions": []}})
    shown = (await client.get(f"/api/public-pages/{token}")).json()
    assert "a1" not in str(
        shown["page"]["components"]
    )  # identyfikator elementu zostaje na serwerze
    opened = await client.get(f"/api/public-pages/{token}/pages/{ident}/{path}")
    assert opened.json() == {"addon_id": "demo", "token": "t" * 24}
