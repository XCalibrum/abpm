# SPDX-License-Identifier: LicenseRef-ABPM
"""Komendy lokalne w eksporcie i paczkach: jadą ze skillem, podgląd pokazuje linię komendy, tylko administrator."""

from __future__ import annotations

import sys

from modules.identity import Principal
from modules.transfer import packages

ECHO = {
    "id": "echo",
    "name": "Echo",
    "description": "Powtarza słowo.",
    "executable": sys.executable,
    "args": ["-c", "print(1)", "{word}"],
    "params": [{"name": "word", "pattern": "[a-z]{1,10}"}],
    "cwd": "",
}


async def _skill_with_command(client) -> dict:
    assert (await client.post("/api/local-commands", json=ECHO)).status_code == 201
    made = await client.post(
        "/api/skills", json={"name": "Komendy", "instructions": "x", "builtin_tools": ["cmd:echo"]}
    )
    assert made.status_code == 201, made.text
    return made.json()


async def test_command_exports_without_enabled_flag_and_imports_by_id(client):
    await _skill_with_command(client)
    exported = await client.get("/api/transfer/command/echo/export")
    assert exported.status_code == 200, exported.text
    file = exported.json()
    assert file["format"] == "abpm.command/1" and "enabled" not in file
    assert file["args"] == ECHO["args"]

    again = await client.post("/api/transfer/command/import", json=file)
    assert again.status_code == 409  # ten sam identyfikator: nic nie nadpisujemy

    other = {**file, "id": "echo_kopia"}
    made = await client.post("/api/transfer/command/import", json=other)
    assert made.status_code == 201, made.text
    assert made.json()["name"] == "echo_kopia"
    listed = (await client.get("/api/local-commands")).json()["items"]
    copy = next(c for c in listed if c["id"] == "echo_kopia")
    assert copy["enabled"] is True


async def test_skill_package_carries_its_command_and_preview_shows_command_line(client):
    skill = await _skill_with_command(client)
    found = await client.post(
        "/api/transfer/resolve", json={"items": [{"kind": "skill", "id": skill["id"]}]}
    )
    assert found.status_code == 200, found.text
    assert [(i["kind"], i["name"]) for i in found.json()["items"]] == [
        ("command", "echo"),
        ("skill", "Komendy"),
    ]
    pid = (
        await client.post(
            "/api/transfer/packages",
            json={"name": "Z komendą", "items": [{"kind": "skill", "id": skill["id"]}]},
        )
    ).json()["id"]
    package = (await client.get(f"/api/transfer/packages/{pid}/download")).json()
    assert package["min_version"] == packages.KIND_SINCE["command"]

    # „druga instalacja”: bez skilla i bez komendy
    assert (await client.delete(f"/api/skills/{skill['id']}")).status_code in (200, 204)
    assert (await client.delete("/api/local-commands/echo")).status_code == 204
    preview = (await client.post("/api/transfer/packages/inspect", json=package)).json()
    command = next(i for i in preview["items"] if i["kind"] == "command")
    assert command["status"] == "new" and command["command"].startswith(sys.executable)
    assert "{word}" in command["command"] and preview["missing"] == []

    done = await client.post("/api/transfer/packages/import", json=package)
    assert [(r["kind"], r["status"]) for r in done.json()["results"]] == [
        ("command", "created"),
        ("skill", "created"),
    ]
    again = await client.post("/api/transfer/packages/import", json=package)
    assert {r["status"] for r in again.json()["results"]} == {"skipped"}


async def test_preview_reports_missing_command_of_a_skill(client):
    skill = await _skill_with_command(client)
    file = (await client.get(f"/api/transfer/skill/{skill['id']}/export")).json()
    package = {
        "format": "abpm.package/1",
        "name": "Sam skill",
        "items": [{"kind": "skill", "name": "Inny skill", "file": {**file, "name": "Inny skill"}}],
    }
    assert (await client.delete("/api/local-commands/echo")).status_code == 204
    preview = (await client.post("/api/transfer/packages/inspect", json=package)).json()
    assert preview["missing"] == [{"kind": "command", "name": "echo"}]


async def test_command_needs_command_manage(client, container):
    file = {"format": "abpm.command/1", "refs": [], **ECHO}
    editor = Principal("e", "e", "e", permissions=frozenset({"skill.manage", "credential.manage"}))
    async with container.db.sessionmaker() as s:
        results = await packages.import_package(
            s,
            editor,
            {
                "format": "abpm.package/1",
                "items": [{"kind": "command", "name": "echo", "file": file}],
            },
        )
        await s.commit()
    assert results[0]["status"] == "failed"
    assert (await client.get("/api/local-commands")).json()["items"] == []
