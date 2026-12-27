# SPDX-License-Identifier: LicenseRef-ABPM
"""Punkty kontrolne w narzędziach Budowniczego: schemat, dopisanie, zmiana i linia po usunięciu kroku."""

from __future__ import annotations

from modules.builder.process_edit import apply_changes
from modules.builder.schemas import schema_for


def _spec() -> dict:
    return {
        "pools": [],
        "steps": [{"id": "a"}, {"id": "b"}, {"id": "c"}],
        "edges": [
            {"id": "e1", "source": "a", "target": "b"},
            {"id": "e2", "source": "b", "target": "c"},
        ],
    }


def test_schema_describes_checkpoints():
    assert "checkpoints" in schema_for("process")["example"]["punkty_kontrolne"]


def test_checkpoint_is_added_changed_and_removed():
    added = apply_changes(_spec(), {"checkpoints": [{"id": "p", "after": ["b"]}]})
    changed = apply_changes(added, {"checkpoints": [{"id": "p", "instructions": "Sumy"}]})
    assert changed["checkpoints"] == [{"id": "p", "after": ["b"], "instructions": "Sumy"}]
    assert apply_changes(changed, {"remove_checkpoints": ["p"]})["checkpoints"] == []


def test_line_moves_up_when_its_step_is_removed():
    added = apply_changes(_spec(), {"checkpoints": [{"id": "p", "after": ["b"]}]})
    assert apply_changes(added, {"remove_steps": ["b"]})["checkpoints"][0]["after"] == ["a"]
