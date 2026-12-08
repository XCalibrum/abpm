# SPDX-License-Identifier: LicenseRef-ABPM
"""Przykładowe wartości zbudowane ze schematu JSON (import swaggera → tryb MOCK działa bez ręcznego uzupełniania).

Pierwszeństwo: ``example``, ``default``, ``const``, pierwsza wartość ``enum``, potem wartość według typu i formatu.
Głębokość i rozmiar są ograniczone, żeby duży schemat nie rozrósł się w ogromny przykład.
"""

from __future__ import annotations

from typing import Any

MAX_DEPTH = 6
MAX_PROPERTIES = 40

_FORMATS = {
    "date-time": "2026-01-01T00:00:00Z",
    "date": "2026-01-01",
    "time": "00:00:00",
    "uuid": "00000000-0000-0000-0000-000000000000",
    "email": "user@example.com",
    "uri": "https://example.com",
    "url": "https://example.com",
    "hostname": "example.com",
    "ipv4": "192.0.2.1",
    "byte": "c3RyaW5n",
}


def example_for(schema: Any, depth: int = 0) -> Any:
    """Przykładowa wartość zgodna ze schematem (brak schematu = ``None``)."""
    if not isinstance(schema, dict) or depth > MAX_DEPTH:
        return None
    for key in ("example", "default", "const"):
        if key in schema and schema[key] is not None:
            return schema[key]
    enum = schema.get("enum")
    if isinstance(enum, list) and enum:
        return enum[0]
    for key in ("oneOf", "anyOf"):
        options = schema.get(key)
        if isinstance(options, list) and options:
            return example_for(options[0], depth + 1)
    if isinstance(schema.get("allOf"), list):
        merged: dict[str, Any] = {}
        for part in schema["allOf"]:
            value = example_for(part, depth + 1)
            if isinstance(value, dict):
                merged.update(value)
        if merged:
            return merged
    kind = schema.get("type")
    if isinstance(kind, list):
        kind = next((k for k in kind if k != "null"), None)
    if kind is None:
        kind = "object" if "properties" in schema else "array" if "items" in schema else None
    if kind == "object":
        props = schema.get("properties")
        if not isinstance(props, dict):
            return {}
        return {
            name: example_for(sub, depth + 1) for name, sub in list(props.items())[:MAX_PROPERTIES]
        }
    if kind == "array":
        item = example_for(schema.get("items"), depth + 1)
        return [] if item is None else [item]
    if kind == "string":
        return _FORMATS.get(str(schema.get("format")), "string")
    if kind == "integer":
        return int(schema.get("minimum", 0))
    if kind == "number":
        return float(schema.get("minimum", 0))
    if kind == "boolean":
        return False
    return None
