# SPDX-License-Identifier: LicenseRef-ABPM
"""Środowisko usługi w kroku procesu: stała, zmienna i pusta zmienna."""

import pytest

from app.core.errors import DomainError
from modules import services
from modules.engine.service import Engine
from modules.processes.spec import Step


def _environment(source: str, inputs: dict[str, str]) -> str:
    step = Step(id="a", pool="system", kind="service_call", title="A", service_environment=source)
    engine = Engine.__new__(Engine)
    return engine._call_environment(step, {"params": inputs})


def test_default_constant_and_variable() -> None:
    assert _environment("", {}) == ""
    assert _environment("const:production", {}) == "production"
    assert _environment("input:env", {"env": " Preprodukcyjne "}) == "preproduction"


def test_empty_variable_stops_instead_of_using_default() -> None:
    with pytest.raises(DomainError):
        _environment("input:env", {"env": ""})


def test_unknown_name_stays_for_the_gateway_to_refuse() -> None:
    assert services.environment_name("qa") == "qa"
