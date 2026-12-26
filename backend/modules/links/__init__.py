# SPDX-License-Identifier: LicenseRef-ABPM
"""A47 — rozwiązywanie adresów stron (nazwa i skrót identyfikatora). Publiczne API modułu."""

from modules.links.service import KINDS, MIN_SHORT, Found, resolve

__all__ = ["KINDS", "MIN_SHORT", "Found", "resolve"]
