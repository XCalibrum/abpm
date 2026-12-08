# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

from modules.processes import ProcessSpec, validate


def _spec(step_columns: list[dict]) -> ProcessSpec:
    param_table = {
        "key": "products",
        "label": "Products",
        "type": "table",
        "columns": [{"key": "kolumna_1", "label": "IBAN"}],
    }
    shown = {
        "key": "produkty",
        "label": "Produkty",
        "type": "table",
        "source": "input",
        "path": "products",
        "columns": step_columns,
    }
    return ProcessSpec.model_validate(
        {
            "name": "P",
            "pools": [{"id": "system", "system": True}],
            "inputs": {"sections": [{"fields": [param_table]}]},
            "steps": [
                {
                    "id": "s1",
                    "pool": "system",
                    "kind": "review",
                    "title": "Podgląd",
                    "form": {"read_only": True, "sections": [{"fields": [shown]}]},
                },
                {"id": "s2", "pool": "system", "kind": "end", "title": "Koniec"},
            ],
            "edges": [{"id": "e1", "source": "s1", "target": "s2"}],
            "start": "s1",
        }
    )


def _codes(spec: ProcessSpec) -> set[str]:
    return {i.code for i in validate(spec)}


def test_input_table_with_unknown_columns_is_reported():
    assert "processes.input_table_columns" in _codes(_spec([{"key": "iban", "label": "IBAN"}]))


def test_input_table_with_matching_columns_is_fine():
    assert "processes.input_table_columns" not in _codes(
        _spec([{"key": "kolumna_1", "label": "IBAN"}])
    )
