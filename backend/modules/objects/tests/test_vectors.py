# SPDX-License-Identifier: LicenseRef-ABPM
"""„Dane z XBPM” (etap 12, D5): indeks wektorowy rekordów, wyszukiwanie, narzędzia agenta i opis w prompcie."""

from __future__ import annotations

import re

from modules import agents, objects
from modules.mcp_gateway.grants import Grant
from modules.objects.vectors import VectorIndex, record_text

VOCAB = ["warszawa", "kraków", "paliwo", "karty", "flota", "gdańsk", "ubezpieczenie"]


async def fake_embed(texts: list[str]):
    """Atrapa modelu osadzeń: wektor obecności słów ze słownika."""
    out = []
    for t in texts:
        stems = {
            w[:5] for w in re.findall(r"\w+", t.lower())
        }  # odmiana słowa nie zmienia znaczenia
        out.append([1.0 if w[:5] in stems else 0.0 for w in VOCAB] + [0.01])
    return out, "atrapa"


FIELDS = [
    {"label": "Nazwa", "type": "text", "required": True},
    {"label": "Miasto", "type": "text"},
    {"label": "Opis", "type": "textarea"},
    {"label": "PESEL", "type": "text", "confidential": True},
]


async def _setup(client) -> str:
    r = await client.post("/api/objects", json={"name": "Klient", "fields": FIELDS})
    assert r.status_code == 201, r.text
    oid = r.json()["id"]
    for name, city, opis, pesel in (
        ("Alfa", "Warszawa", "Karty paliwowe dla floty", "111"),
        ("Beta", "Kraków", "Ubezpieczenie floty", "222"),
        ("Gamma", "Gdańsk", "Sklep internetowy", "333"),
    ):
        rr = await client.post(
            f"/api/objects/{oid}/records",
            json={"data": {"nazwa": name, "miasto": city, "opis": opis, "pesel": pesel}},
        )
        assert rr.status_code == 201, rr.text
    return oid


async def test_index_text_without_confidential_and_semantic_search(client, container):
    oid = await _setup(client)
    index = VectorIndex(container.db.sessionmaker, fake_embed)
    assert await index.refresh() == 3
    assert await index.refresh() == 0  # nic się nie zmieniło
    async with container.db.sessionmaker() as s:
        status = await index.status(s)
        assert status["records"] == 3 and status["with_vectors"] == 3
        hits = await index.search(s, "paliwo dla floty w Warszawie", [oid], 2)
    assert hits[0]["data"]["Nazwa"] == "Alfa"
    assert hits[0]["data"]["PESEL"] == "[POUFNE]"
    async with container.db.sessionmaker() as s:
        obj = await objects.get_live(s, oid)
        rows, _ = await objects.records.query_records(s, obj)
        assert all("111" not in record_text(obj, r.data) for r in rows)
    # zmiana rekordu i definicji: wpisy do przeliczenia, usunięty rekord znika z indeksu
    rec = hits[0]["record_id"]
    await client.put(f"/api/objects/{oid}/records/{rec}", json={"data": {"miasto": "Gdańsk"}})
    assert await index.refresh() == 1
    gamma = next(h for h in hits if h["data"]["Nazwa"] == "Alfa")["record_id"]
    assert (await client.delete(f"/api/objects/{oid}/records/{gamma}")).status_code in (200, 204)
    await index.refresh()
    async with container.db.sessionmaker() as s:
        assert (await index.status(s))["indexed"] == 2


async def test_model_change_reembeds_old_vectors_in_background(client, container):
    oid = await _setup(client)
    current = {"name": "atrapa"}

    async def embed(texts: list[str]):
        vectors, _ = await fake_embed(texts)
        return vectors, current["name"]

    async def model_name() -> str:
        return current["name"]

    index = VectorIndex(container.db.sessionmaker, embed, model_name)
    assert await index.refresh() == 3
    assert await index.refresh() == 0
    current["name"] = "nowy"  # zmiana modelu w Ustawieniach, bez przebudowy indeksu
    # partiami, pozostałe wpisy zostają do następnego kroku
    assert await index.refresh(limit=2) == 2
    async with container.db.sessionmaker() as s:
        assert (await index.status(s))["with_vectors"] == 3  # nic nie skasowane
    assert await index.refresh() == 1
    assert await index.refresh() == 0
    async with container.db.sessionmaker() as s:
        hits = await index.search(s, "paliwo dla floty w Warszawie", [oid], 1)
    assert hits[0]["data"]["Nazwa"] == "Alfa"


async def test_without_embedding_model_search_falls_back_to_words(client, container):
    oid = await _setup(client)
    index = VectorIndex(container.db.sessionmaker, None)
    await index.refresh()
    async with container.db.sessionmaker() as s:
        assert (await index.status(s))["with_vectors"] == 0
        hits = await index.search(s, "sklep Gdańsk", [oid], 5)
    assert [h["data"]["Nazwa"] for h in hits][:1] == ["Gamma"]


async def test_agent_switch_gives_tools_prompt_and_respects_chosen_objects(client, container):
    oid = await _setup(client)
    other = (
        await client.post(
            "/api/objects", json={"name": "Tajne", "fields": [{"label": "X", "type": "text"}]}
        )
    ).json()["id"]
    r = await client.post("/api/agents", json={"name": "Doradca", "role": "Doradca"})
    agent_id = r.json()["id"]
    skill = await client.post(
        "/api/skills",
        json={"name": "Dane firmy", "abpm_data": {"enabled": True, "objects": [oid]}},
    )
    assert skill.status_code == 201 and skill.json()["abpm_data"]["enabled"] is True
    spec = {**r.json()["spec"], "skills": [skill.json()["id"]]}
    assert (await client.put(f"/api/agents/{agent_id}", json=spec)).status_code == 200
    bare = {**r.json()["spec"], "abpm_data": {"enabled": True, "objects": []}}
    assert (await client.put(f"/api/agents/{agent_id}", json=bare)).status_code == 422
    async with container.db.sessionmaker() as s:
        parsed = await agents.resolve(s, agents.AgentSpec.model_validate(spec))
        bare_spec = await agents.resolve(s, agents.AgentSpec(name="Bez"))
    assert objects.abpm_data.tools_for(parsed) == ["objects_search", "objects_get"]
    assert objects.abpm_data.tools_for(bare_spec) == []
    # uruchomienie bez człowieka widzi tylko obiekty publiczne
    r = await client.put(f"/api/sharing/object/{oid}/visibility", json={"visibility": "public"})
    assert r.status_code == 200, r.text
    async with container.db.sessionmaker() as s:
        prompt = await objects.abpm_data.prompt_for(s, parsed, "run-1")
    assert "Klient: Nazwa, Miasto, Opis, PESEL (poufne)" in prompt and "Tajne" not in prompt
    index = VectorIndex(container.db.sessionmaker, fake_embed)
    await index.refresh()
    tools = objects.abpm_data.builtins(container.db.sessionmaker, index)
    grant = Grant(
        id="g", run_id="r", agent_id=agent_id, user_id=None, tools=frozenset(), builtins=frozenset()
    )
    found = await tools["objects_search"].handler(grant, {"query": "ubezpieczenie floty"})
    assert found["items"][0]["data"]["Nazwa"] == "Beta"
    denied = await tools["objects_search"].handler(grant, {"query": "x", "object": "Tajne"})
    assert "Brak dostępu" in denied
    got = await tools["objects_get"].handler(grant, {"record_id": found["items"][0]["record_id"]})
    assert got["data"]["PESEL"] == "[POUFNE]" and got["object"] == "Klient"
    access = (await client.get(f"/api/objects/{oid}/records/{got['record_id']}/access")).json()[
        "items"
    ]
    agent_reads = [e for e in access if e["action"] == "object_record.read"]
    assert agent_reads and {e["actor_id"] for e in agent_reads} == {agent_id}
    assert {e["data"]["via"] for e in agent_reads} == {"agent"}
    assert agent_reads[0]["data"]["agent_run_id"] == "r"
    assert other  # obiekt spoza wyboru nie trafia do wyników


def test_record_text_survives_legacy_string_options():
    from modules.objects.models import ObjectDef
    from modules.objects.vectors import record_text

    obj = ObjectDef(
        name="Stary",
        published_fields=[{"key": "s", "label": "Status", "type": "select", "options": ["A", "B"]}],
    )
    assert record_text(obj, {"s": "B"}) == "Stary\nStatus: B"


async def test_embedding_runs_outside_write_lock_and_pauses_after_error(client, container):
    """Awaria serwera osadzeń: inni zapisują w trakcie liczenia, a kolejne rundy nie próbują od nowa wszystkiego."""
    oid = await _setup(client)
    calls = 0

    async def broken(texts: list[str]):
        nonlocal calls
        calls += 1
        r = await client.post(f"/api/objects/{oid}/records", json={"data": {"nazwa": f"W {calls}"}})
        assert r.status_code == 201, r.text
        raise RuntimeError("serwer nie odpowiada")

    async def model_name() -> str:
        return "model"

    index = VectorIndex(container.db.sessionmaker, broken, model_name)
    assert await index.refresh() == 3
    assert index.last_error == "serwer nie odpowiada"
    assert await index.refresh() == 1  # tylko rekord dodany w trakcie, sam tekst
    assert await index.refresh() == 0
    assert calls == 1
    index.embed = fake_embed
    index._retry_at = 0.0
    assert await index.refresh() == 4


async def test_no_model_means_nothing_to_repeat(client, container):
    await _setup(client)

    async def no_model() -> str:
        return ""

    index = VectorIndex(container.db.sessionmaker, fake_embed, no_model)
    assert await index.refresh() == 3
    assert await index.refresh() == 0


async def test_save_without_change_keeps_vector(client, container):
    oid = await _setup(client)
    texts: list[str] = []

    async def counting(batch: list[str]):
        texts.extend(batch)
        return await fake_embed(batch)

    index = VectorIndex(container.db.sessionmaker, counting)
    await index.refresh()
    rec = (await client.get(f"/api/objects/{oid}/records")).json()["items"][0]
    path = f"/api/objects/{oid}/records/{rec['id']}"
    assert (
        await client.put(path, json={"data": {"nazwa": rec["data"]["nazwa"]}})
    ).status_code == 200
    texts.clear()
    await index.refresh()
    assert texts == []
    async with container.db.sessionmaker() as s:
        assert (await index.status(s))["with_vectors"] == 3
