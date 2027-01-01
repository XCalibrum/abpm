# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia Budowniczego do systemów z dodatków (np. baz danych): spis systemów, tabele i próba zapytania.

Próba tylko czyta, a pracuje z poświadczeniem usługi, więc wymaga prawa do jej edycji (jak obiekt zewnętrzny).
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from app.core.redaction import redact
from modules import identity, mcp_gateway, services
from modules.builder.helpers import actor_for, audit_write, explain

CONNECTOR_TOOLS = ("builder_list_connectors", "builder_list_tables", "builder_check_query")
MAX_LIMIT = 50
MAX_ROWS = 50
MAX_RESULT_CHARS = 6000
_PERM = identity.Permission.SERVICE_MANAGE


def _text(args: dict[str, Any], key: str, *, required: bool = True) -> str:
    value = args.get(key)
    if value is None and not required:
        return ""
    if not isinstance(value, str) or (required and not value):
        raise DomainError("builder.bad_args", f"Podaj „{key}” (tekst).")
    return value


def _number(args: dict[str, Any], key: str, default: int, low: int, high: int) -> int:
    value = args.get(key)
    if not isinstance(value, int) or isinstance(value, bool):
        return default
    return max(low, min(value, high))


def connector_tools(
    sessionmaker: async_sessionmaker[AsyncSession], gateway: services.ServiceGateway
) -> dict[str, mcp_gateway.BuiltinTool]:
    async def _service(grant: mcp_gateway.Grant, args: dict[str, Any]) -> services.Service:
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, _PERM)
            svc = await services.get(s, _text(args, "service_id"))
            identity.access.ensure_edit(actor, svc, "usługa")
            if svc.format != services.connectors.FORMAT:
                raise DomainError(
                    "builder.not_connector", "Ta usługa nie rozmawia zapytaniami, tylko operacjami."
                )
            return svc

    async def list_connectors(grant: mcp_gateway.Grant, _args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            await actor_for(s, grant, _PERM)
        return {
            "items": [
                {
                    k: v
                    for k, v in services.connectors.to_dict(key, c).items()
                    if k not in ("keywords", "credentials")
                }
                # redakcja maskuje klucze „credential*”, a agent musi wiedzieć, jakiego rodzaju poświadczenie wybrać
                | {"auth_kinds": list(c.credentials)}
                for key, c in services.connectors.available().items()
            ]
        }

    async def list_tables(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        svc = await _service(grant, args)
        name = _text(args, "name", required=False)
        try:
            connector, conn = await gateway.connection(
                svc, _text(args, "environment", required=False)
            )
            if name:
                return await services.connectors.describe(connector, conn, name)
            return await services.connectors.resources(
                connector,
                conn,
                _text(args, "q", required=False),
                _number(args, "limit", 20, 1, MAX_LIMIT),
                _number(args, "offset", 0, 0, 1_000_000),
            )
        except DomainError as exc:
            raise explain(exc) from None

    async def check_query(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        svc = await _service(grant, args)
        text, environment = _text(args, "text"), _text(args, "environment", required=False)
        params = args.get("params") or {}
        if not isinstance(params, dict):
            raise DomainError("builder.bad_args", "params to obiekt {parametr: wartość}.")
        try:
            connector_id = str(services.settings_of(svc).get("connector") or "")
            out = services.connectors.check(services.connectors.get(connector_id), text)
            if args.get("run") is not True or not out["ok"]:
                return out
            if not out["read_only"]:
                raise DomainError(
                    "builder.not_read_only",
                    "Próba uruchamia tylko zapytania, które czytają dane. Zapis zrób jako operację usługi.",
                )
            async with sessionmaker() as s:
                audit_write(s, grant, "builder.service.query", "service", svc.id, query=text[:2000])
                await s.commit()
            connector, conn = await gateway.connection(svc, environment)
            result = await services.connectors.run_text(
                connector,
                conn,
                text,
                params,
                max_rows=_number(args, "max_rows", 20, 1, MAX_ROWS),
                read_only=True,
            )
        except DomainError as exc:
            raise explain(exc) from None
        rows = json.dumps(redact(result["rows"]), ensure_ascii=False, default=str)
        if len(rows) > MAX_RESULT_CHARS:
            rows = rows[:MAX_RESULT_CHARS] + "…(obcięto)"
        return {
            **out,
            "columns": result["columns"],
            "row_count": result["row_count"],
            "truncated": result["truncated"],
            "rows": rows,
        }

    text = {"type": "string"}
    environment = {"type": "string", "enum": ["", *services.ENVIRONMENTS]}

    def tool(
        name: str, description: str, props: dict[str, Any], required: list[str], handler: Any
    ) -> mcp_gateway.BuiltinTool:
        return mcp_gateway.BuiltinTool(
            name=name,
            description=description,
            input_schema={"type": "object", "properties": props, "required": required},
            handler=handler,
            read_only=True,
        )

    return {
        t.name: t
        for t in (
            tool(
                "builder_list_connectors",
                "Systemy z dodatków, z którymi można założyć usługę (np. bazy danych): id, pola połączenia, "
                "język zapytań z przykładem i rodzaje poświadczeń. Pusta lista oznacza, że administrator nie "
                "włączył żadnego systemu w Ustawieniach.",
                {},
                [],
                list_connectors,
            ),
            tool(
                "builder_list_tables",
                "Tabele, widoki, kolekcje albo indeksy systemu usługi (szukanie q, strony). Z polem name "
                "zwraca kolumny i klucz wskazanej tabeli.",
                {
                    "service_id": text,
                    "name": text,
                    "q": text,
                    "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT},
                    "offset": {"type": "integer", "minimum": 0},
                    "environment": environment,
                },
                ["service_id"],
                list_tables,
            ),
            tool(
                "builder_check_query",
                "Sprawdza zapytanie w języku systemu usługi: błędy z miejscem, parametry, czy tylko czyta. "
                "run=true dodatkowo uruchamia je z params (tylko odczyt, najwyżej 50 wierszy). Sprawdzaj "
                "każde zapytanie, zanim zapiszesz je jako operację albo źródło obiektu.",
                {
                    "service_id": text,
                    "text": text,
                    "run": {"type": "boolean"},
                    "params": {"type": "object"},
                    "max_rows": {"type": "integer", "minimum": 1, "maximum": MAX_ROWS},
                    "environment": environment,
                },
                ["service_id", "text"],
                check_query,
            ),
        )
    }
