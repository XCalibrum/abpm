# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import asyncio

import pytest

from modules.triggers import soap
from modules.triggers.tests.test_triggers import _runs, _setup

ENVELOPE = """<?xml version="1.0" encoding="utf-8"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/"
                  xmlns:z="urn:proba:zgloszenia" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <soapenv:Header/>
  <soapenv:Body>
    <z:PrzyjmijZgloszenie>
      <z:zrodlo>SOAP</z:zrodlo>
      <z:korelacja>E2E-0001</z:korelacja>
      <z:dane>
        <z:klient>ACME</z:klient>
        <z:kwota>1200.50</z:kwota>
        <z:sztuk>3</z:sztuk>
        <z:pilne>true</z:pilne>
        <z:pesel>01234567890</z:pesel>
        <z:uwagi xsi:nil="true"/>
        <z:pozycja>A</z:pozycja>
        <z:pozycja>B</z:pozycja>
      </z:dane>
    </z:PrzyjmijZgloszenie>
  </soapenv:Body>
</soapenv:Envelope>"""

SOAP12 = """<env:Envelope xmlns:env="http://www.w3.org/2003/05/soap-envelope">
<env:Body><Ping><id>7</id></Ping></env:Body></env:Envelope>"""


def test_envelope_unwraps_to_the_same_json_as_webhook():
    op, payload, ns = soap.parse_envelope(ENVELOPE.encode())
    assert op == "PrzyjmijZgloszenie" and ns == soap.SOAP11
    assert payload == {
        "zrodlo": "SOAP",
        "korelacja": "E2E-0001",
        "dane": {
            "klient": "ACME",
            "kwota": 1200.5,
            "sztuk": 3,
            "pilne": True,
            "pesel": "01234567890",  # wiodące zero: tekst, nie liczba
            "uwagi": None,
            "pozycja": ["A", "B"],
        },
    }


def test_soap12_and_fault_shapes():
    op, payload, ns = soap.parse_envelope(SOAP12.encode())
    assert (op, payload, ns) == ("Ping", {"id": 7}, soap.SOAP12)
    assert "<soap:Value>soap:Sender</soap:Value>" in soap.fault_envelope(ns, "x")
    assert "<faultcode>soap:Client</faultcode>" in soap.fault_envelope("", "a < b")
    assert "a &lt; b" in soap.fault_envelope("", "a < b")
    assert soap.content_type(ns).startswith("application/soap+xml")


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"<nie-xml",
        b"<a/>",
        b'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"/>',
        b'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body/></s:Envelope>',
        b'<!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>',
    ],
)
def test_bad_envelopes_are_rejected(body: bytes):
    with pytest.raises(soap.SoapError):
        soap.parse_envelope(body)


async def _soap_service(client, event: str = "nowe_zgloszenie") -> dict:
    r = await client.post(
        "/api/trigger-services", json={"name": "Wnioski SOAP", "kind": "soap", "event_name": event}
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_soap_receiver_starts_process_and_answers_with_envelope(client, container):
    await _setup(client, container, {"kind": "event", "event": "nowe_zgloszenie"})
    svc = await _soap_service(client)
    assert svc["hook_path"] == f"/api/soap/{svc['token']}"
    headers = {"Content-Type": "text/xml; charset=utf-8", "Idempotency-Key": "k-1"}
    r = await client.post(svc["hook_path"], content=ENVELOPE.encode(), headers=headers)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/xml")
    assert "<PrzyjmijZgloszenieResponse" in r.text and "<duplicate>false</duplicate>" in r.text
    again = await client.post(svc["hook_path"], content=ENVELOPE.encode(), headers=headers)
    assert "<duplicate>true</duplicate>" in again.text
    await asyncio.sleep(0.3)
    await container.triggers.retry_pending()
    runs = await _runs(client)
    assert len(runs) == 1
    events = (await client.get(f"/api/trigger-services/{svc['id']}/events")).json()["items"]
    assert len(events) == 1 and events[0]["payload"]["korelacja"] == "E2E-0001"
    # adres można pokazać ponownie i obrócić token
    shown = (await client.get(f"/api/trigger-services/{svc['id']}/token")).json()
    assert shown["hook_path"] == svc["hook_path"]
    rotated = (await client.post(f"/api/trigger-services/{svc['id']}/token")).json()
    assert rotated["hook_path"].startswith("/api/soap/")
    old = await client.post(svc["hook_path"], content=ENVELOPE.encode())
    assert old.status_code == 404 and "<faultstring>" in old.text


async def test_bad_xml_is_422_fault_and_rejected_trace(client, container):
    await _setup(client, container, {"kind": "event", "event": "nowe_zgloszenie"})
    svc = await _soap_service(client)
    r = await client.post(
        svc["hook_path"], content=b"<nie-xml", headers={"Content-Type": "text/xml"}
    )
    assert r.status_code == 422 and "nie jest poprawnym XML" in r.text
    events = (await client.get(f"/api/trigger-services/{svc['id']}/events")).json()["items"]
    # ślad zostaje: odrzucone żądanie z powodem i treścią, bez przebiegu
    assert [e["status"] for e in events] == ["rejected"]
    assert "XML" in events[0]["error"] and events[0]["payload"] == {"value": "<nie-xml"}
    assert await _runs(client) == []


async def test_webhook_token_does_not_open_soap_endpoint(client, container):
    hook = (
        await client.post(
            "/api/trigger-services", json={"name": "Hook", "kind": "webhook", "event_name": "x"}
        )
    ).json()
    r = await client.post(f"/api/soap/{hook['token']}", content=ENVELOPE.encode())
    assert r.status_code == 404
