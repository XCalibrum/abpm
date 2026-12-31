# SPDX-License-Identifier: LicenseRef-ABPM
"""Edytor kroku „Skrypt”: sprawdzanie, formatowanie i próba kodu."""

from __future__ import annotations

from typing import Any


async def _post(client: Any, what: str, **body: Any) -> Any:
    return await client.post(f"/api/processes/script/{what}", json=body)


async def test_check_reports_place_of_unknown_name(client: Any) -> None:
    out = (await _post(client, "check", script='def main(data):\n    return {"a": zzz}\n')).json()

    problem = out["problems"][0]
    assert (problem["line"], problem["column"], problem["end_column"]) == (2, 18, 21)
    assert problem["severity"] == "error" and "zzz" in problem["message"]


async def test_check_warns_and_requires_main(client: Any) -> None:
    warned = await _post(client, "check", script="def main(data):\n    x = 1\n    return {}\n")
    assert [(p["severity"], p["line"]) for p in warned.json()["problems"]] == [("warning", 2)]
    missing = await _post(client, "check", script="x = 1\n")
    assert "def main(data)" in missing.json()["problems"][0]["message"]
    ok = await _post(client, "check", script="def main(data):\n    return {}\n")
    assert ok.json() == {"problems": []}


async def test_format_and_run(client: Any) -> None:
    messy = "def main( data ):\n  return {'text':data['a']}\n"
    formatted = (await _post(client, "format", script=messy)).json()["script"]

    assert formatted == 'def main(data):\n    return {"text": data["a"]}\n'
    ran = await _post(client, "run", script=formatted, data={"a": "tak"})
    assert ran.json() == {"result": {"text": "tak"}}
    broken = await _post(client, "format", script="def main(:\n")
    assert broken.json()["error"]["code"] == "script.unformattable"
