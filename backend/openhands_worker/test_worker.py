# SPDX-License-Identifier: LicenseRef-ABPM
"""Testy procesu roboczego OpenHands (tylko w ``.venv-openhands``).

Uruchomienie: ``cd backend && .venv-openhands/Scripts/python -m pytest openhands_worker -p no:cacheprovider``.
Mapowanie sprawdzane na prawdziwych klasach zdarzeń SDK (wykrywa zmianę ich pól przy podbiciu wersji).
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

os.environ.setdefault("OPENHANDS_SUPPRESS_BANNER", "1")

import pytest
import worker
from openhands.sdk import Message, TextContent
from openhands.sdk.event import (
    ActionEvent,
    AgentErrorEvent,
    MessageEvent,
    ObservationEvent,
    UserRejectObservation,
)
from openhands.sdk.event.conversation_error import ConversationErrorEvent
from openhands.sdk.llm import MessageToolCall
from openhands.sdk.mcp import MCPToolObservation
from openhands.tools.terminal import TerminalAction, TerminalObservation

HERE = Path(__file__).parent


class Sink:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []

    def __call__(self, kind: str, data: dict[str, Any]) -> None:
        self.events.append((kind, data))


def _call(name: str, args: dict[str, Any], call_id: str = "c1") -> MessageToolCall:
    return MessageToolCall(id=call_id, name=name, arguments=json.dumps(args), origin="completion")


def test_tool_names_map_to_abpm_mcp_names():
    builtin = worker.TOOL_NAMES | worker.CONTROL_TOOLS
    assert worker.abpm_tool_name("terminal", ["abpm"], builtin) == "terminal"
    assert worker.abpm_tool_name("run_agent", ["abpm"], builtin) == "mcp__abpm__run_agent"
    two = ["abpm", "abpm_fs"]
    assert worker.abpm_tool_name("abpm_fs_read", two, builtin) == "mcp__abpm_fs__read"
    assert worker.abpm_tool_name("abpm_x", two, builtin) == "mcp__abpm__x"


def test_mcp_config_from_abpm_format():
    cfg = worker.sdk_mcp_config(
        {
            "abpm": {"type": "http", "url": "http://h/api/mcp", "headers": {"Authorization": "B"}},
            "fs": {"type": "stdio", "command": "node", "args": ["s.js"], "env": {"K": "v"}},
            "bad": {"type": "http"},
        }
    )
    assert cfg == {
        "abpm": {"url": "http://h/api/mcp", "headers": {"Authorization": "B"}},
        "fs": {"command": "node", "args": ["s.js"], "env": {"K": "v"}},
    }


def test_events_map_to_abpm_shape():
    sink = Sink()
    mapper = worker.EventMapper(sink, ["abpm"])
    action = TerminalAction(command="echo hi")
    mapper.on_event(
        ActionEvent(
            thought=[TextContent(text="sprawdzę")],
            action=action,
            tool_name="terminal",
            tool_call_id="c1",
            tool_call=_call("terminal", {"command": "echo hi"}),
            llm_response_id="r1",
        )
    )
    mapper.on_event(
        ObservationEvent(
            observation=TerminalObservation.from_text("hi", command="echo hi"),
            action_id="a1",
            tool_name="terminal",
            tool_call_id="c1",
        )
    )
    mapper.on_event(
        ActionEvent(
            thought=[],
            action=None,
            tool_name="run_agent",
            tool_call_id="c2",
            tool_call=_call("run_agent", {"agent": "x"}, "c2"),
            llm_response_id="r2",
        )
    )
    mapper.on_event(
        ObservationEvent(
            observation=MCPToolObservation.from_text("ok", tool_name="run_agent"),
            action_id="a2",
            tool_name="run_agent",
            tool_call_id="c2",
        )
    )
    mapper.on_event(AgentErrorEvent(error="zły argument", tool_name="terminal", tool_call_id="c3"))
    mapper.on_event(
        UserRejectObservation(
            rejection_reason="poza katalogiem",
            action_id="a4",
            tool_name="file_editor",
            tool_call_id="c4",
        )
    )
    mapper.on_event(
        MessageEvent(
            source="agent",
            llm_message=Message(role="assistant", content=[TextContent(text="Gotowe")]),
        )
    )
    mapper.on_event(
        MessageEvent(
            source="user", llm_message=Message(role="user", content=[TextContent(text="x")])
        )
    )
    kinds = [k for k, _ in sink.events]
    assert kinds == [
        "thinking",
        "tool_use",
        "tool_result",
        "tool_use",
        "tool_result",
        "tool_result",
        "tool_result",
        "text",
    ]
    assert sink.events[1][1] == {"id": "c1", "name": "terminal", "input": {"command": "echo hi"}}
    assert sink.events[2][1]["is_error"] is False and "hi" in sink.events[2][1]["text"]
    assert sink.events[3][1]["name"] == "mcp__abpm__run_agent"
    assert sink.events[5][1] == {"tool_use_id": "c3", "is_error": True, "text": "zły argument"}
    assert sink.events[6][1]["text"] == "Odrzucone: poza katalogiem"
    assert mapper.last_text == "Gotowe"
    assert mapper.turns == 3


def test_finish_tool_becomes_final_text():
    from openhands.sdk.tool.builtins.finish import FinishAction

    sink = Sink()
    mapper = worker.EventMapper(sink, [])
    mapper.on_event(
        ActionEvent(
            thought=[],
            action=FinishAction(message="Wynik końcowy"),
            tool_name="finish",
            tool_call_id="c9",
            tool_call=_call("finish", {"message": "Wynik końcowy"}, "c9"),
            llm_response_id="r9",
        )
    )
    assert sink.events == [("text", {"text": "Wynik końcowy"})]
    result = worker.result_data(mapper, "s1", error=None, cost=0.0, usage={})
    assert result["result"] == "Wynik końcowy"
    assert result["cost_usd"] is None
    assert result["is_error"] is False


def test_token_stream_emits_text_deltas_only():
    from litellm.types.utils import Delta, ModelResponseStream, StreamingChoices

    sink = Sink()
    mapper = worker.EventMapper(sink, [])
    mapper.on_token(
        ModelResponseStream(choices=[StreamingChoices(delta=Delta(reasoning_content="hm"))])
    )
    mapper.on_token(ModelResponseStream(choices=[StreamingChoices(delta=Delta(content="Ala"))]))
    assert sink.events == [("text_delta", {"text": "Ala"})]


def test_conversation_error_is_human_message():
    sink = Sink()
    mapper = worker.EventMapper(sink, [])
    mapper.on_event(
        ConversationErrorEvent(source="environment", code="MaxIterationsReached", detail="x")
    )
    result = worker.result_data(mapper, "s1", error=mapper.error, cost=None, usage={})
    assert result["is_error"] is True
    assert "limit kroków" in result["result"]


@pytest.mark.parametrize(
    ("name", "fragment"),
    [
        ("AuthenticationError", "klucz API"),
        ("NotFoundError", "Nie znaleziono modelu"),
        ("APIConnectionError", "Brak połączenia"),
        ("KeyError", "OpenHands zakończył się błędem (KeyError)"),
    ],
)
def test_friendly_errors_without_details(name, fragment):
    exc = type(name, (Exception,), {})("sk-secret http://x traceback")
    message = worker.friendly_error(exc)
    assert fragment in message
    assert "sk-secret" not in message


def test_conversation_uuid_is_stable():
    sid = "2b1b9d0e-6c6f-4a43-9d6e-0d3b5a1f2c11"
    assert str(worker.conversation_uuid(sid)) == sid
    assert worker.conversation_uuid("rozmowa-1") == worker.conversation_uuid("rozmowa-1")


def _run_process(
    tmp_path: Path, job: dict[str, Any], prompt: str = "cześć"
) -> list[dict[str, Any]]:
    job_file = tmp_path / "job.json"
    job_file.write_text(json.dumps(job), encoding="utf-8")
    proc = subprocess.run(  # noqa: S603
        [sys.executable, str(HERE / "worker.py"), str(job_file)],
        input=prompt.encode("utf-8"),
        capture_output=True,
        timeout=120,
        check=False,
    )
    lines = proc.stdout.decode("utf-8").splitlines()
    return [
        json.loads(line) for line in lines
    ]  # każda linia stdout to JSON (baner i logi na stderr)


def test_connection_error_gives_result_line(tmp_path):
    events = _run_process(
        tmp_path,
        {
            "model": "brak",
            "base_url": "http://127.0.0.1:9/v1",
            "api_key": "sk-tajne",
            "workdir": str(tmp_path / "ws"),
            "sessions_dir": str(tmp_path / "sessions"),
            "session_id": "s-1",
            "tools": ["terminal"],
            "max_iterations": 2,
            "num_retries": 0,
        },
    )
    assert events[0]["kind"] == "session"
    result = events[-1]
    assert result["kind"] == "result"
    assert result["data"]["is_error"] is True
    assert "sk-tajne" not in json.dumps(events)


def test_unreadable_job_file(tmp_path):
    bad = tmp_path / "job.json"
    bad.write_text("nie json", encoding="utf-8")
    proc = subprocess.run(  # noqa: S603
        [sys.executable, str(HERE / "worker.py"), str(bad)],
        input=b"",
        capture_output=True,
        timeout=60,
        check=False,
    )
    assert proc.returncode == 2
    line = json.loads(proc.stdout.decode("utf-8").strip())
    assert line["data"]["is_error"] is True


def test_emitter_writes_json_lines():
    buf = io.StringIO()
    worker.Emitter(buf)("text", {"text": "zażółć"})
    assert json.loads(buf.getvalue()) == {"kind": "text", "data": {"text": "zażółć"}}


def test_context_size_switches_to_native_ollama_api():
    job = {"model": "qwen", "base_url": "http://host:11434/v1", "reasoning_effort": "low"}
    assert worker.llm_options(job) == {
        "model": "openai/qwen",
        "base_url": "http://host:11434/v1",
        "litellm_extra_body": {"reasoning_effort": "low"},
    }
    assert worker.llm_options({**job, "context_size": 32768}) == {
        "model": "ollama_chat/qwen",
        "base_url": "http://host:11434",
        "litellm_extra_body": {"think": "low"},
    }


def test_bad_request_explains_missing_tool_support():
    detail = '{"error":{"message":"translategemma:27b does not support tools"}}'
    assert "nie obsługuje narzędzi" in worker.friendly_code("LLMBadRequestError", detail)
    other = worker.friendly_code("LLMBadRequestError", '{"error":{"message":"context too long"}}')
    assert "context too long" in other
