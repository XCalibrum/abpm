# SPDX-License-Identifier: LicenseRef-ABPM
"""Parser strumienia na nagranych przebiegach prawdziwego Claude CLI (2.1.330)."""

from __future__ import annotations

import json
from pathlib import Path

from modules.runtime import RunSpec, build_argv, parse, parse_line

FIXTURES = Path(__file__).with_name("fixtures")


def events(name: str):
    out = []
    for line in (FIXTURES / f"{name}.jsonl").read_text(encoding="utf-8").splitlines():
        out += parse_line(line)
    return out


def test_tool_call_stream_gives_session_tool_use_result_text_and_cost():
    evs = events("tool_call")
    kinds = [e.kind for e in evs if e.kind != "text_delta"]
    assert kinds == ["session", "tool_use", "tool_result", "text", "result"]
    session = evs[0].data
    assert session["tools"] == ["Read", "mcp__abpm__demo__get_uuid"]
    assert session["mcp_servers"] == [{"name": "abpm", "status": "connected"}]
    use = next(e for e in evs if e.kind == "tool_use").data
    assert use["name"] == "mcp__abpm__demo__get_uuid" and use["input"] == {}
    res = next(e for e in evs if e.kind == "tool_result").data
    assert res["is_error"] is False and '"uuid"' in res["text"]
    deltas = "".join(e.data["text"] for e in evs if e.kind == "text_delta")
    final = next(e for e in evs if e.kind == "result").data
    assert deltas == final["result"] and final["is_error"] is False
    assert (
        final["cost_usd"] > 0
        and final["num_turns"] >= 1
        and final["session_id"] == session["session_id"]
    )


def test_resume_keeps_session_and_answers_from_context():
    evs = events("resume")
    final = next(e for e in evs if e.kind == "result").data
    assert final["session_id"] == evs[0].data["session_id"]
    uuid_from_first = json.loads(
        next(e for e in events("tool_call") if e.kind == "tool_result").data["text"]
    )["data"]["uuid"]
    assert uuid_from_first in final["result"]


def test_tool_outside_agent_tools_is_not_available():
    evs = events("denied")
    assert "Bash" not in evs[0].data["tools"]
    assert not any(e.kind == "tool_use" for e in evs)
    assert next(e for e in evs if e.kind == "result").data["permission_denials"] == []


def test_garbage_unknown_and_subagent_lines_are_ignored():
    assert parse_line("") == [] and parse_line("Warning: coś") == [] and parse_line("[1,2]") == []
    assert parse({"type": "rate_limit_event"}) == []
    assert (
        parse(
            {
                "type": "assistant",
                "parent_tool_use_id": "x",
                "message": {"content": [{"type": "text", "text": "a"}]},
            }
        )
        == []
    )
    long = parse(
        {
            "type": "user",
            "message": {
                "content": [{"type": "tool_result", "tool_use_id": "t", "content": "x" * 200_000}]
            },
        }
    )
    assert len(long[0].data["text"]) < 100_100


def test_argv_isolates_agent_and_never_skips_permissions(tmp_path):
    spec = RunSpec(
        prompt="p",
        workdir=tmp_path,
        session_id="s-1",
        system_prompt="Jesteś agentem",
        model="sonnet",
        builtin_tools=["Read", "Grep"],
        allowed_tools=["Read", "Grep", "mcp__abpm__jira__get_issue"],
        mcp_config_file=tmp_path / "cfg.json",
        add_dirs=["D:/wiedza"],
    )
    argv = build_argv(["claude"], spec)
    joined = " ".join(argv)
    for flag in (
        "--restricted",
        "--strict-mcp-config",
        "--include-partial-messages",
        "--disable-slash-commands",
    ):
        assert flag in argv
    assert argv[argv.index("--permission-prompts") + 1] == "none"
    assert argv[argv.index("--tools") + 1] == "Read,Grep"
    assert argv[argv.index("--allowedTools") + 1] == "Read,Grep,mcp__abpm__jira__get_issue"
    assert argv[argv.index("--session-id") + 1] == "s-1" and "--resume" not in argv
    assert "dangerously" not in joined and "bypassPermissions" not in joined
    assert argv[argv.index("--add-dir") + 1] == "D:/wiedza"
    resumed = build_argv(
        ["claude"], RunSpec(prompt="p", workdir=tmp_path, session_id="s-1", resume=True)
    )
    assert resumed[resumed.index("--resume") + 1] == "s-1" and "--session-id" not in resumed
    assert resumed[resumed.index("--tools") + 1] == ""  # brak narzędzi wbudowanych
