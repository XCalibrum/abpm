# SPDX-License-Identifier: LicenseRef-ABPM
"""Foldery usług wyzwalających, obiektów i stron: własne drzewa, przeniesienie przez ``/meta``, usunięcie folderu."""

from __future__ import annotations

import pytest

CREATE = {
    "triggers": (
        "/api/trigger-services",
        {"name": "Jira", "kind": "webhook", "event_name": "jira"},
    ),
    "objects": ("/api/objects", {"name": "Klient", "fields": [{"label": "Nazwa", "type": "text"}]}),
    "pages": ("/api/pages", {"name": "Pulpit", "components": []}),
}
ITEM = {"triggers": "/api/trigger-services", "objects": "/api/objects", "pages": "/api/pages"}


@pytest.mark.parametrize("scope", ["triggers", "objects", "pages"])
async def test_resource_moves_between_folders_and_survives_folder_delete(client, scope):
    url, body = CREATE[scope]
    created = await client.post(url, json=body)
    assert created.status_code == 201, created.text
    res = created.json()
    assert res["folder_id"] is None

    folder = (await client.post("/api/folders", json={"scope": scope, "name": "Grupa"})).json()
    other = (await client.post("/api/folders", json={"scope": "agents", "name": "Inny"})).json()

    moved = await client.patch(f"{ITEM[scope]}/{res['id']}/meta", json={"folder_id": folder["id"]})
    assert moved.status_code == 200 and moved.json()["folder_id"] == folder["id"]
    listed = (await client.get(ITEM[scope])).json()["items"]
    assert listed[0]["folder_id"] == folder["id"]

    # drzewo innego rodzaju zasobów nie pasuje
    wrong = await client.patch(f"{ITEM[scope]}/{res['id']}/meta", json={"folder_id": other["id"]})
    assert wrong.status_code == 404

    # usunięcie folderu: zasób wraca do katalogu głównego i nie ginie
    assert (await client.delete(f"/api/folders/{folder['id']}")).status_code == 204
    assert (await client.get(f"{ITEM[scope]}/{res['id']}")).json()["folder_id"] is None

    # przeniesienie z powrotem do katalogu głównego
    again = (await client.post("/api/folders", json={"scope": scope, "name": "Druga"})).json()
    await client.patch(f"{ITEM[scope]}/{res['id']}/meta", json={"folder_id": again["id"]})
    cleared = await client.patch(f"{ITEM[scope]}/{res['id']}/meta", json={"clear_folder": True})
    assert cleared.json()["folder_id"] is None
