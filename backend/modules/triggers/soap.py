# SPDX-License-Identifier: LicenseRef-ABPM
"""Wyzwalacz SOAP: rozpakowanie koperty do JSON-a i odpowiedzi w kopercie (potwierdzenie albo Fault).

Ładunek zdarzenia to zawartość elementu operacji z ``soap:Body`` (bez przestrzeni nazw), więc ten sam komunikat
wysłany jako JSON przez webhook i jako koperta SOAP daje ten sam ładunek. Teksty liczbowe i ``true``/``false``
zamieniają się na liczby i wartości logiczne (z wyjątkiem liczb z wiodącym zerem, np. identyfikatorów).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any
from xml.sax.saxutils import escape, quoteattr

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

SOAP11 = "http://schemas.xmlsoap.org/soap/envelope/"
SOAP12 = "http://www.w3.org/2003/05/soap-envelope"
XSI = "http://www.w3.org/2001/XMLSchema-instance"
_INT = re.compile(r"-?(0|[1-9]\d{0,14})")
_DEC = re.compile(r"-?(0|[1-9]\d{0,14})\.\d{1,10}")


class SoapError(ValueError):
    """Koperta nie daje się odczytać. ``message`` trafia do odpowiedzi (Fault) i do autora komunikatu."""

    def __init__(self, message: str, ns: str = "") -> None:
        super().__init__(message)
        self.ns = ns


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _scalar(text: str) -> Any:
    if _INT.fullmatch(text):
        return int(text)
    if _DEC.fullmatch(text):
        return float(text)
    if text in ("true", "false"):
        return text == "true"
    return text


def element_value(el: Any, scalar: Callable[[str], Any] = _scalar) -> Any:
    """Element XML jako wartość JSON: dzieci → obiekt (powtórzenia → lista), liść → wartość prosta."""
    if el.attrib.get(f"{{{XSI}}}nil") in ("true", "1"):
        return None
    children = list(el)
    attrs = {
        _local(k): scalar(v)
        for k, v in el.attrib.items()
        if not k.startswith(f"{{{XSI}}}") and not k.startswith("xmlns")
    }
    if not children:
        text = (el.text or "").strip()
        if attrs:
            return {**attrs, "value": scalar(text)} if text else attrs
        return scalar(text)
    out: dict[str, Any] = dict(attrs)
    for child in children:
        key, value = _local(child.tag), element_value(child, scalar)
        if key in out:
            out[key] = [*out[key], value] if isinstance(out[key], list) else [out[key], value]
        else:
            out[key] = value
    return out


def parse_envelope(body: bytes, *, typed: bool = True) -> tuple[str, dict[str, Any], str]:
    """Koperta SOAP 1.1 albo 1.2 → ``(operacja, ładunek, przestrzeń koperty)``.

    Jedna operacja w ``Body``: ładunek to jej zawartość. Kilka elementów w ``Body``: ładunek ma je pod ich nazwami.
    Bez ``typed`` wartości zostają tekstami (typy nada im kontrakt).
    """
    scalar: Callable[[str], Any] = _scalar if typed else str
    if not body.strip():
        raise SoapError("Pusta treść. Wyślij kopertę SOAP.")
    try:
        root = ElementTree.fromstring(body)
    except (ElementTree.ParseError, DefusedXmlException, RecursionError) as exc:
        raise SoapError("Treść nie jest poprawnym XML.") from exc
    ns = root.tag[1:].split("}", 1)[0] if root.tag.startswith("{") else ""
    if _local(root.tag) != "Envelope" or ns not in (SOAP11, SOAP12):
        raise SoapError("Brak koperty SOAP (Envelope w przestrzeni SOAP 1.1 albo 1.2).")
    soap_body = root.find(f"{{{ns}}}Body")
    if soap_body is None:
        raise SoapError("Koperta nie ma elementu Body.")
    parts = list(soap_body)
    if not parts:
        raise SoapError("Body koperty jest puste.")
    if len(parts) == 1:
        value = element_value(parts[0], scalar)
        payload = value if isinstance(value, dict) else {"value": value}
        return _local(parts[0].tag), payload, ns
    merged = element_value(soap_body, scalar)
    return "", merged if isinstance(merged, dict) else {"value": merged}, ns


def ack_envelope(
    ns: str,
    operation: str,
    event_id: str,
    duplicate: bool,
    *,
    response: str = "",
    namespace: str = "urn:abpm:triggers",
) -> str:
    """Odpowiedź na przyjęte zdarzenie: ``<{operacja}Response>`` z identyfikatorem zdarzenia."""
    name = escape(response or f"{operation or 'Event'}Response")
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        f'<soap:Envelope xmlns:soap="{ns or SOAP11}"><soap:Body>'
        f"<{name} xmlns={quoteattr(namespace)}>"
        f"<eventId>{escape(event_id)}</eventId><duplicate>{str(duplicate).lower()}</duplicate>"
        f"</{name}></soap:Body></soap:Envelope>"
    )


def fault_envelope(ns: str, message: str, *, client: bool = True) -> str:
    """SOAP Fault: dla 1.1 ``faultcode``/``faultstring``, dla 1.2 ``Code``/``Reason``."""
    text = escape(message)
    if ns == SOAP12:
        code = "soap:Sender" if client else "soap:Receiver"
        fault = (
            f"<soap:Fault><soap:Code><soap:Value>{code}</soap:Value></soap:Code>"
            f'<soap:Reason><soap:Text xml:lang="pl">{text}</soap:Text></soap:Reason></soap:Fault>'
        )
    else:
        code = "soap:Client" if client else "soap:Server"
        fault = f"<soap:Fault><faultcode>{code}</faultcode><faultstring>{text}</faultstring></soap:Fault>"
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        f'<soap:Envelope xmlns:soap="{ns or SOAP11}"><soap:Body>{fault}</soap:Body></soap:Envelope>'
    )


def content_type(ns: str) -> str:
    return "application/soap+xml; charset=utf-8" if ns == SOAP12 else "text/xml; charset=utf-8"
