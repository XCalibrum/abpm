# SPDX-License-Identifier: LicenseRef-ABPM
"""Kontrakt odbiornika SOAP: operacje wyklikane w XBPM (z nich powstaje WSDL) albo własny WSDL (z niego powstają
operacje). Kontrakt sprawdza przychodzące koperty, nadaje polom typy i daje przykładową kopertę.

Zapis w ``config["contract"]``: ``{source: manual|wsdl, namespace, operations: [{name, namespace, response, fields:
[{name, type, required, many, fields}]}], wsdl?}``.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape, quoteattr, unescape

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from app.core.errors import DomainError
from modules.triggers.soap import SOAP11, SOAP12

TYPES = ("string", "integer", "number", "boolean", "date", "datetime", "object")
MAX_WSDL = 500_000
MAX_XSD_FILES = 30
MAX_XSD_TOTAL = 2_000_000
MAX_STEPS = 100_000
XSD = "http://www.w3.org/2001/XMLSchema"
#: znane schematy, do których pliki WSDL często się odwołują, a nic z nich nie czytamy
_STANDARD = (
    XSD,
    "http://www.w3.org/XML/1998/namespace",
    "http://schemas.xmlsoap.org/soap/encoding/",
)
_FILE = re.compile(r"[\w .\-()]{1,120}")
_IMPORT_TAG = re.compile(
    r"""<(?:[\w.\-]+:)?(?:import|include|redefine)\b(?:[^>"']|"[^"]*"|'[^']*')*>"""
)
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
        return from_wsdl(str(raw.get("wsdl") or ""), raw.get("xsd"))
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


def _parse(text: str, what: str) -> tuple[Any, dict[Any, dict[str, str]]]:
    """XML od użytkownika: bez DTD i encji (XXE, „billion laughs”). Zwraca korzeń i prefiksy przestrzeni nazw
    widoczne w każdym elemencie (``ElementTree`` sam ich nie pamięta)."""
    scopes: list[dict[str, str]] = [{}]
    pending: dict[str, str] = {}
    seen: dict[Any, dict[str, str]] = {}
    root = None
    try:
        events = ElementTree.iterparse(
            BytesIO(text.encode()), events=("start-ns", "start", "end"), forbid_dtd=True
        )
        for event, item in events:
            if event == "start-ns":
                pending[item[0]] = item[1]
            elif event == "start":
                scopes.append({**scopes[-1], **pending} if pending else scopes[-1])
                pending = {}
                seen[item] = scopes[-1]
                root = item if root is None else root
            else:
                scopes.pop()
    except (ElementTree.ParseError, DefusedXmlException, RecursionError, ValueError) as exc:
        raise _invalid(f"Nie udało się odczytać pliku {what}.") from exc
    return root, seen


def _find(location: str | None, namespace: str | None, files: list[dict[str, str]]) -> int | None:
    """Wgrany plik XSD, o który prosi ``import`` albo ``include``: po nazwie z ``schemaLocation``, a gdy się nie
    zgadza (np. ``?xsd=1``), po jedynej pasującej przestrzeni nazw. Adres z pliku nigdy nie jest pobierany."""
    if location:
        base = location.replace("\\", "/").rstrip("/").split("/")[-1].casefold()
        for i, f in enumerate(files):
            if f["name"].casefold() == base:
                return i
    if namespace is not None:
        matching = [i for i, f in enumerate(files) if f["namespace"] == namespace]
        if len(matching) == 1:
            return matching[0]
    return None


Key = tuple[str, str]


class _Schema:
    """Elementy i typy z ``<types>`` pliku WSDL i z wgranych plików XSD."""

    def __init__(self) -> None:
        self.elements: dict[Key, tuple[Any, str]] = {}
        self.complex: dict[Key, Any] = {}
        self.simple: dict[Key, str] = {}
        self.scope: dict[Any, dict[str, str]] = {}
        self.home: dict[Any, str] = {}
        self.steps = 0

    def add(self, root: Any, scope: dict[Any, dict[str, str]], inherited: str = "") -> None:
        """``inherited``: przestrzeń pliku bez ``targetNamespace`` dołączonego przez ``include``."""
        self.scope.update(scope)
        for schema in (x for x in root.iter() if _local(x.tag) == "schema"):
            ns = schema.get("targetNamespace", inherited)
            for node in schema.iter():
                self.home[node] = ns
            for node in schema:
                key = (ns, node.get("name", ""))
                if _local(node.tag) == "element":
                    self.elements.setdefault(key, (node, ns))
                elif _local(node.tag) == "complexType":
                    self.complex.setdefault(key, node)
                elif _local(node.tag) == "simpleType":
                    base = next((r.get("base", "") for r in node if r.get("base")), "")
                    self.simple.setdefault(key, _FROM_XSD.get(base.split(":")[-1], "string"))

    def key(self, node: Any, value: str) -> Key:
        """Nazwa z prefiksem (``tns:Klient``) widziana z elementu ``node``."""
        prefix, _, local = value.rpartition(":")
        ns = self.scope.get(node, {}).get(prefix, "")
        return (ns or ("" if prefix else self.home.get(node, "")), local)

    def find(self, table: dict[Key, Any], key: Key) -> tuple[Key, Any] | None:
        if not key[1] or key[0] == XSD:
            return None
        if key in table:
            return key, table[key]
        same = [k for k in table if k[1] == key[1]]
        return (same[0], table[same[0]]) if len(same) == 1 else None

    def fields(
        self, node: Any, depth: int, trail: tuple[Key, ...], budget: list[int]
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for child, optional in self._children(node, trail):
            if budget[0] <= 0:
                break
            budget[0] -= 1
            target, ref = child, child.get("ref", "")
            if ref and (found := self.find(self.elements, self.key(child, ref))):
                target = found[1][0]
            name = child.get("name") or ref.split(":")[-1]
            if not name or not _NAME.fullmatch(name) or any(f["name"] == name for f in out):
                continue
            type_name = target.get("type", "")
            key = self.key(target, type_name)
            field: dict[str, Any] = {
                "name": name,
                "type": "string",
                "required": child.get("minOccurs", "1") != "0" and not optional,
                "many": child.get("maxOccurs", "1") not in ("0", "1"),
            }
            inline = next((c for c in target if _local(c.tag) == "complexType"), None)
            if inline is None and (found := self.find(self.complex, key)) and found[0] not in trail:
                key, inline = found
            if inline is not None:
                field["type"] = "object"
                field["fields"] = (
                    self.fields(inline, depth + 1, (*trail, key), budget)
                    if depth < MAX_DEPTH
                    else []
                )
            elif simple := self.find(self.simple, key):
                field["type"] = simple[1]
            elif type_name:
                field["type"] = _FROM_XSD.get(key[1], "string")
            else:
                base = next((r.get("base", "") for r in target.iter() if r.get("base")), "")
                field["type"] = _FROM_XSD.get(base.split(":")[-1], "string")
            out.append(field)
        return out

    def _children(
        self, node: Any, trail: tuple[Key, ...], optional: bool = False
    ) -> Iterator[tuple[Any, bool]]:
        """Bezpośrednie pola typu: sequence, all, choice (pola nieobowiązkowe) i rozszerzenie typu bazowego."""
        for child in node:
            # typy rozszerzające się nawzajem po wiele razy mogłyby liczyć się godzinami
            self.steps += 1
            if self.steps > MAX_STEPS:
                raise _invalid("Schemat jest zbyt złożony.")
            tag = _local(child.tag)
            if tag == "element":
                yield child, optional
                continue
            if tag == "extension":
                found = self.find(self.complex, self.key(child, child.get("base", "")))
                if found and found[0] not in trail and len(trail) < MAX_DEPTH:
                    yield from self._children(found[1], (*trail, found[0]), optional)
            yield from self._children(
                child, trail, optional or tag == "choice" or child.get("minOccurs") == "0"
            )


def _clean_text(raw: Any, what: str) -> str:
    text = str(raw or "").lstrip("\ufeff \t\r\n")
    if len(text.encode()) > MAX_WSDL:
        raise _invalid(f"Plik {what} jest zbyt duży (najwyżej 500 KB).")
    return text


def _read_files(raw: Any) -> list[tuple[dict[str, str], Any, dict[Any, dict[str, str]]]]:
    listed = raw or []
    if not isinstance(listed, list) or len(listed) > MAX_XSD_FILES:
        raise _invalid(f"Najwyżej {MAX_XSD_FILES} plików XSD.")
    out: list[tuple[dict[str, str], Any, dict[Any, dict[str, str]]]] = []
    total = 0
    for item in listed:
        if not isinstance(item, dict):
            raise _invalid("Plik XSD to nazwa i treść.")
        name = str(item.get("name") or "").strip()
        if not _FILE.fullmatch(name):
            raise _invalid(f"Niepoprawna nazwa pliku XSD: „{name[:120]}”.")
        if any(f["name"].casefold() == name.casefold() for f, _, _ in out):
            raise _invalid(f"Plik „{name}” jest dodany dwa razy.")
        text = _clean_text(item.get("text"), name)
        total += len(text.encode())
        if total > MAX_XSD_TOTAL:
            raise _invalid("Pliki XSD są razem zbyt duże (najwyżej 2 MB).")
        root, scope = _parse(text, name)
        if _local(root.tag) != "schema":
            raise _invalid(f"Plik „{name}” nie jest schematem XSD.")
        entry = {"name": name, "namespace": root.get("targetNamespace", ""), "text": text}
        out.append((entry, root, scope))
    return out


def _schema_of(
    root: Any,
    scope: dict[Any, dict[str, str]],
    read: list[tuple[dict[str, str], Any, dict[Any, dict[str, str]]]],
) -> _Schema:
    """Jeden słownik typów z WSDL i plików XSD. Brakujący plik to błąd z jego nazwą."""
    files = [f for f, _, _ in read]
    inherited: dict[int, str] = {}
    missing: list[str] = []
    for doc in [root, *(r for _, r, _ in read)]:
        for block in (x for x in doc.iter() if _local(x.tag) == "schema"):
            for node in block:
                tag, location = _local(node.tag), node.get("schemaLocation")
                if tag not in ("import", "include", "redefine") or not location:
                    continue
                namespace = node.get("namespace") if tag == "import" else None
                index = _find(location, namespace, files)
                if index is None:
                    if namespace not in _STANDARD:
                        missing.append(location[:200])
                elif tag != "import" and not files[index]["namespace"]:
                    inherited[index] = block.get("targetNamespace", "")
    if missing:
        names = ", ".join(sorted(set(missing))[:10])
        raise _invalid(
            f"Brakuje plików XSD: {names}. Dodaj je razem z WSDL, XBPM niczego nie pobiera."
        )
    schema = _Schema()
    schema.add(root, scope)
    for i, (_, doc, doc_scope) in enumerate(read):
        schema.add(doc, doc_scope, inherited.get(i, ""))
    return schema


def from_wsdl(text: str, xsd: Any = None) -> dict[str, Any]:
    """Operacje z własnego WSDL (document/literal i rpc) i jego plików XSD. Pliki zostają zapisane i tak są potem
    wystawiane."""
    text = _clean_text(text, "WSDL")
    if not text:
        raise _invalid("Wklej WSDL albo wskaż plik.")
    root, scope = _parse(text, "WSDL")
    if _local(root.tag) != "definitions":
        raise _invalid("To nie wygląda na definicję WSDL (brak „definitions”).")
    read = _read_files(xsd)
    try:
        operations = _operations(root, _schema_of(root, scope, read))
    except RecursionError as exc:
        raise _invalid("Schemat jest zbyt złożony.") from exc
    if not operations:
        raise _invalid("Nie znaleziono operacji w pliku WSDL.")
    out: dict[str, Any] = {
        "source": "wsdl",
        "namespace": root.get("targetNamespace", ""),
        "operations": operations,
        "wsdl": text,
    }
    if read:
        out["xsd"] = [f for f, _, _ in read]
    return out


def _operations(root: Any, schema: _Schema) -> list[dict[str, Any]]:
    target = root.get("targetNamespace", "")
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
            element = parts[0].get("element", "") if len(parts) == 1 else ""
            found = schema.find(schema.elements, schema.key(parts[0], element)) if element else None
            namespace, budget = target, [MAX_FIELDS]
            if found:  # document/literal: element opakowujący
                (_, wrapper), (node, namespace) = found
                holder = next((c for c in node if _local(c.tag) == "complexType"), None)
                if holder is None:
                    kind = schema.find(schema.complex, schema.key(node, node.get("type", "")))
                    holder = kind[1] if kind else None
                fields = schema.fields(holder, 1, (), budget) if holder is not None else []
            else:  # rpc: każda część wiadomości to osobne pole
                wrapper, fields = name, []
                for part in parts:
                    key = schema.key(part, part.get("type", ""))
                    field: dict[str, Any] = {
                        "name": part.get("name", ""),
                        "type": _FROM_XSD.get(key[1], "string"),
                        "required": True,
                        "many": False,
                    }
                    if kind := schema.find(schema.complex, key):
                        field["type"] = "object"
                        field["fields"] = schema.fields(kind[1], 2, (kind[0],), budget)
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
    return operations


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


def _attribute(tag: str, name: str) -> tuple[re.Match[str] | None, str | None]:
    found = re.search(rf"""(?<![\w:\-]){name}\s*=\s*("[^"]*"|'[^']*')""", tag)
    value = unescape(found.group(1)[1:-1], {"&quot;": '"', "&apos;": "'"}) if found else None
    return found, value


def _relink(text: str, address: str, files: list[dict[str, str]]) -> str:
    """``schemaLocation`` w wystawianych plikach wskazuje adresy wgranych XSD (``?xsd=1``), nie cudze serwery."""

    def one(match: re.Match[str]) -> str:
        tag = match.group(0)
        spot, location = _attribute(tag, "schemaLocation")
        _, namespace = _attribute(tag, "namespace")
        index = _find(location, namespace, files)
        if index is None or (spot is None and _attribute(tag, "location")[0]):
            return tag
        url = quoteattr(f"{address}?xsd={index + 1}")
        if spot:
            return tag[: spot.start(1)] + url + tag[spot.end(1) :]
        end = -2 if tag.endswith("/>") else -1
        return f"{tag[:end].rstrip()} schemaLocation={url}{tag[end:]}"

    return _IMPORT_TAG.sub(one, text) if files else text


def wsdl(contract: dict[str, Any], service_name: str, address: str) -> str:
    """WSDL odbiornika. Własny plik zmienia tylko adres usługi i adresy plików XSD."""
    if contract["source"] != "wsdl":
        return _generate(contract, service_name, address)
    text = re.sub(
        r"""(<(?:[\w\-]+:)?address\b[^>]*?\blocation\s*=\s*)("[^"]*"|'[^']*')""",
        lambda m: m.group(1) + quoteattr(address),
        contract["wsdl"],
    )
    return _relink(text, address, contract.get("xsd", []))


def xsd(contract: dict[str, Any], number: int, address: str) -> str | None:
    """Wgrany plik XSD numer ``number`` (od 1) tak, jak widzi go klient."""
    files = contract.get("xsd", [])
    return _relink(files[number - 1]["text"], address, files) if 0 < number <= len(files) else None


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
    "xsd",
]
