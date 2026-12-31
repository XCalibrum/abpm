# SPDX-License-Identifier: LicenseRef-ABPM
"""Budowniczy sprawdza i próbuje kod kroku „Skrypt” przed zapisem."""

from __future__ import annotations

import json

from modules import identity, mcp_gateway
from modules.builder.script_check import SCRIPT_TOOL
from modules.builder.tests.test_builder_resources import _call


async def test_check_script_reports_problems_and_runs_valid_code(client, container):
    await client.get("/api/agents")  # tworzy administratora
    async with container.db.sessionmaker() as s:
        uid = (await identity.resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s, tools=[], builtins=[SCRIPT_TOOL], run_id="run-s", agent_id="agent-s", user_id=uid
        )
        await s.commit()
    h = {"Authorization": f"Bearer {token}"}

    err, text = await _call(
        client, h, SCRIPT_TOOL, script="def main(data):\n    return nope\n", data={}
    )
    assert not err, text
    out = json.loads(text)
    assert out["problems"][0]["line"] == 2 and "result" not in out

    err, text = await _call(
        client, h, SCRIPT_TOOL, script="def main(data):\n    return data\n", data={"a": 1}
    )
    assert not err and json.loads(text) == {"problems": [], "result": {"a": 1}}, text
