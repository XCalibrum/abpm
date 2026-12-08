# SPDX-License-Identifier: LicenseRef-ABPM
"""Poprawki procesu proponowane przez asystenta: wąska lista dozwolonych operacji, każda sprawdzana przez serwer.

Operacje: ``trigger_param`` (parametr startu bierze wartość z pola zdarzenia), ``record_map`` (źródło wartości pola
w kroku zapisu do obiektu) i ``step_text`` (polecenie kroku zadania). Wszystko inne (graf, agenci, uprawnienia)
zostaje poza zasięgiem asystenta i wymaga zwykłej edycji procesu.
"""

from __future__ import annotations

from typing import Any

from modules.processes import ProcessSpec

SOURCES = ("input:", "step:", "field:", "const:", "tpl:", "data:", "tool:", "row:", "system:")
MAX_OPS = 10


def sanitize(spec: ProcessSpec, raw: Any) -> list[dict[str, Any]]:
    """Tylko poprawne operacje na istniejących elementach procesu, bez powtórzeń i bez zmian pozornych."""
    out: list[dict[str, Any]] = []
    if not isinstance(raw, list):
        return out
    keys = {f.key for f in spec.inputs.input_fields()}
    for item in raw[: MAX_OPS * 2]:
        if not isinstance(item, dict):
            continue
        op = item.get("op")
        if op == "trigger_param":
            key, path = str(item.get("key") or ""), str(item.get("path") or "").strip()
            if spec.trigger.kind != "event" or key not in keys or not path or len(path) > 200:
                continue
            if spec.trigger.params.get(key) == {"event": path}:
                continue
            clean = {"op": op, "key": key, "path": path}
        elif op == "record_map":
            step = spec.step(str(item.get("step") or ""))
            field, source = str(item.get("field") or ""), str(item.get("source") or "").strip()
            if (
                step is None
                or step.kind != "object_save"
                or field not in step.record_map
                or not source.startswith(SOURCES)
                or step.record_map.get(field) == source
            ):
                continue
            clean = {"op": op, "step": step.id, "field": field, "source": source[:300]}
        elif op == "step_text":
            step = spec.step(str(item.get("step") or ""))
            text = str(item.get("text") or "").strip()
            if step is None or step.kind != "task" or not text or step.instructions == text:
                continue
            clean = {"op": op, "step": step.id, "text": text[:4000]}
        else:
            continue
        if clean not in out:
            out.append(clean)
    return out[:MAX_OPS]


def describe(spec: ProcessSpec, ops: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Opis zmian dla człowieka: co się zmieni, było i będzie."""
    out: list[dict[str, Any]] = []
    labels = {f.key: f.label or f.key for f in spec.inputs.input_fields()}
    for op in ops:
        if op["op"] == "trigger_param":
            before = spec.trigger.params.get(op["key"])
            out.append(
                {
                    "op": op["op"],
                    "title": f"Start procesu: parametr „{labels.get(op['key'], op['key'])}”",
                    "before": (before or {}).get("event", "")
                    if isinstance(before, dict)
                    else str(before or ""),
                    "after": f"pole zdarzenia „{op['path']}”",
                }
            )
        elif op["op"] == "record_map":
            step = spec.step(op["step"])
            out.append(
                {
                    "op": op["op"],
                    "title": f"Krok „{step.title if step else op['step']}”: pole „{op['field']}”",
                    "before": step.record_map.get(op["field"], "") if step else "",
                    "after": op["source"],
                }
            )
        else:
            step = spec.step(op["step"])
            out.append(
                {
                    "op": op["op"],
                    "title": f"Krok „{step.title if step else op['step']}”: polecenie",
                    "before": (step.instructions if step else "")[:500],
                    "after": op["text"][:500],
                }
            )
    return out


def apply(spec: ProcessSpec, ops: list[dict[str, Any]]) -> ProcessSpec:
    """Nowa definicja z naniesionymi operacjami (pierwotna zostaje bez zmian)."""
    data = spec.model_dump()
    for op in ops:
        if op["op"] == "trigger_param":
            data["trigger"]["params"] = {
                **data["trigger"].get("params", {}),
                op["key"]: {"event": op["path"]},
            }
        else:
            step = next((s for s in data["steps"] if s["id"] == op["step"]), None)
            if step is None:
                continue
            if op["op"] == "record_map":
                step["record_map"] = {**step.get("record_map", {}), op["field"]: op["source"]}
            else:
                step["instructions"] = op["text"]
    return ProcessSpec.model_validate(data)
