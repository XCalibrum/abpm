# SPDX-License-Identifier: LicenseRef-ABPM
"""Krok „Publikuj wynik”, dane strukturalne agenta (``abpm-data``) i surowe odpowiedzi narzędzi (E1 do E4)."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from modules.engine.tests.shop import import_shop, order
from modules.engine.tests.test_engine import Scripted, _edge, _end, _process
from modules.runtime import RunOutcome, RunSpec, RuntimeEvent

FORM = {
    "sections": [
        {
            "title": "Credit check",
            "fields": [
                {
                    "label": "Status oceny",
                    "type": "status",
                    "source": "step",
                    "step": "kredyt",
                    "part": "data",
                    "path": "request_status",
                    "options": [
                        {"key": "20", "label": "Zaakceptowane", "tone": "success"},
                        {"key": "90", "label": "Odrzucone", "tone": "danger"},
                    ],
                },
                {
                    "label": "Limit",
                    "type": "amount",
                    "unit": "PLN",
                    "source": "step",
                    "step": "kredyt",
                    "part": "tool_response",
                    "operation": "credit_check",
                    "path": "detail.0.limit",
                },
                {
                    "label": "Firma",
                    "type": "text",
                    "source": "input",
                    "path": "customer.company.companyName",
                },
                {
                    "label": "Nagłówek",
                    "type": "data",
                    "source": "step",
                    "step": "kredyt",
                    "part": "tool_response",
                    "operation": "credit_check",
                    "path": "header.0",
                },
                {
                    "label": "Odpowiedź",
                    "type": "json",
                    "source": "step",
                    "step": "kredyt",
                    "part": "tool_response",
                    "operation": "credit_check",
                },
                {
                    "label": "Pozycje",
                    "type": "table",
                    "source": "input",
                    "path": "customer.orderCase.caseItem",
                    "select": "none",
                    "columns": [{"label": "Akcja", "key": "action"}],
                },
            ],
        }
    ]
}


class CreditAgent(Scripted):
    """Agent oceny kredytowej: wywołuje narzędzie MOCK i odpowiada tekstem oraz blokiem ``abpm-data``."""

    def __init__(self, container: Any, service_id: str, payload: dict[str, Any]) -> None:
        super().__init__(lambda prompt: "")
        self.container, self.service_id, self.payload = container, service_id, payload

    async def run(self, spec: RunSpec, on_event, cancel) -> RunOutcome:  # type: ignore[no-untyped-def]
        if spec.prompt.startswith("Napisz po polsku jedno krótkie zdanie"):
            return RunOutcome("succeeded", 0, result={"result": "Streszczenie"})
        request = {"companyNumber": self.payload["customer"]["company"]["companyNumber"]}
        result = await self.container.services.call(
            self.service_id, "credit_check", {"body": request}, actor_type="agent", actor_id="t"
        )
        await on_event(RuntimeEvent("session", {"session_id": spec.session_id}))
        await on_event(
            RuntimeEvent(
                "tool_use",
                {"id": "t1", "name": "kredyty__credit_check", "input": {"body": request}},
            )
        )
        text = json.dumps(
            {
                "status": result["status"],
                "mock": True,
                "mock_example": result["mock_example"],
                "data": result["body"],
            }
        )
        await on_event(
            RuntimeEvent("tool_result", {"tool_use_id": "t1", "is_error": False, "text": text})
        )
        body = result["body"]
        data = {
            "request_status": body["requestStatus"],
            "credit_request_no": body["requestNo"],
        }
        answer = (
            f"STATUS: {body['requestStatus']}\nNumer: {body['requestNo']}\n"
            f"```abpm-data\n{json.dumps(data)}\n```"
        )
        return RunOutcome("succeeded", 0, result={"result": answer})


async def _run_order(client, container):
    made = await import_shop(client)
    service_id = made["services"]["Kredyty"]["id"]
    container.runs.runtime = CreditAgent(container, service_id, order())
    obj = (
        await client.post(
            "/api/objects",
            json={
                "name": "Zam",
                "fields": [{"label": "Numer", "type": "text", "required": True, "unique": True}],
            },
        )
    ).json()["id"]
    await client.post(f"/api/objects/{obj}/publish", json={})
    spec = {
        "name": "Test oceny kredytowej",
        "pools": [
            {"id": "a", "agent_id": made["agents"]["Analityk"]["id"]},
            {"id": "system", "system": True},
        ],
        "steps": [
            {"id": "kredyt", "pool": "a", "kind": "task", "title": "Credit check"},
            {
                "id": "wynik",
                "pool": "system",
                "kind": "publish",
                "title": "Wynik kredytu",
                "form": FORM,
                "object_id": obj,
                "record_key": "numer",
                "result_subject": "input:customer.orderCase.orderNumber",
                "result_status": "const:Zaakceptowane",
                "result_search": [
                    "input:customer.company.companyNumber",
                    "data:kredyt.credit_request_no",
                ],
            },
            _end(),
        ],
        "edges": [_edge(1, "kredyt", "wynik"), _edge(2, "wynik", "end")],
        "start": "kredyt",
        "trigger": {"kind": "event", "event": "test.order.received"},
    }
    await _process(client, spec)
    hook = (
        await client.post(
            "/api/trigger-services",
            json={"name": "Sklep", "kind": "webhook", "event_name": "test.order.received"},
        )
    ).json()
    r = await client.post(
        f"/api/trigger-services/{hook['id']}/test-event",
        json={"payload": order()},
    )
    assert r.status_code == 202, r.text
    await asyncio.sleep(0.3)
    await container.triggers.retry_pending()
    runs = (await client.get("/api/process-runs")).json()["items"]
    assert len(runs) == 1
    await container.engine.wait(runs[0]["id"])
    return runs[0]["id"]


async def test_publish_step_records_result_with_structured_values_and_subject(client, container):
    run_id = await _run_order(client, container)
    run = (await client.get(f"/api/process-runs/{run_id}")).json()
    assert run["status"] == "succeeded", run
    listing = (await client.get("/api/results")).json()
    assert listing["total"] == 1 and listing["processes"] == ["Test oceny kredytowej"]
    assert listing["statuses"] == ["Zaakceptowane"]
    item = listing["items"][0]
    assert item["subject"] == {"object": "Zam", "key": "numer", "value": "ZAM-000001"}
    assert item["read"] is False and item["status"] == "Zaakceptowane"
    full = (await client.get(f"/api/results/{item['id']}")).json()
    values = full["values"]
    assert values["status_oceny"] == "20"
    assert values["limit"] == 100000
    assert values["firma"] == "Przykładowa Firma"
    assert values["naglowek"]["name"] == "Przykładowa Firma"
    assert values["odpowiedz"]["state"] == "SUCCESS"
    assert values["pozycje"]["rows"] == [{"action": "Nowa karta"}]


async def test_results_are_searchable_by_order_company_and_credit_request_no(client, container):
    await _run_order(client, container)
    for query, hits in (
        ("ZAM-000001", 1),
        ("00000001", 1),
        ("12345", 1),
        ("nie-ma", 0),
    ):
        total = (await client.get("/api/results", params={"q": query})).json()["total"]
        assert total == hits, query
    by_subject = (await client.get("/api/results", params={"subject": "zam-000001"})).json()
    assert by_subject["total"] == 1
    assert (await client.get("/api/results", params={"status": "Odrzucone"})).json()["total"] == 0
    assert (await client.get("/api/results", params={"process": "Test oceny kredytowej"})).json()[
        "total"
    ] == 1


async def test_agent_data_block_is_stored_and_hidden_from_step_text(client, container):
    run_id = await _run_order(client, container)
    run = (await client.get(f"/api/process-runs/{run_id}")).json()
    step = next(s for s in run["steps"] if s["step_id"] == "kredyt")
    assert "abpm-data" not in (step["output"] or "") and "STATUS: 20" in step["output"]


async def test_publish_without_form_is_not_ready(client):
    spec = {
        "name": "Bez formularza",
        "pools": [{"id": "system", "system": True}],
        "steps": [{"id": "w", "pool": "system", "kind": "publish", "title": "W"}],
        "edges": [],
        "start": "w",
    }
    pid = (await client.post("/api/processes", json={"name": "Bez formularza"})).json()["id"]
    r = await client.put(f"/api/processes/{pid}", json=spec)
    assert r.status_code == 200 and not r.json()["ready"]
    assert any(i["code"] == "processes.manual_form" for i in r.json()["issues"])


async def test_step_samples_come_from_last_run_then_mock_tools(client, container):
    made = await import_shop(client)
    agent = made["agents"]["Analityk"]["id"]
    spec = {
        "name": "Próbki",
        "pools": [{"id": "a", "agent_id": agent}],
        "steps": [{"id": "kredyt", "pool": "a", "kind": "task", "title": "Credit check"}, _end()],
        "edges": [_edge(1, "kredyt", "end")],
        "start": "kredyt",
    }
    pid = await _process(client, spec)
    r = await client.get(
        "/api/process-runs/step-samples", params={"process_id": pid, "step_id": "kredyt"}
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["from"] == "mock"
    assert {t["operation"] for t in body["tools"]} == {"identity_check", "credit_check"}
    credit = next(t for t in body["tools"] if t["operation"] == "credit_check")
    assert credit["response"]["requestStatus"] == "20"
