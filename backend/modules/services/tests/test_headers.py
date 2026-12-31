# SPDX-License-Identifier: LicenseRef-ABPM
"""Stałe nagłówki usługi i operacji oraz metody HEAD i OPTIONS."""

import pytest
from pydantic import ValidationError

from modules.services.client import build_request
from modules.services.spec import OperationDef, clean_headers, guess_read_only


def test_operation_headers_override_service_headers_ignoring_case() -> None:
    op = OperationDef(
        method="PATCH", path="/a", headers={"accept": "text/plain"}, body_schema={"type": "object"}
    )
    _, _, headers, _, _ = build_request(
        "https://api.example.com",
        op,
        {"body": {"x": 1}},
        {"Accept": "application/xml", "X-Api-Version": "2"},
    )
    assert headers == {
        "accept": "text/plain",
        "X-Api-Version": "2",
        "Content-Type": "application/json",
    }


def test_own_content_type_of_json_body_stays() -> None:
    op = OperationDef(
        method="PATCH",
        path="/a",
        headers={"Content-Type": "application/merge-patch+json"},
        body_schema={"type": "object"},
    )
    _, _, headers, _, _ = build_request("https://api.example.com", op, {"body": {}})
    assert headers["Content-Type"] == "application/merge-patch+json"


@pytest.mark.parametrize(
    "headers",
    [
        {"Authorization": "Bearer x"},
        {"cookie": "a=1"},
        {"Host": "x"},
        {"Zła nazwa": "1"},
        {"X-A": "1\r\nX-B: 2"},
        {"X-A": "zażółć"},
        {"X-A": "1", "x-a": "2"},
    ],
)
def test_bad_headers_are_rejected(headers: dict[str, str]) -> None:
    with pytest.raises(ValueError):
        clean_headers(headers)
    with pytest.raises(ValidationError):
        OperationDef(headers=headers)


@pytest.mark.parametrize("method", ["HEAD", "OPTIONS"])
def test_head_and_options_only_read(method: str) -> None:
    assert OperationDef(method=method).method == method
    assert guess_read_only(method, "x")
