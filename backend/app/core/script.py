# SPDX-License-Identifier: LicenseRef-ABPM
"""Skrypty Starlark kroku „Skrypt”: kontrola składni i wykonanie w osobnym procesie z limitem czasu."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import starlark as sl

from app.core import world
from app.core.child_env import child_env
from app.core.errors import DomainError

TIMEOUT_SECONDS = 10.0
MAX_SCRIPT_CHARS = 20_000
MAX_INPUT_CHARS = 1_000_000
MAX_OUTPUT_CHARS = 1_000_000
_BACKEND = Path(__file__).resolve().parents[2]


def syntax_error(script: str) -> str:
    """Pusty tekst = skrypt da się sparsować i definiuje ``main``."""
    try:
        sl.parse("skrypt", script)
    except sl.StarlarkError as exc:
        return str(exc).strip()[:500]
    if not any(line.startswith("def main(") for line in script.splitlines()):
        return "Skrypt musi definiować funkcję def main(data)."
    return ""


def _run(payload: bytes, timeout: float) -> tuple[int, bytes]:
    done = subprocess.run(
        [sys.executable, "-m", "app.script_runner"],
        input=payload,
        capture_output=True,
        timeout=timeout,
        cwd=_BACKEND,
        env=child_env(),
        check=False,
    )
    return done.returncode, done.stdout


async def run_script(script: str, data: dict[str, Any], *, timeout: float = TIMEOUT_SECONDS) -> Any:
    """Wynik ``main(data)``. Błąd skryptu, przekroczony czas i zbyt duży wynik to ``DomainError``."""
    request = json.dumps({"script": script, "data": data}, ensure_ascii=False, default=str)
    if len(script) > MAX_SCRIPT_CHARS or len(request) > MAX_INPUT_CHARS:
        raise DomainError("script.too_big", "Skrypt albo jego dane są za duże.")
    try:
        with world.outside("script"):  # Starlark nie ma sieci, plików ani importów
            code, out = await asyncio.to_thread(_run, request.encode("utf-8"), timeout)
    except subprocess.TimeoutExpired:
        raise DomainError(
            "script.timeout", f"Skrypt nie skończył się w {timeout:g} s i został przerwany."
        ) from None
    if code != 0 or not out:
        raise DomainError("script.crashed", "Skrypt przerwał pracę (za duże zużycie pamięci?).")
    if len(out) > MAX_OUTPUT_CHARS:
        raise DomainError("script.too_big", "Wynik skryptu jest za duży.")
    answer = json.loads(out)
    if "error" in answer:
        raise DomainError("script.failed", f"Błąd skryptu: {answer['error']}")
    return answer["result"]
