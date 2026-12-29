# SPDX-License-Identifier: LicenseRef-ABPM
"""Opis OpenAPI API formularza, generowany z jego pól."""

from __future__ import annotations

from typing import Any

from modules.forms import Form
from modules.triggers.formtrigger import json_name
from modules.triggers.oauth import mode_of

_DATE_HINT = {"date": "RRRR-MM-DD", "datetime": "RRRR-MM-DDTGG:MM", "time": "GG:MM"}


def _property(field: Any) -> dict[str, Any]:
    out: dict[str, Any] = {"title": field.label}
    if field.help:
        out["description"] = field.help
    if field.type in ("text", "textarea"):
        out["type"] = "string"
        if field.max_length:
            out["maxLength"] = field.max_length
        if field.pattern:
            out["pattern"] = field.pattern
    elif field.type == "number":
        out["type"] = "number"
        if field.min is not None:
            out["minimum"] = field.min
        if field.max is not None:
            out["maximum"] = field.max
    elif field.type == "boolean":
        out["type"] = "boolean"
    elif field.type == "date":
        out["type"] = "string"
        if field.date_format == "date":
            out["format"] = "date"
        else:
            out["description"] = f"{field.help} ({_DATE_HINT[field.date_format]})".strip()
    elif field.type == "choice":
        out.update(type="string", enum=[o.key for o in field.options])
    elif field.type == "multi":
        out.update(type="array", items={"type": "string", "enum": [o.key for o in field.options]})
    return out


def _body(config: dict[str, Any]) -> dict[str, Any]:
    form = Form.model_validate(config["form"])
    fields = form.input_fields()
    schema: dict[str, Any] = {
        "type": "object",
        "properties": {json_name(config, f.key): _property(f) for f in fields},
    }
    # pole tak/nie bez wartości to „nie”, więc nigdy nie jest wymagane w żądaniu
    required = [json_name(config, f.key) for f in fields if f.required and f.type != "boolean"]
    if required:
        schema["required"] = required
    return schema


def openapi(name: str, token: str, config: dict[str, Any]) -> dict[str, Any]:
    """Adres serwera jest względny (``/``), więc opis działa tak samo wewnątrz i przez most."""
    operation: dict[str, Any] = {
        "operationId": "submit",
        "summary": name,
        "parameters": [
            {
                "name": "Idempotency-Key",
                "in": "header",
                "required": False,
                "schema": {"type": "string", "maxLength": 190},
                "description": "Ten sam klucz dwa razy to jedno zgłoszenie.",
            }
        ],
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": _body(config)}},
        },
        "responses": {
            "202": {
                "description": "Przyjęte, proces startuje w tle.",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "event_id": {"type": "string"},
                                "duplicate": {"type": "boolean"},
                            },
                        }
                    }
                },
            },
            "401": {"description": "Brak autoryzacji."},
            "404": {"description": "Nieznany albo wyłączony adres."},
            "422": {"description": "Błędy w polach (lista w error.issues)."},
            "429": {"description": "Zbyt wiele żądań."},
        },
    }
    doc: dict[str, Any] = {
        "openapi": "3.1.0",
        "info": {"title": name, "version": "1.0.0"},
        "servers": [{"url": "/"}],
        "paths": {f"/api/form-api/{token}": {"post": operation}},
    }
    if config.get("intro"):
        doc["info"]["description"] = config["intro"]
    if mode_of(config) != "token":
        doc["components"] = {"securitySchemes": {"bearer": {"type": "http", "scheme": "bearer"}}}
        doc["security"] = [{"bearer": []}]
    return doc
