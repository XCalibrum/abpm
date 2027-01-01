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
from modules import identity, mcp_gateway, services, settings
from modules.builder.helpers import actor_for, audit_write, explain, parse

CONNECTOR_TOOLS = (
    "builder_list_connectors",
    "builder_list_tables",
    "builder_check_query",
    "builder_list_object_interfaces",
    "builder_save_object_interface",
    "builder_set_catalog_command",
)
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
    async def _service(
        grant: mcp_gateway.Grant, args: dict[str, Any], *, http: bool = False
    ) -> services.Service:
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, _PERM)
            svc = await services.get(s, _text(args, "service_id"))
            identity.access.ensure_edit(actor, svc, "usługa")
            if svc.format != services.connectors.FORMAT and not (
                http or services.settings_of(svc).get("interfaces")
            ):
                raise DomainError(
                    "builder.not_connector", "Ta usługa nie rozmawia zapytaniami, tylko operacjami."
                )
            return svc

    async def list_connectors(grant: mcp_gateway.Grant, _args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            await actor_for(s, grant, _PERM)
            custom = await settings.get_value(s, settings.CATALOG_COMMANDS)
        return {
            "items": [
                {
                    k: v
                    for k, v in services.connectors.to_dict(key, c, custom).items()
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

    async def list_interfaces(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        svc = await _service(grant, args, http=True)
        found = services.interfaces.require_port()
        raw = {
            k: v.model_dump(by_alias=True)
            for k, v in services.operations_of(svc).items()
            if v.enabled
        }
        return {
            "methods": found.methods(),
            "interfaces": services.to_dict(svc)["interfaces"],
            "suggestions": found.suggest(raw)[:MAX_LIMIT],
        }

    async def save_interface(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        spec = parse(services.interfaces.ObjectInterface, args.get("interface"), "interface")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, _PERM)
            svc = await services.get(s, _text(args, "service_id"))
            identity.access.ensure_edit(actor, svc, "usługa")
            try:
                saved = await services.save_interface(
                    s, svc.id, actor, spec, _text(args, "id", required=False) or None
                )
            except DomainError as exc:
                raise explain(exc) from None
            audit_write(
                s, grant, "builder.service.interface", "service", svc.id, interface=saved["id"]
            )
            await s.commit()
            return next(i for i in services.to_dict(svc)["interfaces"] if i["id"] == saved["id"])

    async def set_catalog_command(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        connector_id, name = _text(args, "connector_id"), _text(args, "name")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, identity.Permission.SETTINGS_MANAGE)
            audit_write(
                s,
                grant,
                "builder.settings.catalog",
                "setting",
                settings.CATALOG_COMMANDS,
                connector=connector_id,
                command=name,
            )
            try:
                found = await services.save_catalog_command(
                    s,
                    connector_id,
                    name,
                    _text(args, "text", required=False),
                    user_id=actor.user_id,
                    username=actor.username,
                )
            except DomainError as exc:
                raise explain(exc) from None
        return {"catalog": found["catalog"], "commands": found["commands"]}

    text = {"type": "string"}
    environment = {"type": "string", "enum": ["", *services.ENVIRONMENTS]}

    def tool(
        name: str,
        description: str,
        props: dict[str, Any],
        required: list[str],
        handler: Any,
        read_only: bool = True,
    ) -> mcp_gateway.BuiltinTool:
        return mcp_gateway.BuiltinTool(
            name=name,
            description=description,
            input_schema={"type": "object", "properties": props, "required": required},
            handler=handler,
            read_only=read_only,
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
            tool(
                "builder_list_object_interfaces",
                "Interfejs obiektu zewnętrznego zwykłej usługi (REST, SOAP): methods to metody, które trzeba "
                "przypisać do operacji, interfaces to zapisane przypisania z tym, czego brakuje (problems), a "
                "suggestions to przypisania odgadnięte z adresów operacji.",
                {"service_id": text},
                ["service_id"],
                list_interfaces,
            ),
            tool(
                "builder_save_object_interface",
                "Zapisuje interfejs obiektu zewnętrznego usługi. Zacznij od suggestions z "
                "builder_list_object_interfaces. Gdy wynik ma ready=true, usługa jest źródłem obiektów: resource to "
                "id interfejsu (kolumny pokaże builder_list_tables z name). Pominięte id tworzy nowy interfejs.",
                {
                    "service_id": text,
                    "id": text,
                    "interface": services.interfaces.ObjectInterface.model_json_schema(),
                },
                ["service_id", "interface"],
                save_interface,
                read_only=False,
            ),
            tool(
                "builder_set_catalog_command",
                "Zmienia polecenie, którym operacja „Lista tabel i kolumn” czyta system (catalog z "
                "builder_list_connectors, np. zapytanie listy tabel SQL albo wzorzec kluczy Redis). Zmiana obowiązuje "
                "we wszystkich usługach tego systemu i wymaga prawa do ustawień. Pusty text przywraca domyślne.",
                {"connector_id": text, "name": text, "text": text},
                ["connector_id", "name"],
                set_catalog_command,
                read_only=False,
            ),
        )
    }
