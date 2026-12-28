# SPDX-License-Identifier: LicenseRef-ABPM
"""Kontrakt odbiornika SOAP: WSDL z operacji, operacje z WSDL, kontrola kopert."""

import pytest

from app.core.errors import DomainError
from modules.triggers import contract

MANUAL = {
    "namespace": "urn:firma:zamowienia",
    "operations": [
        {
            "name": "ZlozZamowienie",
            "fields": [
                {"name": "numer", "type": "string", "required": True},
                {"name": "ilosc", "type": "integer", "required": True},
                {"name": "klient", "type": "object", "fields": [{"name": "nazwa"}]},
                {"name": "pozycja", "type": "string", "many": True},
            ],
        }
    ],
}


def _envelope(inner: str) -> str:
    return (
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">'
        f"<s:Body>{inner}</s:Body></s:Envelope>"
    )


def test_generated_wsdl_reads_back_to_the_same_operations():
    made = contract.clean(MANUAL)
    text = contract.wsdl(made, "Zamówienia sklepu", "https://xbpm.example/api/soap/T")
    assert 'location="https://xbpm.example/api/soap/T"' in text
    again = contract.from_wsdl(text)
    assert again["operations"] == made["operations"]


def test_values_get_types_from_the_contract():
    op = contract.clean(MANUAL)["operations"][0]
    out = contract.apply(op["fields"], {"numer": "007", "ilosc": "3", "pozycja": "A"})
    assert out == {"numer": "007", "ilosc": 3, "pozycja": ["A"]}
    with pytest.raises(ValueError, match="ilosc"):
        contract.apply(op["fields"], {"numer": "1", "ilosc": "dużo"})
    with pytest.raises(ValueError, match="numer"):
        contract.apply(op["fields"], {"ilosc": "1"})


def test_bad_names_and_bad_wsdl_are_rejected():
    with pytest.raises(DomainError):
        contract.clean({"operations": [{"name": "dwa słowa", "fields": []}]})
    with pytest.raises(DomainError):
        contract.from_wsdl("<x/>")
    assert contract.clean(None) is None and contract.clean({"operations": []}) is None


async def test_receiver_with_contract(client):
    r = await client.post(
        "/api/trigger-services",
        json={"name": "Z", "kind": "soap", "event_name": "z", "config": {"contract": MANUAL}},
    )
    assert r.status_code == 201, r.text
    body = r.json()
    path, sid = body["hook_path"], body["id"]
    assert body["config"]["sample"]["json"]["ilosc"] == 1

    r = await client.get(f"{path}?wsdl")
    assert r.status_code == 200 and "ZlozZamowienie" in r.text and path in r.text

    ok = _envelope("<ZlozZamowienie><numer>007</numer><ilosc>2</ilosc></ZlozZamowienie>")
    r = await client.post(path, content=ok.encode())
    assert r.status_code == 200 and "<ZlozZamowienieResponse" in r.text
    assert 'xmlns="urn:firma:zamowienia"' in r.text

    r = await client.post(path, content=_envelope("<Inna><a>1</a></Inna>").encode())
    assert r.status_code == 422 and "Nieznana operacja" in r.text
    r = await client.post(path, content=_envelope("<ZlozZamowienie/>").encode())
    assert r.status_code == 422 and "Brak pola" in r.text

    r = await client.get(f"/api/trigger-services/{sid}/soap-example")
    envelope = r.json()["operations"][0]["envelope"]
    r = await client.post(f"/api/trigger-services/{sid}/test-soap", json={"envelope": envelope})
    assert r.status_code == 202, r.text
