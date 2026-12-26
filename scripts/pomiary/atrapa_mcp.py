# SPDX-License-Identifier: LicenseRef-ABPM
"""Atrapowy serwer MCP (HTTP na 127.0.0.1) do pomiarów: podane narzędzia, żadnych danych produktu."""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


class Server:
    """``tools`` to opisy narzędzi MCP, ``handler(nazwa, argumenty)`` zwraca tekst wyniku."""

    def __init__(
        self, tools: list[dict[str, Any]], handler: Callable[[str, dict[str, Any]], str]
    ) -> None:
        self.tools, self.handler = tools, handler
        self.seen_auth: list[str] = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *_: Any) -> None:
                pass

            def _send(self, code: int, body: Any = None) -> None:
                raw = b"" if body is None else json.dumps(body, ensure_ascii=False).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self) -> None:
                self._send(405)

            def do_DELETE(self) -> None:
                self._send(200)

            def do_POST(self) -> None:
                msg = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                outer.seen_auth.append(self.headers.get("Authorization", ""))
                if "id" not in msg:
                    self._send(202)
                    return
                method, params = msg.get("method"), msg.get("params") or {}
                result: dict[str, Any] = {}
                if method == "initialize":
                    result = {
                        "protocolVersion": params.get("protocolVersion", "2025-06-18"),
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "atrapa", "version": "1"},
                    }
                elif method == "tools/list":
                    result = {"tools": outer.tools}
                elif method == "tools/call":
                    try:
                        text, bad = (
                            outer.handler(params["name"], params.get("arguments") or {}),
                            False,
                        )
                    except Exception as e:
                        text, bad = f"Błąd: {e}", True
                    result = {"content": [{"type": "text", "text": text}], "isError": bad}
                self._send(200, {"jsonrpc": "2.0", "id": msg["id"], "result": result})

        self._http = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self._http.serve_forever, daemon=True).start()

    def config(self, token: str = "probna", name: str = "dane") -> dict[str, Any]:  # noqa: S107
        url = f"http://127.0.0.1:{self._http.server_address[1]}/mcp"
        return {name: {"type": "http", "url": url, "headers": {"Authorization": f"Bearer {token}"}}}

    def close(self) -> None:
        self._http.shutdown()
        self._http.server_close()
