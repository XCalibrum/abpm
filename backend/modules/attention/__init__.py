# SPDX-License-Identifier: LicenseRef-ABPM
"""A39 — jedno pytanie: otwarte zadania tego samego kroku sklejone w grupę i jedna odpowiedź. Publiczne API modułu."""

from modules.attention.service import KINDS, MAX_BATCH, answer, get_group, list_groups

__all__ = ["KINDS", "MAX_BATCH", "answer", "get_group", "list_groups"]
