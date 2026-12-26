# SPDX-License-Identifier: LicenseRef-ABPM
"""A48: autonomia zarabiana, etap 1 (ciche przewidywanie decyzji i raport zgodności). Publiczne API modułu.

Pojedynczego przewidywania nie eksportujemy celowo: nikt poza raportem nie może go odczytać."""

from modules.autonomy.models import DecisionPrediction, RequiredStep
from modules.autonomy.report import DEFAULT_TARGET, TARGETS
from modules.autonomy.service import Observer, report

__all__ = [
    "DEFAULT_TARGET",
    "TARGETS",
    "DecisionPrediction",
    "Observer",
    "RequiredStep",
    "report",
]
