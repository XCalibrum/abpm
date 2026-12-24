# SPDX-License-Identifier: LicenseRef-ABPM
"""Wyniki w folderach: nazwa folderu procesu, przenoszenie do innego procesu i do własnego folderu."""

from __future__ import annotations

from modules.forms import Form
from modules.human import service
from modules.identity import resolve_principal


async def _results(client, container) -> list[str]:
    await client.get("/api/agents")  # tworzy administratora
    async with container.db.sessionmaker() as s:
        uid = (await resolve_principal(s)).user_id
        ids = []
        for process in ("Faktury", "Kursy"):
            row = await service.record_result(
                s,
                owner_id=uid,
                run_id="run-" + process,
                step_id="k",
                process_name=process,
                title=process,
                form=Form(),
                values={},
                step_titles={},
            )
            ids.append(row.id)
        await s.commit()
    return ids


async def _list(client, **params) -> dict:
    return (await client.get("/api/results", params=params)).json()


async def test_rename_process_folder_keeps_origin(client, container):
    await _results(client, container)
    r = await client.put("/api/results/shelves", json={"process": "Kursy", "label": "Waluty"})
    assert r.status_code == 204, r.text
    folders = {f["name"]: f["label"] for f in (await _list(client))["folders"]}
    assert folders == {"Faktury": "", "Kursy": "Waluty"}


async def test_move_to_other_process_and_own_folder_and_back(client, container):
    invoice, rates = await _results(client, container)

    r = await client.post(f"/api/results/{rates}/move", json={"process": "Faktury"})
    assert r.status_code == 200 and r.json()["process_name"] == "Kursy"
    data = await _list(client, process="Faktury")
    assert {i["id"] for i in data["items"]} == {invoice, rates}
    assert [f["name"] for f in data["folders"]] == ["Faktury"]

    folder = (
        await client.post("/api/folders", json={"name": "Na potem", "scope": "results"})
    ).json()
    await client.post(f"/api/results/{rates}/move", json={"folder_id": folder["id"]})
    data = await _list(client, folder=folder["id"])
    assert [i["id"] for i in data["items"]] == [rates]
    assert data["folder_counts"] == {folder["id"]: 1}
    assert [i["id"] for i in (await _list(client, process="Faktury"))["items"]] == [invoice]

    # usunięcie własnego folderu nie gubi wyniku
    assert (await client.delete(f"/api/folders/{folder['id']}")).status_code == 204
    data = await _list(client, process="Faktury")
    assert {i["id"] for i in data["items"]} == {invoice, rates}

    await client.post(f"/api/results/{rates}/move", json={})
    assert [i["id"] for i in (await _list(client, process="Kursy"))["items"]] == [rates]


async def test_move_refuses_folder_of_other_kind(client, container):
    invoice, _ = await _results(client, container)
    folder = (await client.post("/api/folders", json={"name": "A", "scope": "skills"})).json()
    r = await client.post(f"/api/results/{invoice}/move", json={"folder_id": folder["id"]})
    assert r.status_code == 404
