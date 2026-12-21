# SPDX-License-Identifier: LicenseRef-ABPM
"""A34 — szybkie akcje obiektów (proces z menu na widoku rekordu) i wyzwalacze rekordów (proces startuje sam po
utworzeniu albo zmianie rekordu). Publiczne API modułu."""

from modules.quick_actions import record_triggers
from modules.quick_actions.models import QuickAction, RecordTrigger, RecordTriggerRun
from modules.quick_actions.record_triggers import RecordTriggers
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
from modules.quick_actions.spec import (
    ICONS,
    MAX_ACTIONS,
    MAX_TRIGGERS,
    Param,
    QuickActionSpec,
    RecordTriggerSpec,
)

__all__ = [
    "ICONS",
    "MAX_ACTIONS",
    "MAX_TRIGGERS",
    "Param",
    "QuickAction",
    "QuickActionSpec",
    "RecordTrigger",
    "RecordTriggerRun",
    "RecordTriggerSpec",
    "RecordTriggers",
    "delete",
    "describe",
    "for_record",
    "get_action",
    "list_actions",
    "problems",
    "process_info",
    "record_triggers",
    "save",
    "to_spec",
    "values_for",
]
