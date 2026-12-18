# SPDX-License-Identifier: LicenseRef-ABPM
"""Klucz API w adresie usługi trafiłby do dzienników i eksportu, więc adres z nim jest odrzucany."""

from __future__ import annotations

from app.core.redaction import mask_url, url_secret_params


def test_secret_params_are_found_and_masked():
    url = "https://api.example.com/v1?api_key=abc&page=2&token="
    assert url_secret_params(url) == ["api_key"]
    assert mask_url(url) == "https://api.example.com/v1?api_key=***&page=2&token="
    assert mask_url("https://api.example.com/v1?page=2") == "https://api.example.com/v1?page=2"


async def test_service_url_with_key_is_refused(client):
    r = await client.post(
        "/api/services", json={"name": "Z kluczem", "base_url": "https://api.example.com?apikey=x1"}
    )
    assert r.status_code == 422, r.text
    assert r.json()["error"]["issues"][0]["code"] == "services.url_secret"
