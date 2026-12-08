# SPDX-License-Identifier: LicenseRef-ABPM
"""Fixtury testów asystenta napraw (atrapa wykonawcy z testów silnika)."""

import pytest

from modules.engine.tests.test_engine import agent_reply  # noqa: F401


@pytest.fixture(autouse=True)
def _repair_on(container):
    container.repair.enabled_override = None  # decyduje ustawienie ``repair.enabled``
