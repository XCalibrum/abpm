# SPDX-License-Identifier: LicenseRef-ABPM
"""Proces potomny kroku „Skrypt”: wykonuje Starlark i kończy się. Uruchamia go ``app.core.script``.

Starlark nie ma plików, sieci, zegara ani importów, więc skrypt może tylko liczyć na danych z wejścia. Osobny
proces jest po to, żeby dało się go zabić po limicie czasu i żeby zużycie pamięci nie dotknęło serwera.
"""

from __future__ import annotations

import json
import re
import sys
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import starlark as sl

#: limit pamięci procesu tam, gdzie system go egzekwuje (Linux)
MAX_MEMORY = 512 * 1024 * 1024


def _round(value: Any, digits: int = 0) -> Any:
    """Zaokrąglenie jak w rachunkach (połówka w górę), którego Starlark nie ma."""
    out = Decimal(str(value)).quantize(Decimal(1).scaleb(-int(digits)), rounding=ROUND_HALF_UP)
    return float(out) if digits > 0 else int(out)


def _eval(source: str, data: dict[str, Any]) -> Any:
    module = sl.Module()
    module.add_callable("round", _round)
    module["data"] = data
    globals_ = sl.Globals.extended_by([sl.LibraryExtension.Json])
    return sl.eval(module, sl.parse("skrypt", source), globals_)


def run(script: str, data: dict[str, Any]) -> Any:
    return _eval(script + "\n\nmain(data)\n", data)


def check(script: str) -> list[dict[str, Any]]:
    """Uwagi do kodu bez wywołania ``main``: składnia, nieznane nazwy i ostrzeżenia interpretera."""
    out: list[dict[str, Any]] = []
    try:
        for lint in sl.parse("skrypt", script).lint():
            if str(lint.severity).endswith("Disabled") and lint.short_name != "unused-assign":
                continue
            span = lint.resolved_location.span
            out.append(
                {
                    "line": span.begin.line + 1,
                    "column": span.begin.column + 1,
                    "end_line": span.end.line + 1,
                    "end_column": span.end.column + 1,
                    "severity": "warning",
                    "message": lint.problem,
                }
            )
        _eval(script, {})
    except sl.StarlarkError as exc:
        out.insert(0, _problem(str(exc)))
    return out


def _problem(text: str) -> dict[str, Any]:
    """Błąd interpretera (``error: … --> skrypt:2:18`` z podkreśleniem ``^^^``) jako uwaga z miejscem w kodzie."""
    at = re.search(r"--> skrypt:(\d+):(\d+)", text)
    marks = re.search(r"\^+", text)
    line, column = (int(at[1]), int(at[2])) if at else (1, 1)
    message = text.split("-->")[0].strip().removeprefix("error:").strip()
    message = message.split(", expected one of")[0]  # lista kilkudziesięciu znaków nic nie mówi
    return {
        "line": line,
        "column": column,
        "end_line": line,
        "end_column": column + (len(marks[0]) if marks else 1),
        "severity": "error",
        "message": message[:500],
    }


def main() -> None:
    if sys.platform != "win32":
        import resource

        try:
            resource.setrlimit(resource.RLIMIT_AS, (MAX_MEMORY, MAX_MEMORY))
        except (ValueError, OSError):  # macOS nie pozwala: zostaje limit czasu
            pass
    request = json.loads(sys.stdin.buffer.read())
    try:
        if request.get("mode") == "check":
            answer: dict[str, Any] = {"result": check(request["script"])}
        else:
            answer = {"result": run(request["script"], request["data"])}
        text = json.dumps(answer, ensure_ascii=False)
    except BaseException as exc:  # także błąd wewnętrzny interpretera: proces i tak się kończy
        text = json.dumps({"error": str(exc)[:2000]}, ensure_ascii=False)
    sys.stdout.buffer.write(text.encode("utf-8"))


if __name__ == "__main__":
    main()
