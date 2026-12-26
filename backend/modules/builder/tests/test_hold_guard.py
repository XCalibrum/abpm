# SPDX-License-Identifier: LicenseRef-ABPM
"""Agent nie omija poczekalni skutków przez krok procesu."""

from __future__ import annotations

import pytest

from app.core.errors import DomainError
from modules.builder.hold_guard import ensure_process
from modules.processes import ProcessSpec


def _spec(*, skip: bool, operation: str = "transfer", agent: str = "a1") -> ProcessSpec:
    return ProcessSpec.model_validate(
        {
            "name": "Płatność",
            "pools": [
                {"id": "ai", "name": "Agent", "agent_id": agent},
                {"id": "system", "name": "System", "system": True},
            ],
            "steps": [
                {"id": "kup", "pool": "ai", "kind": "task", "title": "Kup", "skip_hold": skip},
                {
                    "id": "przelew",
                    "pool": "system",
                    "kind": "service_call",
                    "title": "Przelew",
                    "service_id": "bank",
                    "service_operation": operation,
                    "skip_hold": skip,
                },
            ],
            "edges": [],
        }
    )


def test_agent_cannot_add_an_exception():
    for before in (None, _spec(skip=False)):
        with pytest.raises(DomainError) as exc:
            ensure_process(_spec(skip=True), before)
        assert exc.value.code == "builder.escalation"


def test_human_exception_survives_other_edits_but_not_a_new_target():
    human = _spec(skip=True)
    ensure_process(_spec(skip=True), human)
    ensure_process(_spec(skip=False), human)
    for changed in (_spec(skip=True, operation="usun"), _spec(skip=True, agent="a2")):
        with pytest.raises(DomainError):
            ensure_process(changed, human)
