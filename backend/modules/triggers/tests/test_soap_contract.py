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


SPLIT_WSDL = """<definitions name="S" targetNamespace="urn:s" xmlns="http://schemas.xmlsoap.org/wsdl/"
  xmlns:soap="http://schemas.xmlsoap.org/wsdl/soap/" xmlns:xs="http://www.w3.org/2001/XMLSchema"
  xmlns:tns="urn:s">
  <types><xs:schema targetNamespace="urn:s">
    <xs:import namespace="urn:typy" schemaLocation="http://10.0.0.1/svc?xsd=1"/>
    <xs:include schemaLocation="../schemas/zamowienie.xsd"/>
  </xs:schema></types>
  <message name="In"><part name="p" element="tns:Zloz"/></message>
  <portType name="P"><operation name="Zloz"><input message="tns:In"/></operation></portType>
  <service name="S"><port name="p" binding="tns:B"><soap:address location="http://stary/"/></port></service>
</definitions>"""

#: bez targetNamespace: dostaje przestrzeń pliku, który go dołącza
ORDER = """<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:t="urn:typy">
  <xs:import namespace="urn:typy"/>
  <xs:element name="Zloz"><xs:complexType><xs:sequence>
    <xs:element name="klient" type="t:Klient"/><xs:element name="kwota" type="t:Kwota"/>
  </xs:sequence></xs:complexType></xs:element>
</xs:schema>"""

TYPES = """<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema" targetNamespace="urn:typy">
  <xs:complexType name="Klient"><xs:sequence>
    <xs:element name="nazwa" type="xs:string"/>
  </xs:sequence></xs:complexType>
  <xs:simpleType name="Kwota"><xs:restriction base="xs:decimal"/></xs:simpleType>
</xs:schema>"""

FILES = [{"name": "zamowienie.xsd", "text": ORDER}, {"name": "typy.xsd", "text": TYPES}]


def test_types_come_from_uploaded_xsd_files():
    made = contract.from_wsdl(SPLIT_WSDL, FILES)
    fields = made["operations"][0]["fields"]
    assert [(f["name"], f["type"]) for f in fields] == [("klient", "object"), ("kwota", "number")]
    assert fields[0]["fields"][0]["name"] == "nazwa"

    served = contract.wsdl(made, "S", "https://x.example/api/soap/T")
    assert "10.0.0.1" not in served and "../schemas" not in served
    assert 'schemaLocation="https://x.example/api/soap/T?xsd=1"' in served
    assert 'schemaLocation="https://x.example/api/soap/T?xsd=2"' in served
    order = contract.xsd(made, 1, "https://x.example/api/soap/T")
    assert 'schemaLocation="https://x.example/api/soap/T?xsd=2"' in order
    assert contract.xsd(made, 0, "a") is None and contract.xsd(made, 3, "a") is None


def test_missing_and_hostile_files_are_refused():
    with pytest.raises(DomainError, match=r"zamowienie\.xsd"):
        contract.from_wsdl(SPLIT_WSDL, FILES[1:])
    xxe = '<!DOCTYPE s [<!ENTITY x SYSTEM "file:///etc/passwd">]>' + TYPES
    with pytest.raises(DomainError):
        contract.from_wsdl(SPLIT_WSDL, [FILES[0], {"name": "typy.xsd", "text": xxe}])
    with pytest.raises(DomainError, match="nazwa"):
        contract.from_wsdl(SPLIT_WSDL, [{"name": "../typy.xsd", "text": TYPES}])
    with pytest.raises(DomainError, match="schematem"):
        contract.from_wsdl(SPLIT_WSDL, [{"name": "typy.xsd", "text": "<html/>"}])
    with pytest.raises(DomainError, match="500 KB"):
        contract.from_wsdl(SPLIT_WSDL, [{"name": "typy.xsd", "text": "x" * 500_001}])


def test_types_extending_each_other_do_not_run_forever():
    kinds = "".join(
        f'<xs:complexType name="T{i}">'
        + f'<xs:complexContent><xs:extension base="t:T{(i + 1) % 6}"/></xs:complexContent>' * 40
        + "</xs:complexType>"
        for i in range(6)
    )
    bomb = TYPES.replace('name="Klient"', 'name="Inny"').replace(
        "</xs:schema>", f"{kinds}</xs:schema>"
    )
    bomb = bomb.replace("<xs:schema ", '<xs:schema xmlns:t="urn:typy" ')
    order = ORDER.replace('type="t:Klient"', 'type="t:T0"')
    files = [{"name": "zamowienie.xsd", "text": order}, {"name": "typy.xsd", "text": bomb}]
    with pytest.raises(DomainError, match="złożony"):
        contract.from_wsdl(SPLIT_WSDL, files)


async def test_receiver_serves_its_xsd_files(client):
    config = {"contract": {"source": "wsdl", "wsdl": SPLIT_WSDL, "xsd": FILES}}
    r = await client.post(
        "/api/trigger-services",
        json={"name": "X", "kind": "soap", "event_name": "x", "config": config},
    )
    assert r.status_code == 201, r.text
    body = r.json()
    path = body["hook_path"]
    assert "wsdl" not in body["config"]["contract"] and "xsd" not in body["config"]["contract"]
    one = (await client.get(f"/api/trigger-services/{body['id']}")).json()
    assert len(one["config"]["contract"]["xsd"]) == 2
    listed = (await client.get("/api/trigger-services")).json()["items"][0]
    assert "xsd" not in listed["config"]["contract"]

    r = await client.get(f"{path}?xsd=2")
    assert r.status_code == 200 and "Klient" in r.text
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert (await client.get(f"{path}?xsd=9")).status_code == 404
