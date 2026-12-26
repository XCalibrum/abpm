# SPDX-License-Identifier: LicenseRef-ABPM
"""Budowniczy: sprawy asystenta napraw w rozmowie (lista, szczegóły, decyzja człowieka)."""

from __future__ import annotations

import asyncio
import json

import pytest
from sqlalchemy import update

from modules import builder, identity, mcp_gateway, processes
from modules.agents import ResolvedAgentSpec
from modules.builder.repair import REPAIR_TOOLS
from modules.builder.tests.test_builder_resources import _call
from modules.repair.tests.test_step_repair import _failed_run, _setup


@pytest.fixture(autouse=True)
def _repair_on(container):
    container.repair.enabled_override = None  # asystent napraw działa według ustawienia


async def _repair_headers(container, client, role: str | None = None) -> dict[str, str]:
    await client.get("/api/agents")
    async with container.db.sessionmaker() as s:
        if role:
            user = identity.User(username=f"u-{role}", display_name=role)
            s.add(user)
            await s.flush()
            s.add(identity.UserRole(user_id=user.id, role=role))
            uid = user.id
        else:
            uid = (await identity.resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=list(REPAIR_TOOLS),
            run_id="run-r",
            agent_id="agent-r",
            user_id=uid,
        )
        await s.commit()
    return {"Authorization": f"Bearer {token}"}


def test_processes_scope_has_repair_tools():
    got = set(builder.tools_for(ResolvedAgentSpec(name="Bud", builder=["processes"])))
    assert set(REPAIR_TOOLS) <= got


async def test_agent_lists_shows_and_resolves_repair_case_for_the_user(
    client, container, agent_reply
):
    oid, hook = await _setup(client)
    agent_reply(
        lambda p: json.dumps(
            {
                "summary": "Brakuje nazwy.",
                "fixes": [
                    {"path": "o.nazwa", "value": "Acme", "confidence": 90, "reason": "z notatki"}
                ],
                "needs": [],
            }
        )
    )
    run_id = await _failed_run(client, container, hook, {"o": {"id": "7"}})
    h = await _repair_headers(container, client)
    err, text = await _call(client, h, "builder_list_repair_cases")
    assert not err, text
    [case] = json.loads(text)["items"]
    assert case["kind"] == "step" and case["confidence"] == 60 and case["link"] == "/tasks"
    err, text = await _call(client, h, "builder_get_repair_case", case_id=case["id"])
    assert not err and json.loads(text)["proposal"]["fixes"][0]["path"] == "o.nazwa"
    err, text = await _call(
        client,
        h,
        "builder_resolve_repair_case",
        case_id=case["id"],
        task="resume",
        decision="maybe",
    )
    assert err  # zła decyzja
    err, text = await _call(
        client,
        h,
        "builder_resolve_repair_case",
        case_id=case["id"],
        task="resume",
        decision="approve",
        values={"o_nazwa": "Acme"},
    )
    assert not err, text
    assert json.loads(text)["case"]["status"] == "resolved"
    await asyncio.sleep(0.3)
    await container.engine.wait(run_id)
    assert (await client.get(f"/api/process-runs/{run_id}")).json()["status"] == "succeeded"
    rows = (await client.get(f"/api/objects/{oid}/records")).json()["items"]
    assert rows[0]["data"]["nazwa"] == "Acme"
    err, text = await _call(client, h, "builder_list_repair_cases")
    assert json.loads(text)["items"] == []  # rozstrzygnięte nie wracają na listę oczekujących


async def test_executor_cannot_decide_about_process_change(client, container, agent_reply):
    _oid, hook = await _setup(client)
    agent_reply(lambda p: "{}")
    await _failed_run(client, container, hook, {"o": {"id": "7"}})
    async with container.db.sessionmaker() as s:  # sprawę widzi ten, kto widzi proces
        await s.execute(update(processes.Process).values(visibility="public"))
        await s.commit()
    h = await _repair_headers(container, client, role="executor")
    err, text = await _call(client, h, "builder_list_repair_cases")
    assert not err
    [case] = json.loads(text)["items"]
    err, text = await _call(
        client,
        h,
        "builder_resolve_repair_case",
        case_id=case["id"],
        task="process",
        decision="approve",
        mode="apply",
    )
    assert err and "uprawnienia" in text


async def test_repair_case_of_foreign_private_process_is_not_listed(client, container, agent_reply):
    _oid, hook = await _setup(client)
    agent_reply(lambda p: "{}")
    await _failed_run(client, container, hook, {"o": {"id": "7"}})
    async with container.db.sessionmaker() as s:
        await s.execute(update(processes.Process).values(visibility="private"))
        await s.commit()
    h = await _repair_headers(container, client, role="executor")
    err, text = await _call(client, h, "builder_list_repair_cases")
    assert not err and json.loads(text)["items"] == []
