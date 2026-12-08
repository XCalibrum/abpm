# SPDX-License-Identifier: LicenseRef-ABPM
"""„O programie”: wersja i licencja. Jedno źródło dla API, ekranu Ustawień i Narzędzi ABPM."""

from __future__ import annotations

from typing import Any

from app.version import VERSION

LICENSOR = "Calibrum Sp. z o.o."
#: adres portalu zgłoszeń licencyjnych, pusty do czasu uruchomienia portalu
PORTAL_URL = "https://xbpm.pl"


def about() -> dict[str, Any]:
    return {
        "name": "ABPM",
        "version": VERSION,
        "licensor": LICENSOR,
        "license": "LicenseRef-ABPM",
        "noncommercial": "PolyForm Noncommercial 1.0.0",
        "commercial_price_eur_year": 1000,
        "portal_url": PORTAL_URL,
    }
