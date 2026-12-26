# SPDX-License-Identifier: LicenseRef-ABPM
"""Definicja zapisana w 0.4.9 (z polem usuniętej funkcji) wczytuje się dalej."""

from __future__ import annotations

from modules.processes import Step


def test_saved_step_with_removed_field_still_loads():
    step = Step.model_validate(
        {"id": "a", "pool": "p", "kind": "task", "title": "Krok", "proof": False}
    )
    assert "proof" not in step.model_dump()
