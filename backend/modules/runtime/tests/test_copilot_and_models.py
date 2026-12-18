# SPDX-License-Identifier: LicenseRef-ABPM
"""Copilot CLI: argumenty, parser JSONL; katalog modeli: Claude, Copilot, API OpenAI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx

from modules.runtime import catalog
from modules.runtime.catalog import ModelCatalog, page
from modules.runtime.cli import RunSpec
from modules.runtime.cli import build_argv as claude_argv
from modules.runtime.copilot_cli import CopilotParser, build_argv


def spec(tmp_path: Path, **kw: Any) -> RunSpec:
    base: dict[str, Any] = {"prompt": "zrób to", "workdir": tmp_path, "session_id": "sid-1"}
    return RunSpec(**{**base, **kw})


def test_argv_denies_tool_groups_the_agent_does_not_have(tmp_path):
    argv = build_argv(
        ["copilot"], spec(tmp_path, model="gpt-6.1-sol", builtin_tools=["Read", "Grep"]), "zrób to"
    )
    assert argv[:2] == ["copilot", "--prompt=zrób to"]
    assert "--disallow-temp-dir" in argv
    assert "--allow-all-tools" in argv and "--session-id=sid-1" in argv
    assert argv[argv.index("--model") + 1] == "gpt-6.1-sol"
    assert "--deny-tool=shell" in argv and "--deny-tool=write" in argv and "--deny-tool=url" in argv
    assert "--deny-tool=read" not in argv
    assert "--allow-all-paths" not in argv and "--dangerously" not in " ".join(argv)


def test_argv_passes_effort(tmp_path):
    argv = build_argv(["copilot"], spec(tmp_path, effort="high"), "x")
    assert argv[argv.index("--reasoning-effort") + 1] == "high"
    assert "--reasoning-effort" not in build_argv(["copilot"], spec(tmp_path), "x")


def test_claude_argv_passes_effort(tmp_path):
    argv = claude_argv(["claude"], spec(tmp_path, effort="xhigh"))
    assert argv[argv.index("--effort") + 1] == "xhigh"
    assert "--effort" not in claude_argv(["claude"], spec(tmp_path))


def test_argv_passes_mcp_config_as_file(tmp_path):
    cfg = tmp_path / "mcp.json"
    argv = build_argv(["copilot"], spec(tmp_path, mcp_config_file=cfg), "x")
    assert argv[argv.index("--additional-mcp-config") + 1] == f"@{cfg}"


def lines(*objs: dict[str, Any]) -> list[str]:
    return [json.dumps(o) for o in objs]


def test_parser_maps_jsonl_to_runtime_events(tmp_path):
    parser = CopilotParser(spec(tmp_path, model="gpt-6.1-sol"))
    events = []
    for line in lines(
        {"type": "assistant.message_delta", "data": {"deltaContent": "Cz"}},
        {
            "type": "tool.execution_start",
            "data": {
                "toolCallId": "t1",
                "toolName": "x",
                "mcpServerName": "abpm",
                "mcpToolName": "echo",
                "arguments": {"a": 1},
            },
        },
        {
            "type": "tool.execution_complete",
            "data": {"toolCallId": "t1", "success": True, "result": {"content": "ok"}},
        },
        {
            "type": "tool.execution_complete",
            "data": {"toolCallId": "t2", "success": False, "error": {"message": "zły"}},
        },
        {"type": "assistant.message", "data": {"content": "Gotowe."}},
        {"type": "result", "exitCode": 0, "usage": {"premiumRequests": 1}},
    ):
        events += parser.feed(line)
    assert parser.feed("nie json") == [] and parser.feed("") == []
    kinds = [e.kind for e in events]
    assert kinds == [
        "session",
        "text_delta",
        "tool_use",
        "tool_result",
        "tool_result",
        "text",
        "result",
    ]
    assert events[0].data["model"] == "gpt-6.1-sol"
    assert events[2].data == {"id": "t1", "name": "mcp__abpm__echo", "input": {"a": 1}}
    assert events[3].data["text"] == "ok" and not events[3].data["is_error"]
    assert events[4].data["is_error"] and events[4].data["text"] == "zły"
    assert events[-1].data["result"] == "Gotowe." and not events[-1].data["is_error"]
    assert parser.final() is None


def test_parser_synthesizes_result_when_cli_sent_none(tmp_path):
    parser = CopilotParser(spec(tmp_path))
    parser.feed(json.dumps({"type": "assistant.message", "data": {"content": "Odpowiedź"}}))
    final = parser.final()
    assert final is not None and final.data["result"] == "Odpowiedź"
    assert CopilotParser(spec(tmp_path)).final() is None


def test_page_filters_and_slices():
    items = [{"id": f"gpt-{i}", "label": "", "detail": ""} for i in range(5)] + [
        {"id": "claude-x", "label": "", "detail": ""}
    ]
    assert page(items, "claude", 10, 0)["total"] == 1
    out = page(items, "", 2, 4)
    assert out["total"] == 6 and [i["id"] for i in out["items"]] == ["gpt-4", "claude-x"]


class Services:
    async def credential_headers(self, cred_id: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {cred_id}"}


class FakeSession:
    pass


async def models_for(monkeypatch, values: dict[str, Any], handler, runtime="openai-compatible"):
    async def get_value(_s, key):
        return values[key]

    monkeypatch.setattr(catalog.settings, "get_value", get_value)
    cat = ModelCatalog(Services(), transport=httpx.MockTransport(handler))  # type: ignore[arg-type]
    return cat, await cat.models(FakeSession(), runtime)  # type: ignore[arg-type]


OPENAI = {
    "runtime.openai_base_url": "https://api.test/v1/",
    "runtime.openai_credential_id": "c1",
}


async def test_openai_models_are_loaded_with_the_credential(monkeypatch):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200, json={"data": [{"id": "gpt-b"}, {"id": "gpt-a"}, {"id": "gpt-a"}]}
        )

    cat, result = await models_for(monkeypatch, OPENAI, handler)
    assert [m["id"] for m in result.items] == ["gpt-a", "gpt-b"] and result.problem is None
    assert str(seen[0].url) == "https://api.test/v1/models"
    assert seen[0].headers["authorization"] == "Bearer c1"
    await cat.models(FakeSession(), "openai-compatible")  # type: ignore[arg-type]
    assert len(seen) == 1  # druga lista z pamięci podręcznej


async def test_openai_problems_are_human_and_not_cached(monkeypatch):
    _, bad_key = await models_for(monkeypatch, OPENAI, lambda r: httpx.Response(401))
    assert bad_key.items == [] and "klucz" in (bad_key.problem or "")
    _, no_list = await models_for(monkeypatch, OPENAI, lambda r: httpx.Response(404))
    assert "ręcznie" in (no_list.problem or "")
    _, offline = await models_for(
        monkeypatch, OPENAI, lambda r: (_ for _ in ()).throw(httpx.ConnectError("x"))
    )
    assert "adres API" in (offline.problem or "")
    _, unset = await models_for(
        monkeypatch, {**OPENAI, "runtime.openai_base_url": ""}, lambda r: httpx.Response(200)
    )
    assert "adres API" in (unset.problem or "")


async def test_claude_models_are_aliases(monkeypatch):
    _, result = await models_for(
        monkeypatch, {}, lambda r: httpx.Response(500), runtime="claude-cli"
    )
    assert [m["id"] for m in result.items] == ["sonnet", "opus", "haiku"]


async def test_ollama_models_without_tools_are_blocked(monkeypatch):
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        if request.url.path == "/api/tags":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {"name": "qwen", "capabilities": ["completion", "tools"]},
                        {"name": "gemma", "capabilities": ["completion", "vision"]},
                        {"name": "emb", "capabilities": ["embedding", "tools"]},
                    ]
                },
            )
        return httpx.Response(
            200, json={"data": [{"id": "qwen"}, {"id": "gemma"}, {"id": "emb"}, {"id": "nowy"}]}
        )

    values = {**OPENAI, "runtime.openai_base_url": "http://localhost:11434/v1"}
    _, result = await models_for(monkeypatch, values, handler)
    by_id = {m["id"]: m for m in result.items}
    assert "blocked" not in by_id["qwen"] and "blocked" not in by_id["nowy"]
    assert "narzędzi" in by_id["gemma"]["blocked"]
    assert "czatu" in by_id["emb"]["blocked"]
    assert "http://localhost:11434/api/tags" in seen


async def test_other_providers_are_never_blocked(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/api/tags"):
            return httpx.Response(404)
        return httpx.Response(200, json={"data": [{"id": "gpt-a"}]})

    _, result = await models_for(monkeypatch, OPENAI, handler)  # adres bez /v1 na końcu? ma /v1/
    assert [m.get("blocked") for m in result.items] == [None]
    values = {**OPENAI, "runtime.openai_base_url": "http://localhost:11434/v1"}
    _, broken = await models_for(monkeypatch, values, handler)  # /api/tags = 404 → bez blokad
    assert [m.get("blocked") for m in broken.items] == [None]
