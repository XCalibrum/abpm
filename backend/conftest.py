# SPDX-License-Identifier: LicenseRef-ABPM
"""Wspólna konfiguracja testów backendu (ustawiana przed importem aplikacji)."""

from __future__ import annotations

import os

os.environ["ABPM_ENV"] = "test"

pytest_plugins = ["tests.fixtures"]


def pytest_xdist_auto_num_workers() -> int:
    """Liczba procesów dla ``-n auto``. Na PostgreSQL testy dzielą jedną bazę, więc idą po kolei. Na SQLite
    każdy ma własną, a powyżej ośmiu procesów czas już nie spada i częściej zawodzą testy zależne od czasu."""
    if os.environ.get("ABPM_TEST_PG_URL"):
        return 0
    return min(8, os.cpu_count() or 1)
