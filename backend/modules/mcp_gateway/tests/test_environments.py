# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia na środowisko usługi: nazwy, odwołania i pokazywanie przy kilku aktywnych."""

from modules.agents.spec import ToolRefIn
from modules.mcp_gateway.catalog import ToolRef


def test_reference_without_environment_keeps_old_shape() -> None:
    assert ToolRef("s", "op").to_dict() == {"service_id": "s", "operation": "op"}
    assert ToolRefIn(service_id="s", operation="op").model_dump() == {
        "service_id": "s",
        "operation": "op",
    }
    chosen = ToolRefIn(service_id="s", operation="op", environment="production")
    assert chosen.model_dump()["environment"] == "production"
    assert ToolRef.parse(chosen.model_dump()) == ToolRef("s", "op", "production")
