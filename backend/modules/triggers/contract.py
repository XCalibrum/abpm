# SPDX-License-Identifier: LicenseRef-ABPM
"""Kontrakt odbiornika SOAP: operacje wyklikane w XBPM (z nich powstaje WSDL) albo własny WSDL (z niego powstają
operacje). Kontrakt sprawdza przychodzące koperty, nadaje polom typy i daje przykładową kopertę.

Zapis w ``config["contract"]``: ``{source: manual|wsdl, namespace, operations: [{name, namespace, response, fields:
[{name, type, required, many, fields}]}], wsdl?}``.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any
from xml.sax.saxutils import escape, quoteattr

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from app.core.errors import DomainError
from modules.triggers.soap import SOAP11, SOAP12

TYPES = ("string", "integer", "number", "boolean", "date", "datetime", "object")
MAX_WSDL = 500_000
MAX_OPERATIONS = 100
MAX_FIELDS = 200
MAX_DEPTH = 6

_XSD = {"datetime": "dateTime", "number": "decimal"}
_FROM_XSD = {
    **dict.fromkeys(("int", "integer", "long", "short", "byte"), "integer"),
    **dict.fromkeys(("unsignedInt", "unsignedLong", "positiveInteger"), "integer"),
    "nonNegativeInteger": "integer",
    **dict.fromkeys(("decimal", "double", "float"), "number"),
    "boolean": "boolean",
    "date": "date",
    "dateTime": "datetime",
}
_EXAMPLES = {
    "string": "tekst",
    "integer": 1,
    "number": 1.5,
    "boolean": True,
    "date": "2026-01-15",
    "datetime": "2026-01-15T10:00:00",
}
_NAME = re.compile(r"[^\W\d][\w.\-]{0,99}")


def _invalid(message: str) -> DomainError:
    return DomainError("triggers.soap_contract", message, status_code=422)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _named(raw: Any, what: str) -> str:
    name = str(raw or "").strip()
    if not _NAME.fullmatch(name):
        raise _invalid(f"Niepoprawna nazwa {what}: „{name}”. Użyj liter, cyfr i _, bez spacji.")
    return name


def _clean_fields(raw: Any, depth: int, budget: list[int]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            raise _invalid("Pole operacji musi być obiektem.")
        name = _named(item.get("name"), "pola")
        kind = str(item.get("type") or "string")
        if kind not in TYPES:
            raise _invalid(f"Nieznany typ pola „{name}”: {kind}.")
        if name in seen:
            raise _invalid(f"Pole „{name}” występuje dwa razy.")
        seen.add(name)
        budget[0] -= 1
        if budget[0] < 0:
            raise _invalid(f"Za dużo pól (najwyżej {MAX_FIELDS} w operacji).")
        field: dict[str, Any] = {
            "name": name,
            "type": kind,
            "required": bool(item.get("required")),
            "many": bool(item.get("many")),
        }
        if kind == "object":
            nested = item.get("fields") if depth < MAX_DEPTH else []
            field["fields"] = _clean_fields(nested, depth + 1, budget)
        out.append(field)
    return out


def clean(raw: Any) -> dict[str, Any] | None:
    """Kontrakt z formularza albo od agenta. ``None``, gdy odbiornik ma przyjmować dowolną kopertę."""
    if not isinstance(raw, dict):
        return None
    if raw.get("source") == "wsdl" or (raw.get("wsdl") and not raw.get("operations")):
        return from_wsdl(str(raw.get("wsdl") or ""))
    listed = raw.get("operations") or []
    if not listed:
        return None
    if not isinstance(listed, list) or len(listed) > MAX_OPERATIONS:
        raise _invalid(f"Najwyżej {MAX_OPERATIONS} operacji.")
    namespace = str(raw.get("namespace") or "").strip()[:200] or "urn:xbpm:triggers"
    operations: list[dict[str, Any]] = []
    for item in listed:
        if not isinstance(item, dict):
            raise _invalid("Operacja musi być obiektem.")
        name = _named(item.get("name"), "operacji")
        if any(o["name"] == name for o in operations):
            raise _invalid(f"Operacja „{name}” występuje dwa razy.")
        operations.append(
            {
                "name": name,
                "namespace": namespace,
                "response": f"{name}Response",
                "fields": _clean_fields(item.get("fields"), 1, [MAX_FIELDS]),
            }
        )
    return {"source": "manual", "namespace": namespace, "operations": operations}


class _Schema:
    """Elementy i typy z ``<types>`` pliku WSDL (bez dociągania plików z ``import``)."""

    def __init__(self, root: Any) -> None:
        self.elements: dict[str, tuple[Any, str]] = {}
        self.complex: dict[str, Any] = {}
        self.simple: dict[str, str] = {}
        for schema in (x for x in root.iter() if _local(x.tag) == "schema"):
            ns = schema.get("targetNamespace", "")
            for node in schema:
                name = node.get("name", "")
                if _local(node.tag) == "element":
                    self.elements.setdefault(name, (node, ns))
                elif _local(node.tag) == "complexType":
                    self.complex.setdefault(name, node)
                elif _local(node.tag) == "simpleType":
                    base = next((r.get("base", "") for r in node if r.get("base")), "")
                    self.simple.setdefault(name, _FROM_XSD.get(base.split(":")[-1], "string"))

    def fields(
        self, node: Any, depth: int, trail: tuple[str, ...], budget: list[int]
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for child, optional in self._children(node, trail):
            if budget[0] <= 0:
                break
            budget[0] -= 1
            target = child
            if ref := child.get("ref", "").split(":")[-1]:
                target = self.elements.get(ref, (child, ""))[0]
            name = child.get("name") or ref
            if not name or not _NAME.fullmatch(name) or any(f["name"] == name for f in out):
                continue
            type_name = target.get("type", "").split(":")[-1]
            field: dict[str, Any] = {
                "name": name,
                "type": "string",
                "required": child.get("minOccurs", "1") != "0" and not optional,
                "many": child.get("maxOccurs", "1") not in ("0", "1"),
            }
            inline = next((c for c in target if _local(c.tag) == "complexType"), None)
            if inline is None and type_name in self.complex and type_name not in trail:
                inline = self.complex[type_name]
            if inline is not None:
                field["type"] = "object"
                field["fields"] = (
                    self.fields(inline, depth + 1, (*trail, type_name), budget)
                    if depth < MAX_DEPTH
                    else []
                )
            elif type_name in self.simple:
                field["type"] = self.simple[type_name]
            elif type_name:
                field["type"] = _FROM_XSD.get(type_name, "string")
            else:
                base = next((r.get("base", "") for r in target.iter() if r.get("base")), "")
                field["type"] = _FROM_XSD.get(base.split(":")[-1], "string")
            out.append(field)
        return out

    def _children(
        self, node: Any, trail: tuple[str, ...], optional: bool = False
    ) -> Iterator[tuple[Any, bool]]:
        """Bezpośrednie pola typu: sequence, all, choice (pola nieobowiązkowe) i rozszerzenie typu bazowego."""
        for child in node:
            tag = _local(child.tag)
            if tag == "element":
                yield child, optional
                continue
            if tag == "extension":
                base = child.get("base", "").split(":")[-1]
                if base in self.complex and base not in trail and len(trail) < MAX_DEPTH:
                    yield from self._children(self.complex[base], (*trail, base), optional)
            yield from self._children(
                child, trail, optional or tag == "choice" or child.get("minOccurs") == "0"
            )


def from_wsdl(text: str) -> dict[str, Any]:
    """Operacje z własnego WSDL (document/literal i rpc). Plik zostaje zapisany i tak jest potem wystawiany."""
    text = text.lstrip("﻿ \t\r\n")
    if not text:
        raise _invalid("Wklej WSDL albo wskaż plik.")
    if len(text.encode()) > MAX_WSDL:
        raise _invalid("Plik WSDL jest zbyt duży (najwyżej 500 KB).")
    try:
        root = ElementTree.fromstring(text.encode())
    except (ElementTree.ParseError, DefusedXmlException, RecursionError, ValueError) as exc:
        raise _invalid("Nie udało się odczytać pliku WSDL.") from exc
    if _local(root.tag) != "definitions":
        raise _invalid("To nie wygląda na definicję WSDL (brak „definitions”).")
    target = root.get("targetNamespace", "")
    schema = _Schema(root)
    messages = {
        m.get("name", ""): [p for p in m if _local(p.tag) == "part"]
        for m in root
        if _local(m.tag) == "message"
    }

    def parts_of(op: Any, side: str) -> list[Any]:
        ref = next((c.get("message", "") for c in op if _local(c.tag) == side), "")
        return messages.get(ref.split(":")[-1], [])

    operations: list[dict[str, Any]] = []
    for port in (x for x in root if _local(x.tag) == "portType"):
        for op in (o for o in port if _local(o.tag) == "operation"):
            name = op.get("name", "")
            if not _NAME.fullmatch(name) or len(operations) >= MAX_OPERATIONS:
                continue
            parts, output = parts_of(op, "input"), parts_of(op, "output")
            element = parts[0].get("element", "").split(":")[-1] if len(parts) == 1 else ""
            namespace, budget = target, [MAX_FIELDS]
            if element in schema.elements:  # document/literal: element opakowujący
                node, namespace = schema.elements[element]
                holder = next((c for c in node if _local(c.tag) == "complexType"), None)
                if holder is None:
                    holder = schema.complex.get(node.get("type", "").split(":")[-1])
                fields = schema.fields(holder, 1, (), budget) if holder is not None else []
                wrapper = element
            else:  # rpc: każda część wiadomości to osobne pole
                wrapper = name
                fields = []
                for part in parts:
                    kind = part.get("type", "").split(":")[-1]
                    field: dict[str, Any] = {
                        "name": part.get("name", ""),
                        "type": _FROM_XSD.get(kind, "string"),
                        "required": True,
                        "many": False,
                    }
                    if kind in schema.complex:
                        field["type"] = "object"
                        field["fields"] = schema.fields(schema.complex[kind], 2, (kind,), budget)
                    if _NAME.fullmatch(field["name"]):
                        fields.append(field)
            response = output[0].get("element", "").split(":")[-1] if len(output) == 1 else ""
            if any(o["name"] == wrapper for o in operations):
                continue
            operations.append(
                {
                    "name": wrapper,
                    "namespace": namespace or "urn:xbpm:triggers",
                    "response": response or f"{name}Response",
                    "fields": fields,
                }
            )
    if not operations:
        raise _invalid("Nie znaleziono operacji w pliku WSDL.")
    return {"source": "wsdl", "namespace": target, "operations": operations, "wsdl": text}


def operation(contract: dict[str, Any], name: str) -> dict[str, Any] | None:
    return next((o for o in contract["operations"] if o["name"] == name), None)


def _scalar(kind: str, value: Any, path: str) -> Any:
    text = str(value).strip()
    if kind == "integer" and re.fullmatch(r"[+-]?\d{1,30}", text):
        return int(text)
    if kind == "number" and re.fullmatch(r"[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d{1,3})?", text):
        return float(text)
    if kind == "boolean" and text in ("true", "false", "1", "0"):
        return text in ("true", "1")
    if kind == "date" and re.fullmatch(r"\d{4}-\d{2}-\d{2}(Z|[+-]\d{2}:\d{2})?", text):
        return text
    if kind == "datetime" and re.match(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", text):
        return text
    if kind == "string" and not isinstance(value, dict | list):
        return str(value)
    raise ValueError(
        f"Pole „{path}” ma niepoprawną wartość (oczekiwany typ {_XSD.get(kind, kind)})."
    )


def apply(fields: list[dict[str, Any]], value: Any, path: str = "") -> dict[str, Any]:
    """Wartości z koperty (same teksty) w typach z kontraktu. ``ValueError`` przy braku pola albo złej wartości.
    Pola spoza kontraktu przechodzą bez zmian."""
    if value in ("", None):
        value = {}
    if not isinstance(value, dict):
        raise ValueError(f"„{path or 'operacja'}” powinno mieć elementy potomne.")
    out = dict(value)
    for f in fields:
        name, where = f["name"], f"{path}.{f['name']}" if path else f["name"]
        got = value.get(name)
        items = got if isinstance(got, list) else [] if name not in value else [got]
        # pusty element: dla tekstu to pusty napis, dla reszty brak wartości
        items = [x for x in items if x is not None and (x != "" or f["type"] == "string")]
        if not items:
            if f["required"]:
                raise ValueError(f"Brak pola „{where}”.")
            out.pop(name, None)
            continue
        if f["type"] == "object":
            done = [apply(f.get("fields", []), x, where) for x in items]
        else:
            done = [_scalar(f["type"], x, where) for x in items]
        if not f["many"] and len(done) > 1:
            raise ValueError(f"Pole „{where}” może wystąpić tylko raz.")
        out[name] = done if f["many"] else done[0]
    return out


def example(fields: list[dict[str, Any]]) -> dict[str, Any]:
    """Przykładowy ładunek zgodny z polami (przykład usługi i treść testu)."""
    out: dict[str, Any] = {}
    for f in fields:
        value = example(f.get("fields", [])) if f["type"] == "object" else _EXAMPLES[f["type"]]
        out[f["name"]] = [value] if f["many"] else value
    return out


def sample(contract: dict[str, Any]) -> dict[str, Any]:
    """Pola wszystkich operacji razem: drzewo danych startu procesu."""
    out: dict[str, Any] = {}
    for op in contract["operations"]:
        out.update(example(op["fields"]))
    return out


def _xml(name: str, value: Any) -> str:
    if isinstance(value, list):
        return "".join(_xml(name, v) for v in value)
    if isinstance(value, dict):
        inner = "".join(_xml(k, v) for k, v in value.items())
    elif isinstance(value, bool):
        inner = "true" if value else "false"
    else:
        inner = escape(str(value))
    return f"<{name}>{inner}</{name}>"


def example_envelope(op: dict[str, Any]) -> str:
    inner = "".join(f"\n      {_xml(k, v)}" for k, v in example(op["fields"]).items())
    return (
        f'<?xml version="1.0" encoding="utf-8"?>\n<soap:Envelope xmlns:soap="{SOAP11}">\n  <soap:Body>\n'
        f"    <{op['name']} xmlns={quoteattr(op['namespace'])}>{inner}\n    </{op['name']}>\n"
        "  </soap:Body>\n</soap:Envelope>"
    )


def _xsd_element(f: dict[str, Any]) -> str:
    attrs = f'name="{f["name"]}"'
    if not f["required"]:
        attrs += ' minOccurs="0"'
    if f["many"]:
        attrs += ' maxOccurs="unbounded"'
    if f["type"] != "object":
        return f'<xs:element {attrs} type="xs:{_XSD.get(f["type"], f["type"])}"/>'
    return f"<xs:element {attrs}>{_xsd_complex(f.get('fields', []))}</xs:element>"


def _xsd_complex(fields: list[dict[str, Any]]) -> str:
    inner = "".join(_xsd_element(f) for f in fields)
    return f"<xs:complexType><xs:sequence>{inner}</xs:sequence></xs:complexType>"


def _generate(contract: dict[str, Any], service_name: str, address: str) -> str:
    ns = quoteattr(contract["namespace"])
    ack = [
        {"name": "eventId", "type": "string", "required": True, "many": False},
        {"name": "duplicate", "type": "boolean", "required": True, "many": False},
    ]
    types, messages, abstract = "", "", ""
    bindings: dict[str, str] = {"11": "", "12": ""}
    for op in contract["operations"]:
        name = op["name"]
        types += f'<xs:element name="{name}">{_xsd_complex(op["fields"])}</xs:element>'
        types += f'<xs:element name="{name}Response">{_xsd_complex(ack)}</xs:element>'
        messages += (
            f'<message name="{name}Input"><part name="parameters" element="tns:{name}"/></message>'
            f'<message name="{name}Output"><part name="parameters" element="tns:{name}Response"/></message>'
        )
        abstract += (
            f'<operation name="{name}"><input message="tns:{name}Input"/>'
            f'<output message="tns:{name}Output"/></operation>'
        )
        action = quoteattr(f"{contract['namespace']}#{name}")
        for version in bindings:
            prefix = "soap" if version == "11" else "soap12"
            bindings[version] += (
                f'<operation name="{name}"><{prefix}:operation soapAction={action}/>'
                f'<input><{prefix}:body use="literal"/></input>'
                f'<output><{prefix}:body use="literal"/></output></operation>'
            )
    title = re.sub(r"[^\w]", "_", service_name) or "Service"
    if not _NAME.fullmatch(title):
        title = f"_{title}"
    location = quoteattr(address)
    transport = "http://schemas.xmlsoap.org/soap/http"
    out = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        f'<definitions name="{title}" targetNamespace={ns} xmlns="http://schemas.xmlsoap.org/wsdl/" '
        'xmlns:soap="http://schemas.xmlsoap.org/wsdl/soap/" '
        'xmlns:soap12="http://schemas.xmlsoap.org/wsdl/soap12/" '
        f'xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:tns={ns}>\n'
        f'<types><xs:schema targetNamespace={ns} elementFormDefault="qualified">{types}</xs:schema></types>\n'
        f'{messages}\n<portType name="Events">{abstract}</portType>\n'
    )
    for version, prefix in (("11", "soap"), ("12", "soap12")):
        out += (
            f'<binding name="Events{version}" type="tns:Events">'
            f'<{prefix}:binding style="document" transport="{transport}"/>{bindings[version]}</binding>\n'
        )
    ports = "".join(
        f'<port name="Events{v}" binding="tns:Events{v}"><{p}:address location={location}/></port>'
        for v, p in (("11", "soap"), ("12", "soap12"))
    )
    return f'{out}<service name="{title}">{ports}</service>\n</definitions>\n'


def wsdl(contract: dict[str, Any], service_name: str, address: str) -> str:
    """WSDL odbiornika. Własny plik wychodzi bez zmian poza adresem usługi."""
    if contract["source"] != "wsdl":
        return _generate(contract, service_name, address)
    return re.sub(
        r"""(<(?:[\w\-]+:)?address\b[^>]*?\blocation\s*=\s*)("[^"]*"|'[^']*')""",
        lambda m: m.group(1) + quoteattr(address),
        contract["wsdl"],
    )


__all__ = [
    "SOAP11",
    "SOAP12",
    "apply",
    "clean",
    "example",
    "example_envelope",
    "from_wsdl",
    "operation",
    "sample",
    "wsdl",
]
