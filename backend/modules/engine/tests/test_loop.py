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
SCORES = {
    "name": "Wynik quizu",
    "fields": [
        {"label": "Dobrze", "type": "number"},
        {"label": "Źle", "key": "zle", "type": "number"},
        {"label": "Procent", "type": "number"},
    ],
}
PAIRS = [("pies", "dog"), ("kot", "cat"), ("dom", "house"), ("woda", "water"), ("chleb", "bread")]


async def _objects(client) -> tuple[str, str]:
    ids = []
    for body in (WORDS, SCORES):
        r = await client.post("/api/objects", json=body)
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])
    for pl, en in PAIRS:
        r = await client.post(
            f"/api/objects/{ids[0]}/records", json={"data": {"definicja": pl, "angielski": en}}
        )
        assert r.status_code == 201, r.text
    return ids[0], ids[1]


def _quiz(words: str, scores: str, limit: int = 3) -> dict:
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
                "loop_check": {
                    "source": "field:pytanie.odpowiedz",
                    "op": "eq",
                    "value_from": "data:petla.element.angielski",
                },
            },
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
            {"id": "end", "pool": "system", "kind": "end", "title": "Koniec"},
        ],
        "edges": [
            _edge(1, "losuj", "petla"),
            _edge(2, "petla", "pytanie"),
            _edge(3, "pytanie", "koniec_petli"),
            _edge(4, "koniec_petli", "zapis"),
            _edge(5, "zapis", "end"),
        ],
        "start": "losuj",
    }


async def test_quiz_loop_asks_each_word_and_counts_answers(client, container):
    words, scores = await _objects(client)
    pid = await _process(client, _quiz(words, scores))
    run_id = await _start(client, container, pid)
    answers = dict(PAIRS)
    asked = []
    for n in range(3):
        [task] = [t for t in (await _run(client, run_id))["tasks"] if t["status"] == "open"]
        assert task["title"] == f"Przetłumacz ({n + 1}/3)"
        word = task["prefill"]["slowo"]
        asked.append(word)
        # pierwsza odpowiedź zła, reszta dobra (wielkość liter bez znaczenia)
        reply = "zle" if n == 0 else answers[word].upper()
        await _complete(client, container, task, run_id, values={"slowo": word, "odpowiedz": reply})
    run = await _run(client, run_id)
    assert run["status"] == "succeeded", run
    assert len(set(asked)) == 3 and set(asked) <= set(answers)
    [saved] = (await client.get(f"/api/objects/{scores}/records")).json()["items"]
    assert saved["data"] == {"dobrze": 2, "zle": 1, "procent": 67}
    outputs = [s["output"] or "" for s in run["steps"]]
    assert "Pętla zakończona po 3 przejściach. Zgodne: 2, niezgodne: 1." in outputs


async def test_count_loop_with_empty_list_skips_body(client, container):
    words, scores = await _objects(client)
    spec = _quiz(words, scores)
    spec["steps"][0]["record_filters"] = [{"field": "definicja", "op": "eq", "value": "brak"}]
    pid = await _process(client, spec)
    run_id = await _start(client, container, pid)
    run = await _run(client, run_id)
    assert run["status"] == "succeeded", run
    assert not run["tasks"]
    [saved] = (await client.get(f"/api/objects/{scores}/records")).json()["items"]
    assert saved["data"]["dobrze"] == 0


async def test_count_mode_repeats_n_times(client, container):
    words, scores = await _objects(client)
    spec = _quiz(words, scores)
    loop = spec["steps"][1]
    loop.update({"loop_mode": "count", "loop_count": 2, "loop_items": ""})
    spec["steps"][2]["form"]["sections"][0]["fields"][0] = {
        "key": "slowo",
        "label": "Numer",
        "type": "text",
    }
    spec["steps"][3]["loop_check"] = None
    pid = await _process(client, spec)
    run_id = await _start(client, container, pid)
    for _ in range(2):
        [task] = [t for t in (await _run(client, run_id))["tasks"] if t["status"] == "open"]
        await _complete(client, container, task, run_id, values={"slowo": "1", "odpowiedz": "x"})
    assert (await _run(client, run_id))["status"] == "succeeded"


async def test_loop_validation(client):
    spec = _quiz("obj", "obj2")
    spec["steps"][3]["loop_of"] = ""
    spec["steps"][1]["loop_items"] = ""
    pid = (await client.post("/api/processes", json={"name": "Q"})).json()["id"]
    r = await client.put(f"/api/processes/{pid}", json=spec)
    codes = {i["code"] for i in r.json()["issues"]}
    assert {"processes.loop_end_missing", "processes.loop_start_missing"} <= codes
