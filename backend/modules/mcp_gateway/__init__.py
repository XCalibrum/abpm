# SPDX-License-Identifier: LicenseRef-ABPM
"""A08 — brama MCP: serwer MCP XBPM, narzędzia z usług, zewnętrzne serwery MCP. Publiczne API."""

from modules.mcp_gateway import portal, relay
from modules.mcp_gateway.catalog import ToolInfo, ToolRef, list_tools, slug, tools_for
from modules.mcp_gateway.external import (
    ADDON,
    ADDON_MANAGED,
    McpClientError,
    call_tool,
    client_config,
    credential_usage,
    discover,
    export_spec,
    import_spec,
    needs_relay,
    search_servers,
)
from modules.mcp_gateway.external import create as create_server
from modules.mcp_gateway.external import delete as delete_server
from modules.mcp_gateway.external import get as get_server
from modules.mcp_gateway.external import save_addon as save_addon_server
from modules.mcp_gateway.external import to_dict as server_view
from modules.mcp_gateway.external import update as update_server
from modules.mcp_gateway.grants import (
    DECIDED_GRANT,
    Grant,
    issue,
    revoke_run,
    verify,
)
from modules.mcp_gateway.importer import apply as import_servers
from modules.mcp_gateway.importer import export as export_servers
from modules.mcp_gateway.importer import preview as preview_import
from modules.mcp_gateway.interchange import load as load_servers_file
from modules.mcp_gateway.models import McpGrant, McpPackage, McpServer
from modules.mcp_gateway.packages import (
    agent_package_plan,
    agent_package_view,
    agent_packages,
    list_packages,
)
from modules.mcp_gateway.packages import export_catalog as export_package_catalog
from modules.mcp_gateway.packages import export_package as export_package_doc
from modules.mcp_gateway.packages import get_view as get_package
from modules.mcp_gateway.packages import import_apply as import_packages
from modules.mcp_gateway.packages import import_preview as preview_packages
from modules.mcp_gateway.packages import install as install_package
from modules.mcp_gateway.packages import uninstall as uninstall_package
from modules.mcp_gateway.server import RESULT_KEEPERS, BuiltinTool, RichResult
from modules.mcp_gateway.service_servers import SERVICE, ServiceServer, get_any, may_call
from modules.mcp_gateway.service_servers import call as call_service_tool
from modules.mcp_gateway.service_servers import of_service as get_service_server

__all__ = [
    "ADDON",
    "ADDON_MANAGED",
    "DECIDED_GRANT",
    "RESULT_KEEPERS",
    "SERVICE",
    "BuiltinTool",
    "Grant",
    "McpClientError",
    "McpGrant",
    "McpPackage",
    "McpServer",
    "RichResult",
    "ServiceServer",
    "ToolInfo",
    "ToolRef",
    "agent_package_plan",
    "agent_package_view",
    "agent_packages",
    "call_service_tool",
    "call_tool",
    "client_config",
    "create_server",
    "credential_usage",
    "delete_server",
    "discover",
    "export_package_catalog",
    "export_package_doc",
    "export_servers",
    "export_spec",
    "get_any",
    "get_package",
    "get_server",
    "get_service_server",
    "import_packages",
    "import_servers",
    "import_spec",
    "install_package",
    "issue",
    "list_packages",
    "list_tools",
    "load_servers_file",
    "may_call",
    "needs_relay",
    "portal",
    "preview_import",
    "preview_packages",
    "relay",
    "revoke_run",
    "save_addon_server",
    "search_servers",
    "server_view",
    "slug",
    "tools_for",
    "uninstall_package",
    "update_server",
    "verify",
]
