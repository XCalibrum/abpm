# SPDX-License-Identifier: LicenseRef-ABPM
"""Własne kategorie (wiele na treść), liczniki, pełne położenie dokumentu i stały rodzaj źródła."""

from __future__ import annotations

import json

DOC = """# Płatności

## Zwroty

Zwrot płatności kartą trwa 3 dni.

## Kontakt

Zespół odpowiada w godzinach pracy.
"""


def own(*names: str) -> list[dict]:
    values = [{"value": n, "description": f"treści o: {n}"} for n in names]
    return [
        {
            "key": "category",
            "label": "Kategorie",
            "level": "section",
            "multi": True,
            "values": values,
        }
    ]


class Model:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def __call__(self, prompt: str, system: str) -> str:
        self.prompts.append(prompt)
        # nagłówek dokumentu bywa osobną sekcją, więc numery bierzemy z promptu
        number = {
            name: line.split("]")[0].lstrip("[")
            for line in prompt.splitlines()
            for name in ("Zwroty", "Kontakt")
            if line.startswith("[") and f"{name}:" in line
        }
        return json.dumps(
            {
                "sections": {
                    number["Zwroty"]: {"category": ["Finanse", "Reklamacje", "zmyślona"]},
                    number["Kontakt"]: {"category": "Reklamacje"},
                }
            }
        )


async def _documents(client, kid: str, **params) -> dict:
    r = await client.get(f"/api/knowledge/{kid}/documents", params=params)
    assert r.status_code == 200, r.text
    return r.json()


async def test_added_categories_are_assigned_many_per_content(client, container):
    model = Model()
    container.sources.complete = model
    created = await client.post("/api/knowledge", json={"kind": "text", "title": "W", "value": DOC})
    kid = created.json()["id"]
    await client.post(f"/api/knowledge/{kid}/check")
    assert model.prompts == []

    # kategorie dodane później: opisuje je praca w tle, bez pobierania treści od nowa
    changed = await client.put(
        f"/api/knowledge/{kid}",
        json={
            "kind": "text",
            "title": "W",
            "value": DOC,
            "config": {"categories": own("Finanse", "Reklamacje")},
        },
    )
    assert changed.status_code == 200, changed.text
    assert (await client.get(f"/api/knowledge/{kid}/index")).json()["unclassified"] == 1
    assert await container.sources.reclassify() == 1
    assert "treści o: Finanse" in model.prompts[0]
    assert (await client.get(f"/api/knowledge/{kid}/index")).json()["unclassified"] == 0

    page = await _documents(client, kid)
    assert page["items"][0]["categories"] == {"category": ["Finanse", "Reklamacje"]}
    assert {(c["value"], c["count"]) for c in page["categories"]} == {
        ("Finanse", 1),
        ("Reklamacje", 1),
    }
    assert (await _documents(client, kid, category="category:Finanse"))["total"] == 1
    assert (await _documents(client, kid, category="category:Inne"))["total"] == 0

    r = await client.post(
        f"/api/knowledge/{kid}/search",
        json={"query": "zwrot płatności", "filters": {"category": "reklamacje"}},
    )
    assert r.json()["items"], r.text

    # poprawka człowieka też może mieć kilka wartości
    doc = page["items"][0]["id"]
    detail = (await client.get(f"/api/knowledge/{kid}/documents/{doc}")).json()
    section = detail["sections"][0]["id"]
    saved = await client.put(
        f"/api/knowledge/{kid}/documents/{doc}/categories",
        json={"section_id": section, "categories": {"category": ["Reklamacje", "Finanse"]}},
    )
    assert saved.status_code == 200, saved.text


async def test_document_has_full_path_and_kind_cannot_change(client, container, tmp_path):
    docs = tmp_path / "docs"  # obok katalogu danych (tmp_path/var), nie nad nim
    (docs / "pod").mkdir(parents=True)
    (docs / "pod" / "plik z opisem.md").write_text("# Opis\n\nTreść.", encoding="utf-8")
    created = await client.post(
        "/api/knowledge", json={"kind": "dir", "title": "K", "value": str(docs)}
    )
    kid = created.json()["id"]
    await client.post(f"/api/knowledge/{kid}/check")
    row = (await _documents(client, kid))["items"][0]
    assert row["location"] == str((docs / "pod" / "plik z opisem.md").resolve())
    detail = (await client.get(f"/api/knowledge/{kid}/documents/{row['id']}")).json()
    assert detail["location"] == row["location"]

    r = await client.put(f"/api/knowledge/{kid}", json={"kind": "text", "title": "K", "value": "x"})
    assert r.status_code == 409, r.text
    assert (await client.get(f"/api/knowledge/{kid}")).json()["kind"] == "dir"
