# SPDX-License-Identifier: LicenseRef-ABPM
"""Wyzwalacz „Formularz”: publiczna strona z polami, walidacja, uruchomienie procesu z mapowaniem pól na parametry
(dane zmyślone)."""

from __future__ import annotations

import asyncio
from typing import Any

from modules.triggers.tests.test_triggers import INPUTS, _setup

FORM = {
    "sections": [
        {
            "title": "Zgłoszenie",
            "fields": [
                {"label": "Imię i nazwisko", "type": "text", "key": "osoba"},
                {"label": "Opis", "type": "textarea", "required": False},
            ],
        }
    ]
}


async def _form(client, pid: str, name: str = "Zgłoszenia", **config: Any) -> dict:
    cfg = {"form": FORM, "process_id": pid, "mapping": {"klient": "osoba"}, **config}
    r = await client.post(
        "/api/trigger-services", json={"name": name, "kind": "form", "config": cfg}
    )
    assert r.status_code == 201, r.text
    return r.json()


def _token(created: dict) -> str:
    assert created["hook_path"].startswith("/public/form/")
    return created["hook_path"].rsplit("/", 1)[1]


async def test_public_form_starts_the_chosen_process_with_mapped_params(client, container):
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)
    created = await _form(client, pid, done_message="Dziękujemy")
    token = _token(created)
    view = (await client.get(f"/api/public-forms/{token}")).json()
    assert view["name"] == "Zgłoszenia" and view["done_message"] == "Dziękujemy"
    assert view["needs_login"] is False and "process_id" not in str(view)
    sent = await client.post(
        f"/api/public-forms/{token}",
        json={"values": {"osoba": "Jan Kowalski", "obce": "x"}, "submission_id": "a1"},
    )
    assert sent.status_code == 202, sent.text
    again = await client.post(
        f"/api/public-forms/{token}",
        json={"values": {"osoba": "Jan Kowalski"}, "submission_id": "a1"},
    )
    assert again.json()["duplicate"] is True
    await asyncio.sleep(0.3)
    await container.triggers.retry_pending()
    runs = (await client.get("/api/process-runs")).json()["items"]
    assert len(runs) == 1
    detail = (await client.get(f"/api/process-runs/{runs[0]['id']}")).json()
    assert "Jan Kowalski" in detail["input"] and detail["source"]["kind"] == "web_form"
    events = (await client.get(f"/api/trigger-services/{created['id']}/events")).json()["items"]
    assert [e["status"] for e in events] == ["done"] and "obce" not in events[0]["payload"]


async def test_invalid_answer_is_rejected_with_the_field(client, container):
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)
    token = _token(await _form(client, pid))
    r = await client.post(f"/api/public-forms/{token}", json={"values": {"opis": "tylko opis"}})
    assert r.status_code == 422
    assert r.json()["error"]["issues"][0]["path"] == "values.osoba"


async def test_unknown_or_disabled_form_is_404(client, container):
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)
    created = await _form(client, pid)
    token = _token(created)
    assert (await client.get("/api/public-forms/nieznany")).status_code == 404
    await client.post(f"/api/trigger-services/{created['id']}/stop")
    assert (await client.get(f"/api/public-forms/{token}")).status_code == 404
    assert (await client.post(f"/api/public-forms/{token}", json={"values": {}})).status_code == 404


async def test_theme_defaults_to_ocean_and_unknown_falls_back(client, container):
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)
    ocean = _token(await _form(client, pid))
    plain = _token(await _form(client, pid, "Zwykły", theme="plain"))
    odd = _token(await _form(client, pid, "Dziwny", theme="<script>"))
    for token, theme in ((ocean, "ocean"), (plain, "plain"), (odd, "ocean")):
        assert (await client.get(f"/api/public-forms/{token}")).json()["theme"] == theme


async def test_form_config_is_validated(client, container):
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)

    async def create(config: dict) -> int:
        r = await client.post(
            "/api/trigger-services", json={"name": "Z", "kind": "form", "config": config}
        )
        return r.status_code

    assert await create({"form": FORM, "process_id": ""}) == 422
    assert await create({"form": FORM, "process_id": "brak"}) == 422
    assert await create({"form": {"sections": []}, "process_id": pid}) == 422
    table = {
        "sections": [{"fields": [{"label": "T", "type": "table", "columns": [{"label": "A"}]}]}]
    }
    assert await create({"form": table, "process_id": pid}) == 422


async def test_unpublished_process_leaves_an_unmatched_event(client, container):
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)
    created = await _form(client, pid)
    await client.post(f"/api/processes/{pid}/discard-draft")
    # proces bez opublikowanej wersji: zdarzenie zostaje w dzienniku z powodem
    from sqlalchemy import update

    from modules.processes import Process

    async with container.triggers.sessionmaker() as s:
        await s.execute(update(Process).where(Process.id == pid).values(published_version=None))
        await s.commit()
    token = _token(created)
    r = await client.post(f"/api/public-forms/{token}", json={"values": {"osoba": "Ewa"}})
    assert r.status_code == 202
    await asyncio.sleep(0.3)
    events = (await client.get(f"/api/trigger-services/{created['id']}/events")).json()["items"]
    assert events[0]["status"] == "unmatched" and "formularza" in events[0]["error"]


async def test_public_form_shows_texts_in_the_requested_language(client, container):
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)
    created = await _form(client, pid, done_message="Dziękujemy")
    token, scope = _token(created), f"trigger:{created['id']}"
    first = FORM["sections"][0]["fields"][0]
    await client.post("/api/translations/languages", json={"code": "de", "name": "Deutsch"})
    for ref, value in (
        (f"{scope}:name", "Meldungen"),
        (f"{scope}:done", "Danke"),
        (f"{scope}:f:{first['key']}:label", "Person"),
    ):
        put = await client.put(f"/api/translations/fields/de?ref={ref}", json={"value": value})
        assert put.status_code == 204, put.text
    german = (await client.get(f"/api/public-forms/{token}?lang=de")).json()
    assert german["name"] == "Meldungen" and german["done_message"] == "Danke"
    assert german["form"]["sections"][0]["fields"][0]["label"] == "Person"
    assert (
        german["form"]["sections"][0]["fields"][1]["label"]
        == FORM["sections"][0]["fields"][1]["label"]
    )
    plain = (await client.get(f"/api/public-forms/{token}?lang=en")).json()
    assert plain["name"] == "Zgłoszenia"
    assert plain["form"]["sections"][0]["fields"][0]["label"] == first["label"]

    assert (await client.delete(f"/api/trigger-services/{created['id']}")).status_code == 204
    left = await client.post(
        "/api/translations/fields/resolve", json={"refs": [f"{scope}:name"], "locale": "de"}
    )
    assert left.json() == {}


async def test_public_form_data_is_foreign(client, container):
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)
    token = _token(await _form(client, pid))
    sent = await client.post(f"/api/public-forms/{token}", json={"values": {"osoba": "Ewa"}})
    assert sent.status_code == 202, sent.text
    await asyncio.sleep(0.3)
    await container.triggers.retry_pending()
    [run] = (await client.get("/api/process-runs")).json()["items"]
    labels = (await client.get(f"/api/process-runs/{run['id']}/taint")).json()["labels"]
    assert labels["_params"] == {
        "label": "foreign",
        "sources": [{"kind": "web_form", "name": "Zgłoszenia"}],
    }


async def test_form_behind_login_is_trusted(client, container):
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)
    token = _token(await _form(client, pid, login_required=True))
    sent = await client.post(f"/api/public-forms/{token}", json={"values": {"osoba": "Ewa"}})
    assert sent.status_code == 202, sent.text
    await asyncio.sleep(0.3)
    await container.triggers.retry_pending()
    [run] = (await client.get("/api/process-runs")).json()["items"]
    labels = (await client.get(f"/api/process-runs/{run['id']}/taint")).json()["labels"]
    assert labels["_params"]["label"] == "trusted"
