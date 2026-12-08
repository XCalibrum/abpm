# SPDX-License-Identifier: LicenseRef-ABPM
"""Udawany serwer SMTP dla testów (działa w pętli testu, klient wysyła z osobnego wątku)."""

from __future__ import annotations

import asyncio
import base64
import datetime as dt
import ipaddress
import ssl
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from email import message_from_bytes, policy
from email.message import EmailMessage
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID


def server_tls(directory: Path) -> tuple[ssl.SSLContext, str]:
    """Kontekst serwera z certyfikatem na 127.0.0.1 i jego PEM (do pola „certyfikat CA”)."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "smtp.test")])
    now = dt.datetime.now(dt.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(days=1))
        .not_valid_after(now + dt.timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), False
        )
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), True)
        .sign(key, hashes.SHA256())
    )
    pem = cert.public_bytes(serialization.Encoding.PEM)
    key_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    (directory / "smtp.pem").write_bytes(pem + key_pem)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(directory / "smtp.pem")
    return context, pem.decode()


class FakeSmtp:
    def __init__(self, password: str = "") -> None:
        self.password = password
        self.port = 0
        self.messages: list[EmailMessage] = []
        self.logins: list[tuple[str, str]] = []

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        async def say(line: str) -> None:
            writer.write(f"{line}\r\n".encode())
            await writer.drain()

        try:
            await say("220 smtp.test")
            while line := await reader.readline():
                command = line.decode().strip()
                verb = command.split(" ", 1)[0].upper()
                if verb == "EHLO":
                    await say("250-smtp.test")
                    await say("250 AUTH PLAIN XOAUTH2")
                elif verb == "AUTH":
                    _, mechanism, blob = command.split()
                    text = base64.b64decode(blob).decode()
                    if mechanism == "XOAUTH2":
                        user, password = (p.split("=", 1)[1] for p in text.split("\x01")[:2])
                        password = password.removeprefix("Bearer ")
                    else:
                        _, user, password = text.split("\0")
                    self.logins.append((user, password))
                    await say("235 ok" if password == self.password else "535 bad")
                elif verb == "DATA":
                    await say("354 go")
                    data = bytearray()
                    while (part := await reader.readline()) not in (b".\r\n", b""):
                        data += part[1:] if part.startswith(b"..") else part
                    self.messages.append(message_from_bytes(bytes(data), policy=policy.default))  # type: ignore[arg-type]
                    await say("250 queued")
                elif verb == "QUIT":
                    await say("221 bye")
                    break
                else:
                    await say("250 ok")
        except (ConnectionError, ssl.SSLError):
            pass
        finally:
            writer.close()


@asynccontextmanager
async def running(fake: FakeSmtp, context: ssl.SSLContext | None = None) -> AsyncIterator[FakeSmtp]:
    server = await asyncio.start_server(fake.handle, "127.0.0.1", 0, ssl=context)
    fake.port = server.sockets[0].getsockname()[1]
    try:
        yield fake
    finally:
        server.close()
