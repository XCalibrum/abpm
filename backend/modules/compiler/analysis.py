# SPDX-License-Identifier: LicenseRef-ABPM
"""Część bez bazy i bez AI: dane wejściowe śladu, ich kształt, strażnicy i porównanie wyników."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from typing import Any

#: tyle różnych napisów w polu uznajemy za słownik (waluta, rodzaj), jeśli przykładów jest dość
MAX_ENUM = 5
MIN_FOR_ENUM = 10
#: części danych, z których wynika kształt i na które zakładamy strażników. Teksty wyników i opis startu to proza:
#: program może je czytać, ale strażnik na nich niczego by nie mówił.
STRUCTURED = ("params", "event", "data", "field")


def step_inputs(run_input: str, state: dict[str, Any], step_id: str) -> dict[str, Any]:
    """Wszystko, co było wiadomo przed krokiem, bez jego własnego wyniku."""

    def others(part: str) -> dict[str, Any]:
        return {k: v for k, v in (state.get(part) or {}).items() if k != step_id}

    out = {
        "input": run_input,
        "params": state.get("params") or {},
        "event": state.get("event") or {},
        "data": others("data"),
        "field": others("values"),
        "step": {r["step"]: r["text"] for r in state.get("results") or [] if r["step"] != step_id},
    }
    # kopia przez JSON: silnik dalej zmienia stan, a program i tak dostaje JSON
    return dict(json.loads(json.dumps(out, ensure_ascii=False, default=str)))


def _kind(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _kind(v) for k, v in sorted(value.items())}
    if isinstance(value, list):
        return sorted({json.dumps(_kind(v), sort_keys=True) for v in value})
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, (int, float)):
        return "number"
    return type(value).__name__


def shape(inputs: dict[str, Any]) -> str:
    """Ślady o tym samym kształcie tworzą jedną grupę."""
    text = json.dumps({p: _kind(inputs.get(p, {})) for p in STRUCTURED}, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _leaves(value: Any, path: str) -> Iterator[tuple[str, Any]]:
    if isinstance(value, dict):
        for key, item in value.items():
            yield from _leaves(item, f"{path}.{key}")
    elif isinstance(value, list):
        yield f"{path}#", len(value)
        for item in value:
            yield from _leaves(item, f"{path}[]")
    else:
        yield path, value


def _values(inputs: dict[str, Any]) -> dict[str, list[Any]]:
    found: dict[str, list[Any]] = {}
    for part in STRUCTURED:
        for path, value in _leaves(inputs.get(part, {}), part):
            found.setdefault(path, []).append(value)
    return found


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def guards(examples: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Warunki z danych grupy: poza zakresem, który program widział, sprawa należy do agenta."""
    seen: dict[str, list[Any]] = {}
    for inputs in examples:
        for path, values in _values(inputs).items():
            seen.setdefault(path, []).extend(values)
    out: list[dict[str, Any]] = []
    for path, values in sorted(seen.items()):
        if all(_is_number(v) for v in values):
            out.append({"path": path, "kind": "range", "min": min(values), "max": max(values)})
        elif all(isinstance(v, bool) for v in values):
            out.append({"path": path, "kind": "one_of", "values": sorted(set(values))})
        elif all(isinstance(v, str) for v in values):
            distinct = sorted(set(values))
            if len(distinct) <= MAX_ENUM and len(values) >= MIN_FOR_ENUM:
                out.append({"path": path, "kind": "one_of", "values": distinct})
            else:
                out.append(
                    {
                        "path": path,
                        "kind": "text",
                        "empty": "" in values,
                        "max": max(len(v) for v in values),
                    }
                )
    return out


def _passes(guard: dict[str, Any], value: Any) -> bool:
    if guard["kind"] == "range":
        return _is_number(value) and guard["min"] <= value <= guard["max"]
    if guard["kind"] == "one_of":
        return bool(value in guard["values"])
    if not isinstance(value, str) or (not value and not guard["empty"]):
        return False
    return bool(len(value) <= guard["max"])


def violated(rules: list[dict[str, Any]], inputs: dict[str, Any]) -> str:
    """Ścieżka pierwszego niespełnionego warunku albo pusty tekst."""
    found = _values(inputs)
    for guard in rules:
        if not all(_passes(guard, v) for v in found.get(guard["path"], [])):
            return str(guard["path"])
    return ""


def same(expected: Any, got: Any) -> bool:
    if _is_number(expected) and _is_number(got):
        return abs(float(expected) - float(got)) < 1e-9
    if isinstance(expected, str) and isinstance(got, str):
        return expected.strip() == got.strip()
    if isinstance(expected, list):
        return (
            isinstance(got, list)
            and len(expected) == len(got)
            and all(same(a, b) for a, b in zip(expected, got, strict=True))
        )
    if isinstance(expected, dict):
        return (
            isinstance(got, dict)
            and expected.keys() == got.keys()
            and all(same(v, got[k]) for k, v in expected.items())
        )
    return type(expected) is type(got) and expected == got


def differing(output: dict[str, Any], result: Any) -> list[str]:
    """Pola wyniku agenta, których program nie oddał tak samo. Dodatkowe pola programu (``text``) nie szkodzą."""
    if not isinstance(result, dict):
        return sorted(output)
    return sorted(k for k, v in output.items() if k not in result or not same(v, result[k]))
