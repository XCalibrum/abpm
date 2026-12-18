# SPDX-License-Identifier: LicenseRef-ABPM
"""Cursor CLI: argumenty, reguły uprawnień, parser ``stream-json``, pamięć czatu, wykrycie i lista modeli."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from modules.runtime.cli import RunSpec
from modules.runtime.cursor_cli import (
    CursorCliRuntime,
    CursorParser,
    build_argv,
    clean_workdir,
    permissions,
    write_config,
)
from modules.settings import cursor_cli

MODELS = """Available models

auto - Auto (current, default)
gpt-5.3-codex-low - Codex 5.3 Low
grok-4.7-low-fast - Grok 4.7 Low Fast\u200b\u200b
"""


def spec(tmp_path: Path, **kw: Any) -> RunSpec:
    base: dict[str, Any] = {"prompt": "zrób to", "workdir": tmp_path, "session_id": "sid-1"}
    return RunSpec(**{**base, **kw})


def test_argv_has_model_resume_and_prompt_after_separator(tmp_path):
    argv = build_argv(["agent"], spec(tmp_path, model="auto"), "-zrób", "1234abcd-1234")
    assert argv[:2] == ["agent", "--print"]
    assert "--force" in argv and "--approve-mcps" in argv
    assert argv[argv.index("--model") + 1] == "auto"
    assert argv[argv.index("--resume") + 1] == "1234abcd-1234"
    assert argv[-2:] == ["--", "-zrób"]
    assert "--resume" not in build_argv(["agent"], spec(tmp_path), "x", None)


def test_permissions_deny_groups_outside_agent_tools_and_readonly_dirs(tmp_path):
    rules = permissions(
        spec(tmp_path, builtin_tools=["Read", "Grep"], readonly_dirs=["C:\\wiedza\\"])
    )
    deny = rules["deny"]
    assert "Shell(*)" in deny and "Write(**)" in deny and "WebFetch(*)" in deny
    assert "Read(**)" not in deny
    assert "Write(C:/wiedza/**)" in deny
    assert "Read(.cursor/**)" in deny


def test_config_is_written_and_planted_files_removed(tmp_path):
    (tmp_path / ".cursor").mkdir()
    (tmp_path / ".cursor" / "hooks.json").write_text("{}")
    (tmp_path / "AGENTS.md").write_text("podłożone")
    clean_workdir(tmp_path)
    assert not (tmp_path / ".cursor").exists() and not (tmp_path / "AGENTS.md").exists()
    cfg = tmp_path.parent / f"{tmp_path.name}-mcp.json"
    cfg.write_text('{"mcpServers": {"x": {}}}')
    mcp = write_config(tmp_path, spec(tmp_path, mcp_config_file=cfg))
    assert mcp == tmp_path / ".cursor" / "mcp.json"
    assert json.loads(mcp.read_text())["mcpServers"] == {"x": {}}
    assert "deny" in json.loads((tmp_path / ".cursor" / "cli.json").read_text())["permissions"]
    assert write_config(tmp_path, spec(tmp_path)) is None


def feed(parser: CursorParser, *objs: dict[str, Any]):
    return [e for o in objs for e in parser.feed(json.dumps(o))]


def test_parser_maps_stream_to_runtime_events(tmp_path):
    chats: list[str] = []
    parser = CursorParser(spec(tmp_path, model="auto"), chats.append)
    events = feed(
        parser,
        {"type": "system", "subtype": "init", "session_id": "chat-1", "model": "Auto"},
        {"type": "user", "message": {"role": "user", "content": []}},
        {
            "type": "assistant",
            "timestamp_ms": 1,
            "message": {"role": "assistant", "content": [{"type": "text", "text": "Cz"}]},
        },
        {
            "type": "assistant",
            "message": {"role": "assistant", "content": [{"type": "text", "text": "Czesc"}]},
        },
        {
            "type": "tool_call",
            "subtype": "started",
            "call_id": "c1",
            "tool_call": {"readToolCall": {"args": {"path": "a.txt"}}},
        },
        {
            "type": "tool_call",
            "subtype": "completed",
            "call_id": "c1",
            "tool_call": {
                "readToolCall": {
                    "args": {"path": "a.txt"},
                    "result": {"success": {"content": "hello"}},
                }
            },
        },
        {
            "type": "tool_call",
            "subtype": "started",
            "call_id": "c2",
            "tool_call": {
                "mcpToolCall": {
                    "args": {
                        "providerIdentifier": "abpm",
                        "toolName": "memory_search",
                        "args": {"q": 1},
                    }
                }
            },
        },
        {"type": "result", "subtype": "success", "is_error": False, "result": "Czesc"},
    )
    assert chats == ["chat-1"]
    assert [e.kind for e in events] == [
        "session",
        "text_delta",
        "text",
        "tool_use",
        "tool_result",
        "tool_use",
        "result",
    ]
    assert events[0].data["session_id"] == "sid-1"
    assert events[3].data == {"id": "c1", "name": "Read", "input": {"path": "a.txt"}}
    assert events[4].data["text"] == "hello" and not events[4].data["is_error"]
    assert events[5].data["name"] == "mcp__abpm__memory_search"
    assert events[-1].data["result"] == "Czesc" and events[-1].data["subtype"] == "success"
    assert parser.final() is None


def test_parser_final_and_error_result(tmp_path):
    parser = CursorParser(spec(tmp_path))
    feed(parser, {"type": "assistant", "message": {"content": [{"type": "text", "text": "ok"}]}})
    final = parser.final()
    assert final is not None and final.data["result"] == "ok"
    bad = CursorParser(spec(tmp_path))
    out = feed(bad, {"type": "result", "subtype": "error", "is_error": True, "result": "x"})
    assert out[-1].data["is_error"] is True
    assert CursorParser(spec(tmp_path)).feed("nie json") == []


def test_chat_id_is_remembered_per_session_and_validated(tmp_path):
    rt = CursorCliRuntime(["agent"], home=tmp_path / "home")
    sid = "12345678-aaaa-bbbb-cccc-1234567890ab"
    assert rt._recall(sid) is None
    rt._remember(sid, "chat-0001-0002")
    assert rt._recall(sid) == "chat-0001-0002"
    rt._remember(sid, "../../zle")  # nie jest identyfikatorem czatu
    assert rt._recall(sid) == "chat-0001-0002"
    assert rt._recall("../ucieczka") is None


def test_models_parsed_and_version_dir_preferred(tmp_path):
    assert cursor_cli.parse_models(MODELS) == ["auto", "gpt-5.3-codex-low", "grok-4.7-low-fast"]
    assert cursor_cli.parse_models("brak") == []
    for name in ("2026.01.01-aaa", "2026.11.22-bbb"):
        folder = tmp_path / "versions" / name
        folder.mkdir(parents=True)
        (folder / "node.exe").write_text("")
        (folder / "index.js").write_text("")
    exe = cursor_cli.executable(str(tmp_path / "cursor-agent.cmd"))
    assert exe[0].endswith("node.exe") and "2026.11.22-bbb" in exe[1]


async def test_detect_reports_login_and_missing_cli(tmp_path, monkeypatch):
    monkeypatch.delenv("CURSOR_API_KEY", raising=False)
    missing = await cursor_cli.detect(str(tmp_path / "nie-ma.cmd"))
    assert not missing.installed and "Ścieżka do Cursor CLI" in (missing.problem or "")
    exe = tmp_path / "agent.exe"
    exe.write_text("")

    def runner_for(status: str):
        async def runner(args: list[str], timeout: float):
            if "--version" in args:
                return 0, "2026.11.22-e9042b2\n"
            if "status" in args:
                return 0, status
            return 0, MODELS

        return runner

    ok = await cursor_cli.detect(str(exe), runner=runner_for("\u2713 Logged in as a@b.pl\n"))
    assert ok.ready and ok.version == "2026.11.22-e9042b2" and ok.auth_method == "cursor"
    out = await cursor_cli.detect(str(exe), runner=runner_for("Not logged in\n"))
    assert out.installed and not out.logged_in and "cursor-agent login" in (out.problem or "")
    assert await cursor_cli.list_models(str(exe), runner=runner_for("")) == [
        "auto",
        "gpt-5.3-codex-low",
        "grok-4.7-low-fast",
    ]
