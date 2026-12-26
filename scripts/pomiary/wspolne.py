# SPDX-License-Identifier: LicenseRef-ABPM
"""Wspólna część pomiarów: wywołania Claude CLI i Ollamy, dziennik, budżet, statystyka.

Tylko biblioteka standardowa. Surowe odpowiedzi trafiają do ``todo/przyszlosc/pomiary/`` (poza gitem).
"""

from __future__ import annotations

import base64
import json
import os
import re
import statistics
import subprocess
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "todo" / "przyszlosc" / "pomiary"
OUT.mkdir(parents=True, exist_ok=True)
WORK = Path(os.environ.get("POMIARY_CWD") or Path(tempfile.gettempdir()) / "xbpm-pomiary")
WORK.mkdir(parents=True, exist_ok=True)

CLAUDE = os.environ.get("POMIARY_CLAUDE", str(Path.home() / ".local/bin/claude.exe"))
OLLAMA = os.environ.get("POMIARY_OLLAMA", "http://localhost:11434")
QWEN = os.environ.get("POMIARY_QWEN", "qwen4:35b-a3b-q4_K_M")
MAX_CALLS = int(os.environ.get("POMIARY_MAX_CALLS", "400"))
MAX_TOKENS = int(os.environ.get("POMIARY_MAX_TOKENS", "3000000"))
# razem z jednym wywołaniem qwen obok daje najwyżej trzy naraz
PARALLEL = int(os.environ.get("POMIARY_NARAZ", "2"))

_lock = threading.Lock()
_BUDGET = OUT / "budzet.json"


class Stop(RuntimeError):
    """Limit subskrypcji albo własny budżet: kończymy pomiar z tym, co jest."""


def budget() -> dict[str, int]:
    if _BUDGET.exists():
        return json.loads(_BUDGET.read_text("utf-8"))
    return {"calls": 0, "tokens": 0, "stopped": 0}


def _spend(tokens: int, stopped: bool = False) -> None:
    with _lock:
        b = budget()
        b["calls"] += 1
        b["tokens"] += tokens
        b["stopped"] = int(stopped or b["stopped"])
        _BUDGET.write_text(json.dumps(b), "utf-8")


def _env() -> dict[str, str]:
    """Środowisko bez śladów sesji, z której uruchomiono pomiar."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC"))}
    env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"
    env["CLAUDE_CODE_DISABLE_TERMINAL_TITLE"] = "1"
    return env


def claude(
    prompt: str,
    *,
    system: str | None = None,
    append_system: str | None = None,
    images: list[bytes] | None = None,
    mcp: dict[str, Any] | None = None,
    allowed: list[str] | None = None,
    resume: str | None = None,
    fork: bool = False,
    keep: bool = False,
    max_seconds: int = 300,
) -> dict[str, Any]:
    """Jedno uruchomienie CLI na modelu Haiku, bez narzędzi wbudowanych i bez serwerów MCP właściciela."""
    b = budget()
    if b["stopped"] or b["calls"] >= MAX_CALLS or b["tokens"] >= MAX_TOKENS:
        raise Stop(f"budżet wyczerpany: {b}")
    argv = [CLAUDE, "-p", "--model", "haiku", "--input-format", "stream-json"]
    argv += ["--output-format", "stream-json", "--verbose", "--restricted", "--safe-mode"]
    argv += ["--strict-mcp-config", "--permission-prompts", "none", "--disable-slash-commands"]
    argv += ["--setting-sources", "", "--tools", ""]
    if system is not None:
        argv += ["--system-prompt", system]
    if append_system is not None:
        argv += ["--append-system-prompt", append_system]
    if mcp:
        # --safe-mode wyłącza także serwery z --mcp-config, tu wystarcza --strict-mcp-config
        argv.remove("--safe-mode")
        argv += ["--mcp-config", json.dumps({"mcpServers": mcp})]
    if allowed:
        argv += ["--allowedTools", ",".join(allowed)]
    if resume:
        argv += ["--resume", resume]
    if fork:
        argv += ["--fork-session"]
    if not keep:
        argv += ["--no-session-persistence"]
    content: list[dict[str, Any]] = [
        {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/png",
                "data": base64.b64encode(i).decode(),
            },
        }
        for i in images or []
    ]
    content.append({"type": "text", "text": prompt})
    line = json.dumps({"type": "user", "message": {"role": "user", "content": content}})
    t0 = time.time()
    p = subprocess.run(  # noqa: S603
        argv,
        input=line + "\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=WORK,
        env=_env(),
        timeout=max_seconds,
    )
    wall = time.time() - t0
    result: dict[str, Any] = {}
    tools: list[dict[str, Any]] = []
    for raw in p.stdout.splitlines():
        try:
            ev = json.loads(raw)
        except ValueError:
            continue
        if ev.get("type") == "result":
            result = ev
        if ev.get("type") == "assistant":
            for part in ev["message"].get("content", []):
                if part.get("type") == "tool_use":
                    tools.append({"name": part["name"], "input": part["input"]})
    u = result.get("usage") or {}
    total = 0
    for m in (result.get("modelUsage") or {}).values():
        total += m["inputTokens"] + m["outputTokens"]
        total += m["cacheReadInputTokens"] + m["cacheCreationInputTokens"]
    text = result.get("result") or ""
    trouble = (text + p.stderr)[-600:]
    limited = bool(result.get("is_error") or not result) and bool(
        re.search(r"limit|429|quota|overloaded", trouble, re.I)
    )
    _spend(total, limited)
    if limited:
        raise Stop(trouble)
    if not result or result.get("is_error"):
        raise RuntimeError(trouble or "brak wyniku CLI")
    return {
        "model": "haiku",
        "model_id": ",".join(result.get("modelUsage") or {}),
        "text": text,
        "input": u.get("input_tokens", 0),
        "cache_write": u.get("cache_creation_input_tokens", 0),
        "cache_read": u.get("cache_read_input_tokens", 0),
        "output": u.get("output_tokens", 0),
        "thinking": (u.get("output_tokens_details") or {}).get("thinking_tokens", 0),
        "total_all": total,
        "turns": result.get("num_turns"),
        "seconds": round(wall, 2),
        "api_seconds": round((result.get("duration_api_ms") or 0) / 1000, 2),
        "session": result.get("session_id"),
        "tools": tools,
    }


def qwen(
    prompt: str,
    *,
    system: str | None = None,
    images: list[bytes] | None = None,
    tools: list[dict[str, Any]] | None = None,
    handler: Any = None,
    max_turns: int = 14,
    max_seconds: int = 400,
) -> dict[str, Any]:
    """Ta sama próba na serwerze Ollama (pętla narzędzi po naszej stronie, bez rozumowania)."""
    messages: list[dict[str, Any]] = []
    if system:
        messages.append({"role": "system", "content": system})
    user: dict[str, Any] = {"role": "user", "content": prompt}
    if images:
        user["images"] = [base64.b64encode(i).decode() for i in images]
    messages.append(user)
    t0 = time.time()
    tin = tout = turns = 0
    used: list[dict[str, Any]] = []
    text = ""
    while turns < max_turns:
        body: dict[str, Any] = {
            "model": QWEN,
            "stream": False,
            "think": False,
            "messages": messages,
            "options": {"num_predict": 6000},
        }
        if tools:
            body["tools"] = tools
        req = urllib.request.Request(  # noqa: S310
            f"{OLLAMA}/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=max_seconds) as r:  # noqa: S310
            data = json.load(r)
        turns += 1
        tin += data.get("prompt_eval_count", 0)
        tout += data.get("eval_count", 0)
        msg = data["message"]
        text = msg.get("content") or ""
        calls = msg.get("tool_calls") or []
        if not calls:
            break
        messages.append(msg)
        for c in calls:
            fn = c["function"]
            used.append({"name": fn["name"], "input": fn["arguments"]})
            messages.append(
                {
                    "role": "tool",
                    "tool_name": fn["name"],
                    "content": handler(fn["name"], fn["arguments"]),
                }
            )
    return {
        "model": "qwen",
        "model_id": QWEN,
        "text": text,
        "input": tin,
        "cache_write": 0,
        "cache_read": 0,
        "output": tout,
        "thinking": 0,
        "turns": turns,
        "seconds": round(time.time() - t0, 2),
        "tools": used,
    }


def total_in(r: dict[str, Any]) -> int:
    return r["input"] + r["cache_write"] + r["cache_read"]


class Log:
    """Dziennik JSONL z kluczem, dzięki któremu przerwany pomiar wznawia się bez powtarzania wywołań."""

    def __init__(self, name: str) -> None:
        self.path = OUT / name
        self.rows: dict[str, dict[str, Any]] = {}
        if self.path.exists():
            for line in self.path.read_text("utf-8").splitlines():
                row = json.loads(line)
                self.rows[row["key"]] = row

    def add(self, key: str, **data: Any) -> dict[str, Any]:
        row = {"key": key, **data}
        with _lock:
            self.rows[key] = row
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row


def find_json(text: str) -> Any:
    """Pierwszy poprawny obiekt albo tablica JSON w odpowiedzi, inaczej ``None``."""
    dec = json.JSONDecoder()
    for m in re.finditer(r"[\[{]", text):
        try:
            return dec.raw_decode(text[m.start() :])[0]
        except ValueError:
            continue
    return None


def spread(values: list[float]) -> str:
    if not values:
        return "brak"
    if len(values) == 1:
        return f"{values[0]:.2f}"
    return (
        f"{statistics.mean(values):.2f} (mediana {statistics.median(values):.2f}, "
        f"odch. {statistics.stdev(values):.2f}, {min(values):.2f} do {max(values):.2f})"
    )
