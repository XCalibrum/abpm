# SPDX-License-Identifier: LicenseRef-ABPM
"""A34 — szybkie akcje obiektów: proces uruchamiany z menu na widoku rekordu. Publiczne API modułu."""

from modules.quick_actions.models import QuickAction
from modules.quick_actions.service import (
    delete,
    describe,
    for_record,
    get_action,
    list_actions,
    problems,
    process_info,
    save,
    to_spec,
    values_for,
)
from modules.quick_actions.spec import ICONS, MAX_ACTIONS, Param, QuickActionSpec

__all__ = [
    "ICONS",
    "MAX_ACTIONS",
    "Param",
    "QuickAction",
    "QuickActionSpec",
    "delete",
    "describe",
    "for_record",
    "get_action",
    "list_actions",
    "problems",
    "process_info",
    "save",
    "to_spec",
    "values_for",
]
