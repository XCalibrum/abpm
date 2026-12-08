# SPDX-License-Identifier: LicenseRef-ABPM
"""Straż ścieżek, filtr narzędzi MCP i prompt wiedzy (tylko w ``.venv-openhands``)."""

from __future__ import annotations

import os
import re
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("OPENHANDS_SUPPRESS_BANNER", "1")

import guard
import worker
from openhands.tools.file_editor.definition import FileEditorAction
from openhands.tools.glob.definition import GlobAction
from openhands.tools.grep.definition import GrepAction


def _state(workdir: Path):
    llm = SimpleNamespace(vision_is_active=lambda: False)
    return SimpleNamespace(
        workspace=SimpleNamespace(working_dir=str(workdir)), agent=SimpleNamespace(llm=llm)
    )


def _editor(workdir: Path, knowledge: Path, writable: bool):
    [tool] = guard.AbpmFileEditorTool.create(
        _state(workdir), workdir=str(workdir), read_dirs=[str(knowledge)], writable=writable
    )
    return tool


def test_tools_keep_sdk_names():
    assert guard.AbpmFileEditorTool.name == "file_editor"
    assert guard.AbpmGlobTool.name == "glob" and guard.AbpmGrepTool.name == "grep"


def test_write_outside_workdir_is_denied(tmp_path):
    ws, kb = tmp_path / "ws", tmp_path / "kb"
    ws.mkdir()
    kb.mkdir()
    tool = _editor(ws, kb, writable=True)
    outside = tmp_path / "poza.txt"
    obs = tool.executor(FileEditorAction(command="create", path=str(outside), file_text="x"))
    assert obs.is_error and "poza katalogiem roboczym" in obs.text
    assert not outside.exists()
    inside = ws / "ok.txt"
    obs = tool.executor(FileEditorAction(command="create", path=str(inside), file_text="x"))
    assert not obs.is_error and inside.read_text() == "x"


def test_knowledge_is_read_only_and_write_needs_permission(tmp_path):
    ws, kb = tmp_path / "ws", tmp_path / "kb"
    ws.mkdir()
    kb.mkdir()
    (kb / "wiedza.md").write_text("tajemnica firmy", encoding="utf-8")
    tool = _editor(ws, kb, writable=False)
    obs = tool.executor(FileEditorAction(command="view", path=str(kb / "wiedza.md")))
    assert not obs.is_error and "tajemnica firmy" in obs.text
    obs = tool.executor(
        FileEditorAction(
            command="str_replace", path=str(kb / "wiedza.md"), old_str="a", new_str="b"
        )
    )
    assert obs.is_error and "uprawnienia do zapisu" in obs.text
    obs = tool.executor(FileEditorAction(command="create", path=str(ws / "a.txt"), file_text="x"))
    assert obs.is_error
    escape = ws / ".." / ".." / "inne.txt"
    obs = tool.executor(FileEditorAction(command="view", path=str(escape)))
    assert obs.is_error and "Odczyt poza" in obs.text


def test_glob_and_grep_are_guarded(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "a.py").write_text("print(1)", encoding="utf-8")
    params = {"workdir": str(ws), "read_dirs": [], "writable": False}
    [glob_tool] = guard.AbpmGlobTool.create(_state(ws), **params)
    [grep_tool] = guard.AbpmGrepTool.create(_state(ws), **params)
    assert glob_tool.executor(GlobAction(pattern="*.py", path=str(tmp_path))).is_error
    assert not glob_tool.executor(GlobAction(pattern="*.py")).is_error
    assert grep_tool.executor(GrepAction(pattern="print", path="C:/Windows")).is_error


def test_filter_builds_regex_from_allowed_tools():
    one = worker.tool_filter(
        ["Read", "mcp__abpm__demo__get_uuid", "mcp__abpm__memory_search"], ["abpm"], ["file_editor"]
    )
    assert one is not None
    assert re.match(one, "demo__get_uuid") and re.match(one, "memory_search")
    assert re.match(one, "file_editor") and re.match(one, "finish")
    assert not re.match(one, "run_agent") and not re.match(one, "terminal")
    many = worker.tool_filter(["mcp__abpm__x", "mcp__fs"], ["abpm", "fs"], [])
    assert many is not None
    assert re.match(many, "abpm_x") and re.match(many, "fs_read") and not re.match(many, "abpm_y")
    assert worker.tool_filter(["Read"], [], ["file_editor"]) is None


def test_knowledge_dirs_in_system_prompt():
    text = worker.system_suffix({"system_prompt": "Jesteś agentem.", "add_dirs": ["C:/kb"]})
    assert text is not None and text.startswith("Jesteś agentem.") and "- C:/kb" in text
    assert worker.system_suffix({}) is None


def test_agent_home_is_writable_besides_workdir(tmp_path):
    ws, home = tmp_path / "ws", tmp_path / "agent"
    ws.mkdir()
    home.mkdir()
    [tool] = guard.AbpmFileEditorTool.create(
        _state(ws), workdir=str(ws), read_dirs=[], writable=True, write_dirs=[str(home)]
    )
    note = home / "notatka.md"
    obs = tool.executor(FileEditorAction(command="create", path=str(note), file_text="x"))
    assert not obs.is_error and note.read_text() == "x"
    other = tmp_path / "inne.txt"
    obs = tool.executor(FileEditorAction(command="create", path=str(other), file_text="x"))
    assert obs.is_error and not other.exists()
