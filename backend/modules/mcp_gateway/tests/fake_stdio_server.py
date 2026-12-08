# SPDX-License-Identifier: LicenseRef-ABPM
"""Minimalny serwer MCP na stdio do testów wykrywania narzędzi (bez zależności)."""

import json
import os
import sys

print("log: start", flush=True)  # nie-JSON na stdout — klient ma to pominąć
for line in sys.stdin:
    msg = json.loads(line)
    if "id" not in msg:
        continue
    if msg["method"] == "initialize":
        result = {
            "protocolVersion": "2025-03-26",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "fake"},
        }
    elif msg["method"] == "tools/list":
        result = {
            "tools": [
                {
                    "name": "browser_navigate",
                    "description": "token=" + os.environ.get("FAKE_TOKEN", ""),
                    "inputSchema": {"type": "object", "properties": {"url": {"type": "string"}}},
                    "annotations": {"readOnlyHint": False},
                },
                {
                    "name": "browser_snapshot",
                    "description": "Zrzut",
                    "annotations": {"readOnlyHint": True},
                },
            ]
        }
    else:
        result = {}
    print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}), flush=True)
