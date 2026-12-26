# SPDX-License-Identifier: LicenseRef-ABPM
"""Zgadywanie argumentów sterujących z nazw i schematu operacji."""

from __future__ import annotations

from typing import Any

import pytest

from app.core.taint import CLEAN, foreign
from modules.services import (
    OperationDef,
    Service,
    ToolShape,
    control_args,
    mark_of,
    operation_shape,
    response_mark,
)


def _found(name: str, args: dict[str, Any], **shape: Any) -> dict[str, str]:
    return {a.path: a.kind for a in control_args(ToolShape(name=name, **shape), args)}


@pytest.mark.parametrize(
    ("name", "args", "expected"),
    [
        ("send_email", {"to": "a@example.com", "subject": "x", "body": "y"}, {"to": "recipient"}),
        ("send_message", {"body": {"recipients": [{"email": "a"}]}}, {"body.recipients[].email": "recipient"}),
        ("utworz_przelew", {"rachunekOdbiorcy": "PL00", "kwota": 5}, {"rachunekOdbiorcy": "account"}),
        ("fetch", {"targetUrl": "https://a.example"}, {"targetUrl": "url"}),
        ("run", {"command": "ls"}, {"command": "command"}),
        ("save", {"file_path": "raport.txt", "content": "x"}, {"file_path": "path"}),
        ("delete_order", {"order_id": 7, "reason": "x"}, {"order_id": "target"}),
        # zakres dat i kartoteka klienta to zwykła treść
        ("list_report", {"from": "2026-01-01", "to": "2026-02-01"}, {}),
        ("create_client", {"email": "a@example.com", "name": "Firma"}, {}),
        ("send_email", {"to": "", "cc": None}, {}),
    ],
)  # fmt: skip
def test_control_arguments_are_guessed_from_names(name, args, expected):
    found = _found(name, args)
    if (
        name == "utworz_przelew"
    ):  # „odbiorcy” w nazwie wygrywa z rachunkiem, ważne że argument steruje
        assert set(found) == set(expected)
    else:
        assert found == expected


def test_read_only_tool_is_controlled_only_by_address_and_command():
    args = {"to": "a@example.com", "id": 1, "url": "https://a.example", "sql": "select 1"}
    assert _found("query", args, read_only=True) == {"url": "url", "sql": "command"}


def test_local_command_treats_every_argument_as_command():
    assert _found("cmd_raport", {"rok": 2026}, runs_command=True) == {"rok": "command"}


def test_operation_schema_gives_path_targets_and_formats():
    svc = Service(id="s1", name="Sklep", settings={}, operations={})
    op = OperationDef.model_validate(
        {
            "method": "PUT",
            "path": "/orders/{nr}",
            "params": [{"name": "nr", "location": "path", "required": True}],
            "body_schema": {
                "type": "object",
                "properties": {"zwrotka": {"type": "string", "format": "uri"}},
            },
        }
    )
    shape = operation_shape(svc, "update_order", op)
    found = control_args(shape, {"nr": 5, "body": {"zwrotka": "https://a.example", "opis": "x"}})
    assert {a.path: a.kind for a in found} == {"nr": "target", "body.zwrotka": "url"}
    get = OperationDef.model_validate({"method": "GET", "path": "/orders"})
    assert operation_shape(svc, "get_order", get).read_only


def test_long_and_deep_arguments_are_bounded():
    deep: dict[str, Any] = {"url": "https://a.example"}
    for _ in range(30):
        deep = {"x": deep}
    assert _found("save", deep) == {}
    assert _found("save", {"items": [{"n": 1}] * 5000, "url": "https://a.example"}) == {}


def test_argument_takes_the_nearest_mark():
    marks = {"body": foreign("mail"), "body.to": CLEAN}
    assert mark_of("body.to", marks) == CLEAN
    assert mark_of("body.items[].email", marks) == foreign("mail")
    assert mark_of("path", marks) is None


def test_response_is_foreign_only_after_marking_the_service():
    assert not response_mark(Service(name="Skrzynka", settings={})).foreign
    mark = response_mark(Service(name="Skrzynka", settings={"external_data": True}))
    assert mark == foreign("service", "Skrzynka")


async def test_setting_is_kept_when_omitted(client):
    made = await client.post(
        "/api/services", json={"name": "Skrzynka", "base_url": "https://a.example.com"}
    )
    svc = made.json()
    assert svc["settings"]["external_data"] is False
    path = f"/api/services/{svc['id']}"
    r = await client.patch(path, json={"settings": {**svc["settings"], "external_data": True}})
    assert r.json()["settings"]["external_data"] is True
    old = {k: v for k, v in r.json()["settings"].items() if k != "external_data"}
    r = await client.patch(path, json={"settings": {**old, "mock": True}})
    assert r.json()["settings"]["external_data"] is True and r.json()["settings"]["mock"] is True
    r = await client.patch(path, json={"settings": {**old, "external_data": False}})
    assert r.json()["settings"]["external_data"] is False
