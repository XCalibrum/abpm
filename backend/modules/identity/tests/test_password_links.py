# SPDX-License-Identifier: LicenseRef-ABPM
"""E-mail jako login, link do ustawienia hasła i wymuszone logowanie domenowe (zmyślone dane)."""

from __future__ import annotations

import json
import re
from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app.core.db import utcnow
from modules import identity
from modules.audit import AuditLog
from modules.identity import idp, sessions
from modules.identity.models import IdentityProvider, PasswordToken, User
from tests.smtp_fake import FakeSmtp, running

ADMIN_PW = "Admin#2026-test"
NEW_PW = "Zupelnie-Nowe#haslo-5"


@pytest.fixture
async def auth(client, container):
    async with container.db.sessionmaker() as s:
        user = await identity.service.create_user(s, "szef", "Szef", ["administrator"])
        await sessions.set_password(s, user, ADMIN_PW)
        await s.commit()
    container.settings.auth_enabled = True
    return client


@pytest.fixture
async def smtp():
    async with running(FakeSmtp()) as server:
        yield server


async def _login(client, username, password):
    body = {"username": username, "password": password, "bearer": True}
    r = await client.post("/api/auth/login", json=body)
    client.cookies.clear()
    return r


async def _admin(client):
    token = (await _login(client, "szef", ADMIN_PW)).json()["token"]
    return {"Authorization": f"Bearer {token}"}


async def _mail_on(client, smtp, **extra):
    body = {
        "host": "127.0.0.1",
        "port": smtp.port,
        "security": "none",
        "from_address": "xbpm@firma.test",
        "app_url": "https://xbpm.firma.test/",
        **extra,
    }
    r = await client.put("/api/auth/mail", json=body, headers=await _admin(client))
    assert r.status_code == 200, r.text
    return r.json()


async def _create(client, **body):
    return await client.post("/api/users", json=body, headers=await _admin(client))


def _token(message) -> str:
    text = message.get_body(("plain",)).get_content()
    found = re.search(r"https://xbpm\.firma\.test/public/password#(\S+)", text)
    assert found, text
    return found.group(1)


async def _invite(client, smtp, **body):
    await _mail_on(client, smtp)
    r = await _create(client, email="Anna.Nowak@firma.test", send_link=True, **body)
    assert r.status_code == 201, r.text
    return r.json(), _token(smtp.messages[-1])


async def _use(client, token, password=NEW_PW):
    return await client.post(
        "/api/auth/password-link/use", json={"token": token, "new_password": password}
    )


async def test_invitation_sets_password_and_email_is_the_login(auth, container, smtp):
    user, token = await _invite(auth, smtp)
    assert user["email"] == "anna.nowak@firma.test" and user["username"] == "anna.nowak"
    assert user["link_sent"] and "temporary_password" not in user and not user["has_password"]
    assert smtp.messages[0]["To"] == "anna.nowak@firma.test"
    check = await auth.post("/api/auth/password-link/check", json={"token": token})
    assert check.json()["login"] == "anna.nowak@firma.test"
    assert (await _use(auth, token)).status_code == 204
    for login in ("ANNA.NOWAK@firma.test", "anna.nowak"):
        assert (await _login(auth, login, NEW_PW)).status_code == 200
    async with container.db.sessionmaker() as s:
        data = json.dumps([r.data for r in await s.scalars(select(AuditLog))])
        digests = list(await s.scalars(select(PasswordToken.token_digest)))
    assert token not in data and NEW_PW not in data and digests == []


async def test_link_works_once_and_ends_sessions(auth, smtp):
    user, token = await _invite(auth, smtp)
    assert (await _use(auth, token)).status_code == 204
    bearer = {
        "Authorization": f"Bearer {(await _login(auth, 'anna.nowak', NEW_PW)).json()['token']}"
    }
    again = await _use(auth, token, "Inne-Calkiem#haslo-9")
    assert again.status_code == 400 and again.json()["error"]["code"] == "auth.link_invalid"
    headers = await _admin(auth)
    r = await auth.post(f"/api/users/{user['id']}/password-link", headers=headers)
    assert r.status_code == 204, r.text
    assert (await auth.get("/api/me", headers=bearer)).status_code == 200  # sam link nie wylogowuje
    assert (await _use(auth, _token(smtp.messages[-1]), "Inne-Calkiem#haslo-9")).status_code == 204
    assert (await auth.get("/api/me", headers=bearer)).status_code == 401


async def test_weak_password_keeps_the_link(auth, smtp):
    _, token = await _invite(auth, smtp)
    weak = await _use(auth, token, "krotkie")
    assert weak.status_code == 422 and weak.json()["error"]["code"] == "auth.weak_password"
    assert (await _use(auth, token)).status_code == 204


async def test_expired_replaced_and_revoked_links_are_dead(auth, container, smtp):
    user, first = await _invite(auth, smtp)
    headers = await _admin(auth)
    await auth.post(f"/api/users/{user['id']}/password-link", headers=headers)
    second = _token(smtp.messages[-1])
    assert (await _use(auth, first)).status_code == 400
    async with container.db.sessionmaker() as s:
        await s.execute(update(PasswordToken).values(expires_at=utcnow() - timedelta(seconds=1)))
        await s.commit()
    assert (await _use(auth, second)).status_code == 400
    for change in ({"email": "anna@firma.test"}, {"is_active": False}):
        await auth.post(f"/api/users/{user['id']}/password-link", headers=headers)
        token = _token(smtp.messages[-1])
        await auth.patch(f"/api/users/{user['id']}", json=change, headers=headers)
        assert (await _use(auth, token)).status_code == 400, change


async def _credential(client, name="Skrzynka", kind="basic", secret=None, headers=None):
    body = {
        "name": name,
        "kind": kind,
        "secret": secret or {"username": "xbpm@firma.test", "password": "Skrzynka#1"},
    }
    r = await client.post("/api/credentials", json=body, headers=headers or await _admin(client))
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_mailbox_logs_in_with_a_credential(auth, smtp):
    smtp.password = "Skrzynka#1"
    await _mail_on(auth, smtp)
    cred = await _credential(auth)
    saved = await _mail_on(auth, smtp, credential_id=cred)
    assert saved["credential"] == {"id": cred, "name": "Skrzynka", "kind": "basic"}
    headers = await _admin(auth)
    r = await auth.post("/api/auth/mail/test", json={"to": "jan@firma.test"}, headers=headers)
    assert r.status_code == 204, r.text
    assert smtp.logins == [("xbpm@firma.test", "Skrzynka#1")]
    used = await auth.delete(f"/api/credentials/{cred}", headers=headers)
    assert used.status_code == 409 and "Poczta" in used.json()["error"]["message"]


async def test_only_visible_suitable_credential_can_be_chosen(auth, container, smtp):
    await _mail_on(auth, smtp)
    headers = await _admin(auth)
    key = await _credential(auth, "Klucz", "api_key", {"value": "abc"})
    wrong = await auth.put("/api/auth/mail", json={"credential_id": key}, headers=headers)
    assert wrong.status_code == 422
    async with container.db.sessionmaker() as s:
        user = await identity.service.create_user(s, "kadrowy", "Kadrowy", ["executor"])
        await identity.service.set_permissions(s, user.id, ["user.manage"])
        await sessions.set_password(s, user, ADMIN_PW)
        await s.commit()
    token = (await _login(auth, "kadrowy", ADMIN_PW)).json()["token"]
    other = {"Authorization": f"Bearer {token}"}
    cred = await _credential(auth, "Prywatne")
    denied = await auth.put("/api/auth/mail", json={"credential_id": cred}, headers=other)
    assert denied.status_code == 403


async def test_failed_delivery_keeps_account_without_link(auth, container, smtp):
    smtp.password = "inne"
    await _mail_on(auth, smtp)
    await _mail_on(auth, smtp, credential_id=await _credential(auth))
    r = await _create(auth, email="anna@firma.test", send_link=True)
    assert r.status_code == 201 and "logowanie do skrzynki" in r.json()["mail_error"]
    async with container.db.sessionmaker() as s:
        assert list(await s.scalars(select(PasswordToken))) == []


async def test_email_is_unique_and_validated(auth):
    assert (await _create(auth, email="anna@firma.test")).status_code == 201
    taken = await _create(auth, username="inna", email="ANNA@firma.test")
    assert taken.status_code == 409 and taken.json()["error"]["code"] == "identity.email_taken"
    second = await _create(auth, email="anna@inna-firma.test")
    assert second.json()["username"] == "anna.2" and second.json()["temporary_password"]
    assert (await _create(auth, email="bez-malpy")).status_code == 422
    assert (await _create(auth, display_name="Nikt")).status_code == 422
    link = await _create(auth, email="x@firma.test", send_link=True)
    assert link.status_code == 400 and link.json()["error"]["code"] == "identity.mail_missing"


async def test_forgot_password_never_tells_who_exists(auth, smtp):
    await _create(auth, email="anna@firma.test")
    await _mail_on(auth, smtp)
    assert (await auth.get("/api/auth/status")).json() == {"auth_enabled": True}
    off = await auth.post("/api/auth/forgot", json={"login": "anna@firma.test"})
    assert off.status_code == 204 and smtp.messages == []
    await _mail_on(auth, smtp, self_reset=True)
    assert (await auth.get("/api/auth/status")).json()["password_reset"] is True
    for login in ("nikt@firma.test", "anna@firma.test", "anna@firma.test"):
        r = await auth.post("/api/auth/forgot", json={"login": login})
        assert r.status_code == 204 and r.content == b""
    assert len(smtp.messages) == 1  # drugi raz w ciągu kilku minut nie wysyłamy
    assert (await _use(auth, _token(smtp.messages[0]))).status_code == 204


async def test_public_routes_are_rate_limited(auth):
    codes = [
        (await auth.post("/api/auth/forgot", json={"login": "x"})).status_code for _ in range(6)
    ]
    assert codes == [204] * 5 + [429]


async def test_mail_settings_are_only_for_user_managers(auth, container):
    async with container.db.sessionmaker() as s:
        user = await identity.service.create_user(s, "konfig", "Konfig", ["configurator"])
        await sessions.set_password(s, user, ADMIN_PW)
        await s.commit()
    token = (await _login(auth, "konfig", ADMIN_PW)).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert (await auth.get("/api/auth/mail", headers=headers)).status_code == 403
    assert (await auth.put("/api/auth/mail", json={}, headers=headers)).status_code == 403
    assert (await auth.get("/api/auth/mail")).status_code == 401


# --- tylko logowanie domenowe -------------------------------------------------------------------


async def _domain_on(container):
    async with container.db.sessionmaker() as s:
        s.add(
            IdentityProvider(
                id="default",
                enabled=True,
                kind="ldap",
                domain="firma.test",
                default_role="executor",
                config={"url": "ldaps://127.0.0.1"},
            )
        )
        await s.commit()


async def _provision(container, login, external="ldap:guid:aa"):
    async with container.db.sessionmaker() as s:
        row = await idp.get_row(s)
        assert row is not None
        user, event = await idp.provision(
            s, idp.snapshot(row), idp.DomainIdentity(external, login, "Z domeny")
        )
        await s.commit()
        return user.id, event


async def test_domain_only_blocks_password_and_links_account(auth, container, smtp):
    user, token = await _invite(auth, smtp, roles=["process_author"])
    await _use(auth, token)
    session = (await _login(auth, "anna.nowak", NEW_PW)).json()["token"]
    headers = await _admin(auth)
    off = await auth.patch(f"/api/users/{user['id']}", json={"domain_only": True}, headers=headers)
    assert off.status_code == 400 and off.json()["error"]["code"] == "identity.no_domain"
    await _domain_on(container)
    r = await auth.patch(f"/api/users/{user['id']}", json={"domain_only": True}, headers=headers)
    assert r.json()["source"] == "domain" and not r.json()["has_password"]
    assert (await _login(auth, "anna.nowak@firma.test", NEW_PW)).status_code == 401
    bearer = {"Authorization": f"Bearer {session}"}
    assert (await auth.get("/api/me", headers=bearer)).status_code == 401
    link = await auth.post(f"/api/users/{user['id']}/password-link", headers=headers)
    assert link.json()["error"]["code"] == "auth.domain_account"
    # pierwsze logowanie domenowe (login z adresu) trafia na to konto, z jego rolami
    assert await _provision(container, "anna.nowak") == (user["id"], "link")
    assert await _provision(container, "anna.nowak") == (user["id"], None)
    back = await auth.patch(
        f"/api/users/{user['id']}", json={"domain_only": False}, headers=headers
    )
    assert back.json()["source"] == "local" and back.json()["linked"]
    assert await _provision(container, "anna.nowak") == (user["id"], None)


async def test_account_without_forced_domain_is_never_linked(auth, container):
    await _create(auth, username="jan", email="jan@firma.test")
    await _domain_on(container)
    _, event = await _provision(container, "jan")
    assert event == "provision"
    async with container.db.sessionmaker() as s:
        local = await s.scalar(select(User).where(User.username == "jan"))
    assert local is not None and local.external_id is None


async def test_created_domain_only_account_has_no_password(auth, container):
    await _domain_on(container)
    r = await _create(auth, email="ewa@firma.test", domain_only=True, send_link=True)
    assert r.status_code == 201, r.text
    assert r.json()["source"] == "domain" and "temporary_password" not in r.json()
    assert (await _provision(container, "ewa"))[1] == "link"


async def test_admin_cannot_lock_out_every_local_administrator(auth, container):
    await _domain_on(container)
    headers = await _admin(auth)
    me = (await auth.get("/api/me", headers=headers)).json()
    mine = await auth.patch(f"/api/users/{me['id']}", json={"domain_only": True}, headers=headers)
    assert mine.json()["error"]["code"] == "identity.self_domain"
    async with container.db.sessionmaker() as s:
        other = await identity.service.create_user(s, "drugi", "Drugi", ["administrator"])
        await sessions.set_password(s, other, ADMIN_PW)
        await s.commit()
    token = (await _login(auth, "drugi", ADMIN_PW)).json()["token"]
    other_headers = {"Authorization": f"Bearer {token}"}
    ok = await auth.patch(
        f"/api/users/{me['id']}", json={"domain_only": True}, headers=other_headers
    )
    assert ok.status_code == 200, ok.text
    async with container.db.sessionmaker() as s:
        with pytest.raises(Exception, match="administratora z hasłem"):
            await identity.service.ensure_local_admin_remains(s, other.id)
