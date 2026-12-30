# SPDX-License-Identifier: LicenseRef-ABPM
"""Ustawienia, Poczta: wygląd wiadomości, podgląd, próba i link do hasła w nowym wyglądzie (zmyślone dane)."""

from __future__ import annotations

import io
import re
import struct
import zlib

from modules import identity
from modules.identity import sessions
from modules.identity.tests.test_password_links import (  # noqa: F401  (fixture)
    ADMIN_PW,
    _admin,
    _create,
    _login,
    _mail_on,
    _token,
    auth,
    smtp,
)


def _png(width: int = 4, height: int = 2) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    head = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    pixels = (b"\x00" + b"\x10\x20\x30" * width) * height
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", head)
        + chunk(b"IDAT", zlib.compress(pixels))
        + chunk(b"IEND", b"")
    )


async def _put(client, body):
    return await client.put("/api/auth/mail/design", json=body, headers=await _admin(client))


async def _preview(client, **body):
    r = await client.post(
        "/api/auth/mail/design/preview",
        json={"template": "password", **body},
        headers=await _admin(client),
    )
    assert r.status_code == 200, r.text
    return r.json()


async def test_design_is_saved_and_survives_server_settings(auth, smtp):  # noqa: F811
    r = await _put(auth, {"color": "#AA0000", "footer": "Firma Testowa"})
    assert r.status_code == 200 and r.json()["design"]["color"] == "#aa0000"
    assert r.json()["main_language"] == "pl"
    await _mail_on(auth, smtp)
    got = await auth.get("/api/auth/mail/design", headers=await _admin(auth))
    assert got.json()["design"]["footer"] == "Firma Testowa"
    keys = ["welcome", "password", "guest_welcome", "guest_code"]
    assert [t["key"] for t in got.json()["templates"]] == keys
    preview = await _preview(auth, theme="dark")
    assert "Firma Testowa" in preview["text"] and "#aa0000" in preview["html"]
    assert "prefers-color-scheme" not in preview["html"]
    assert (await _preview(auth, locale="en"))["subject"] == "XBPM: set your password"
    assert (await _put(auth, {"color": "czerwony"})).status_code == 422


async def test_logo_and_header_travel_with_the_password_link(auth, container, smtp):  # noqa: F811
    headers = await _admin(auth)
    upload = await auth.post(
        "/api/images",
        files={"file": ("logo.png", io.BytesIO(_png()), "image/png")},
        headers=headers,
    )
    assert upload.status_code == 201, upload.text
    image = upload.json()["id"]
    r = await auth.put("/api/settings/ui.logo", json={"value": image}, headers=headers)
    assert r.status_code == 200, r.text
    await _put(auth, {"header_id": image})
    await _mail_on(auth, smtp)
    assert (await _create(auth, email="anna@firma.test", send_link=True)).status_code == 201
    message = smtp.messages[-1]
    assert message["Subject"] == "Witaj w XBPM"
    ids = {part["Content-ID"] for part in message.walk() if part["Content-ID"]}
    assert ids == {"<logo@xbpm>", "<header@xbpm>"}
    html = message.get_body(("html",)).get_content()
    assert _token(message) in html and "UTC+0" in html
    # usunięte zdjęcie nie psuje wysyłki
    await _put(auth, {"header_id": "nie-ma-takiego"})
    assert "header@xbpm" not in (await _preview(auth))["html"]


async def test_test_message_goes_to_the_given_address(auth, smtp):  # noqa: F811
    await _mail_on(auth, smtp)
    body = {"template": "guest_code", "to": "jan@firma.test", "locale": "en"}
    r = await auth.post("/api/auth/mail/design/test", json=body, headers=await _admin(auth))
    assert r.status_code == 204, r.text
    [message] = smtp.messages
    assert (
        message["To"] == "jan@firma.test"
        and message["Subject"] == "Your access code: Visit booking"
    )


async def test_forgot_uses_the_language_of_the_login_screen(auth, smtp):  # noqa: F811
    await _create(auth, email="anna@firma.test")
    await _mail_on(auth, smtp, self_reset=True)
    r = await auth.post("/api/auth/forgot", json={"login": "anna@firma.test", "locale": "en"})
    assert r.status_code == 204
    assert smtp.messages[0]["Subject"] == "XBPM: set your password"
    text = smtp.messages[0].get_body(("plain",)).get_content()
    assert re.search(r"valid until \d\d \w{3} \d{4}", text)


async def test_translation_of_mail_texts_needs_user_management(auth, container):  # noqa: F811
    async with container.db.sessionmaker() as s:
        user = await identity.service.create_user(s, "konfig", "Konfig", ["process_author"])
        await sessions.set_password(s, user, ADMIN_PW)
        await s.commit()
    token = (await _login(auth, "konfig", ADMIN_PW)).json()["token"]
    other = {"Authorization": f"Bearer {token}"}
    url = "/api/translations/fields/en"
    body = {"value": "Zły odnośnik https://zly.test {link}"}
    r = await auth.put(f"{url}?ref=mail:password:body", json=body, headers=other)
    assert r.status_code == 403
    assert (await auth.put(f"{url}?ref=agent:1:name", json=body, headers=other)).status_code == 204
    assert (await auth.get("/api/auth/mail/design", headers=other)).status_code == 403
    mine = await auth.put(
        f"{url}?ref=mail:password:body",
        json={"value": "Your own text {link}"},
        headers=await _admin(auth),
    )
    assert mine.status_code == 204
    assert "Your own text" in (await _preview(auth, locale="en"))["text"]
