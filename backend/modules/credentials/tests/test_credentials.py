# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import pytest
from sqlalchemy import select, text

from app.core.errors import DomainError
from modules.audit import AuditLog
from modules.credentials import Credential

SECRET = "sk-live-SUPER-SECRET-123"


async def _create(client, name="Jira produkcja", kind="api_key", secret=None, meta=None):
    return await client.post(
        "/api/credentials",
        json={
            "name": name,
            "kind": kind,
            "secret": secret if secret is not None else {"value": SECRET},
            "meta": meta if meta is not None else {"location": "header", "name": "X-Api-Key"},
        },
    )


async def test_secret_is_encrypted_never_returned_and_audited(client, container):
    r = await _create(client)
    assert r.status_code == 201, r.text
    body = r.json()
    assert SECRET not in r.text and body["has_secret"] is True and body["name"] == "Jira produkcja"
    for path in ("/api/credentials", "/api/credentials?q=jira"):
        listing = await client.get(path)
        assert SECRET not in listing.text and listing.json()["total"] == 1
    async with container.db.sessionmaker() as s:
        row = await s.scalar(select(Credential))
        assert SECRET not in row.ciphertext and SECRET not in str(row.meta)
        assert row.owner_id  # właściciel = bieżący użytkownik (stub)
        dump = " ".join(
            str(x) for x in (await s.execute(text("SELECT data FROM audit_logs"))).all()
        )
        assert SECRET not in dump
    one = await client.get(f"/api/credentials/{body['id']}")
    assert one.status_code == 200 and SECRET not in one.text and one.json()["kind"] == "api_key"
    resolved = await container.credentials.resolve(body["id"], run_id="r1")
    assert resolved.secret["value"] == SECRET and SECRET not in repr(resolved)
    async with container.db.sessionmaker() as s:
        use = await s.scalar(select(AuditLog).where(AuditLog.action == "credential.use"))
    assert use is not None and use.run_id == "r1"


@pytest.mark.parametrize(
    ("kind", "secret", "meta", "field"),
    [
        ("api_key", {}, {}, "secret.value"),
        ("bearer", {"token": " "}, {}, "secret.token"),
        ("basic", {"username": "a"}, {}, "secret.password"),
        (
            "oauth2_client_credentials",
            {"client_id": "a", "client_secret": "b"},
            {},
            "meta.token_url",
        ),
        (
            "oauth2_jwt",
            {"client_id": "a", "private_key": "nie-pem"},
            {"token_url": "https://idp.example/token"},
            "secret.private_key",
        ),
        (
            "oauth2_jwt",
            {"client_id": "a"},
            {"token_url": "https://idp.example/token", "grant": "inne"},
            "meta.grant",
        ),
        (
            "oauth2_client_credentials",
            {"client_id": "a", "client_secret": "b"},
            {"token_url": "https://idp.example/token", "client_auth": "inne"},
            "meta.client_auth",
        ),
        ("api_key", {"value": "x", "extra": "y"}, {}, "secret.extra"),
        ("api_key", {"value": "x"}, {"location": "cookie"}, "meta.location"),
        ("nope", {"value": "x"}, {}, "kind"),
    ],
)
async def test_each_kind_is_validated_with_human_messages(client, kind, secret, meta, field):
    r = await _create(client, name="Złe", kind=kind, secret=secret, meta=meta)
    assert r.status_code == 422
    assert field in {i["path"] for i in r.json()["error"]["issues"]}


async def test_name_is_human_readable_unique_case_insensitive_and_renamable(client):
    first = (await _create(client, name="  GitHub   firmowy ")).json()
    assert first["name"] == "GitHub firmowy"
    r = await _create(client, name="github FIRMOWY")
    assert r.status_code == 409 and r.json()["error"]["code"] == "credential.exists"
    assert (await _create(client, name="x")).status_code == 422
    r = await client.patch(f"/api/credentials/{first['id']}", json={"name": "GitHub prywatny"})
    assert r.status_code == 200 and r.json()["name"] == "GitHub prywatny"


async def test_rotation_replaces_secret(client, container):
    cred = (await _create(client)).json()
    r = await client.put(
        f"/api/credentials/{cred['id']}/secret", json={"secret": {"value": "nowy-klucz"}}
    )
    assert r.status_code == 200 and r.json()["rotated_at"]
    resolved = await container.credentials.resolve(cred["id"])
    assert resolved.secret == {"value": "nowy-klucz"} and resolved.meta["name"] == "X-Api-Key"


async def test_ciphertext_cannot_be_moved_to_another_credential(client, container):
    a = (await _create(client, name="Pierwsze")).json()
    b = (await _create(client, name="Drugie", secret={"value": "inne"})).json()
    async with container.db.sessionmaker() as s:
        ra, rb = await s.get(Credential, a["id"]), await s.get(Credential, b["id"])
        rb.ciphertext = ra.ciphertext
        await s.commit()
    with pytest.raises(DomainError) as exc:
        await container.credentials.resolve(b["id"])
    assert exc.value.code == "credential.unreadable"


async def test_delete_blocked_while_in_use_and_allowed_after(client, container):
    cred = (await _create(client)).json()
    used = {"on": True}

    async def check(_s, cred_id):
        return ["usługa Jira"] if used["on"] and cred_id == cred["id"] else []

    container.credential_usage.append(check)
    listing = await client.get("/api/credentials")
    assert listing.json()["items"][0]["used_by"] == ["usługa Jira"]
    detail = await client.get(f"/api/credentials/{cred['id']}")
    assert detail.json()["used_by"] == ["usługa Jira"]
    r = await client.delete(f"/api/credentials/{cred['id']}")
    assert r.status_code == 409 and "usługa Jira" in r.json()["error"]["message"]
    used["on"] = False
    assert (await client.delete(f"/api/credentials/{cred['id']}")).status_code == 204
    with pytest.raises(DomainError) as exc:
        await container.credentials.resolve(cred["id"])
    assert exc.value.code == "credential.missing"


async def test_list_loads_when_a_secret_cannot_be_decrypted(client, container):
    created = await client.post(
        "/api/credentials",
        json={"name": "Token", "kind": "bearer", "secret": {"token": "abc"}},
    )
    assert created.status_code == 201, created.text
    async with container.db.sessionmaker() as s:
        cred = await s.get(Credential, created.json()["id"])
        cred.kind, cred.ciphertext = "oauth2_browser", "v2:nieznanyklucz:AAAA"
        await s.commit()

    listing = await client.get("/api/credentials")

    assert listing.status_code == 200, listing.text
    assert listing.json()["items"][0]["connected"] is False


async def test_kinds_endpoint_lists_fields_without_typing(client):
    items = (await client.get("/api/credentials/kinds")).json()["items"]
    by_kind = {i["kind"]: i for i in items}
    assert by_kind["basic"]["secret_fields"] == ["password", "username"]
    assert by_kind["oauth2_client_credentials"]["meta_required"] == ["token_url"]


async def test_credential_folders_are_separate_tree_and_block_delete(client):
    cred = (await _create(client)).json()
    assert cred["folder_id"] is None
    folder = (
        await client.post("/api/folders", json={"scope": "credentials", "name": "Prod"})
    ).json()
    agents = (await client.post("/api/folders", json={"scope": "agents", "name": "Inny"})).json()

    moved = await client.patch(
        f"/api/credentials/{cred['id']}/meta", json={"folder_id": folder["id"]}
    )
    assert moved.status_code == 200 and moved.json()["folder_id"] == folder["id"]
    # folder innego rodzaju zasobów nie pasuje
    wrong = await client.patch(
        f"/api/credentials/{cred['id']}/meta", json={"folder_id": agents["id"]}
    )
    assert wrong.status_code == 404
    listed = (await client.get("/api/folders?scope=credentials")).json()["items"]
    assert [f["id"] for f in listed] == [folder["id"]]

    # usunięcie folderu z zasobem: zasób wraca do katalogu głównego i nie ginie
    assert (await client.delete(f"/api/folders/{folder['id']}")).status_code == 204
    assert (await client.get(f"/api/credentials/{cred['id']}")).json()["folder_id"] is None


async def test_kind_can_change_with_full_new_secret(client, container):
    cred = (await _create(client)).json()
    r = await client.put(
        f"/api/credentials/{cred['id']}/secret", json={"secret": {"token": "tok"}, "kind": "bearer"}
    )
    assert r.status_code == 200 and r.json()["kind"] == "bearer"
    resolved = await container.credentials.resolve(cred["id"])
    assert resolved.kind == "bearer" and resolved.secret == {"token": "tok"}
    incomplete = await client.put(
        f"/api/credentials/{cred['id']}/secret", json={"secret": {"username": "u"}, "kind": "basic"}
    )
    assert incomplete.status_code == 422


async def test_sigv4_requires_region_and_service_and_hides_keys(client):
    body = {
        "name": "Podpis",
        "kind": "sigv4",
        "secret": {"access_key_id": "AK", "secret_access_key": "SK-tajne"},
        "meta": {"region": "eu test/1"},
    }
    r = await client.post("/api/credentials", json=body)
    assert r.status_code == 422
    assert "meta.region" in r.text and "meta.service" in r.text
    body["meta"] = {"region": " eu-test-1 ", "service": "demo", "path_encoding": "triple"}
    assert (await client.post("/api/credentials", json=body)).status_code == 422
    body["meta"].pop("path_encoding")
    r = await client.post("/api/credentials", json=body)
    assert r.status_code == 201 and "SK-tajne" not in r.text
    assert r.json()["meta"] == {
        "region": "eu-test-1",
        "service": "demo",
        "path_encoding": "double",
    }
