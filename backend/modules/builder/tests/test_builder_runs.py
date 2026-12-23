# SPDX-License-Identifier: LicenseRef-ABPM
"""Budowniczy: stan przebiegu z gałęziami i wznowienie od wybranego kroku."""

# ruff: noqa: F401, F811
from __future__ import annotations

import json

from modules import identity, mcp_gateway
from modules.builder.runs import RUN_TOOLS
from modules.builder.tests.test_builder_resources import _call
from modules.engine.tests.test_engine import agent_reply
from modules.engine.tests.test_parallel import _by_title, _launch, _settle, _task


async def _headers(container) -> dict[str, str]:
    async with container.db.sessionmaker() as s:
        uid = (await identity.resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=list(RUN_TOOLS),
            run_id="run-t",
            agent_id="agent-t",
            user_id=uid,
        )
        await s.commit()
    return {"Authorization": f"Bearer {token}"}


async def test_run_is_shown_with_branches_and_resumed_from_a_step(client, container, agent_reply):
    _fake, run_id = await _launch(
        client,
        container,
        agent_reply,
        _by_title,
        _task("lewa"),
        _task("prawa"),
        branch_names=["Analiza", "Ryzyko"],
    )
    headers = await _headers(container)
    error, text = await _call(client, headers, "builder_get_run", run_id=run_id)
    assert not error, text
    run = json.loads(text)
    assert [(b["name"], b["status"]) for b in run["branches"]] == [
        ("Analiza", "succeeded"),
        ("Ryzyko", "succeeded"),
    ]
    fork = next(x["step_id"] for x in run["steps"] if x["title"] == "Rozdziel")
    end = run["steps"][-1]["step_id"]
    error, text = await _call(
        client, headers, "builder_resume_run", run_id=run_id, from_step=fork, stop_at=end
    )
    assert not error, text
    again = json.loads(text)
    await _settle(container)
    assert again["id"] == run_id and again["status"] != "succeeded"
