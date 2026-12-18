# SPDX-License-Identifier: LicenseRef-ABPM
"""Logowanie domenowe: udawany serwer LDAP po prawdziwym TLS i udawany dostawca OIDC (zmyślone dane)."""

from __future__ import annotations

import asyncio
import datetime as dt
import ipaddress
import json
import ssl
import time
from urllib.parse import parse_qs

import httpx
import jwt
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import NameOID
from sqlalchemy import select

from app.core.outbound import HttpFactory
from modules import identity
from modules.audit import AuditLog
from modules.identity import ldap, sessions
from modules.identity.models import IdentityProvider, User

ADMIN_PW = "Admin#2026-test"
DOMAIN_PW = "Domenowe#haslo-77"
GUID = bytes(range(16))


def _cert(tmp_path):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "ldap.test")])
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
    (tmp_path / "ldap.pem").write_bytes(pem + key_pem)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(tmp_path / "ldap.pem")
    return context, pem.decode()


def _result(tag: int, code: int = 0) -> bytes:
    return ldap.sequence(ldap.integer(code, 0x0A), ldap.octets(""), ldap.octets(""), tag=tag)


class FakeLdap:
    def __init__(self, context: ssl.SSLContext) -> None:
        self.context = context
        self.accounts = {"jan@firma.test": DOMAIN_PW, "szef@firma.test": DOMAIN_PW}
        self.binds: list[str] = []
        self.searches: list[bytes] = []

    async def handle(self, reader, writer, *, tls: bool) -> None:
        bound = ""
        try:
            while True:
                message_id, tag, body = await ldap.read_message(reader)

                def send(op: bytes, mid: int = message_id) -> None:
                    writer.write(ldap.sequence(ldap.integer(mid), op))

                if tag == 0x77:  # StartTLS
                    send(_result(0x78))
                    await writer.drain()
                    await writer.start_tls(self.context)
                    tls = True
                elif tag == 0x60:
                    assert tls, "hasło bez TLS"
                    parts = ldap.split(body)
                    name, password = parts[1][1].decode(), parts[2][1].decode()
                    self.binds.append(name)
                    ok = self.accounts.get(name) == password
                    bound = name if ok else ""
                    send(_result(0x61, 0 if ok else ldap.INVALID_CREDENTIALS))
                elif tag == 0x63:
                    self.searches.append(body)
                    login = bound.split("@")[0]
                    attributes = [
                        ldap.sequence(
                            ldap.octets(name), ldap.sequence(ldap.octets(value), tag=0x31)
                        )
                        for name, value in (
                            ("displayName", f"{login.title()} Testowy".encode()),
                            ("objectGUID", GUID[:-1] + login[:1].encode()),
                        )
                    ]
                    send(
                        ldap.sequence(
                            ldap.octets(f"cn={login},dc=firma,dc=test"),
                            ldap.sequence(*attributes),
                            tag=0x64,
                        )
                    )
                    send(_result(0x65))
                else:
                    break
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError, ssl.SSLError):
            pass
        finally:
            writer.close()


@pytest.fixture
async def fake_ldap(tmp_path):
    context, ca = _cert(tmp_path)
    fake = FakeLdap(context)
    secure = await asyncio.start_server(
        lambda r, w: fake.handle(r, w, tls=True), "127.0.0.1", 0, ssl=context
    )
    plain = await asyncio.start_server(lambda r, w: fake.handle(r, w, tls=False), "127.0.0.1", 0)
    fake.ca = ca
    fake.ldaps = f"ldaps://127.0.0.1:{secure.sockets[0].getsockname()[1]}"
    fake.starttls = f"ldap://127.0.0.1:{plain.sockets[0].getsockname()[1]}"
    yield fake
    secure.close()
    plain.close()


@pytest.fixture
async def auth(client, container):
    async with container.db.sessionmaker() as s:
        user = await identity.service.create_user(s, "szef", "Szef", ["administrator"])
        await sessions.set_password(s, user, ADMIN_PW)
        await s.commit()
    container.settings.auth_enabled = True
    return client


async def _admin(client):
    r = await client.post(
        "/api/auth/login", json={"username": "szef", "password": ADMIN_PW, "bearer": True}
    )
    client.cookies.clear()
    return {"Authorization": f"Bearer {r.json()['token']}"}


async def _configure(client, **fields):
    r = await client.put("/api/auth/provider", json=fields, headers=await _admin(client))
    assert r.status_code == 200, r.text
    return r.json()


async def _domain(client, username, password=DOMAIN_PW):
    r = await client.post(
        "/api/auth/login",
        json={"username": username, "password": password, "domain": True, "bearer": True},
    )
    client.cookies.clear()
    return r


async def _ldap_on(auth, fake, url=None):
    await _configure(
        auth, domain="firma.test", url=url or fake.ldaps, ca_cert=fake.ca, enabled=True
    )


async def test_status_shows_domain_only_when_enabled(auth, fake_ldap):
    assert (await auth.get("/api/auth/status")).json() == {"auth_enabled": True}
    await _ldap_on(auth, fake_ldap)
    assert (await auth.get("/api/auth/status")).json() == {
        "auth_enabled": True,
        "domain": "firma.test",
    }


async def test_ldap_login_creates_account_once(auth, container, fake_ldap):
    await _ldap_on(auth, fake_ldap)
    first = await _domain(auth, "FIRMA\\Jan")
    assert first.status_code == 200, first.text
    assert first.json()["username"] == "jan" and first.json()["source"] == "domain"
    assert first.json()["display_name"] == "Jan Testowy"
    assert first.json()["roles"] == ["executor"]
    again = await _domain(auth, "jan@firma.test")
    assert again.json()["id"] == first.json()["id"]
    assert fake_ldap.binds == ["jan@firma.test", "jan@firma.test"]
    async with container.db.sessionmaker() as s:
        rows = list(await s.scalars(select(AuditLog)))
    assert [r.action for r in rows].count("user.provision") == 1
    assert DOMAIN_PW not in json.dumps([r.data for r in rows])


async def test_ldap_starttls(auth, fake_ldap):
    await _ldap_on(auth, fake_ldap, url=fake_ldap.starttls)
    assert (await _domain(auth, "jan")).status_code == 200


async def test_domain_account_never_takes_over_local_one(auth, fake_ldap):
    await _ldap_on(auth, fake_ldap)
    r = await _domain(auth, "szef")
    assert r.status_code == 200
    assert r.json()["username"] == "szef@firma.test" and r.json()["roles"] == ["executor"]


async def test_domain_account_has_no_local_password(auth, fake_ldap):
    await _ldap_on(auth, fake_ldap)
    created = await _domain(auth, "jan")
    headers = await _admin(auth)
    reset = await auth.post(f"/api/users/{created.json()['id']}/reset-password", headers=headers)
    assert reset.status_code == 400 and reset.json()["error"]["code"] == "auth.domain_account"
    local = await auth.post(
        "/api/auth/login", json={"username": "jan", "password": DOMAIN_PW, "bearer": True}
    )
    assert local.status_code == 401


async def test_bad_password_and_throttle(auth, container, fake_ldap):
    await _ldap_on(auth, fake_ldap)
    for _ in range(container.settings.login_max_failures):
        assert (await _domain(auth, "jan", "zle-haslo")).status_code == 401
    for variant in ("jan", "JAN@firma.test", "FIRMA\\jan"):
        assert (await _domain(auth, variant)).status_code == 429
    assert len(fake_ldap.binds) == container.settings.login_max_failures


async def test_untrusted_certificate_is_rejected(auth, fake_ldap):
    await _configure(auth, domain="firma.test", url=fake_ldap.ldaps, enabled=True)
    r = await _domain(auth, "jan")
    assert r.status_code == 502 and r.json()["error"]["code"] == "auth.idp_config"
    assert fake_ldap.binds == []


async def test_disabled_account_and_disabled_provider(auth, fake_ldap):
    await _ldap_on(auth, fake_ldap)
    created = await _domain(auth, "jan")
    bearer = {"Authorization": f"Bearer {created.json()['token']}"}
    await _configure(auth, enabled=False)
    assert (await auth.get("/api/me", headers=bearer)).status_code == 401
    assert (await _domain(auth, "jan")).json()["error"]["code"] == "auth.no_domain"
    await _configure(auth, enabled=True)
    await auth.patch(
        f"/api/users/{created.json()['id']}",
        json={"is_active": False},
        headers=await _admin(auth),
    )
    assert (await _domain(auth, "jan")).status_code == 401


async def test_provider_is_admin_only_and_validated(auth, container):
    async with container.db.sessionmaker() as s:
        user = await identity.service.create_user(s, "konfig", "Konfig", ["configurator"])
        await sessions.set_password(s, user, ADMIN_PW)
        await s.commit()
    r = await auth.post(
        "/api/auth/login", json={"username": "konfig", "password": ADMIN_PW, "bearer": True}
    )
    auth.cookies.clear()
    other = {"Authorization": f"Bearer {r.json()['token']}"}
    assert (await auth.get("/api/auth/provider", headers=other)).status_code == 403
    assert (await auth.put("/api/auth/provider", json={}, headers=other)).status_code == 403
    headers = await _admin(auth)
    for bad in (
        {"enabled": True},
        {"default_role": "administrator"},
        {"domain": "firma.test", "url": "http://serwer", "enabled": True},
        {"kind": "oidc", "domain": "f", "issuer": "http://sso.firma.test", "enabled": True},
    ):
        r = await auth.put("/api/auth/provider", json=bad, headers=headers)
        assert r.status_code == 422, bad


class FakeOidc:
    ISSUER = "https://sso.firma.test/realms/firma"

    def __init__(self) -> None:
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.audience = "xbpm"
        self.forms: list[dict[str, str]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/.well-known/openid-configuration"):
            return httpx.Response(
                200,
                json={
                    "issuer": self.ISSUER,
                    "token_endpoint": f"{self.ISSUER}/token",
                    "jwks_uri": f"{self.ISSUER}/keys",
                },
            )
        if path.endswith("/keys"):
            jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key()))
            return httpx.Response(200, json={"keys": [{**jwk, "kid": "k1", "alg": "RS256"}]})
        form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        self.forms.append(form)
        if form["password"] != DOMAIN_PW:
            return httpx.Response(401, json={"error": "invalid_grant"})
        claims = {
            "iss": self.ISSUER,
            "aud": self.audience,
            "sub": "sub-ola",
            "name": "Ola Testowa",
            "exp": int(time.time()) + 300,
        }
        token = jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": "k1"})
        return httpx.Response(200, json={"id_token": token})


async def test_oidc_password_grant(auth, container):
    fake = FakeOidc()
    container.http = HttpFactory(transport=httpx.MockTransport(fake))
    saved = await _configure(
        auth,
        kind="oidc",
        domain="firma.test",
        issuer=fake.ISSUER,
        client_id="xbpm",
        client_secret="sekret-klienta-testowy",
        default_role="agent_author",
        enabled=True,
    )
    assert saved["has_client_secret"] and "sekret-klienta-testowy" not in json.dumps(saved)
    async with container.db.sessionmaker() as s:
        row = await s.get(IdentityProvider, "default")
        assert "sekret-klienta-testowy" not in json.dumps(row.secret)
    headers = await _admin(auth)
    assert (await auth.post("/api/auth/provider/test", headers=headers)).status_code == 204

    assert (await _domain(auth, "ola", "zle")).status_code == 401
    ok = await _domain(auth, "ola")
    assert ok.status_code == 200, ok.text
    assert ok.json()["roles"] == ["agent_author"] and ok.json()["display_name"] == "Ola Testowa"
    assert fake.forms[-1]["client_secret"] == "sekret-klienta-testowy"

    fake.audience = "inna-aplikacja"
    assert (await _domain(auth, "ola")).json()["error"]["code"] == "auth.idp_config"
    async with container.db.sessionmaker() as s:
        assert len(list(await s.scalars(select(User)))) == 2

    # po zmianie adresu wystawcy stary sekret nie może tam trafić
    changed = await _configure(auth, issuer="https://inny.firma.test", enabled=False)
    assert not changed["has_client_secret"]
