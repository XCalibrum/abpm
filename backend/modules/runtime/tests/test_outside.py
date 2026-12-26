# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia omijające bramę MCP: co o nich wiadomo ze strumienia zdarzeń."""

from __future__ import annotations

import pytest

from modules.runtime import outside

NONE: frozenset[str] = frozenset()


@pytest.mark.parametrize("name", ["mcp__abpm__send_email", "Read", "Grep", "TodoWrite", ""])
def test_gateway_and_local_reading_tools_are_skipped(name):
    assert outside.classify(name, {}, NONE) is None


def test_web_tools_read_foreign_content():
    shape, via, mark = outside.classify("WebFetch", {"url": "https://a.example/x"}, NONE)
    assert (shape.name, via, mark.sources[0].name) == ("WebFetch", "cli", "a.example")
    assert outside.classify("web_search", {"query": "x"}, NONE)[2].foreign
    assert outside.classify("WebFetch", {"url": "http://[zle"}, NONE)[2].foreign


def test_shell_is_foreign_only_when_it_reaches_the_network():
    assert outside.classify("Bash", {"command": "ls"}, NONE)[2] is None
    assert outside.classify("terminal", {"command": "curl a.example"}, NONE)[2].foreign


def test_external_mcp_is_recognised_with_and_without_prefix():
    for name in ("mcp__tablica__add_card", "tablica__add_card"):
        shape, via, mark = outside.classify(name, {}, frozenset({"tablica"}))
        assert (shape.name, shape.service_name, via) == ("add_card", "tablica", "mcp")
        assert mark.foreign
    assert outside.classify("sklep__add_card", {}, NONE) is None  # operacja usługi z bramy


async def test_failing_watch_is_swallowed():
    class Broken:
        async def agent_call(self, *_a):
            raise RuntimeError("baza zajęta")

    await outside.observe(Broken(), "r1", {"name": "Bash", "input": {"command": "ls"}}, NONE)
    await outside.observe(None, "r1", {"name": "Bash"}, NONE)
