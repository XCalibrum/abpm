# SPDX-License-Identifier: LicenseRef-ABPM
"""Hasła (Argon2id) i tokeny sesji (losowe, w bazie tylko HMAC)."""

from __future__ import annotations

import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()
# Hash do weryfikacji „na pusto”, gdy użytkownik nie istnieje (stały czas odpowiedzi).
_DUMMY_HASH = _hasher.hash("dummy-password-for-timing")

MIN_PASSWORD_LENGTH = 10


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def password_problems(password: str, username: str) -> list[str]:
    problems = []
    if len(password) < MIN_PASSWORD_LENGTH:
        problems.append(f"Hasło musi mieć co najmniej {MIN_PASSWORD_LENGTH} znaków.")
    if username and username.lower() in password.lower():
        problems.append("Hasło nie może zawierać nazwy użytkownika.")
    if len(set(password)) < 5:
        problems.append("Hasło jest zbyt proste.")
    return problems


# bez znaków łatwych do pomylenia (0/O, 1/l/I) — hasło tymczasowe bywa przepisywane ręcznie
_TEMP_ALPHABET = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
TEMP_PASSWORD_LENGTH = 16


def generate_password(username: str = "") -> str:
    """Losowe hasło tymczasowe spełniające politykę haseł (CSPRNG)."""
    while True:
        candidate = "".join(secrets.choice(_TEMP_ALPHABET) for _ in range(TEMP_PASSWORD_LENGTH))
        if not password_problems(candidate, username):
            return candidate


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def token_digest(token: str, secret_key: str) -> str:
    return hmac.new(secret_key.encode(), token.encode(), hashlib.sha256).hexdigest()
