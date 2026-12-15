# SPDX-License-Identifier: LicenseRef-ABPM
"""Poświadczenia w eksporcie i paczkach: ustawienia jadą, sekrety nie."""

from __future__ import annotations

import json

from modules.transfer import presets

SECRET = "tajny-sekret-12345"


async def _browser_credential(client):
    made = await client.post(
        "/api/credentials",
        json={
            "name": "Meta Ads",
            "kind": "oauth2_browser",
            "secret": {"client_id": "app-1", "access_token": SECRET, "refresh_token": SECRET},
            "meta": {
                "token_url": "https://graph.example.test/token",
                "authorization_url": "https://www.example.test/dialog",
                "scope": "ads_read",
                "redirect_uri": "http://localhost:5180/api/credentials/oauth/callback",
            },
        },
    )
    assert made.status_code == 201, made.text
    return made.json()


async def test_export_has_settings_but_no_secret(client):
    cred = await _browser_credential(client)
    exported = await client.get(f"/api/transfer/credential/{cred['id']}/export")
    assert exported.status_code == 200, exported.text
    body = exported.json()
    assert body["format"] == "abpm.credential/1"
    assert body["kind"] == "oauth2_browser"
    assert body["meta"]["scope"] == "ads_read"
    assert body["meta"]["token_url"] == "https://graph.example.test/token"
    assert "redirect_uri" not in body["meta"]  # adres powrotu zależy od instalacji
    assert SECRET not in json.dumps(body) and "app-1" not in json.dumps(body)
    assert "client_id" in body["secret_fields"]  # same nazwy pól, bez wartości


async def test_import_creates_template_without_secret(client):
    cred = await _browser_credential(client)
    file = (await client.get(f"/api/transfer/credential/{cred['id']}/export")).json()
    file["name"] = "Meta Ads (kopia)"
    created = await client.post("/api/transfer/credential/import", json=file)
    assert created.status_code == 201, created.text
    shown = (await client.get(f"/api/credentials/{created.json()['id']}")).json()
    assert shown["has_secret"] is False
    assert shown["meta"]["scope"] == "ads_read"

    again = await client.post("/api/transfer/credential/import", json=file)
    assert again.status_code == 409  # ta nazwa jest już zajęta

    # szablon bez sekretu: rotacja samych ustawień nie ma z czego wziąć sekretu
    bare = await client.put(f"/api/credentials/{shown['id']}/secret", json={"secret": {}})
    assert bare.status_code == 422
    filled = await client.put(
        f"/api/credentials/{shown['id']}/secret",
        json={"secret": {"client_id": "c", "access_token": "t"}},
    )
    assert filled.status_code == 200 and filled.json()["has_secret"] is True


async def test_import_rejects_missing_required_setting(client):
    file = {
        "format": "abpm.credential/1",
        "name": "Bez adresu",
        "kind": "oauth2_browser",
        "meta": {},
        "refs": [],
    }
    bad = await client.post("/api/transfer/credential/import", json=file)
    assert bad.status_code == 422, bad.text


async def test_package_with_credentials_carries_no_secret(client):
    cred = await _browser_credential(client)
    made = await client.post(
        "/api/transfer/packages",
        json={"name": "Reklamy", "items": [{"kind": "credential", "id": cred["id"]}]},
    )
    assert made.status_code == 201, made.text
    payload = (await client.get(f"/api/transfer/packages/{made.json()['id']}/download")).json()
    assert [(i["kind"], i["name"]) for i in payload["items"]] == [("credential", "Meta Ads")]
    assert SECRET not in json.dumps(payload)


async def test_marketing_preset_imports_as_templates(client):
    package = presets.marketing_package()
    seen = await client.post("/api/transfer/packages/inspect", json=package)
    assert seen.status_code == 200, seen.text
    assert all(i["status"] == "new" and i["allowed"] for i in seen.json()["items"])
    assert seen.json()["missing"] == []

    done = await client.post("/api/transfer/packages/import", json=package)
    assert done.status_code == 201, done.text
    results = done.json()["results"]
    assert [r["status"] for r in results] == ["created"] * len(presets.MARKETING), results

    listed = (await client.get("/api/credentials?limit=100")).json()["items"]
    by_name = {c["name"]: c for c in listed}
    assert by_name["Google Ads"]["meta"]["scope"] == "https://www.googleapis.com/auth/adwords"
    assert "access_type=offline" in by_name["Google Ads"]["meta"]["authorization_url"]
    assert by_name["Meta Ads (Facebook)"]["meta"]["scope"].startswith("ads_read")
    assert by_name["TikTok Ads"]["meta"]["name"] == "Access-Token"
    assert not any(c["has_secret"] for c in listed)

    second = await client.post("/api/transfer/packages/import", json=package)
    assert {r["status"] for r in second.json()["results"]} == {"skipped"}
