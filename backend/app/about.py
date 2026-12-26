# SPDX-License-Identifier: LicenseRef-ABPM
"""„O programie”: wersja i licencja. Jedno źródło dla API, ekranu Ustawień i Narzędzi XBPM."""

from __future__ import annotations

from typing import Any

from app import updates
from app.version import VERSION, entries

LICENSOR = "Calibrum Sp. z o.o."
#: adres portalu zgłoszeń licencyjnych, pusty do czasu uruchomienia portalu
PORTAL_URL = "https://xbpm.pl"


def about() -> dict[str, Any]:
    return {
        "name": "XBPM",
        "version": VERSION,
        "history": [{k: e[k] for k in ("version", "date", "pl", "en")} for e in entries()[:20]],
        "licensor": LICENSOR,
        "license": "LicenseRef-ABPM",
        "noncommercial": "PolyForm Noncommercial 1.0.0",
        "commercial_price_eur_year": 120,
        "portal_url": PORTAL_URL,
        "addons": "XBPM Voice: dyktowanie do pól, rozpoznawanie mowy na serwerze XBPM. Instaluje administrator "
        "w Ustawieniach, karta System. Dodatki w osobnych paczkach (np. UDM, urządzenia podłączone do serwera) instaluje "
        "administrator w Ustawieniach, zakładka Dodatki.",
        # instalacja z kreatora może się aktualizować z pliku ZIP (też bez internetu)
        "installer": updates.installer_managed(),
        "offline_bundle": updates.offline_bundle(),
    }
