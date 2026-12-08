# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import json

TABLE = {
    "label": "Kursy walut",
    "type": "table",
    "source": "const",
    "select": "none",
    "columns": [
        {"key": "waluta", "label": "Waluta", "width": "narrow"},
        {"key": "kurs", "label": "Kurs", "format": "number", "align": "right"},
    ],
    "rows": [{"waluta": "EUR", "kurs": "4.30"}, {"waluta": "USD", "kurs": "4.00"}],
}


async def _suggest(client, **body):
    return await client.post("/api/forms/suggest-field", json=body)


async def test_ai_returns_validated_field_from_description(client, agent_reply):
    fake = agent_reply(lambda p: "Proszę:\n```json\n" + json.dumps(TABLE) + "\n```")
    r = await _suggest(
        client, type="table", description="tabela z 2 kolumnami: waluta i kurs, ładny nagłówek"
    )
    assert r.status_code == 200, r.text
    field = r.json()["field"]
    assert field["type"] == "table" and field["source"] == "const"
    assert [c["format"] for c in field["columns"]] == ["text", "number"]
    assert len(field["rows"]) == 2 and field["ai"] is False
    prompt = fake.prompts[0]
    assert "tabela z 2 kolumnami" in prompt and "żądany rodzaj" in prompt


async def test_requested_type_wins_over_what_ai_says(client, agent_reply):
    agent_reply(lambda p: json.dumps({"label": "Nazwa", "type": "number"}))
    r = await _suggest(client, type="text", description="imię i nazwisko klienta")
    assert r.status_code == 200 and r.json()["field"]["type"] == "text"


async def test_invalid_ai_json_gives_readable_error_not_silent_drop(client, agent_reply):
    agent_reply(lambda p: "nie umiem")
    r = await _suggest(client, type="table", description="tabela z kursami")
    assert r.status_code == 422 and "AI nie zwróciła pola" in r.json()["error"]["message"]
    agent_reply(lambda p: json.dumps({**TABLE, "columns": [{"label": "A", "format": "magia"}]}))
    r = await _suggest(client, type="table", description="tabela z kursami")
    assert r.status_code == 422 and r.json()["error"]["code"] == "engine.suggest_invalid"


async def test_suggestion_is_not_saved_anywhere_and_needs_permission(
    client, container, agent_reply
):
    agent_reply(lambda p: json.dumps(TABLE))
    assert (await _suggest(client, type="table", description="")).status_code == 422
    from modules.identity import principal_for
    from modules.identity.models import User

    created = await client.post("/api/users", json={"username": "ola", "roles": ["executor"]})
    async with container.db.sessionmaker() as s:
        user = await s.get(User, created.json()["id"])
        assert user is not None
        client._transport.app.state.identity_stub_principal = await principal_for(s, user)
    assert (await _suggest(client, type="table", description="tabela z kursami")).status_code == 403
