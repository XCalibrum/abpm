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


#: przyrostek nazwy narzędzia dla wskazanego środowiska
ENV_SUFFIX = {
    "test": "test",
    "integration": "int",
    "preproduction": "preprod",
    "production": "prod",
}


@dataclass(frozen=True)
class ToolRef:
    service_id: str
    operation: str
    #: puste = środowisko domyślne usługi
    environment: str = ""

    def to_dict(self) -> dict[str, str]:
        out = {"service_id": self.service_id, "operation": self.operation}
        if self.environment:
            out["environment"] = self.environment
        return out

    @classmethod
    def parse(cls, raw: Any) -> ToolRef | None:
        if isinstance(raw, dict) and isinstance(raw.get("service_id"), str):
            op, environment = raw.get("operation"), raw.get("environment") or ""
            if isinstance(op, str) and isinstance(environment, str):
                return cls(raw["service_id"], op, environment)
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
            **({"environment": self.ref.environment} if self.ref.environment else {}),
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


def _environments(svc: services.Service, wanted: set[str], include_disabled: bool) -> list[str]:
    """Środowiska, które dostają własne narzędzia obok domyślnego. Gdy aktywne jest tylko jedno, wystarczy
    domyślne, chyba że ktoś ma już odwołanie do konkretnego. Nieaktywne widać tylko w spisie do podglądu."""
    if include_disabled:
        return list(services.ENVIRONMENTS)
    cfg = services.settings_of(svc)
    active = [e for e in services.ENVIRONMENTS if cfg["environments"][e]["enabled"]]
    several = len(active) > 1 and not cfg["mock"]
    return [
        e
        for e in services.ENVIRONMENTS
        if (e in active and (several or e in wanted)) or (cfg["mock"] and e in wanted)
    ]


async def list_tools(
    s: AsyncSession, *, include_disabled: bool = False, wanted: frozenset[ToolRef] = frozenset()
) -> list[ToolInfo]:
    """Narzędzie środowiska domyślnego każdej operacji oraz osobne na każde aktywne środowisko, gdy jest ich
    kilka. ``wanted`` to odwołania, które muszą się znaleźć także przy jednym aktywnym."""
    rows, _ = await services.search(s, limit=1000)
    prefixes = _names(rows)
    out: list[ToolInfo] = []
    for svc in rows:
        asked = {r.environment for r in wanted if r.service_id == svc.id and r.environment}
        environments = ["", *_environments(svc, asked, include_disabled)]
        for op_name, op in services.operations_of(svc).items():
            if not op.enabled and not include_disabled:
                continue
            for environment in environments:
                prefix, service_name = prefixes[svc.id], svc.name
                if environment:
                    prefix = f"{prefix}_{ENV_SUFFIX[environment]}"
                    service_name = f"{svc.name} · {services.ENVIRONMENT_LABELS[environment]}"
                out.append(
                    ToolInfo(
                        name=f"{prefix}{SEP}{op_name}"[:MAX_NAME],
                        title=op.title or op_name,
                        description=_operation_description(op),
                        input_schema=_tool_schema(op),
                        read_only=op.read_only,
                        ref=ToolRef(svc.id, op_name, environment),
                        service_name=service_name,
                        fresh_arg=op.fresh_arg(),
                    )
                )
    return out


async def tools_for(s: AsyncSession, refs: list[ToolRef]) -> list[ToolInfo]:
    """Narzędzia z listy odwołań (pomija usunięte i wyłączone operacje)."""
    wanted = frozenset(refs)
    return [t for t in await list_tools(s, wanted=wanted) if t.ref in wanted]
