# SPDX-License-Identifier: LicenseRef-ABPM
"""A13 — anonimizator danych osobowych (pamięć agentów, logi). Publiczne API modułu."""

from modules.anonymizer.service import anonymize

__all__ = ["anonymize"]
