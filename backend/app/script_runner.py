# SPDX-License-Identifier: LicenseRef-ABPM
"""Proces potomny kroku „Skrypt”: wykonuje Starlark i kończy się. Uruchamia go ``app.core.script``.

Starlark nie ma plików, sieci, zegara ani importów, więc skrypt może tylko liczyć na danych z wejścia. Osobny
proces jest po to, żeby dało się go zabić po limicie czasu i żeby zużycie pamięci nie dotknęło serwera.
"""

from __future__ import annotations

import json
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


def run(script: str, data: dict[str, Any]) -> Any:
    module = sl.Module()
    module.add_callable("round", _round)
    module["data"] = data
    tree = sl.parse("skrypt", script + "\n\nmain(data)\n")
    globals_ = sl.Globals.extended_by([sl.LibraryExtension.Json])
    return sl.eval(module, tree, globals_)


def main() -> None:
    if sys.platform != "win32":
        import resource

        try:
            resource.setrlimit(resource.RLIMIT_AS, (MAX_MEMORY, MAX_MEMORY))
        except (ValueError, OSError):  # macOS nie pozwala: zostaje limit czasu
            pass
    request = json.loads(sys.stdin.buffer.read())
    try:
        answer: dict[str, Any] = {"result": run(request["script"], request["data"])}
        text = json.dumps(answer, ensure_ascii=False)
    except BaseException as exc:  # także błąd wewnętrzny interpretera: proces i tak się kończy
        text = json.dumps({"error": str(exc)[:2000]}, ensure_ascii=False)
    sys.stdout.buffer.write(text.encode("utf-8"))


if __name__ == "__main__":
    main()
