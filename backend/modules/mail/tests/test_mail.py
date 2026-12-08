# SPDX-License-Identifier: LicenseRef-ABPM
"""Wysyłka SMTP na udawanym serwerze (zmyślone dane)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from app.core.errors import DomainError
from app.core.outbound import OutboundPolicy
from modules import mail
from tests.smtp_fake import FakeSmtp, running, server_tls

SECRET = "Skrzynka#haslo-1"


def _config(port: int, **changes) -> mail.MailConfig:
    base = mail.MailConfig(
        host="127.0.0.1",
        port=port,
        security="none",
        from_address="xbpm@firma.test",
        from_name="XBPM Firma",
    )
    return replace(base, **changes)


async def _send(
    cfg: mail.MailConfig, to: str = "jan@firma.test", auth: mail.MailAuth | None = None
) -> None:
    body = "Treść z polskimi znakami: łódź.\n"
    await mail.send(cfg, OutboundPolicy(), to, "Temat zażółć", body, auth)


async def test_send_delivers_message():
    async with running(FakeSmtp()) as server:
        await _send(_config(server.port))
    [message] = server.messages
    assert message["To"] == "jan@firma.test" and message["Subject"] == "Temat zażółć"
    assert message["From"] == "XBPM Firma <xbpm@firma.test>"
    assert "łódź" in message.get_content()


async def test_send_over_tls_logs_in(tmp_path):
    context, ca = server_tls(tmp_path)
    async with running(FakeSmtp(SECRET), context) as server:
        cfg = _config(server.port, security="ssl", ca_cert=ca)
        await _send(cfg, auth=mail.MailAuth("xbpm", password=SECRET))
    assert server.logins == [("xbpm", SECRET)] and len(server.messages) == 1


async def test_token_logs_in_with_xoauth2():
    async with running(FakeSmtp(SECRET)) as server:
        await _send(_config(server.port), auth=mail.MailAuth("xbpm@firma.test", token=SECRET))
        with pytest.raises(DomainError) as error:
            await _send(_config(server.port), auth=mail.MailAuth("xbpm@firma.test", token="zly"))
    assert server.logins[0] == ("xbpm@firma.test", SECRET) and len(server.messages) == 1
    assert "logowanie do skrzynki" in error.value.message


async def test_untrusted_certificate_gets_no_password(tmp_path):
    context, _ = server_tls(tmp_path)
    async with running(FakeSmtp(SECRET), context) as server:
        with pytest.raises(DomainError) as error:
            cfg = _config(server.port, security="ssl")
            await _send(cfg, auth=mail.MailAuth("xbpm", password=SECRET))
    assert "Certyfikat" in error.value.message and server.logins == []


async def test_starttls_missing_does_not_fall_back_to_plain_text():
    async with running(FakeSmtp(SECRET)) as server:
        cfg = _config(server.port, security="starttls")
        with pytest.raises(DomainError) as error:
            await _send(cfg, auth=mail.MailAuth("xbpm", password=SECRET))
    assert error.value.code == "mail.send_failed" and server.logins == []


async def test_wrong_password_is_reported_without_it():
    async with running(FakeSmtp(SECRET)) as server:
        with pytest.raises(DomainError) as error:
            await _send(_config(server.port), auth=mail.MailAuth("xbpm", password="zle-haslo"))
    assert "logowanie do skrzynki" in error.value.message
    assert "zle-haslo" not in str(error.value.technical)
    assert "zle-haslo" not in repr(mail.MailAuth("xbpm", password="zle-haslo"))


async def test_recipient_cannot_inject_headers():
    with pytest.raises(DomainError) as error:
        await _send(_config(25), to="jan@firma.test\r\nBcc: obcy@zewnatrz.test")
    assert error.value.code == "mail.bad_address"


@pytest.mark.parametrize(
    "change",
    [{"host": "smtp.obcy.test"}, {"port": 465}, {"security": "ssl"}],
)
async def test_credential_is_detached_when_server_changes(db, change):
    async with db.sessionmaker() as s:
        await mail.save(s, {"host": "smtp.firma.test", "credential_id": "c-1"})
        row, _ = await mail.save(s, {"from_name": "Inna nazwa", "username": "x@firma.test"})
        assert mail.to_dict(row)["credential_id"] == "c-1"
        row, _ = await mail.save(s, change)
        assert mail.to_dict(row)["credential_id"] == ""


@pytest.mark.parametrize(
    "changes",
    [
        {"host": "smtp.firma.test:25"},
        {"host": "smtp.firma.test", "security": "none"},
        {"app_url": "http://xbpm.firma.test"},
        {"app_url": "https://xbpm.firma.test/?x=1"},
        {"from_address": "to nie adres"},
        {"ca_cert": "bzdura"},
    ],
)
async def test_save_rejects_unsafe_settings(db, changes):
    async with db.sessionmaker() as s:
        with pytest.raises(DomainError):
            await mail.save(s, changes)
