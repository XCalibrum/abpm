# SPDX-License-Identifier: LicenseRef-ABPM
"""Pętla: kroki między „Pętla” a „Koniec pętli” powtarzają się dla każdego elementu listy albo N razy."""

from __future__ import annotations

from modules.engine.tests.test_engine import _complete, _edge, _process, _run, _start

WORDS = {
    "name": "Słowo",
    "fields": [
        {"label": "Definicja", "type": "text", "required": True},
        {"label": "Po angielsku", "key": "angielski", "type": "text", "required": True},
    ],
}
PAIRS = [("pies", "dog"), ("kot", "cat"), ("dom", "house"), ("woda", "water"), ("chleb", "bread")]


async def _objects(client) -> str:
    r = await client.post("/api/objects", json=WORDS)
    assert r.status_code == 201, r.text
    object_id = r.json()["id"]
    for pl, en in PAIRS:
        r = await client.post(
            f"/api/objects/{object_id}/records", json={"data": {"definicja": pl, "angielski": en}}
        )
        assert r.status_code == 201, r.text
    return object_id


def _quiz(words: str, limit: int = 3) -> dict:
    question = {
        "sections": [
            {
                "fields": [
                    {
                        "key": "slowo",
                        "label": "Słowo",
                        "type": "text",
                        "source": "step",
                        "step": "petla",
                        "part": "data",
                        "path": "element.definicja",
                        "editable": False,
                    },
                    {"key": "odpowiedz", "label": "Po angielsku", "type": "text"},
                ]
            }
        ]
    }
    return {
        "name": "Quiz",
        "pools": [{"id": "system", "system": True}],
        "steps": [
            {
                "id": "losuj",
                "pool": "system",
                "kind": "object_read",
                "title": "Losuj słowa",
                "object_id": words,
                "record_limit": limit,
                "record_order": "random",
            },
            {
                "id": "petla",
                "pool": "system",
                "kind": "loop",
                "title": "Dla każdego słowa",
                "loop_items": "data:losuj.rekordy",
            },
            {
                "id": "pytanie",
                "pool": "system",
                "kind": "manual",
                "title": "Przetłumacz",
                "form": question,
            },
            {
                "id": "koniec_petli",
                "pool": "system",
                "kind": "loop_end",
                "title": "Następne słowo",
                "loop_of": "petla",
            },
            {"id": "end", "pool": "system", "kind": "end", "title": "Koniec"},
        ],
        "edges": [
            _edge(1, "losuj", "petla"),
            _edge(2, "petla", "pytanie"),
            _edge(3, "pytanie", "koniec_petli"),
            _edge(4, "koniec_petli", "end"),
        ],
        "start": "losuj",
    }


def _legacy_quiz_with_score(words: str, scores: str) -> dict:
    spec = _quiz(words)
    spec["steps"][3]["loop_check"] = {
        "source": "field:pytanie.odpowiedz",
        "op": "eq",
        "value_from": "data:petla.element.angielski",
    }
    spec["steps"].insert(
        4,
        {
            "id": "zapis",
            "pool": "system",
            "kind": "object_save",
            "title": "Zapisz wynik",
            "object_id": scores,
            "record_map": {
                "dobrze": "data:petla.zgodne",
                "zle": "data:petla.niezgodne",
                "procent": "data:petla.procent",
            },
        },
    )
    spec["edges"][-1] = _edge(4, "koniec_petli", "zapis")
    spec["edges"].append(_edge(5, "zapis", "end"))
    return spec


async def test_legacy_loop_check_still_supplies_quiz_aggregates(client, container):
    words = await _objects(client)
    r = await client.post(
        "/api/objects",
        json={
            "name": "Wynik quizu",
            "fields": [
                {"label": "Dobrze", "key": "dobrze", "type": "number"},
                {"label": "Źle", "key": "zle", "type": "number"},
                {"label": "Procent", "key": "procent", "type": "number"},
            ],
        },
    )
    assert r.status_code == 201, r.text
    scores = r.json()["id"]
    pid = await _process(client, _legacy_quiz_with_score(words, scores))
    run_id = await _start(client, container, pid)
    answers = dict(PAIRS)
    for n in range(3):
        [task] = [t for t in (await _run(client, run_id))["tasks"] if t["status"] == "open"]
        word = task["prefill"]["slowo"]
        reply = "zle" if n == 0 else answers[word].upper()
        await _complete(client, container, task, run_id, values={"slowo": word, "odpowiedz": reply})
    run = await _run(client, run_id)
    assert run["status"] == "succeeded", run
    [saved] = (await client.get(f"/api/objects/{scores}/records")).json()["items"]
    assert saved["data"] == {"dobrze": 2, "zle": 1, "procent": 67}
    outputs = [s["output"] or "" for s in run["steps"]]
    assert "Pętla zakończona po 3 przejściach. Zgodne: 2, niezgodne: 1." in outputs


async def test_quiz_loop_asks_each_word_and_completes(client, container):
    words = await _objects(client)
    pid = await _process(client, _quiz(words))
    run_id = await _start(client, container, pid)
    answers = dict(PAIRS)
    asked = []
    for n in range(3):
        [task] = [t for t in (await _run(client, run_id))["tasks"] if t["status"] == "open"]
        assert task["title"] == f"Przetłumacz ({n + 1}/3)"
        [listed] = (await client.get(f"/api/tasks?run_id={run_id}")).json()["items"]
        assert listed["in_loop"] is True
        word = task["prefill"]["slowo"]
        asked.append(word)
        # Odpowiedź nie wpływa na dalsze przejścia pętli.
        reply = "zle" if n == 0 else answers[word].upper()
        await _complete(client, container, task, run_id, values={"slowo": word, "odpowiedz": reply})
    run = await _run(client, run_id)
    assert run["status"] == "succeeded", run
    assert len(set(asked)) == 3 and set(asked) <= set(answers)
    outputs = [s["output"] or "" for s in run["steps"]]
    assert "Pętla zakończona po 3 przejściach." in outputs
    assert "Koniec przejścia 1 z 3" in outputs
    assert all("Zgodne:" not in output for output in outputs)


async def test_empty_loop_list_skips_body(client, container):
    words = await _objects(client)
    spec = _quiz(words)
    spec["steps"][0]["record_filters"] = [{"field": "definicja", "op": "eq", "value": "brak"}]
    pid = await _process(client, spec)
    run_id = await _start(client, container, pid)
    run = await _run(client, run_id)
    assert run["status"] == "succeeded", run
    assert not run["tasks"]


async def test_count_mode_repeats_n_times(client, container):
    words = await _objects(client)
    spec = _quiz(words)
    loop = spec["steps"][1]
    loop.update({"loop_mode": "count", "loop_count": 2, "loop_items": ""})
    spec["steps"][2]["form"]["sections"][0]["fields"][0] = {
        "key": "slowo",
        "label": "Numer",
        "type": "text",
    }
    pid = await _process(client, spec)
    run_id = await _start(client, container, pid)
    for _ in range(2):
        [task] = [t for t in (await _run(client, run_id))["tasks"] if t["status"] == "open"]
        await _complete(client, container, task, run_id, values={"slowo": "1", "odpowiedz": "x"})
    assert (await _run(client, run_id))["status"] == "succeeded"


async def test_loop_validation(client):
    spec = _quiz("obj")
    spec["steps"][3]["loop_of"] = ""
    spec["steps"][1]["loop_items"] = ""
    pid = (await client.post("/api/processes", json={"name": "Q"})).json()["id"]
    r = await client.put(f"/api/processes/{pid}", json=spec)
    codes = {i["code"] for i in r.json()["issues"]}
    assert {"processes.loop_end_missing", "processes.loop_start_missing"} <= codes
