# SPDX-License-Identifier: LicenseRef-ABPM
"""Zaawansowane odszukanie rekordu (``record_match``): reguły po kolei, kilka trafień, akcje końcowe, wiele wierszy."""

from __future__ import annotations

import itertools
import json

import pytest
from sqlalchemy import select

from modules import audit
from modules.engine.tests.test_engine import (
    Scripted,
    _agent,
    _edge,
    _end,
    _process,
    _run,
    _start,
)
from modules.engine.tests.test_engine_objects import CONTACT

PHONE = {
    "filters": {"op": "and", "items": [{"field": "telefon", "op": "eq", "value": "row:telefon"}]}
}
_N = itertools.count(1)
MAIL = {"filters": {"op": "and", "items": [{"field": "e_mail", "op": "eq", "value": "row:e_mail"}]}}


@pytest.fixture
def scripted(container):
    def install(reply):
        fake = Scripted(reply)
        container.runs.runtime = fake
        return fake

    return install


def _spec(agent: str, oid: str, match: list[dict], fallback: str = "create") -> dict:
    return {
        "name": f"Dopasowanie {next(_N)}",
        "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
        "steps": [
            {"id": "lista", "pool": "a", "kind": "task", "title": "Lista", "instructions": "Podaj"},
            {
                "id": "zapis",
                "pool": "system",
                "kind": "object_save",
                "title": "Zapis",
                "object_id": oid,
                "record_mode": "upsert",
                "record_rows": "step:lista",
                "record_map": {
                    "nazwisko": "row:nazwisko",
                    "telefon": "row:telefon",
                    "e_mail": "row:e_mail",
                },
                "record_match": match,
                "record_match_fallback": fallback,
            },
            _end(),
        ],
        "edges": [_edge(1, "lista", "zapis"), _edge(2, "zapis", "end")],
        "start": "lista",
    }


async def _setup(client, scripted, rows: list[dict], seed: list[dict]) -> tuple[str, str]:
    block = "```abpm-table\n" + json.dumps(rows) + "\n```"
    scripted(lambda _p: f"Lista kontaktów\n{block}")
    oid = (await client.post("/api/objects", json=CONTACT)).json()["id"]
    await client.post(f"/api/objects/{oid}/publish", json={})
    for data in seed:
        r = await client.post(f"/api/objects/{oid}/records", json={"data": data})
        assert r.status_code == 201, r.text
    return oid, await _agent(client, "Agent")


async def _records(client, oid: str) -> list[dict]:
    items = (await client.get(f"/api/objects/{oid}/records?sort=nazwisko")).json()["items"]
    return [r["data"] for r in items]


def _output(run: dict) -> str:
    return " ".join(s["output"] or "" for s in run["steps"])


async def test_rules_in_order_phone_then_mail_then_create_with_audit(client, container, scripted):
    seed = [
        {"nazwisko": "Kowalski", "telefon": "111", "e_mail": "k@x.pl"},
        {"nazwisko": "Nowak", "telefon": "222", "e_mail": "n@x.pl"},
    ]
    rows = [
        {"nazwisko": "Kowalski J.", "telefon": "111", "e_mail": "inny@x.pl"},  # reguła 1 (telefon)
        {"nazwisko": "Nowak N.", "telefon": "999", "e_mail": "n@x.pl"},  # reguła 2 (e-mail)
        {"nazwisko": "Zieliński", "telefon": "333", "e_mail": "z@x.pl"},  # brak trafień: nowy
        {
            "nazwisko": "Wiśniewski",
            "telefon": "",
            "e_mail": "n@x.pl",
        },  # pusty telefon: od razu reguła 2
    ]
    oid, agent = await _setup(client, scripted, rows, seed)
    pid = await _process(client, _spec(agent, oid, [PHONE, MAIL]))
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "succeeded", run
    assert [r["nazwisko"] for r in await _records(client, oid)] == [
        "Kowalski J.",
        "Wiśniewski",
        "Zieliński",
    ]
    out = _output(run)
    assert "nowych 1, zaktualizowanych 3, pominiętych 0" in out
    assert "Dopasowanie: reguła 1: 1, reguła 2: 2, bez trafień: 1 (dodano)." in out
    async with container.engine.sessionmaker() as s:
        entry = await s.scalar(
            select(audit.AuditLog).where(audit.AuditLog.action == "object_record.match")
        )
    assert entry is not None and entry.run_id == run["id"]
    assert [m["rule"] for m in entry.data["matches"]] == [1, 2, None, 2]


async def test_several_hits_fail_next_or_update_first(client, container, scripted):
    seed = [
        {"nazwisko": "A", "telefon": "1", "e_mail": "m@x.pl"},
        {"nazwisko": "B", "telefon": "2", "e_mail": "m@x.pl"},
    ]
    rows = [{"nazwisko": "C", "telefon": "2", "e_mail": "m@x.pl"}]
    oid, agent = await _setup(client, scripted, rows, seed)
    # kilka trafień = błąd
    pid = await _process(client, _spec(agent, oid, [{**MAIL, "on_many": "fail"}]))
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "failed"
    assert "Reguła 1 znalazła 2 rekordów" in json.dumps(run, ensure_ascii=False)
    assert sorted(r["nazwisko"] for r in await _records(client, oid)) == ["A", "B"]
    # kilka trafień = następna reguła (telefon 2 trafia w B)
    pid = await _process(client, _spec(agent, oid, [{**MAIL, "on_many": "next"}, PHONE]))
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "succeeded", run
    assert sorted(r["nazwisko"] for r in await _records(client, oid)) == ["A", "C"]
    # domyślnie: zaktualizuj pierwszy z kilku
    pid = await _process(client, _spec(agent, oid, [MAIL]))
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "succeeded", run
    assert len(await _records(client, oid)) == 2
    assert "reguła 1: 1" in _output(run)


async def test_skip_and_fallback_actions(client, container, scripted):
    seed = [{"nazwisko": "Kowalski", "telefon": "111", "e_mail": "k@x.pl"}]
    rows = [
        {"nazwisko": "Kowalski Zmiana", "telefon": "111", "e_mail": "k@x.pl"},
        {"nazwisko": "Nowy", "telefon": "555", "e_mail": "nowy@x.pl"},
    ]
    oid, agent = await _setup(client, scripted, rows, seed)
    # znaleziony: pomiń zapis, brak trafień: pomiń
    pid = await _process(client, _spec(agent, oid, [{**PHONE, "on_one": "skip"}], "skip"))
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "succeeded", run
    assert [r["nazwisko"] for r in await _records(client, oid)] == ["Kowalski"]
    assert "pominiętych 2" in _output(run) and "bez trafień: 1 (pominięto)" in _output(run)
    # znaleziony: zatrzymaj z błędem
    pid = await _process(client, _spec(agent, oid, [{**PHONE, "on_one": "fail"}]))
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "failed"
    assert "Reguła 1 znalazła rekord" in json.dumps(run, ensure_ascii=False)
    # brak trafień: zatrzymaj z błędem (zapisy kroku wycofane)
    pid = await _process(client, _spec(agent, oid, [PHONE], "fail"))
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "failed"
    assert "Żadna reguła nie znalazła rekordu." in json.dumps(run, ensure_ascii=False)
    assert [r["nazwisko"] for r in await _records(client, oid)] == ["Kowalski"]
