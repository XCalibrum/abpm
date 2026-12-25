# SPDX-License-Identifier: LicenseRef-ABPM
"""Wspólne fixtury: atrapa wykonawcy agenta z testów silnika, w każdym teście (Claude CLI się nie uruchamia)."""

import pytest

from modules.engine.tests.test_engine import agent_reply  # noqa: F401


@pytest.fixture(autouse=True)
def _no_cli(agent_reply):  # noqa: F811
    agent_reply(lambda _prompt: "Gotowe")
