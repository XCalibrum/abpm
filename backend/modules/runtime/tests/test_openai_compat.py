# SPDX-License-Identifier: LicenseRef-ABPM
"""Wykonawca openai-compatible na atrapie serwera: strumień, pętla narzędzi, historia, błędy."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx

from modules.runtime.cli import RunSpec
from modules.runtime.openai_compat import OpenAiRuntime
from modules.runtime.stream import RuntimeEvent


def sse(*chunks: dict[str, Any]) -> httpx.Response:
    body = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
    return httpx.Response(200, content=body, headers={"content-type": "text/event-stream"})


def text_chunks(text: str) -> httpx.Response:
    return sse(
        {"choices": [{"delta": {"content": text[:3]}}]},
        {"choices": [{"delta": {"content": text[3:]}}]},
        {"choices": [], "usage": {"prompt_tokens": 7, "completion_tokens": 3}},
    )


def tool_call_chunks() -> httpx.Response:
    return sse(
        {
            "choices": [
                {
                    "delta": {
                        "tool_calls": [
                            {
                                "index": 0,
                                "id": "c1",
                                "function": {"name": "echo", "arguments": '{"te'},
                            }
                        ]
                    }
                }
            ]
        },
        {
            "choices": [
                {"delta": {"tool_calls": [{"index": 0, "function": {"arguments": 'xt":"hej"}'}}]}}
            ]
        },
    )


def mcp_response(request: httpx.Request) -> httpx.Response:
    msg = json.loads(request.content)
    method = msg["method"]
    if method == "initialize":
        result: dict[str, Any] = {"protocolVersion": "2025-06-18"}
    elif method == "tools/list":
        result = {
            "tools": [
                {"name": "echo", "description": "Echo", "inputSchema": {"type": "object"}},
                {"name": "secret", "description": "Zabronione", "inputSchema": {"type": "object"}},
            ]
        }
    else:
        text = f"echo:{msg['params']['arguments']['text']}"
        result = {"content": [{"type": "text", "text": text}], "isError": False}
    return httpx.Response(200, json={"jsonrpc": "2.0", "id": msg["id"], "result": result})


def make(handler: Any) -> OpenAiRuntime:
    return OpenAiRuntime(
        "https://api.test/v1", {"Authorization": "Bearer k"}, httpx.MockTransport(handler)
    )


def spec_for(tmp_path: Path, **kw: Any) -> RunSpec:
    config = tmp_path / "mcp.json"
    config.write_text(
        json.dumps(
            {
                "mcpServers": {
                    "abpm": {
                        "type": "http",
                        "url": "https://abpm.test/api/mcp",
                        "headers": {"Authorization": "Bearer t"},
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    return RunSpec(
        prompt="cześć",
        workdir=tmp_path / "w",
        session_id="s1",
        system_prompt="Jesteś pomocny.",
        model="gpt-test",
        allowed_tools=["mcp__abpm__echo"],
        mcp_config_file=config,
        state_dir=tmp_path / "state",
        **kw,
    )


async def run(rt: OpenAiRuntime, spec: RunSpec):
    events: list[RuntimeEvent] = []

    async def sink(e: RuntimeEvent) -> None:
        events.append(e)

    outcome = await rt.run(spec, sink, asyncio.Event())
    return outcome, events


async def test_text_answer_streams_and_reports_usage(tmp_path):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return text_chunks("Witaj!")

    outcome, events = await run(make(handler), spec_for(tmp_path))
    assert outcome.status == "succeeded"
    assert outcome.result and outcome.result["result"] == "Witaj!"
    assert outcome.result["usage"] == {"input_tokens": 7, "output_tokens": 3}
    assert [e.data["text"] for e in events if e.kind == "text_delta"] == ["Wit", "aj!"]
    chat = next(r for r in seen if r.url.host == "api.test")
    assert chat.headers["authorization"] == "Bearer k"
    body = json.loads(chat.content)
    assert body["model"] == "gpt-test" and body["messages"][0]["role"] == "system"


async def test_tool_loop_uses_only_allowed_mcp_tools(tmp_path):
    chat_bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "abpm.test":
            return mcp_response(request)
        chat_bodies.append(json.loads(request.content))
        return tool_call_chunks() if len(chat_bodies) == 1 else text_chunks("Gotowe")

    outcome, events = await run(make(handler), spec_for(tmp_path))
    assert outcome.status == "succeeded" and outcome.result["num_turns"] == 2
    assert [t["function"]["name"] for t in chat_bodies[0]["tools"]] == [
        "echo"
    ]  # „secret” odfiltrowane
    kinds = [e.kind for e in events if e.kind in ("tool_use", "tool_result")]
    assert kinds == ["tool_use", "tool_result"]
    tool_msg = chat_bodies[1]["messages"][-1]
    assert tool_msg == {"role": "tool", "tool_call_id": "c1", "content": "echo:hej"}


async def test_resume_replays_saved_history(tmp_path):
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "abpm.test":
            return mcp_response(request)
        bodies.append(json.loads(request.content))
        return text_chunks("ok")

    rt = make(handler)
    await run(rt, spec_for(tmp_path))
    second = spec_for(tmp_path, resume=True)
    second.prompt = "dalej"
    await run(rt, second)
    roles = [m["role"] for m in bodies[1]["messages"]]
    assert roles == ["system", "user", "assistant", "user"]


async def test_api_error_is_human_and_has_no_secret(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "bad key"}})

    outcome, events = await run(make(handler), spec_for(tmp_path))
    assert outcome.status == "failed"
    message = outcome.result["result"]
    assert "klucz" in message and "Bearer" not in message
    assert events[-1].kind == "result"


async def test_cancel_stops_run(tmp_path):
    async def slow(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(30)
        return text_chunks("nigdy")

    cancel = asyncio.Event()
    rt = make(slow)

    async def sink(_: RuntimeEvent) -> None:
        return None

    task = asyncio.ensure_future(rt.run(spec_for(tmp_path), sink, cancel))
    await asyncio.sleep(0.1)
    cancel.set()
    assert (await asyncio.wait_for(task, 5)).status == "cancelled"


async def test_unreachable_tool_server_is_reported_in_run(tmp_path):
    """Zły ABPM_INTERNAL_API_URL nie może po cichu odebrać agentowi narzędzi usług."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "abpm.test":
            raise httpx.ConnectError("odmowa połączenia")
        return text_chunks("Bez narzędzi")

    outcome, events = await run(make(handler), spec_for(tmp_path))
    assert outcome.status == "succeeded"
    notes = [e.data["text"] for e in events if e.kind == "thinking"]
    assert len(notes) == 1 and "„abpm”" in notes[0] and "ABPM_INTERNAL_API_URL" in notes[0]


async def test_context_size_uses_native_ollama_api_with_tools(tmp_path):
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "abpm.test":
            return mcp_response(request)
        assert request.url.path == "/api/chat"
        bodies.append(json.loads(request.content))
        if len(bodies) == 1:
            call = {"function": {"name": "echo", "arguments": {"text": "hej"}}}
            chunks = [{"message": {"content": "", "tool_calls": [call]}, "done": True}]
        else:
            chunks = [
                {"message": {"content": "Gotowe"}, "done": False},
                {"message": {"content": ""}, "done": True, "prompt_eval_count": 9, "eval_count": 2},
            ]
        return httpx.Response(200, content="".join(json.dumps(c) + chr(10) for c in chunks))

    outcome, _ = await run(make(handler), spec_for(tmp_path, context_size=32768, effort="max"))
    assert outcome.status == "succeeded"
    assert outcome.result is not None and outcome.result["result"] == "Gotowe"
    assert outcome.result["usage"] == {"input_tokens": 9, "output_tokens": 2}
    assert bodies[0]["options"] == {"num_ctx": 32768} and bodies[0]["think"] == "max"
    assistant, tool = bodies[1]["messages"][-2:]
    assert assistant["tool_calls"][0]["function"]["arguments"] == {"text": "hej"}
    assert assistant["content"] == "" and tool["content"] == "echo:hej"


async def test_effort_none_turns_thinking_off_in_ollama(tmp_path):
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "abpm.test":
            return mcp_response(request)
        bodies.append(json.loads(request.content))
        chunk = {"message": {"content": "ok"}, "done": True}
        return httpx.Response(200, content=json.dumps(chunk) + chr(10))

    outcome, _ = await run(make(handler), spec_for(tmp_path, context_size=8192, effort="none"))
    assert outcome.status == "succeeded"
    assert bodies[0]["think"] is False


async def test_effort_goes_as_reasoning_effort(tmp_path):
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "abpm.test":
            return mcp_response(request)
        bodies.append(json.loads(request.content))
        return text_chunks("Dzień dobry")

    await run(make(handler), spec_for(tmp_path, effort="low"))
    assert bodies[0]["reasoning_effort"] == "low" and "options" not in bodies[0]
