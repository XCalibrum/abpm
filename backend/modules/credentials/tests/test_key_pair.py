# SPDX-License-Identifier: LicenseRef-ABPM
"""Poświadczenie z parą kluczy: klucz zaszyfrowany wymaga pasującego hasła."""

from __future__ import annotations

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def _pem(password: str) -> str:
    return (
        ec.generate_private_key(ec.SECP256R1())
        .private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.BestAvailableEncryption(password.encode()),
        )
        .decode()
    )


async def test_encrypted_key_needs_its_passphrase(client, container):
    secret = {"username": "loader", "private_key": _pem("dobre"), "passphrase": "zle"}
    body = {"name": "Klucz bazy", "kind": "key_pair", "secret": secret}
    refused = await client.post("/api/credentials", json=body)
    assert refused.status_code == 422 and "secret.private_key" in refused.text
    secret["passphrase"] = "dobre"
    saved = await client.post("/api/credentials", json=body)
    assert saved.status_code == 201 and "PRIVATE KEY" not in saved.text
    resolved = await container.services.credentials.resolve(saved.json()["id"])
    assert resolved.secret["username"] == "loader"
