# SPDX-License-Identifier: LicenseRef-ABPM
"""Wspólna konfiguracja testów backendu (ustawiana przed importem aplikacji)."""

from __future__ import annotations

import os

os.environ["ABPM_ENV"] = "test"

pytest_plugins = ["tests.fixtures"]
