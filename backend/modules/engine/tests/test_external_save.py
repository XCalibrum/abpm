# SPDX-License-Identifier: LicenseRef-ABPM
"""Krok „Zapisz do obiektu” na obiekcie zewnętrznym: zapis i ślad w obcym systemie, a odmowa kończy ten sam krok."""

from __future__ import annotations

from modules.engine.tests.test_engine import _agent, _complete, _process, _run, _start
from modules.engine.tests.test_engine_objects import _spec
from modules.objects.tests.test_external_objects import _object, shop  # noqa: F401

SAVE = {"record_map": {"code": "field:dane.firma", "name": "field:dane.firma"}}


async def _once(client, container, object_id: str, firm: str) -> dict:
    agent = await _agent(client, f"Agent {firm}")
    spec = {**_spec(agent, object_id, SAVE), "name": f"Zapis {firm}"}
    run_id = await _start(client, container, await _process(client, spec))
    [task] = (await _run(client, run_id))["tasks"]
    await _complete(client, container, task, run_id, values={"firma": firm, "obrot": "1"})
    return await _run(client, run_id)


async def test_step_writes_row_and_refusal_fails_the_same_step(client, container, shop):  # noqa: F811
    allowed = await _object(client, shop, "customers", "Klienci", allow_create=True)
    run = await _once(client, container, allowed["id"], "acme")
    assert run["status"] == "succeeded", run
    assert shop.db.execute("SELECT name FROM customers WHERE code = 'acme'").fetchone() == ("acme",)
    closed = await _object(client, shop, "customers", "Klienci do odczytu")
    run = await _once(client, container, closed["id"], "beta")
    saves = [x for x in run["steps"] if x["step_id"] == "zapis"]
    assert run["status"] == "failed" and [x["status"] for x in saves] == ["failed"]
    assert "nie pozwala" in run["error"]
