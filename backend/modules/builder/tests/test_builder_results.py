# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

from modules import mcp_gateway
from modules.builder.results import RESULTS_TOOL
from modules.builder.tests.test_builder_resources import _call
from modules.human.tests.test_result_folders import _results
from modules.identity import resolve_principal


async def test_agent_renames_folder_and_moves_result(client, container):
    invoice, _ = await _results(client, container)
    async with container.db.sessionmaker() as s:
        uid = (await resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s, tools=[], builtins=[RESULTS_TOOL], run_id="r", agent_id="a", user_id=uid
        )
        await s.commit()
    h = {"Authorization": f"Bearer {token}"}

    for args in (
        {"action": "rename_folder", "process": "Kursy", "label": "Waluty"},
        {"action": "move", "id": invoice, "path": "Archiwum/2026"},
    ):
        err, text = await _call(client, h, RESULTS_TOOL, **args)
        assert not err, text

    data = (await client.get("/api/results")).json()
    assert [(f["name"], f["label"]) for f in data["folders"]] == [("Kursy", "Waluty")]
    assert list(data["folder_counts"].values()) == [1]
