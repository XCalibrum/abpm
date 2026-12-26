# SPDX-License-Identifier: LicenseRef-ABPM
"""Numery wyników narzędzi (``t1``…) na przepustce przebiegu z dowodem. Zwykła przepustka działa bez zmian."""

from __future__ import annotations

import asyncio

import pytest

from modules.mcp_gateway import issue, last_number, split_number


async def _call(client, token: str) -> list[dict]:
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "memory_search", "arguments": {"query": "nic"}},
    }
    r = await client.post("/api/mcp", json=body, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    return r.json()["result"]["content"]


async def _token(container, **extra) -> str:
    async with container.db.sessionmaker() as s:
        token = await issue(
            s, tools=[], builtins=["memory_search"], agent_id="a", user_id="u", **extra
        )
        await s.commit()
    return token


async def test_only_numbered_grant_numbers_results(client, container):
    plain = await _call(client, await _token(container))
    token = await _token(container, run_id="r1", number_from=4)
    numbered = await _call(client, token)
    assert numbered[0] == {"type": "text", "text": "[t5]\n"} and numbered[1:] == plain
    async with container.db.sessionmaker() as s:
        assert await last_number(s, ["r1", "inny"]) == 5
        assert await last_number(s, []) == 0


async def test_parallel_calls_get_different_numbers(client, container):
    token = await _token(container, run_id="r2", number_from=0)
    found = await asyncio.gather(*(_call(client, token) for _ in range(6)))
    assert sorted(c[0]["text"] for c in found) == [f"[t{i}]\n" for i in range(1, 7)]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('[t3]\n\n{"a": 1}', ("t3", '{"a": 1}')),
        ("[t3]\nzwykły", ("t3", "zwykły")),
        ("[Tool executed.]\n[t12]\ntreść", ("t12", "[Tool executed.]\ntreść")),
        ("[t3]", ("t3", "")),
        ("patrz [t3] w treści", ("", "patrz [t3] w treści")),
        ("x" * 400 + "\n[t3]\n", ("", "x" * 400 + "\n[t3]\n")),
    ],
)
def test_number_is_taken_off_the_stored_result(text, expected):
    assert split_number(text) == expected
