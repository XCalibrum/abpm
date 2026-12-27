# SPDX-License-Identifier: LicenseRef-ABPM
"""Duże procesy: nic nie ginie po cichu. Całość zostaje zapisana, a ponad twardy limit jest czytelny błąd."""

from __future__ import annotations

import itertools
import json
from typing import Any

import httpx
import pytest
from sqlalchemy import select

from app.core.errors import DomainError
from app.core.outbound import HttpFactory
from modules import mcp_gateway
from modules.engine import protocol, structured
from modules.engine.models import ProcessRun
from modules.engine.service import Engine, _typed
from modules.engine.tests.test_engine import (
    Scripted,
    _agent,
    _complete,
    _edge,
    _end,
    _process,
    _run,
    _start,
    _task,
)
from modules.engine.tests.test_service_call import _service, _spec
from modules.forms import FormField, validate_values
from modules.forms.spec import Form
from modules.mcp_gateway import server
from modules.runtime import AgentRun, RunOutcome, RunSpec, RuntimeEvent
from modules.services.client import MAX_TEXT_CHARS, parse_body

END = "KONIEC-DANYCH"


def _linear(agent: str, *steps: dict[str, Any], **extra: Any) -> dict[str, Any]:
    ids = [s["id"] for s in steps] + ["end"]
    return {
        "name": "Duży proces",
        "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
        "steps": [*steps, _end()],
        "edges": [_edge(i, a, b) for i, (a, b) in enumerate(itertools.pairwise(ids), 1)],
        "start": ids[0],
        **extra,
    }


def _publish(*fields: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": "pub",
        "pool": "system",
        "kind": "publish",
        "title": "Publikacja",
        "form": {"sections": [{"fields": list(fields)}]},
    }


async def _state(container: Any, run_id: str) -> dict[str, Any]:
    async with container.db.sessionmaker() as s:
        run = await s.get(ProcessRun, run_id)
        assert run is not None
        return dict(run.state)


def _big_body(chars: int) -> dict[str, Any]:
    items = [{"n": i, "name": "x" * 100} for i in range(chars // 120)]
    return {"items": items, "last": END}


async def _http_service(client: Any, container: Any, body: Any) -> str:
    sid = await _service(client, [{"name": "ok", "body": {}}])
    svc = (await client.get(f"/api/services/{sid}")).json()
    r = await client.patch(
        f"/api/services/{sid}", json={"settings": {**svc["settings"], "mock": False}}
    )
    assert r.status_code == 200, r.text
    container.services.http = HttpFactory(
        transport=httpx.MockTransport(lambda _req: httpx.Response(200, json=body))
    )
    return sid


async def _run_service(client: Any, container: Any, body: Any) -> tuple[str, dict[str, Any]]:
    sid = await _http_service(client, container, body)
    agent = await _agent(client, "Agent")
    spec = _spec(agent, sid, {"city": "const:Lublin", "body.AmountCreditLimit": "const:1"})
    spec["steps"] = [s for s in spec["steps"] if s["id"] != "dane"]
    spec["edges"] = [e for e in spec["edges"] if e["source"] != "dane"]
    spec["start"] = "kredyt"
    pid = await _process(client, spec)
    run_id = await _start(client, container, pid)
    return run_id, await _run(client, run_id)


async def test_large_service_response_is_stored_whole_once(client, container):
    run_id, run = await _run_service(client, container, _big_body(300_000))
    assert run["status"] == "succeeded", run
    step = next(s for s in run["steps"] if s["step_id"] == "kredyt")
    assert len(step["output"]) > 150_000 and END in step["output"]
    st = await _state(container, run_id)
    assert st["tools"]["kredyt"][0]["response"]["last"] == END
    assert "kredyt" not in st.get("data", {})  # jedna kopia zamiast dwóch
    assert structured.data_value(st, "kredyt", "last") == END
    assert Engine._resolve("tool:kredyt.credit.last", st) == END


async def test_service_response_over_limit_fails_with_message(client, container, monkeypatch):
    monkeypatch.setattr(structured, "MAX_VALUE_CHARS", 5_000)
    _run_id, run = await _run_service(client, container, _big_body(20_000))
    assert run["status"] == "failed"
    assert "Wywołanie się udało" in run["error"] and "limit to 5000" in run["error"]


async def test_state_over_limit_fails_with_message(client, container, monkeypatch):
    monkeypatch.setattr(structured, "MAX_STATE_CHARS", 5_000)
    _run_id, run = await _run_service(client, container, _big_body(20_000))
    assert run["status"] == "failed" and "Dane zebrane w przebiegu" in run["error"]


def _script(code: str) -> dict[str, Any]:
    return {"id": "s", "pool": "system", "kind": "script", "title": "Skrypt", "script": code}


async def test_large_script_output_is_stored_whole(client, container):
    agent = await _agent(client, "Agent")
    code = f'def main(data):\n    return "a" * 60000 + "{END}"\n'
    pid = await _process(client, _linear(agent, _script(code)))
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "succeeded", run
    assert run["steps"][0]["output"].endswith(END)


async def test_script_output_over_limit_fails(client, container, monkeypatch):
    monkeypatch.setattr(structured, "MAX_VALUE_CHARS", 1_000)
    agent = await _agent(client, "Agent")
    pid = await _process(
        client, _linear(agent, _script('def main(data):\n    return "a" * 2000\n'))
    )
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "failed" and "Wynik skryptu jest za duży" in run["error"]


def test_field_values_and_cells_are_not_clipped(monkeypatch):
    long = "x" * 30_000
    assert _typed(FormField(key="a", label="A", type="textarea"), long) == long
    table = FormField(key="t", label="T", type="table", columns=[{"label": "K", "key": "k"}])
    assert _typed(table, [{"k": long}]) == [{"k": long}]
    assert _typed(FormField(key="j", label="J", type="json"), {"v": long}) == {"v": long}
    monkeypatch.setattr(structured, "MAX_VALUE_CHARS", 1_000)
    with pytest.raises(DomainError) as e:
        _typed(table, [{"k": long}])
    assert "Pole „T”" in e.value.message


def test_object_value_keeps_whole_structure():
    value = Engine._object_value({"type": "textarea"}, {"v": "y" * 30_000})
    assert len(value) > 30_000


def test_form_cells_keep_long_text_and_reject_over_limit():
    form = Form.model_validate(
        {
            "sections": [
                {
                    "fields": [
                        {
                            "key": "t",
                            "label": "T",
                            "type": "table",
                            "columns": [{"label": "K", "key": "k"}],
                        }
                    ]
                }
            ]
        }
    )
    clean, issues = validate_values(form, {"t": [{"k": "z" * 30_000}]})
    assert not issues and len(clean["t"][0]["k"]) == 30_000
    _clean, issues = validate_values(form, {"t": [{"k": "z" * 100_001}]})
    assert "w komórce" in issues[0].message


async def test_locked_long_review_field_can_be_approved_uncut(client, container, agent_reply):
    long = "w" * 30_000 + END
    agent_reply(lambda p: long)
    agent = await _agent(client, "Autor")
    review = {
        "id": "rev",
        "pool": "system",
        "kind": "review",
        "title": "Przegląd",
        "form": {
            "sections": [
                {
                    "fields": [
                        {
                            "label": "Tekst",
                            "type": "textarea",
                            "source": "step",
                            "step": "analiza",
                            "part": "summary",
                            "editable": False,
                        }
                    ]
                }
            ]
        },
    }
    pid = await _process(client, _linear(agent, _task("analiza"), review))
    run_id = await _start(client, container, pid)
    [task] = (await _run(client, run_id))["tasks"]
    await _complete(client, container, task, run_id, decision="approve")
    st = await _state(container, run_id)
    [value] = st["values"]["rev"].values()
    assert value == long


AI_FIELD = {"label": "Wniosek", "type": "textarea", "source": "manual", "ai": True, "prompt": "?"}


async def test_ai_field_sees_more_than_old_limit(client, container, agent_reply):
    long = "linia\n" * 5_000 + END
    fake = agent_reply(lambda p: "OK" if "podaj wartość pola" in p else long)
    agent = await _agent(client, "Analityk")
    pid = await _process(client, _linear(agent, _task("analiza"), _publish(AI_FIELD)))
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "succeeded", run
    [prompt] = [p for p in fake.prompts if "podaj wartość pola" in p]
    assert END in prompt


async def test_ai_field_over_window_fails_publish(client, container, agent_reply, monkeypatch):
    monkeypatch.setattr(structured, "AI_CONTEXT_CHARS", 2_000)
    fake = agent_reply(lambda p: "linia\n" * 1_000)
    agent = await _agent(client, "Analityk")
    pid = await _process(client, _linear(agent, _task("analiza"), _publish(AI_FIELD)))
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "failed" and "za duże dla AI" in run["error"]
    assert not [p for p in fake.prompts if "podaj wartość pola" in p]


async def test_ai_info_over_window_says_it_was_partial(client, container, agent_reply, monkeypatch):
    monkeypatch.setattr(structured, "AI_CONTEXT_CHARS", 2_000)
    fake = agent_reply(lambda p: "Krótko" if "informacyjną" in p else "linia\n" * 1_000)
    agent = await _agent(client, "Analityk")
    info = {"label": "Info", "type": "info", "ai": True, "prompt": "streść"}
    text = {"label": "Status", "type": "status", "source": "const", "value": "ok"}
    pid = await _process(client, _linear(agent, _task("analiza"), _publish(info, text)))
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "succeeded", run
    [prompt] = [p for p in fake.prompts if "informacyjną" in p]
    assert "skrócone: pokazano" in prompt


def test_fair_clip_keeps_short_sections_whole():
    out = structured.fair_clip([("a", "krótki"), ("b", "d" * 10_000)], 1_000)
    assert "krótki" in out and "skrócone: pokazano" in out and len(out) < 1_200


async def _child_and_parent(client: Any, container: Any, param_map: dict[str, str]) -> str:
    agent = await _agent(client, "Agent")
    child = await _process(
        client,
        {
            "name": "Potomny",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("praca"), _end()],
            "edges": [_edge(1, "praca", "end")],
            "start": "praca",
            "inputs": {"sections": [{"fields": [{"key": "temat", "label": "Temat"}]}]},
        },
    )
    sub = {
        "id": "sub",
        "pool": "system",
        "kind": "subprocess",
        "title": "Uruchom",
        "process_id": child,
        "param_map": param_map,
    }
    return await _process(client, _linear(agent, _task("analiza"), sub))


async def test_subprocess_gets_whole_previous_result(client, container, agent_reply):
    long = "r" * 70_000 + END
    agent_reply(lambda p: long if "Twój krok: „Analiza”" in p else "Gotowe")
    pid = await _child_and_parent(client, container, {"temat": "const:x"})
    run_id = await _start(client, container, pid)
    async with container.db.sessionmaker() as s:
        child = await s.scalar(select(ProcessRun).where(ProcessRun.id != run_id))
        assert END in child.input
    await container.engine.wait(child.id)
    await container.engine.wait(run_id)
    assert (await _run(client, run_id))["status"] == "succeeded"


async def test_subprocess_ai_parameters_over_window_fail(
    client, container, agent_reply, monkeypatch
):
    monkeypatch.setattr(structured, "AI_CONTEXT_CHARS", 2_000)
    agent_reply(lambda p: "r" * 5_000)
    pid = await _child_and_parent(client, container, {"temat": "ask:"})
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "failed" and "za duże dla AI" in run["error"]


async def test_start_input_over_limit_is_rejected(client, container, monkeypatch):
    from modules.engine import service

    monkeypatch.setattr(service, "MAX_STORED_INPUT", 100)
    agent = await _agent(client, "Agent")
    pid = await _process(client, _linear(agent, _task("praca")))
    r = await client.post("/api/process-runs", json={"process_id": pid, "input": "a" * 200})
    assert r.status_code == 400 or r.status_code == 422
    assert "Dane wejściowe procesu" in r.json()["error"]["message"]


async def test_run_list_clips_input_and_keeps_state_fields(client, container, agent_reply):
    agent_reply(lambda p: "Gotowe")
    agent = await _agent(client, "Agent")
    pid = await _process(client, _linear(agent, _task("praca")))
    run_id = await _start(client, container, pid, "i" * 20_000)
    [item] = (await client.get("/api/process-runs")).json()["items"]
    assert item["id"] == run_id and len(item["input"]) == 2001 and item["input"].endswith("…")
    assert item["source"]["kind"] == "manual"
    assert item["waiting_lock"] is None and item["waiting_effect"] is False
    assert item["repair"] is None and item["current_title"] == "Koniec"
    assert len((await _run(client, run_id))["input"]) == 20_000


class Calling(Scripted):
    """Agent woła narzędzie usługi przez bramkę, a do zdarzeń trafia to, co naprawdę dostał (obcięte)."""

    def __init__(self, container: Any, service_id: str) -> None:
        super().__init__(lambda prompt: "")
        self.container, self.service_id = container, service_id
        self.seen = ""

    async def run(self, spec: RunSpec, on_event, cancel) -> RunOutcome:  # type: ignore[no-untyped-def]
        if spec.prompt.startswith("Napisz po polsku jedno krótkie zdanie"):
            return RunOutcome("succeeded", 0, result={"result": "Streszczenie"})
        await on_event(RuntimeEvent("session", {"session_id": spec.session_id}))
        args = {"city": "Lublin", "body": {"AmountCreditLimit": 1}}
        async with self.container.db.sessionmaker() as s:
            run = await s.scalar(select(AgentRun).where(AgentRun.session_id == spec.session_id))
            refs = frozenset({mcp_gateway.ToolRef(self.service_id, "credit")})
            grant = mcp_gateway.Grant("g", run.id, run.agent_id, run.owner_id, refs, frozenset())
            ctx = server.Context(s, grant, self.container.services, {})
            [tool] = await mcp_gateway.tools_for(s, list(refs))
            result = await server.call_tool(ctx, tool.name, args)
        self.seen = result["content"][0]["text"]
        await on_event(
            RuntimeEvent("tool_use", {"id": "t1", "name": f"mcp__abpm__{tool.name}", "input": args})
        )
        await on_event(RuntimeEvent("tool_result", {"tool_use_id": "t1", "text": self.seen}))
        return RunOutcome("succeeded", 0, result={"result": "Gotowe"})


async def test_agent_tool_response_over_gateway_limit_is_kept_whole(client, container):
    sid = await _http_service(client, container, _big_body(200_000))
    fake = Calling(container, sid)
    container.runs.runtime = fake
    agent = await _agent(client, "Agent")
    pid = await _process(client, _linear(agent, _task("praca")))
    run_id = await _start(client, container, pid)
    assert (await _run(client, run_id))["status"] == "succeeded"
    assert "obcięto" in fake.seen
    st = await _state(container, run_id)
    [call] = st["tools"]["praca"]
    assert call["status"] == 200 and call["ok"]
    assert Engine._resolve("tool:praca.credit.last", st) == END


def test_reading_an_oversize_tool_response_raises():
    st = {"tools": {"a": [{"operation": "o", "response": {structured.TOO_BIG: 2_000_000}}]}}
    with pytest.raises(DomainError) as e:
        structured.tool_value(st, "a", "o", "items")
    assert "Odpowiedź narzędzia" in e.value.message
    assert structured.tool_value(st, "a", "o", "@status") is None


def test_older_repeats_drop_first_and_last_call_of_each_operation_stays():
    calls = [{"operation": "rare", "response": "r"}] + [
        {"operation": "page", "response": i} for i in range(100)
    ]
    kept = structured._bounded(calls)
    assert len(kept) == structured.MAX_TOOL_CALLS
    assert kept[0]["operation"] == "rare" and kept[-1]["response"] == 99


def test_older_repeats_lose_content_over_total_size(monkeypatch):
    monkeypatch.setattr(structured, "MAX_TOOLS_TOTAL", 250)
    calls = [{"operation": "p", "response": "a" * 100} for _ in range(4)]
    kept = structured._bounded(calls)
    assert [c["response"] for c in kept] == [
        {"skrócone": True},
        {"skrócone": True},
        "a" * 100,
        "a" * 100,
    ]


def test_data_block_over_limit_stays_in_text(monkeypatch):
    monkeypatch.setattr(structured, "MAX_DATA_CHARS", 20)
    text = 'x\n```abpm-data\n{"klucz": "' + "w" * 40 + '"}\n```'
    assert structured.parse_data(text) is None
    assert "klucz" in structured.strip_data(text)


def test_table_over_limit_is_named_instead_of_dropped():
    def block(rows: list[dict[str, int]]) -> str:
        return f"```abpm-table\n{json.dumps(rows)}\n```"

    assert protocol.table_over_limit(block([{"a": 1}])) is None
    assert protocol.table_over_limit("bez tabeli") is None
    assert "501 wierszy" in str(protocol.table_over_limit(block([{"a": 1}] * 501)))
    wide = block([{f"k{i}": i for i in range(21)}])
    assert "21 kolumn" in str(protocol.table_over_limit(wide))


def test_cut_text_response_says_how_much_is_missing():
    whole = parse_body(b"x" * MAX_TEXT_CHARS, "text/plain")
    assert whole == "x" * MAX_TEXT_CHARS
    cut = parse_body(b"x" * (MAX_TEXT_CHARS + 7), "text/csv")
    assert f"pokazano {MAX_TEXT_CHARS} z {MAX_TEXT_CHARS + 7} znaków" in cut
