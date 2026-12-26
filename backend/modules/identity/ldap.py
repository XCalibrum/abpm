# SPDX-License-Identifier: LicenseRef-ABPM
"""Minimalny klient LDAPv3 (RFC 4511) do logowania domenowego: StartTLS, simple bind, odczyt własnego wpisu.

Własny, bo ``ldap3`` ma licencję spoza listy dozwolonej (``scripts/licenses.py``), a potrzebne są trzy operacje.
Hasło idzie wyłącznie po TLS (``ldaps://`` albo ``ldap://`` ze StartTLS) z weryfikacją certyfikatu.
Filtr wyszukiwania jest budowany binarnie (BER), więc login nie może zmienić jego znaczenia.
"""

from __future__ import annotations

import asyncio
import ssl
from collections.abc import Sequence
from dataclasses import dataclass

from app.core import world

STARTTLS_OID = b"1.3.6.1.4.1.1466.20037"
SUCCESS = 0
INVALID_CREDENTIALS = 49
SIZE_LIMIT = 4
MAX_MESSAGE = 1024 * 1024


class LdapError(Exception):
    def __init__(self, message: str, code: int | None = None) -> None:
        super().__init__(message)
        self.code = code


# --- BER ---------------------------------------------------------------------------------------


def tlv(tag: int, body: bytes) -> bytes:
    n = len(body)
    if n < 0x80:
        return bytes([tag, n]) + body
    size = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([tag, 0x80 | len(size)]) + size + body


def integer(value: int, tag: int = 0x02) -> bytes:
    return tlv(tag, value.to_bytes(value.bit_length() // 8 + 1, "big"))


def octets(value: str | bytes, tag: int = 0x04) -> bytes:
    return tlv(tag, value.encode() if isinstance(value, str) else value)


def sequence(*parts: bytes, tag: int = 0x30) -> bytes:
    return tlv(tag, b"".join(parts))


def split(data: bytes) -> list[tuple[int, bytes]]:
    """Kolejne elementy BER (znacznik, treść) z bufora."""
    out: list[tuple[int, bytes]] = []
    i = 0
    while i < len(data):
        if i + 2 > len(data):
            raise LdapError("Uszkodzona odpowiedź serwera.")
        tag, length = data[i], data[i + 1]
        i += 2
        if length & 0x80:
            size = length & 0x7F
            if not 0 < size <= 4:
                raise LdapError("Uszkodzona odpowiedź serwera.")
            length = int.from_bytes(data[i : i + size], "big")
            i += size
        if i + length > len(data):
            raise LdapError("Uszkodzona odpowiedź serwera.")
        out.append((tag, data[i : i + length]))
        i += length
    return out


async def read_message(reader: asyncio.StreamReader) -> tuple[int, int, bytes]:
    """(messageID, znacznik operacji, treść operacji)."""
    head = await reader.readexactly(2)
    if head[0] != 0x30:
        raise LdapError("To nie jest serwer LDAP.")
    length = head[1]
    if length & 0x80:
        size = length & 0x7F
        if not 0 < size <= 4:
            raise LdapError("Uszkodzona odpowiedź serwera.")
        length = int.from_bytes(await reader.readexactly(size), "big")
    if length > MAX_MESSAGE:
        raise LdapError("Odpowiedź serwera jest zbyt duża.")
    parts = split(await reader.readexactly(length))
    if len(parts) < 2:
        raise LdapError("Uszkodzona odpowiedź serwera.")
    return int.from_bytes(parts[0][1], "big"), parts[1][0], parts[1][1]


# --- operacje ----------------------------------------------------------------------------------


@dataclass
class Entry:
    dn: str
    attributes: dict[str, list[bytes]]  # nazwy atrybutów małymi literami

    def first(self, name: str) -> bytes | None:
        values = self.attributes.get(name.lower())
        return values[0] if values else None


class LdapConnection:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.reader = reader
        self.writer = writer
        self._id = 0

    @classmethod
    async def open(
        cls, address: str, port: int, *, server_name: str, context: ssl.SSLContext, start_tls: bool
    ) -> LdapConnection:
        """Łączy z ``address``, certyfikat sprawdza dla ``server_name``."""
        world.forbid("ldap", "Bliźniak nie łączy się z katalogiem firmowym.")
        if not start_tls:
            reader, writer = await asyncio.open_connection(
                address, port, ssl=context, server_hostname=server_name
            )
            return cls(reader, writer)
        conn = cls(*await asyncio.open_connection(address, port))
        try:
            await conn._send(sequence(octets(STARTTLS_OID, 0x80), tag=0x77))
            conn._check(await conn._receive(0x78))
            await conn.writer.start_tls(context, server_hostname=server_name)
        except BaseException:
            conn.writer.close()
            raise
        return conn

    async def _send(self, operation: bytes) -> None:
        self._id += 1
        self.writer.write(sequence(integer(self._id), operation))
        await self.writer.drain()

    async def _next(self) -> tuple[int, bytes]:
        while True:
            message_id, tag, body = await read_message(self.reader)
            if message_id == self._id:
                return tag, body

    async def _receive(self, expected: int) -> bytes:
        tag, body = await self._next()
        if tag != expected:
            raise LdapError("Nieoczekiwana odpowiedź serwera LDAP.")
        return body

    @staticmethod
    def _check(body: bytes, *, also: tuple[int, ...] = ()) -> None:
        parts = split(body)
        code = int.from_bytes(parts[0][1], "big") if parts else -1
        if code != SUCCESS and code not in also:
            detail = parts[2][1].decode(errors="replace")[:200] if len(parts) > 2 else ""
            raise LdapError(detail or f"LDAP {code}", code)

    async def bind(self, name: str, password: str) -> None:
        # puste hasło to w LDAP „unauthenticated bind”, który serwer przyjmuje bez sprawdzenia
        if not name or not password:
            raise LdapError("Brak nazwy albo hasła.", INVALID_CREDENTIALS)
        await self._send(
            sequence(integer(3), octets(name), octets(password, 0x80), tag=0x60),
        )
        self._check(await self._receive(0x61))

    async def search(
        self,
        base: str,
        *,
        attributes: Sequence[str],
        equals: tuple[str, str] | None = None,
        limit: int = 2,
    ) -> list[Entry]:
        """``equals`` przeszukuje poddrzewo; bez niego czytany jest tylko wpis ``base``."""
        if equals:
            scope, flt = 2, sequence(octets(equals[0]), octets(equals[1]), tag=0xA3)
        else:
            scope, flt = 0, octets("objectClass", 0x87)
        await self._send(
            sequence(
                octets(base),
                integer(scope, 0x0A),
                integer(0, 0x0A),
                integer(limit),
                integer(10),
                tlv(0x01, b"\x00"),
                flt,
                sequence(*(octets(a) for a in attributes)),
                tag=0x63,
            )
        )
        entries: list[Entry] = []
        while True:
            tag, body = await self._next()
            if tag == 0x65:  # searchResultDone
                self._check(body, also=(SIZE_LIMIT,))
                return entries
            if tag != 0x64:  # odsyłacze (AD) pomijamy
                continue
            parts = split(body)
            found: dict[str, list[bytes]] = {}
            for _, attribute in split(parts[1][1]):
                name, values = split(attribute)[:2]
                found[name[1].decode(errors="replace").lower()] = [v for _, v in split(values[1])]
            entries.append(Entry(parts[0][1].decode(errors="replace"), found))

    async def close(self) -> None:
        try:
            await self._send(tlv(0x42, b""))
        except (OSError, ssl.SSLError):
            pass
        self.writer.close()


def escape_dn_value(value: str) -> str:
    """Wartość RDN we wzorcu DN (RFC 4514)."""
    out = "".join(f"\\{c}" if c in ',+"\\<>;=' else c for c in value.replace("\x00", ""))
    if out.startswith(("#", " ")):
        out = "\\" + out
    if out.endswith(" "):
        out = out[:-1] + "\\ "
    return out
