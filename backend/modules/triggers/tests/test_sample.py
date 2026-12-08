# SPDX-License-Identifier: LicenseRef-ABPM
"""Przykładowe żądanie zdarzenia (etap 7, pkt 4): JSON, plik, lista plików, ostatnie żądanie jako przykład."""

from __future__ import annotations

import pytest

from app.core.errors import DomainError
from modules.triggers import service
from modules.triggers.tests.test_triggers import _hook


def test_sample_payload_shapes_json_file_and_files():
    assert service.sample_payload(
        service.clean_sample({"kind": "json", "json": {"a": {"b": 1}}})
    ) == {"a": {"b": 1}}
    assert service.sample_payload(service.clean_sample({"kind": "json", "json": [1, 2]})) == {
        "value": [1, 2]
    }
    one = service.clean_sample(
        {
            "kind": "file",
            "file": {"name": "faktura.pdf", "content_type": "application/pdf", "size": 12},
        }
    )
    assert service.sample_payload(one) == {
        "file": {
            "$file": {
                "id": "",
                "name": "faktura.pdf",
                "content_type": "application/pdf",
                "size": 12,
            }
        }
    }
    many = service.clean_sample({"kind": "files", "files": [{"name": "a.png"}, {"name": "b.png"}]})
    payload = service.sample_payload(many)
    assert [f["$file"]["name"] for f in payload["files"]] == ["a.png", "b.png"]
    assert payload["files"][0]["$file"]["content_type"] == "application/octet-stream"
    assert service.clean_sample(None) is None
    for bad in ({"kind": "xml"}, {"kind": "json", "json": "tekst"}, {"kind": "files", "files": []}):
        with pytest.raises(DomainError):
            service.clean_sample(bad)


async def test_sample_saved_kept_on_edit_and_offered_for_event(client):
    hook = await _hook(client, "zamowienie")
    r = await client.put(
        f"/api/trigger-services/{hook['id']}/sample",
        json={"sample": {"kind": "json", "json": {"order": {"no": "Z1"}}}},
    )
    assert r.status_code == 200, r.text
    assert r.json()["config"]["sample"] == {"kind": "json", "json": {"order": {"no": "Z1"}}}
    # zwykła edycja usługi nie gubi przykładu
    r = await client.put(
        f"/api/trigger-services/{hook['id']}",
        json={"name": "Jira 2", "kind": "webhook", "event_name": "zamowienie", "config": {}},
    )
    assert r.status_code == 200, r.text
    assert r.json()["config"]["sample"]["json"] == {"order": {"no": "Z1"}}
    got = (
        await client.get("/api/trigger-services/event-sample", params={"event": "zamowienie"})
    ).json()
    assert got == {"payload": {"order": {"no": "Z1"}}}
    none = (await client.get("/api/trigger-services/event-sample", params={"event": "inne"})).json()
    assert none == {"payload": None}
    r = await client.put(f"/api/trigger-services/{hook['id']}/sample", json={"sample": None})
    assert "sample" not in r.json()["config"]


async def test_last_request_with_files_becomes_sample(client):
    hook = await _hook(client, "dokumenty")
    missing = await client.post(f"/api/trigger-services/{hook['id']}/sample/from-last")
    assert missing.status_code == 422
    r = await client.post(
        hook["hook_path"],
        data={"numer": "Z7"},
        files=[
            ("dok", ("a.txt", b"pierwszy", "text/plain")),
            ("dok", ("b.txt", b"drugi", "text/plain")),
        ],
    )
    assert r.status_code == 202, r.text
    events = (await client.get(f"/api/trigger-services/{hook['id']}/events")).json()["items"]
    payload = events[0]["payload"]
    assert payload["numer"] == "Z7"
    assert [f["$file"]["name"] for f in payload["files"]] == ["a.txt", "b.txt"]
    stored = await client.get(f"/api/files/{payload['files'][0]['$file']['id']}")
    assert stored.content == b"pierwszy"
    r = await client.post(f"/api/trigger-services/{hook['id']}/sample/from-last")
    assert r.status_code == 200, r.text
    sample = r.json()["config"]["sample"]
    assert sample["kind"] == "json" and sample["json"]["numer"] == "Z7"
    # samo żądanie z jednym plikiem daje przykład „plik”
    await client.post(hook["hook_path"], files={"x": ("skan.pdf", b"%PDF", "application/pdf")})
    r = await client.post(f"/api/trigger-services/{hook['id']}/sample/from-last")
    assert r.json()["config"]["sample"] == {
        "kind": "file",
        "file": {"name": "skan.pdf", "content_type": "application/pdf", "size": 4},
    }
