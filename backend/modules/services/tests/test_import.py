# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import json

import pytest

from app.core.errors import DomainError
from modules.services import OperationDef, import_definition

OPENAPI = {
    "openapi": "3.0.3",
    "info": {"title": "Sklep"},
    "servers": [{"url": "https://{env}.sklep.pl/api", "variables": {"env": {"default": "prod"}}}],
    "paths": {
        "/orders/{orderId}": {
            "parameters": [{"name": "orderId", "in": "path", "schema": {"type": "string"}}],
            "get": {
                "operationId": "getOrder",
                "summary": "Pobierz zamówienie",
                "parameters": [
                    {"$ref": "#/components/parameters/Expand"},
                    {"name": "X-Tenant", "in": "header", "schema": {"type": "string"}},
                    {"name": "Authorization", "in": "header"},
                ],
            },
            "put": {
                "operationId": "updateOrder",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {"schema": {"$ref": "#/components/schemas/Order"}}
                    },
                },
            },
        },
        "/orders": {"post": {"summary": "Nowe", "requestBody": {"content": {"text/csv": {}}}}},
    },
    "components": {
        "parameters": {"Expand": {"name": "expand", "in": "query", "schema": {"type": "boolean"}}},
        "schemas": {
            "Order": {
                "type": "object",
                "required": ["id"],
                "properties": {
                    "id": {"type": "string"},
                    "parent": {"$ref": "#/components/schemas/Order"},
                },
            }
        },
    },
}


def test_openapi3_with_refs_server_variables_and_json_schema():
    r = import_definition(json.dumps(OPENAPI))
    assert r["format"] == "openapi" and r["title"] == "Sklep"
    assert r["base_url"] == "https://prod.sklep.pl/api"
    ops = r["operations"]
    assert set(ops) == {"get_order", "update_order", "post_orders"}
    get = OperationDef.model_validate(ops["get_order"])
    assert get.read_only and get.method == "GET" and get.title == "Pobierz zamówienie"
    names = {p.name: p for p in get.params}
    assert set(names) == {
        "orderId",
        "expand",
        "X-Tenant",
    }  # Authorization pominięty (poświadczenie)
    assert names["orderId"].required and names["expand"].schema_ == {"type": "boolean"}
    schema = get.input_schema()
    assert schema["required"] == ["orderId"] and "body" not in schema["properties"]
    upd = OperationDef.model_validate(ops["update_order"])
    assert not upd.read_only and upd.body_required
    body = upd.input_schema()["properties"]["body"]
    assert body["required"] == ["id"]
    assert body["properties"]["parent"] == {"type": "object"}  # cykl $ref przerwany
    assert ops["post_orders"]["body_schema"] is None  # tylko JSON jest obsługiwany


def test_swagger2_yaml_with_body_parameter():
    text = """
swagger: "2.0"
info: {title: Stary}
host: api.example.com
basePath: /v1
schemes: [http]
paths:
  /pets/{id}:
    delete:
      operationId: deletePet
      parameters:
        - {name: id, in: path, required: true, type: integer}
        - {name: reason, in: query, type: string, enum: [a, b]}
  /pets:
    post:
      operationId: addPet
      parameters:
        - {name: pet, in: body, required: true, schema: {type: object, properties: {name: {type: string}}}}
"""
    r = import_definition(text)
    assert r["format"] == "swagger2" and r["base_url"] == "http://api.example.com/v1"
    delete = OperationDef.model_validate(r["operations"]["delete_pet"])
    assert {p.name: p.schema_ for p in delete.params} == {
        "id": {"type": "integer"},
        "reason": {"type": "string", "enum": ["a", "b"]},
    }
    add = OperationDef.model_validate(r["operations"]["add_pet"])
    assert add.body_required and add.body_schema == {
        "type": "object",
        "properties": {"name": {"type": "string"}},
    }


WSDL = """<?xml version="1.0"?>
<definitions name="Kursy" targetNamespace="urn:kursy" xmlns="http://schemas.xmlsoap.org/wsdl/"
  xmlns:soap12="http://schemas.xmlsoap.org/wsdl/soap12/" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:tns="urn:kursy">
  <types><xs:schema><xs:element name="GetRate"><xs:complexType><xs:sequence>
    <xs:element name="currency" type="xs:string"/><xs:element name="date" type="xs:string"/>
  </xs:sequence></xs:complexType></xs:element></xs:schema></types>
  <message name="GetRateIn"><part name="parameters" element="tns:GetRate"/></message>
  <message name="SetRateIn"><part name="value"/></message>
  <portType name="P"><operation name="GetRate"><input message="tns:GetRateIn"/></operation>
    <operation name="SetRate"><input message="tns:SetRateIn"/></operation></portType>
  <binding name="B" type="tns:P"><soap12:binding/><operation name="GetRate"><soap12:operation soapAction="urn:GetRate"/></operation></binding>
  <service name="S"><port name="p"><soap12:address location="https://kursy.example/soap"/></port></service>
</definitions>"""


def test_wsdl_document_literal_fields_and_soap12():
    r = import_definition(WSDL)
    assert r["format"] == "wsdl" and r["base_url"] == "https://kursy.example/soap"
    get = OperationDef.model_validate(r["operations"]["get_rate"])
    assert get.soap is not None and get.soap.version == "1.2" and get.soap.action == "urn:GetRate"
    assert get.soap.operation == "GetRate" and get.read_only
    assert set(get.input_schema()["properties"]["body"]["properties"]) == {"currency", "date"}
    assert not OperationDef.model_validate(r["operations"]["set_rate"]).read_only


@pytest.mark.parametrize(
    ("text", "fragment"),
    [
        ("", "Wklej definicję"),
        ('{"a": 1}', "Nie rozpoznano"),
        ("<html><body/></html>", "WSDL"),
        ("<definitions", "WSDL"),
        ("key: [unclosed", "Nie udało się odczytać"),
    ],
)
def test_unreadable_definitions_give_human_errors(text, fragment):
    with pytest.raises(DomainError) as exc:
        import_definition(text)
    assert fragment in exc.value.message and exc.value.status_code == 422


def test_xml_bombs_are_refused():
    bomb = '<?xml version="1.0"?><!DOCTYPE d [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]><definitions>&b;</definitions>'
    with pytest.raises(DomainError):
        import_definition(bomb)
