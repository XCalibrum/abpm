# SPDX-License-Identifier: LicenseRef-ABPM
"""Szyfrowanie danych poufnych w spoczynku (AES-256-GCM, klucze wyprowadzone z ABPM_SECRET_KEY).

Zaszyfrowana wartość ma postać ``{"$sealed": "<szyfrogram>"}`` — łatwo ją rozpoznać
i nigdy nie zawiera jawnego tekstu. Formaty szyfrogramu:

* ``v2:<kid>:<base64>`` — zapis bieżący; ``kid`` to identyfikator klucza (8 znaków skrótu
  klucza pochodnego), dzięki któremu odczyt od razu wybiera właściwy klucz;
* ``v1:<base64>`` — starszy zapis bez identyfikatora; odczytywany kolejno każdym znanym kluczem.

Rotacja klucza bez utraty danych (ADR-010): nowy klucz w ``ABPM_SECRET_KEY``, poprzedni
(poprzednie) w ``ABPM_SECRET_KEY_PREVIOUS``; zapis zawsze kluczem bieżącym, odczyt każdym
z kluczy. Przeszyfrowanie danych na nowy klucz (``rotate``) — narzędzie CLI dojdzie razem z obsługą
rotacji w XBPM.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from collections.abc import Sequence
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

SEALED = "$sealed"
_AAD_VERSION = "v1"  # stała część danych uwierzytelnianych — wspólna dla v1 i v2
_CURRENT = "v2"

Keyring = list[tuple[str, AESGCM]]
_keys: Keyring = []


def _derive(secret_key: str) -> tuple[str, AESGCM]:
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=b"abpm-sealing", info=b"v1").derive(
        secret_key.encode()
    )
    kid = hashlib.sha256(b"abpm-kid|" + key).hexdigest()[:8]
    return kid, AESGCM(key)


def configure(secret_key: str, previous: Sequence[str] = ()) -> None:
    """Ustawia klucz bieżący (zapis) i poprzednie (tylko odczyt)."""
    global _keys
    ring: Keyring = [_derive(secret_key)]
    for old in previous:
        derived = _derive(old)
        if all(derived[0] != kid for kid, _ in ring):
            ring.append(derived)
    _keys = ring


def _ring() -> Keyring:
    if not _keys:
        from app.core.config import get_settings

        settings = get_settings()
        configure(settings.resolved_secret_key(), settings.previous_secret_keys())
    return _keys


def current_key_id() -> str:
    return _ring()[0][0]


def shell_hook_key(secret_key: str, run_id: str) -> str:
    """Klucz haka powłoki (A46): pozwala zapytać tylko o ten jeden przebieg."""
    message = f"abpm-shell-hook|{run_id}".encode()
    return hmac.new(secret_key.encode(), message, hashlib.sha256).hexdigest()


def is_sealed(value: Any) -> bool:
    return isinstance(value, dict) and set(value) == {SEALED}


def _aad(context: str) -> bytes:
    return f"{_AAD_VERSION}|{context}".encode()


def seal(value: Any, context: str = "") -> dict[str, str]:
    """``context`` (np. id rekordu) wiąże szyfrogram z miejscem — nie da się go przenieść."""
    kid, aead = _ring()[0]
    nonce = os.urandom(12)
    data = json.dumps(value, ensure_ascii=False).encode()
    blob = nonce + aead.encrypt(nonce, data, _aad(context))
    return {SEALED: f"{_CURRENT}:{kid}:{base64.b64encode(blob).decode()}"}


def _parse(text: str) -> tuple[str | None, bytes]:
    """(kid albo ``None`` dla v1, bajty nonce+szyfrogram)."""
    version, _, rest = text.partition(":")
    if version == "v1":
        return None, base64.b64decode(rest)
    if version == _CURRENT:
        kid, _, payload = rest.partition(":")
        return kid, base64.b64decode(payload)
    raise ValueError("Nieznana wersja szyfrowania")


def unseal(value: Any, context: str = "") -> Any:
    if not is_sealed(value):
        return value
    kid, blob = _parse(str(value[SEALED]))
    ring = _ring()
    candidates = [aead for k, aead in ring if kid is None or k == kid]
    if not candidates:
        raise ValueError("Brak klucza szyfrującego tej wartości (sprawdź ABPM_SECRET_KEY_PREVIOUS)")
    for aead in candidates:
        try:
            return json.loads(aead.decrypt(blob[:12], blob[12:], _aad(context)))
        except InvalidTag:
            continue
    raise ValueError("Nie udało się odszyfrować wartości (zły klucz albo zmieniony kontekst)")


def needs_rotation(value: Any) -> bool:
    """Czy wartość jest zaszyfrowana inaczej niż bieżącym kluczem w bieżącym formacie."""
    if not is_sealed(value):
        return False
    try:
        kid, _ = _parse(str(value[SEALED]))
    except ValueError:
        return True
    return kid != current_key_id()


def rotate(value: Any, context: str = "") -> Any:
    """Przeszyfrowuje wartość na klucz bieżący; wartość już bieżąca zostaje bez zmian."""
    if not needs_rotation(value):
        return value
    return seal(unseal(value, context), context)
