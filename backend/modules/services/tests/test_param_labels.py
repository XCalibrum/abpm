# SPDX-License-Identifier: LicenseRef-ABPM
"""Parametr usługi: nazwa API (bez zmian w wywołaniu) i etykieta dla ludzi (etap 6, pkt 5)."""

from __future__ import annotations

from modules.services.spec import OperationDef, ParamDef


def test_label_defaults_from_title_short_description_or_name():
    assert ParamDef(name="customerNumber", location="query").label == "Customer number"
    assert (
        ParamDef(name="nip", location="query", description="Numer NIP firmy").label
        == "Numer NIP firmy"
    )
    long = "Identyfikator klienta w systemie. Wymagany przy wszystkich zamówieniach hurtowych."
    assert ParamDef(name="cust_id", location="query", description=long).label == "Cust id"
    titled = ParamDef(name="cc", location="query", schema={"type": "string", "title": "Kraj"})
    assert titled.label == "Kraj"
    assert ParamDef(name="cc", location="query", label="Kod kraju").label == "Kod kraju"
    # stara usługa bez etykiety wczytuje się z etykietą liczoną z nazwy
    old = ParamDef.model_validate({"name": "order_id", "location": "path"})
    assert old.label == "Order id" and old.model_dump(by_alias=True)["name"] == "order_id"


def test_mcp_argument_description_carries_label_and_keeps_api_name():
    op = OperationDef.model_validate(
        {
            "title": "Klient",
            "method": "GET",
            "path": "/customers",
            "params": [
                {"name": "custNo", "location": "query", "label": "Numer klienta"},
                {"name": "q", "location": "query", "description": "Szukany tekst"},
            ],
        }
    )
    props = op.input_schema()["properties"]
    assert set(props) == {"custNo", "q"}
    assert props["custNo"]["description"] == "Numer klienta"
    assert props["q"]["description"] == "Szukany tekst"
