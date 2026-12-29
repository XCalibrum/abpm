# SPDX-License-Identifier: LicenseRef-ABPM
"""Kody jednorazowe do przepisania przez człowieka (urządzenia w kiosku, goście) i skróty sekretów."""

from __future__ import annotations

import hashlib
import secrets

#: bez znaków mylących się przy przepisywaniu (0/O, 1/I/L)
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8


def new_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


def normalize_code(raw: str) -> str:
    """Wielkość liter, myślnik i spacje nie mają znaczenia."""
    return "".join(ch for ch in raw.upper() if ch in ALPHABET)


def pretty(code: str) -> str:
    return f"{code[:4]}-{code[4:]}"


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()
