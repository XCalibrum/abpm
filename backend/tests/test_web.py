# SPDX-License-Identifier: LicenseRef-ABPM
"""UI serwowane przez API oraz ustawienie ciasteczka dla instalacji po HTTP."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.web import mount_web


def _client(tmp_path) -> TestClient:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<div id=root></div>", encoding="utf-8")
    (tmp_path / "assets" / "app.js").write_text("1", encoding="utf-8")
    (tmp_path.parent / "secret.txt").write_text("tajne", encoding="utf-8")
    app = FastAPI()
    mount_web(app, tmp_path)
    return TestClient(app)


def test_serves_ui_with_spa_fallback_and_headers(tmp_path):
    web = tmp_path / "dist"
    web.mkdir()
    client = _client(web)
    for path in ("/", "/config/users", "/tasks/abc"):
        r = client.get(path)
        assert r.status_code == 200
        assert "id=root" in r.text
        assert r.headers["cache-control"] == "no-cache"
        assert "script-src 'self'" in r.headers["content-security-policy"]
    asset = client.get("/assets/app.js")
    assert asset.text == "1"
    assert "immutable" in asset.headers["cache-control"]


def test_missing_asset_and_api_are_404_and_no_traversal(tmp_path):
    web = tmp_path / "dist"
    web.mkdir()
    client = _client(web)
    assert client.get("/assets/stary.js").status_code == 404
    assert client.get("/api/nie-ma").status_code == 404
    assert "tajne" not in client.get("/%2e%2e/secret.txt").text
    assert "tajne" not in client.get("/assets/%2e%2e%2f%2e%2e%2fsecret.txt").text


def test_cookie_secure_follows_env_unless_set():
    assert Settings(env="prod", _env_file=None).secure_cookies is True
    assert Settings(env="dev", _env_file=None).secure_cookies is False
    assert Settings(env="prod", cookie_secure=False, _env_file=None).secure_cookies is False
