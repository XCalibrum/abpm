# SPDX-License-Identifier: LicenseRef-ABPM
"""B2 — narzędzia zapisu usług: REST (OpenAPI/ręcznie) i publikacja do brokera (Kafka, RabbitMQ), operacje, test
operacji tylko do odczytu."""

from __future__ import annotations

import json
from typing import Any, get_args

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from app.core.redaction import redact
from modules import credentials, identity, mcp_gateway, services
from modules.builder.helpers import actor_for, audit_write, ensure_quota, explain, link_for, parse
from modules.builder.hold_guard import ensure_control, ensure_operation

WRITE_TOOLS = (
    "builder_create_service",
    "builder_add_operation",
    "builder_update_operation",
    "builder_test_service",
)
MAX_TEST_CHARS = 4000
_PERM = identity.Permission.SERVICE_MANAGE


async def _check_credential(
    s: AsyncSession, actor: identity.Principal, cred_id: str | None
) -> None:
    """Agent wskazuje tylko istniejące poświadczenie; przy pomyłce dostaje listę (id, nazwa)."""
    if not cred_id:
        return
    try:
        identity.access.ensure_view(actor, await credentials.get(s, cred_id), "poświadczenie")
    except DomainError:
        rows, _ = await credentials.search(s, limit=50, actor=actor)
        known = ", ".join(f"{c.id} ({c.name})" for c in rows) or "brak"
        raise DomainError(
            "builder.unknown_credential",
            f"Nie ma poświadczenia „{cred_id}”. Dostępne: {known}. Sekretów nie tworzysz, poproś człowieka.",
        ) from None


def _headers(value: Any) -> dict[str, str] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or not all(isinstance(v, str) for v in value.values()):
        raise DomainError("builder.bad_args", "headers to obiekt {nazwa: wartość}.")
    return value


def _str(args: dict[str, Any], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value:
        raise DomainError("builder.bad_args", f"Podaj „{key}” (tekst).")
    return value


def write_tools(
    sessionmaker: async_sessionmaker[AsyncSession], gateway: services.ServiceGateway
) -> dict[str, mcp_gateway.BuiltinTool]:
    async def create_service(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, _PERM)
            await ensure_quota(s, grant)
            cred_id = args.get("credential_id") or None
            await _check_credential(s, actor, cred_id)
            text, url = args.get("openapi_text"), args.get("openapi_url")
            broker = args.get("broker")
            if broker is not None and not isinstance(broker, dict):
                raise DomainError(
                    "builder.bad_args", "broker to obiekt {kind, tls, sasl_mechanism}."
                )
            connector = args.get("connector")
            if connector is not None and not isinstance(connector, dict):
                raise DomainError("builder.bad_args", "connector to obiekt {id, options}.")
            try:
                definition = (
                    await services.load_definition(text, url, gateway.http) if text or url else None
                )
                svc = await services.create_service(
                    s,
                    actor=actor,
                    definition=definition,
                    name=args.get("name"),
                    base_url=args.get("base_url"),
                    source_url=url or None,
                    credential_id=cred_id,
                    broker=broker,
                    connector=connector,
                    external_data=args.get("external_data") is True,
                    headers=_headers(args.get("headers")),
                )
                raw_ops = args.get("operations") or {}
                if not isinstance(raw_ops, dict):
                    raise DomainError("builder.bad_args", "operations to obiekt {nazwa: operacja}.")
                for name, body in raw_ops.items():
                    op = parse(services.OperationDef, body, f"operacja {name}")
                    ensure_control(None, op)
                    await services.add_operation(s, svc.id, actor, name, op)
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(s, grant, "builder.service.create", "service", svc.id, name=svc.name)
            await s.commit()
            out = services.to_dict(svc)
            return redact(
                {
                    "id": out["id"],
                    "link": link_for("service", out["id"]),
                    "name": out["name"],
                    "base_url": out["base_url"],
                    "external_data": out["settings"]["external_data"],
                    "operations": sorted(svc.operations),
                }
            )

    async def _op_write(grant: mcp_gateway.Grant, args: dict[str, Any], *, new: bool) -> Any:
        svc_id, name = _str(args, "service_id"), _str(args, "name")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, _PERM)
            await ensure_quota(s, grant)
            op = parse(services.OperationDef, args.get("operation"), f"operacja {name}")
            try:
                current = await services.get(s, svc_id)
                identity.access.ensure_edit(actor, current, "usługa")
                before = None if new else services.operations_of(current).get(name)
                if before is not None:
                    # te pola mógł ustawić człowiek, więc pominięcie ich w nowej definicji nie kasuje ustalenia
                    kept = {"effect_class", "fresh_seconds", "hold_minutes", "control"}
                    kept -= op.model_fields_set
                    op = op.model_copy(update={field: getattr(before, field) for field in kept})
                    ensure_operation(before, op)
                    if "hold_minutes" in kept and not op.holds():
                        op = op.model_copy(update={"hold_minutes": 0})
                ensure_control(before, op)
                fn = services.add_operation if new else services.update_operation
                svc = await fn(s, svc_id, actor, name, op)
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            action = "create" if new else "update"
            audit_write(
                s, grant, f"builder.service.operation_{action}", "service", svc.id, operation=name
            )
            await s.commit()
            return {
                "service_id": svc.id,
                "operation": name,
                "effect_class": op.effect_class,
                "fresh_seconds": op.fresh_seconds,
                "hold_minutes": op.hold_minutes,
                "operations": sorted(svc.operations),
            }

    async def add_operation(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        return await _op_write(grant, args, new=True)

    async def update_operation(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        return await _op_write(grant, args, new=False)

    async def test_service(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        svc_id, name = _str(args, "service_id"), _str(args, "operation")
        call_args = args.get("args") or {}
        if not isinstance(call_args, dict):
            raise DomainError("builder.bad_args", "args to obiekt {parametr: wartość}.")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, _PERM)
            svc = await services.get(s, svc_id)
            identity.access.ensure_view(actor, svc, "usługa")
            op = services.operations_of(svc).get(name)
            if op is None:
                raise DomainError(
                    "builder.unknown_operation",
                    f"Brak operacji „{name}”. Dostępne: {', '.join(sorted(svc.operations)) or 'brak'}.",
                )
            if not op.read_only:
                raise DomainError(
                    "builder.not_read_only",
                    "Test dozwolony tylko dla operacji read_only (nie zmienia danych).",
                )
        try:
            result = await gateway.call(
                svc_id,
                name,
                call_args,
                actor_type="agent",
                actor_id=grant.agent_id,
                run_id=grant.run_id,
            )
        except DomainError as exc:
            raise explain(exc) from None
        body = json.dumps(redact(result.get("body")), ensure_ascii=False, default=str)
        if len(body) > MAX_TEST_CHARS:
            body = body[:MAX_TEST_CHARS] + "…(obcięto)"
        return {"ok": result["ok"], "status": result["status"], "body": body}

    op_schema = {
        "type": "object",
        "description": "OperationDef, zob. builder_get_schema(service_operation)",
        "properties": {
            "protocol": {
                "type": "string",
                "description": "query dla zapytania usługi z connector, puste dla REST.",
            },
            "query": {
                "type": "object",
                "description": "{mode: saved, text, max_rows}: zapisane zapytanie. Najpierw builder_check_query.",
            },
            "method": {
                "type": "string",
                "enum": list(get_args(services.HttpMethod)),
                "description": "Metoda REST. GET, HEAD i OPTIONS tylko czytają.",
            },
            "headers": {
                "type": "object",
                "additionalProperties": {"type": "string"},
                "description": "Stałe nagłówki operacji (nadpisują nagłówki usługi). Bez sekretów.",
            },
            "effect_class": {
                "type": "string",
                "enum": list(get_args(services.EffectClass)),
                "description": "Czy skutek operacji zapisu da się cofnąć (domyślnie unknown).",
            },
            "fresh_seconds": {
                "type": "integer",
                "minimum": 0,
                "maximum": 3600,
                "description": "Ważność odczytu w sekundach dla operacji read_only (domyślnie 0, czyli wyłączone).",
            },
            "hold_minutes": {
                "type": "integer",
                "minimum": 0,
                "maximum": 1440,
                "description": "Poczekalnia w minutach dla effect_class irreversible (domyślnie 0, czyli wyłączona). "
                "Możesz ją włączyć i wydłużyć. Skraca i wyłącza ją człowiek w UI.",
            },
        },
    }

    def tool(
        name: str,
        description: str,
        props: dict[str, Any],
        required: list[str],
        handler: Any,
        ro: bool = False,
    ) -> mcp_gateway.BuiltinTool:
        return mcp_gateway.BuiltinTool(
            name=name,
            description=description,
            input_schema={"type": "object", "properties": props, "required": required},
            handler=handler,
            read_only=ro,
        )

    text = {"type": "string"}
    return {
        t.name: t
        for t in (
            tool(
                "builder_create_service",
                "Tworzy usługę REST: z definicji OpenAPI/Swagger/WSDL (openapi_text albo openapi_url) "
                "albo ręcznie (name + base_url + operations). credential_id tylko z builder_list_credentials. "
                "Usługa publikująca do brokera: broker {kind: kafka albo rabbitmq, tls, sasl_mechanism}, "
                "base_url to serwery Kafki host:port (po przecinku) albo adres amqp:// lub amqps://. "
                "broker.destination (temat albo kolejka) od razu zakłada operację publikuj. Operacje "
                "mają protocol kafka (broker.topic) albo amqp (broker.exchange, broker.routing_key), opcjonalnie "
                "broker.key_field i body_schema wiadomości. Agent wywołuje je z argumentami body i key. "
                "System z dodatku, np. baza danych: connector {id, options} z builder_list_connectors (bez "
                "base_url), a zapytania sprawdzaj przez builder_check_query.",
                {
                    "name": text,
                    "base_url": text,
                    "openapi_text": text,
                    "openapi_url": text,
                    "credential_id": text,
                    "broker": {
                        "type": "object",
                        "properties": {
                            "kind": {"type": "string", "enum": ["kafka", "rabbitmq"]},
                            "tls": {"type": "boolean"},
                            "destination": {
                                "type": "string",
                                "description": "temat (kafka) albo kolejka (rabbitmq)",
                            },
                            "sasl_mechanism": {
                                "type": "string",
                                "enum": ["PLAIN", "SCRAM-SHA-256", "SCRAM-SHA-512"],
                            },
                        },
                        "required": ["kind"],
                    },
                    "connector": {
                        "type": "object",
                        "properties": {"id": text, "options": {"type": "object"}},
                        "required": ["id"],
                    },
                    "operations": {
                        "type": "object",
                        "description": "{nazwa_operacji: OperationDef}",
                    },
                    "headers": {
                        "type": "object",
                        "additionalProperties": {"type": "string"},
                        "description": "Stałe nagłówki wszystkich operacji REST, np. Accept albo X-Api-Version. "
                        "Authorization i Cookie daje poświadczenie, nie nagłówek.",
                    },
                    "external_data": {
                        "type": "boolean",
                        "description": "true, gdy odpowiedzi usługi niosą treść spoza firmy (poczta, zgłoszenia "
                        "klientów, strony WWW). Domyślnie false. Tylko do raportu, niczego nie blokuje.",
                    },
                },
                [],
                create_service,
            ),
            tool(
                "builder_add_operation",
                "Dodaje operację do usługi (nazwa: małe litery, cyfry, _): REST w usłudze HTTP, publikację "
                "(protocol kafka albo amqp z polem broker) w usłudze brokera, zapisane zapytanie (protocol query "
                "z polem query) w usłudze systemu z dodatku.",
                {"service_id": text, "name": text, "operation": op_schema},
                ["service_id", "name", "operation"],
                add_operation,
            ),
            tool(
                "builder_update_operation",
                "Zastępuje definicję istniejącej operacji usługi. Pominięte effect_class, fresh_seconds "
                "i hold_minutes zostają bez zmian.",
                {"service_id": text, "name": text, "operation": op_schema},
                ["service_id", "name", "operation"],
                update_operation,
            ),
            tool(
                "builder_test_service",
                "Próbne wywołanie operacji read_only usługi. Wynik jest skrócony i zredagowany.",
                {"service_id": text, "operation": text, "args": {"type": "object"}},
                ["service_id", "operation"],
                test_service,
                ro=True,
            ),
        )
    }
