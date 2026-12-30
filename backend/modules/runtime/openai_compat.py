# SPDX-License-Identifier: LicenseRef-ABPM
"""Wykonawca ``openai-compatible``: API ``/chat/completions`` (OpenAI, Azure, Ollama, vLLM, LM Studio…).

Pętla agenta po stronie XBPM: model dostaje narzędzia z serwerów MCP agenta (przepustka XBPM i
zewnętrzne serwery HTTP z pliku konfiguracji uruchomienia), wywołania idą przez JSON-RPC do tych
serwerów. Nie ma narzędzi wbudowanych CLI (pliki, powłoka, web) ani serwerów MCP typu stdio.
Historia rozmowy (``--resume`` odpowiednik) leży w ``RunSpec.state_dir/<session>.json``.
Zdarzenia są te same co z Claude CLI (``RuntimeEvent``), więc UI i silnik nie widzą różnicy.
"""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any

import httpx

from app.core.outbound import OutboundDenied
from modules.runtime.cli import EventSink, RunOutcome, RunSpec
from modules.runtime.stream import MAX_TOOL_RESULT_CHARS, RuntimeEvent

NAME = "openai-compatible"
MAX_TURNS = 25
PROTOCOL = "2025-06-18"
FN_NAME = re.compile(r"[^A-Za-z0-9_-]")


class ApiError(Exception):
    """Błąd dostawcy opisany po ludzku (bez sekretów)."""


def ollama_url(base_url: str) -> str:
    """Adres API zgodnego z OpenAI (``…/v1``) → korzeń natywnego API Ollama."""
    return base_url.rstrip("/").removesuffix("/v1")


def _ollama_message(message: dict[str, Any]) -> dict[str, Any]:
    """Wiadomość z historii (format OpenAI) → ``/api/chat``: treść to napis, argumenty to obiekt."""
    out = {**message, "content": message.get("content") or ""}
    if message.get("tool_calls"):
        calls = []
        for call in message["tool_calls"]:
            try:
                args = json.loads(call["function"]["arguments"] or "{}")
            except ValueError:
                args = {}
            calls.append({"function": {"name": call["function"]["name"], "arguments": args}})
        out["tool_calls"] = calls
    return out


def _friendly(status: int, body: str) -> str:
    detail = ""
    try:
        err = json.loads(body).get("error")
        detail = str(err.get("message") if isinstance(err, dict) else err or "")[:300]
    except (ValueError, AttributeError):
        pass
    reasons = {
        401: "Dostawca odrzucił klucz API. Sprawdź poświadczenie w Ustawieniach.",
        403: "Dostawca odmówił dostępu (klucz bez uprawnień do tego modelu).",
        404: "Nie znaleziono modelu lub adresu API. Sprawdź adres i nazwę modelu.",
        429: "Dostawca ogranicza liczbę zapytań albo skończył się limit konta.",
    }
    base = reasons.get(status, f"Dostawca zwrócił błąd {status}.")
    return f"{base} {detail}".strip()


class _McpTools:
    """Narzędzia z serwerów MCP typu HTTP: lista (``tools/list``) i wywołania (``tools/call``)."""

    def __init__(self, client: httpx.AsyncClient, servers: dict[str, Any], allowed: list[str]):
        self.client = client
        self.servers = {k: v for k, v in servers.items() if v.get("type") == "http"}
        self.allowed = allowed
        self.routes: dict[str, tuple[str, str]] = {}  # nazwa funkcji → (serwer, narzędzie)
        self.unreachable: list[str] = []
        self._id = 0

    async def _rpc(self, server: str, method: str, params: dict[str, Any] | None = None) -> Any:
        cfg = self.servers[server]
        self._id += 1
        resp = await self.client.post(
            cfg["url"],
            headers={
                **(cfg.get("headers") or {}),
                "Accept": "application/json, text/event-stream",
            },
            json={"jsonrpc": "2.0", "id": self._id, "method": method, "params": params or {}},
            timeout=120,
        )
        resp.raise_for_status()
        text = resp.text
        if "text/event-stream" in resp.headers.get("content-type", ""):
            data = [ln[5:].strip() for ln in text.splitlines() if ln.startswith("data:")]
            text = data[-1] if data else "{}"
        body = json.loads(text)
        if "error" in body:
            raise ApiError(str(body["error"].get("message", "Błąd serwera MCP.")))
        return body.get("result") or {}

    def _permitted(self, server: str, tool: str) -> bool:
        return f"mcp__{server}" in self.allowed or f"mcp__{server}__{tool}" in self.allowed

    async def definitions(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for server in self.servers:
            try:
                await self._rpc(
                    server,
                    "initialize",
                    {
                        "protocolVersion": PROTOCOL,
                        "capabilities": {},
                        "clientInfo": {"name": "abpm", "version": "1"},
                    },
                )
                tools = (await self._rpc(server, "tools/list")).get("tools", [])
            except (httpx.HTTPError, OutboundDenied, ApiError, ValueError):
                # niedostępny serwer = agent pracuje bez jego narzędzi, przebieg dostaje ostrzeżenie
                self.unreachable.append(server)
                continue
            for tool in tools:
                name = str(tool.get("name", ""))
                if not name or not self._permitted(server, name):
                    continue
                fn = FN_NAME.sub("_", name if server == "abpm" else f"{server}__{name}")[:64]
                self.routes[fn] = (server, name)
                out.append(
                    {
                        "type": "function",
                        "function": {
                            "name": fn,
                            "description": str(tool.get("description", ""))[:1000],
                            "parameters": tool.get("inputSchema")
                            or {"type": "object", "properties": {}},
                        },
                    }
                )
        return out

    async def call(self, fn: str, arguments: dict[str, Any]) -> tuple[str, bool]:
        route = self.routes.get(fn)
        if route is None:
            return f"Nieznane narzędzie: {fn}.", True
        try:
            result = await self._rpc(
                route[0], "tools/call", {"name": route[1], "arguments": arguments}
            )
        except (httpx.HTTPError, OutboundDenied, ApiError, ValueError) as exc:
            return f"Wywołanie narzędzia nie powiodło się: {type(exc).__name__}.", True
        parts = [
            str(c.get("text", ""))
            for c in result.get("content", [])
            if isinstance(c, dict) and c.get("type") == "text"
        ]
        return "\n".join(parts), bool(result.get("isError"))


def _load_servers(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    servers = data.get("mcpServers")
    return servers if isinstance(servers, dict) else {}


def _load_history(path: Path | None) -> list[dict[str, Any]]:
    if path is None or not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return data if isinstance(data, list) else []


class OpenAiRuntime:
    name = NAME

    def __init__(
        self,
        base_url: str,
        headers: dict[str, str] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.headers = headers or {}
        self.transport = transport

    async def run(self, spec: RunSpec, on_event: EventSink, cancel: asyncio.Event) -> RunOutcome:
        task = asyncio.ensure_future(self._loop(spec, on_event))
        cancel_wait = asyncio.ensure_future(cancel.wait())
        try:
            done, _ = await asyncio.wait(
                {task, cancel_wait},
                timeout=spec.timeout_seconds,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if task in done:
                return task.result()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            return RunOutcome("cancelled" if cancel_wait in done else "timeout", None)
        finally:
            cancel_wait.cancel()

    async def _stream_completion(
        self,
        client: httpx.AsyncClient,
        payload: dict[str, Any],
        on_event: EventSink,
    ) -> tuple[str, list[dict[str, Any]], dict[str, Any]]:
        text: list[str] = []
        calls: dict[int, dict[str, str]] = {}
        usage: dict[str, Any] = {}
        async with client.stream(
            "POST", f"{self.base_url}/chat/completions", json=payload, headers=self.headers
        ) as resp:
            if resp.status_code >= 400:
                raise ApiError(
                    _friendly(resp.status_code, (await resp.aread()).decode("utf-8", "replace"))
                )
            async for line in resp.aiter_lines():
                if not line.startswith("data:"):
                    continue
                raw = line[5:].strip()
                if raw == "[DONE]":
                    break
                try:
                    chunk = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(chunk.get("usage"), dict):
                    usage = chunk["usage"]
                for choice in chunk.get("choices") or []:
                    delta = choice.get("delta") or {}
                    if delta.get("content"):
                        text.append(str(delta["content"]))
                        await on_event(RuntimeEvent("text_delta", {"text": str(delta["content"])}))
                    for tc in delta.get("tool_calls") or []:
                        slot = calls.setdefault(
                            int(tc.get("index", 0)), {"id": "", "name": "", "arguments": ""}
                        )
                        slot["id"] = tc.get("id") or slot["id"]
                        fn = tc.get("function") or {}
                        slot["name"] += fn.get("name") or ""
                        slot["arguments"] += fn.get("arguments") or ""
        return "".join(text), [calls[i] for i in sorted(calls)], usage

    async def _stream_ollama(
        self,
        client: httpx.AsyncClient,
        payload: dict[str, Any],
        on_event: EventSink,
    ) -> tuple[str, list[dict[str, Any]], dict[str, Any]]:
        """Natywne ``/api/chat``: tylko tędy Ollama przyjmuje ``num_ctx``. Wynik jak ``_stream_completion``."""
        text: list[str] = []
        calls: list[dict[str, str]] = []
        usage: dict[str, Any] = {}
        async with client.stream(
            "POST", f"{ollama_url(self.base_url)}/api/chat", json=payload, headers=self.headers
        ) as resp:
            if resp.status_code >= 400:
                body = (await resp.aread()).decode("utf-8", "replace")
                raise ApiError(
                    _friendly(resp.status_code, body)
                    + " Rozmiar kontekstu działa tylko z serwerem Ollama (0 w Ustawieniach go wyłącza)."
                )
            async for line in resp.aiter_lines():
                try:
                    chunk = json.loads(line)
                except ValueError:
                    continue
                if chunk.get("error"):
                    raise ApiError(f"Dostawca zwrócił błąd. {str(chunk['error'])[:300]}")
                message = chunk.get("message") or {}
                if message.get("content"):
                    text.append(str(message["content"]))
                    await on_event(RuntimeEvent("text_delta", {"text": str(message["content"])}))
                for tc in message.get("tool_calls") or []:
                    fn = tc.get("function") or {}
                    calls.append(
                        {
                            "id": str(tc.get("id") or ""),
                            "name": str(fn.get("name") or ""),
                            "arguments": json.dumps(fn.get("arguments") or {}, ensure_ascii=False),
                        }
                    )
                if chunk.get("done"):
                    usage = {
                        "prompt_tokens": chunk.get("prompt_eval_count"),
                        "completion_tokens": chunk.get("eval_count"),
                    }
        return "".join(text), calls, usage

    async def _loop(self, spec: RunSpec, on_event: EventSink) -> RunOutcome:
        history_file = (
            spec.state_dir / f"{spec.session_id}.json" if spec.state_dir is not None else None
        )
        history = _load_history(history_file) if spec.resume else []
        messages: list[dict[str, Any]] = []
        if spec.system_prompt:
            messages.append({"role": "system", "content": spec.system_prompt})
        messages += history
        messages.append({"role": "user", "content": spec.prompt})
        usage_total = {"input_tokens": 0, "output_tokens": 0}
        final = ""
        turns = 0
        await on_event(
            RuntimeEvent(
                "session", {"session_id": spec.session_id, "model": spec.model, "tools": []}
            )
        )
        async with httpx.AsyncClient(
            transport=self.transport, timeout=httpx.Timeout(300, connect=15)
        ) as client:
            tools = _McpTools(client, _load_servers(spec.mcp_config_file), spec.allowed_tools)
            definitions = await tools.definitions()
            if tools.unreachable:
                await on_event(
                    RuntimeEvent(
                        "thinking",
                        {
                            "text": "Serwer narzędzi "
                            + ", ".join(f"„{n}”" for n in tools.unreachable)
                            + " nie odpowiada, więc agent pracuje bez jego narzędzi. Dla serwera „abpm” "
                            "sprawdź ABPM_INTERNAL_API_URL (adres API widziany z węzła)."
                        },
                    )
                )
            try:
                for _ in range(MAX_TURNS):
                    turns += 1
                    payload: dict[str, Any] = {
                        "model": spec.model,
                        "messages": messages,
                        "stream": True,
                    }
                    if spec.context_size:
                        payload["messages"] = [_ollama_message(m) for m in messages]
                        payload["options"] = {"num_ctx": spec.context_size}
                        if spec.effort:
                            #: „none”: model myślący odpowiada od razu
                            payload["think"] = False if spec.effort == "none" else spec.effort
                        stream = self._stream_ollama
                    else:
                        payload["stream_options"] = {"include_usage": True}
                        if spec.effort:
                            payload["reasoning_effort"] = spec.effort
                        stream = self._stream_completion
                    if definitions:
                        payload["tools"] = definitions
                    text, calls, usage = await stream(client, payload, on_event)
                    usage_total["input_tokens"] += int(usage.get("prompt_tokens") or 0)
                    usage_total["output_tokens"] += int(usage.get("completion_tokens") or 0)
                    assistant: dict[str, Any] = {"role": "assistant", "content": text or None}
                    if text:
                        await on_event(RuntimeEvent("text", {"text": text}))
                    if not calls:
                        messages.append({"role": "assistant", "content": text})
                        final = text
                        break
                    assistant["tool_calls"] = [
                        {
                            "id": c["id"] or f"call_{i}",
                            "type": "function",
                            "function": {"name": c["name"], "arguments": c["arguments"] or "{}"},
                        }
                        for i, c in enumerate(calls)
                    ]
                    messages.append(assistant)
                    for tc in assistant["tool_calls"]:
                        fn = tc["function"]["name"]
                        try:
                            args = json.loads(tc["function"]["arguments"])
                            args = args if isinstance(args, dict) else {}
                        except ValueError:
                            args = {}
                        await on_event(
                            RuntimeEvent("tool_use", {"id": tc["id"], "name": fn, "input": args})
                        )
                        out, is_error = await tools.call(fn, args)
                        shown = (
                            out
                            if len(out) <= MAX_TOOL_RESULT_CHARS
                            else out[:MAX_TOOL_RESULT_CHARS] + "…"
                        )
                        await on_event(
                            RuntimeEvent(
                                "tool_result",
                                {"tool_use_id": tc["id"], "is_error": is_error, "text": shown},
                            )
                        )
                        messages.append({"role": "tool", "tool_call_id": tc["id"], "content": out})
                else:
                    raise ApiError(f"Agent przekroczył limit {MAX_TURNS} kroków narzędziowych.")
            except ApiError as exc:
                return await self._fail(on_event, str(exc), turns)
            except OutboundDenied as exc:
                msg = f"Adres dostawcy modelu jest zablokowany przez politykę ruchu wychodzącego: {exc}"
                return await self._fail(on_event, msg, turns)
            except httpx.HTTPError as exc:
                msg = f"Brak połączenia z dostawcą modelu ({type(exc).__name__}). Sprawdź adres API w Ustawieniach."
                return await self._fail(on_event, msg, turns)
        if history_file is not None:
            history_file.parent.mkdir(parents=True, exist_ok=True)
            saved = [m for m in messages if m.get("role") != "system"]
            history_file.write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")
        result = {
            "subtype": "success",
            "is_error": False,
            "result": final,
            "session_id": spec.session_id,
            "cost_usd": None,
            "num_turns": turns,
            "usage": usage_total,
            "permission_denials": [],
        }
        await on_event(RuntimeEvent("result", result))
        return RunOutcome("succeeded", 0, "", result)

    async def _fail(self, on_event: EventSink, message: str, turns: int) -> RunOutcome:
        result = {"subtype": "error", "is_error": True, "result": message, "num_turns": turns}
        await on_event(RuntimeEvent("result", result))
        return RunOutcome("failed", 1, "", result)
