# SPDX-License-Identifier: LicenseRef-ABPM
"""Katalog narzędzi XBPM: każda włączona operacja usługi = narzędzie MCP (zasada 6, ADR-001 D6).

Agent odwołuje się do pary (usługa, operacja) — nazwa narzędzia jest wyliczana przy każdym
uruchomieniu, więc zmiana nazwy usługi nie psuje konfiguracji agenta.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from modules import services

MAX_NAME = 64
SEP = "__"


@dataclass(frozen=True)
class ToolRef:
    service_id: str
    operation: str

    def to_dict(self) -> dict[str, str]:
        return {"service_id": self.service_id, "operation": self.operation}

    @classmethod
    def parse(cls, raw: Any) -> ToolRef | None:
        if isinstance(raw, dict) and isinstance(raw.get("service_id"), str):
            op = raw.get("operation")
            if isinstance(op, str):
                return cls(raw["service_id"], op)
        return None


@dataclass(frozen=True)
class ToolInfo:
    name: str
    title: str
    description: str
    input_schema: dict[str, Any]
    read_only: bool
    ref: ToolRef
    service_name: str
    #: argument wymuszający pytanie do źródła, gdy operacja zostawia ślady (A44)
    fresh_arg: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "title": self.title,
            "description": self.description,
            "input_schema": self.input_schema,
            "read_only": self.read_only,
            "service_id": self.ref.service_id,
            "service_name": self.service_name,
            "operation": self.ref.operation,
        }

    def mcp(self) -> dict[str, Any]:
        """Opis narzędzia w ``tools/list``."""
        desc = self.description or self.title
        return {
            "name": self.name,
            "description": f"[{self.service_name}] {desc}",
            "inputSchema": self.input_schema,
            "annotations": {"title": self.title, "readOnlyHint": self.read_only},
        }


def slug(text: str, limit: int) -> str:
    """Nazwa ASCII z transliteracją (``Główny`` → ``glowny``) — wymóg nazw narzędzi MCP."""
    ascii_text = (
        unicodedata.normalize("NFKD", text.replace("ł", "l").replace("Ł", "L"))
        .encode("ascii", "ignore")
        .decode()
    )
    out = re.sub(r"[^a-z0-9]+", "_", ascii_text.lower()).strip("_") or "x"
    return out[:limit].strip("_") or "x"


def _names(svc_rows: list[services.Service]) -> dict[str, str]:
    """Identyfikator usługi → przedrostek nazwy narzędzi (unikalny w katalogu)."""
    out: dict[str, str] = {}
    taken: set[str] = set()
    for svc in sorted(svc_rows, key=lambda r: r.created_at):
        base = slug(svc.name, 24)
        prefix = base if base not in taken else f"{base[:19]}_{svc.id[:4]}"
        taken.add(prefix)
        out[svc.id] = prefix
    return out


def _operation_description(op: services.OperationDef) -> str:
    parts = [op.description or op.title]
    for label, value in (
        ("Odpowiedź poprawna — JSON Schema", op.response_schema),
        ("Odpowiedź poprawna — przykład", op.response_example),
        ("Odpowiedź błędna — JSON Schema", op.error_schema),
        ("Odpowiedź błędna — przykład", op.error_example),
    ):
        if value is not None:
            parts.append(f"{label}:\n{json.dumps(value, ensure_ascii=False, indent=2)}")
    if op.holds():
        parts.append(
            f"Wywołanie czeka {op.hold_minutes} min w poczekalni i człowiek może je zatrzymać. Dostaniesz numer, nie wynik."
        )
    return "\n\n".join(part for part in parts if part)


def _tool_schema(op: services.OperationDef) -> dict[str, Any]:
    schema = op.input_schema()
    if name := op.fresh_arg():
        schema["properties"][name] = {
            "type": "boolean",
            "description": (
                f"Bez tego argumentu możesz dostać odczyt sprzed najwyżej {op.fresh_seconds} s (wynik ma wtedy "
                "pole trace). Wartość true pyta źródło, użyj jej przed decyzją zależną od bieżącego stanu."
            ),
        }
    return schema


async def list_tools(s: AsyncSession, *, include_disabled: bool = False) -> list[ToolInfo]:
    rows, _ = await services.search(s, limit=1000)
    prefixes = _names(rows)
    out: list[ToolInfo] = []
    for svc in rows:
        for op_name, op in services.operations_of(svc).items():
            if not op.enabled and not include_disabled:
                continue
            name = f"{prefixes[svc.id]}{SEP}{op_name}"[:MAX_NAME]
            out.append(
                ToolInfo(
                    name=name,
                    title=op.title or op_name,
                    description=_operation_description(op),
                    input_schema=_tool_schema(op),
                    read_only=op.read_only,
                    ref=ToolRef(svc.id, op_name),
                    service_name=svc.name,
                    fresh_arg=op.fresh_arg(),
                )
            )
    return out


async def tools_for(s: AsyncSession, refs: list[ToolRef]) -> list[ToolInfo]:
    """Narzędzia z listy odwołań (pomija usunięte i wyłączone operacje)."""
    wanted = set(refs)
    return [t for t in await list_tools(s) if t.ref in wanted]
