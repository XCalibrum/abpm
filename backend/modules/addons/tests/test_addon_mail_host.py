# SPDX-License-Identifier: LicenseRef-ABPM
"""Poczta w ``Host``: logowanie z sejfu, sprawdzony adres serwera i blokada dróg na zewnątrz."""

from __future__ import annotations

import pytest

from app.core.errors import DomainError
from modules import identity
from modules.addons.deps import addons_of
from modules.addons.host import Host

SECRET = {"username": "biuro@firma.example", "password": "zmyslone"}


@pytest.fixture
def host(client, container, tmp_path) -> Host:
    return Host("mail", tmp_path, addons_of(client._transport.app.state)._container)


async def _principal(container, permissions: list[str]) -> identity.Principal:
    async with container.db.sessionmaker() as s:
        user = await identity.service.create_user(s, "ola", "Ola", permissions)
        await s.commit()
        return await identity.principal_for(s, user)


async def test_login_comes_from_the_vault_and_listing_needs_permission(client, container, host):
    created = await client.post(
        "/api/credentials", json={"name": "Poczta", "kind": "basic", "secret": SECRET}
    )
    cred_id = created.json()["id"]
    assert await host.mail_login(cred_id, "inny@firma.example") == {**SECRET, "token": ""}
    admin = await _principal(container, ["administrator"])
    async with host.session() as s:
        listed = await host.mail_credentials(s, admin)
        assert listed["items"] == [{"id": cred_id, "name": "Poczta", "kind": "basic"}]
        nobody = identity.Principal(
            user_id=admin.user_id, username="x", display_name="X", permissions=frozenset()
        )
        with pytest.raises(DomainError):
            await host.mail_credentials(s, nobody)


async def test_cloud_metadata_is_not_a_mail_server(host):
    with pytest.raises(DomainError) as denied:
        await host.mail_address("169.254.169.254", 993)
    assert denied.value.code == "mail.host"
    assert await host.mail_address("127.0.0.1", 993) == "127.0.0.1"


async def test_password_never_leaves_without_tls(host):
    with pytest.raises(DomainError) as refused:
        await host.send_mail(
            {"host": "poczta.firma.example", "port": 25, "security": "none"}, None, "", "a"
        )
    assert refused.value.code == "mail.bad_config"
