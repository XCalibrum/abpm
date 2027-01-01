# SPDX-License-Identifier: LicenseRef-ABPM
"""Katalog usług zewnętrznych: import i ręczne REST, CRUD, test, wywołanie operacji.

Źródło: xbpm ``integration_api/catalog.py`` (CRUD, ``credential_usage``, ``test_connection``,
pobieranie definicji z adresu z kontrolą SSRF). Kreator UI: import lub ręczna usługa → poświadczenia → test.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
import unicodedata
from collections.abc import Callable
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

import httpx
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import world
from app.core.db import utcnow
from app.core.errors import Conflict, DomainError, Issue, NotFound, ValidationFailed
from app.core.outbound import HttpFactory, OutboundDenied
from app.core.redaction import redact_message, url_secret_params
from app.core.text import contains
from modules import audit, files, settings
from modules.credentials import Credential, CredentialStore, UsageRef
from modules.identity import Principal, access
from modules.identity import library as shared
from modules.services import brokers, client, connectors, interfaces, trace
from modules.services.auth import TokenCache, credential_headers
from modules.services.control import ToolWatch, operation_shape, schema_controls
from modules.services.effect import (
    EffectCall,
    EffectHold,
    EffectJournal,
    EffectResult,
    Release,
    held_result,
    maybe_sent,
    note_begin,
    note_finish,
)
from modules.services.errors import ServiceCallError
from modules.services.importer import MAX_IMPORT_BYTES, import_definition
from modules.services.models import Service
from modules.services.sigv4 import KIND as SIGV4
from modules.services.sigv4 import SigV4Auth
from modules.services.spec import (
    BODY_ARG,
    ENVIRONMENT_LABELS,
    ENVIRONMENTS,
    KEY_ARG,
    OP_NAME,
    MockExample,
    OperationDef,
    clean_headers,
)
from modules.services.spec import BROKER_PROTOCOLS as BROKER_OP_PROTOCOLS

log = logging.getLogger(__name__)

MAX_NAME = 120
#: filtr listy usług: te, z których da się założyć obiekt zewnętrzny
OBJECT_SOURCES = "object_source"
FETCH_TIMEOUT = 20.0
TEST_TIMEOUT = 15.0


# ---------------------------------------------------------------- definicja


async def fetch_definition(url: str, http: HttpFactory) -> str:
    """Pobiera definicję spod adresu (polityka SSRF, bez przekierowań, limit rozmiaru)."""
    if urlsplit(url).scheme not in ("http", "https"):
        raise DomainError(
            "services.url_invalid",
            "Podaj adres zaczynający się od http:// albo https://.",
            status_code=422,
        )
    try:
        async with http.client(timeout=FETCH_TIMEOUT) as c, c.stream("GET", url) as resp:
            if 300 <= resp.status_code < 400:
                raise DomainError(
                    "services.fetch_redirect",
                    "Adres przekierowuje gdzie indziej — podaj adres docelowy definicji.",
                    status_code=422,
                )
            if resp.status_code >= 400:
                raise DomainError(
                    "services.fetch_failed",
                    f"Serwer nie oddał definicji (kod {resp.status_code}). Sprawdź adres.",
                    status_code=422,
                )
            chunks, size = [], 0
            async for chunk in resp.aiter_bytes():
                size += len(chunk)
                if size > MAX_IMPORT_BYTES:
                    raise DomainError(
                        "services.import_invalid",
                        "Plik definicji jest zbyt duży (maksymalnie 2 MB).",
                        status_code=422,
                    )
                chunks.append(chunk)
    except OutboundDenied as exc:
        raise DomainError(
            "services.fetch_denied", f"Ten adres jest zablokowany: {exc.message}", status_code=422
        ) from exc
    except httpx.HTTPError as exc:
        raise DomainError(
            "services.fetch_failed",
            "Nie udało się pobrać definicji spod tego adresu.",
            technical=type(exc).__name__,
            status_code=422,
        ) from exc
    return b"".join(chunks).decode("utf-8", errors="replace")


async def load_definition(text: str | None, url: str | None, http: HttpFactory) -> dict[str, Any]:
    if url:
        return import_definition(await fetch_definition(url, http), source_url=url)
    return import_definition(text or "")


def summary(result: dict[str, Any]) -> dict[str, Any]:
    """Podgląd importu dla kreatora (bez pełnych schematów)."""
    return {
        "format": result["format"],
        "title": result["title"],
        "base_url": result["base_url"],
        "operations": [
            {
                "name": name,
                "title": op["title"],
                "method": op["method"],
                "path": op["path"],
                "protocol": op["protocol"],
                "read_only": op["read_only"],
            }
            for name, op in result["operations"].items()
        ],
        "total": result["total"],
        "skipped": result["skipped"],
        "truncated": result["truncated"],
    }


# ---------------------------------------------------------------- walidacja i widok


def _clean_name(name: str) -> str:
    clean = " ".join(name.split())
    if not 2 <= len(clean) <= MAX_NAME:
        raise ValidationFailed(
            "Popraw nazwę usługi.",
            [Issue("services.name", f"Nazwa: od 2 do {MAX_NAME} znaków.", "name")],
        )
    return clean


def _clean_base_url(url: str) -> str:
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username:
        raise ValidationFailed(
            "Popraw adres usługi.",
            [
                Issue(
                    "services.base_url",
                    "Podaj pełny adres usługi (http:// lub https://).",
                    "base_url",
                )
            ],
        )
    if names := url_secret_params(url):
        raise ValidationFailed(
            "Popraw adres usługi.",
            [
                Issue(
                    "services.url_secret",
                    f"Klucz w adresie ({', '.join(names)}) trafiłby do dzienników i eksportu. Zapisz go w "
                    "Poświadczeniach jako klucz API przekazywany w parametrze adresu.",
                    "base_url",
                )
            ],
        )
    return url.strip().rstrip("/")


async def _check_name_free(s: AsyncSession, name: str, except_id: str | None = None) -> None:
    stmt = select(Service.id).where(func.lower(Service.name) == name.lower())
    if except_id:
        stmt = stmt.where(Service.id != except_id)
    if await s.scalar(stmt):
        raise Conflict("services.exists", "Usługa o tej nazwie już istnieje.")


async def _check_credential(s: AsyncSession, cred_id: str | None) -> None:
    if cred_id and await s.get(Credential, cred_id) is None:
        raise ValidationFailed(
            "Wybrane poświadczenie nie istnieje.",
            [Issue("services.credential", "Wybierz poświadczenie z listy.", "credential_id")],
        )


def settings_of(svc: Service) -> dict[str, Any]:
    raw = svc.settings
    environments = raw.get("environments") if isinstance(raw, dict) else None
    if not environments:
        environments = {
            "test": {"base_url": svc.base_url, "credential_id": svc.credential_id},
            "production": {"base_url": None, "credential_id": None},
        }
    active = raw.get("active_environment", "test") if isinstance(raw, dict) else "test"
    if active not in ENVIRONMENTS:
        raise DomainError(
            "services.settings_invalid",
            "Konfiguracja środowisk usługi jest nieprawidłowa.",
            status_code=500,
        )
    normalized: dict[str, dict[str, Any]] = {}
    for name in ENVIRONMENTS:
        config = environments.get(name, {})
        if not isinstance(config, dict):
            raise DomainError(
                "services.settings_invalid",
                "Konfiguracja środowisk usługi jest nieprawidłowa.",
                status_code=500,
            )
        base = config.get("base_url")
        credential = config.get("credential_id")
        if (base is not None and not isinstance(base, str)) or (
            credential is not None and not isinstance(credential, str)
        ):
            raise DomainError(
                "services.settings_invalid",
                "Konfiguracja środowisk usługi jest nieprawidłowa.",
                status_code=500,
            )
        enabled = config.get("enabled")
        normalized[name] = {
            "base_url": base,
            "credential_id": credential,
            # starsze wpisy bez znacznika: aktywne jest to, które ma adres
            "enabled": bool(base) and enabled is not False,
        }
    mock = bool(raw.get("mock", False)) if isinstance(raw, dict) else False
    chosen = raw.get("mock_active") if isinstance(raw, dict) else None
    mock_active = (
        {str(k): str(v) for k, v in chosen.items() if v} if isinstance(chosen, dict) else {}
    )
    out: dict[str, Any] = {
        "environments": normalized,
        "active_environment": active,
        "mock": mock,
        "mock_active": mock_active,
        "external_data": isinstance(raw, dict) and raw.get("external_data") is True,
        "headers": dict(raw.get("headers") or {}) if isinstance(raw, dict) else {},
    }
    if isinstance(raw, dict) and raw.get("interfaces"):
        out["interfaces"] = list(raw["interfaces"])
    if svc.format in brokers.BROKER_FORMATS:
        out["broker"] = brokers.clean_broker_settings(
            svc.format, raw.get("broker") if isinstance(raw, dict) else None
        )
    if svc.format == connectors.FORMAT:
        out["connector"] = str(raw.get("connector") or "") if isinstance(raw, dict) else ""
        for name, config in normalized.items():
            given = environments.get(name, {}).get("options")
            config["options"] = dict(given) if isinstance(given, dict) else {}
    return out


def _clean_address(url: str, fmt: str) -> str:
    """Adres środowiska: HTTP(S) dla REST i SOAP, serwery Kafki albo adres AMQP dla usługi brokera."""
    if fmt in brokers.BROKER_FORMATS:
        try:
            return brokers.clean_address(fmt, url)
        except DomainError as exc:
            raise ValidationFailed(
                "Popraw adres brokera.", [Issue("services.base_url", exc.message, "base_url")]
            ) from None
    return _clean_base_url(url)


def _connector_address(
    key: str, config: dict[str, Any], environment: str
) -> tuple[str | None, dict[str, Any]]:
    given = config.get("options")
    if not isinstance(given, dict) or not given:
        return None, {}
    try:
        options, address = connectors.clean_options(connectors.get(key), given)
    except ValidationFailed as exc:
        raise ValidationFailed(
            exc.message,
            [
                Issue(i.code, i.message, f"settings.environments.{environment}.{i.path}")
                for i in exc.issues
            ],
        ) from None
    return address, options


async def save_catalog_command(
    s: AsyncSession, connector_id: str, name: str, text: str, *, user_id: str, username: str
) -> dict[str, Any]:
    """Polecenie listy tabel albo kolumn dla wszystkich usług systemu, po sprawdzeniu przez łącznik. Pusta treść
    przywraca domyślne. Oddaje system z poleceniami po zmianie."""
    connector = connectors.get(connector_id)
    clean = connectors.check_catalog(connector, name, text)
    custom = dict(await settings.get_value(s, settings.CATALOG_COMMANDS))
    custom.pop(f"{connector_id}/{name}", None)
    if clean:
        custom[f"{connector_id}/{name}"] = clean
    await settings.put(s, settings.CATALOG_COMMANDS, custom, user_id=user_id, username=username)
    return connectors.to_dict(connector_id, connector, custom)


async def _normalize_settings(
    s: AsyncSession,
    settings: dict[str, Any] | None,
    *,
    fallback_url: str,
    fallback_credential: str | None,
    fmt: str = "manual",
    connector: str | None = None,
    fallback_broker: Any = None,
    fallback_external: bool = False,
    fallback_headers: dict[str, str] | None = None,
    fallback_interfaces: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], str, str | None]:
    given_external = (settings or {}).get("external_data")
    if settings is None:
        settings = {
            "active_environment": "test",
            "environments": {
                "test": {"base_url": fallback_url, "credential_id": fallback_credential},
                "production": {"base_url": None, "credential_id": None},
            },
        }
    environments = settings.get("environments")
    active = settings.get("active_environment")
    if not isinstance(environments, dict) or active not in ENVIRONMENTS:
        raise ValidationFailed(
            "Popraw konfigurację środowisk.",
            [Issue("services.settings", "Wybierz środowisko z listy.", "settings")],
        )

    normalized: dict[str, dict[str, Any]] = {}
    for name in ENVIRONMENTS:
        config = environments.get(name, {})
        if not isinstance(config, dict):
            raise ValidationFailed(
                "Popraw konfigurację środowisk.",
                [Issue("services.settings", "Uzupełnij konfigurację środowiska.", "settings")],
            )
        base = config.get("base_url")
        credential = config.get("credential_id")
        options: dict[str, Any] = {}
        if fmt == connectors.FORMAT:
            # adres usługi z łącznikiem wynika z pól połączenia, środowisko bez pól jest puste
            base, options = _connector_address(str(connector or ""), config, name)
        elif name == "test":
            base = fallback_url if base is None else base
            credential = fallback_credential if "credential_id" not in config else credential
        if base is not None and fmt != connectors.FORMAT:
            if not isinstance(base, str):
                raise ValidationFailed(
                    "Popraw adres usługi.",
                    [
                        Issue(
                            "services.base_url",
                            "Podaj pełny adres usługi HTTP(S).",
                            f"settings.environments.{name}.base_url",
                        )
                    ],
                )
            try:
                base = _clean_address(base, fmt)
            except ValidationFailed as exc:
                # błąd wskazuje pole adresu właśnie tego środowiska
                raise ValidationFailed(
                    exc.message,
                    [
                        Issue(i.code, i.message, f"settings.environments.{name}.base_url")
                        for i in exc.issues
                    ],
                ) from None
        if credential is not None and not isinstance(credential, str):
            raise ValidationFailed(
                "Wybierz poświadczenie z listy.",
                [
                    Issue(
                        "services.credential",
                        "Wybierz poświadczenie z listy.",
                        f"settings.environments.{name}.credential_id",
                    )
                ],
            )
        try:
            await _check_credential(s, credential)
        except ValidationFailed as exc:
            raise ValidationFailed(
                exc.message,
                [
                    Issue(i.code, i.message, f"settings.environments.{name}.credential_id")
                    for i in exc.issues
                ],
            ) from None
        enabled = config.get("enabled")
        normalized[name] = {
            "base_url": base,
            "credential_id": credential,
            "enabled": bool(base) and enabled is not False,
        }
        if fmt == connectors.FORMAT:
            normalized[name]["options"] = options

    active_config = normalized[active]
    if active_config["base_url"] is None:
        raise ValidationFailed(
            "Ustaw adres wybranego środowiska.",
            [
                Issue(
                    "services.active_environment",
                    "Podaj adres aktywnego środowiska przed jego wyborem.",
                    "settings.active_environment",
                )
            ],
        )
    given_headers = settings.get("headers")
    try:
        headers = clean_headers(
            dict(fallback_headers or {}) if given_headers is None else given_headers
        )
    except ValueError as exc:
        raise ValidationFailed(
            str(exc), [Issue("services.headers", str(exc), "settings.headers")]
        ) from None

    if not active_config["enabled"]:
        raise ValidationFailed(
            "Środowisko domyślne musi być aktywne.",
            [
                Issue(
                    "services.active_environment",
                    "Włącz to środowisko albo wybierz inne jako domyślne.",
                    "settings.active_environment",
                )
            ],
        )
    out: dict[str, Any] = {
        "environments": normalized,
        "active_environment": active,
        "headers": headers,
        "mock": bool(settings.get("mock")),
        "mock_active": {
            str(k): str(v) for k, v in (settings.get("mock_active") or {}).items() if v
        },
        # pominięte zostaje bez zmian, żeby zapis środowisk nie zgubił oznaczenia
        "external_data": fallback_external if given_external is None else bool(given_external),
    }
    if fmt in brokers.BROKER_FORMATS:
        given = settings.get("broker")
        out["broker"] = brokers.clean_broker_settings(
            fmt, given if isinstance(given, dict) else fallback_broker
        )
    if fmt == connectors.FORMAT:
        out["connector"] = str(connector or "")
    # w ustawieniach są tylko przy imporcie paczki, zmieniają je ``save_interface`` i ``delete_interface``
    if found := settings.get("interfaces") or fallback_interfaces:
        out["interfaces"] = _clean_interfaces(found)
    return out, active_config["base_url"], active_config["credential_id"]


def _clean_interfaces(found: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    try:
        for raw in list(found)[: interfaces.MAX_INTERFACES]:
            key = str(raw["id"])
            if not OP_NAME.fullmatch(key) or key in {i["id"] for i in out}:
                raise ValueError(key)
            given = {k: v for k, v in raw.items() if k != "id"}
            out.append({"id": key, **interfaces.ObjectInterface.model_validate(given).model_dump()})
    except (KeyError, TypeError, ValueError, AttributeError):
        message = "Interfejs obiektu zewnętrznego w tej usłudze jest uszkodzony."
        raise ValidationFailed(
            message, [Issue("services.interface", message, "settings.interfaces")]
        ) from None
    return out


def _arg_value(args: dict[str, Any], path: str) -> Any:
    cur: Any = args
    for part in path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return None
    return cur


def _message_problem(op: OperationDef, args: dict[str, Any]) -> str | None:
    """Dlaczego wiadomości nie da się wysłać do brokera (argumenty operacji publikacji)."""
    if unknown := sorted(set(args) - {BODY_ARG, KEY_ARG}):
        return f"Nieznany argument: {unknown[0]}."
    if args.get(BODY_ARG) is None:
        return "Podaj treść wiadomości (body)."
    return check_message(op.body_schema or {"type": "object"}, args[BODY_ARG])


def environment_of(svc: Service, cfg: dict[str, Any], environment: str) -> tuple[str, str | None]:
    """(adres, poświadczenie) wywołania. Puste ``environment`` to środowisko domyślne usługi."""
    if not environment:
        return svc.base_url, svc.credential_id
    label = ENVIRONMENT_LABELS.get(environment)
    if label is None:
        raise DomainError(
            "service.environment_unknown",
            f"Nie ma środowiska „{environment}”. Dostępne: {', '.join(ENVIRONMENTS)}.",
            status_code=422,
        )
    if cfg["mock"]:
        return svc.base_url, svc.credential_id
    config = cfg["environments"][environment]
    if not config["enabled"]:
        raise DomainError(
            "service.environment_disabled",
            f"Środowisko „{label}” usługi „{svc.name}” nie jest aktywne.",
            status_code=409,
        )
    return config["base_url"], config["credential_id"]


def _sending_scope(
    base_url: str,
    cred_id: str | None,
    op: OperationDef,
    broker: Any,
    headers: dict[str, str] | None = None,
    options: dict[str, Any] | None = None,
) -> str:
    """Odcisk tego, dokąd i czym wychodzi operacja. Zmiana w czasie czekania zatrzymuje wysyłkę."""
    sent = op.model_dump(
        by_alias=True, include={"protocol", "method", "path", "params", "soap", "broker"}
    )
    # nagłówki tylko gdy są, żeby nie zmienić odcisku operacji już czekających
    extra = [h for h in (op.headers, headers) if h]
    if op.query is not None:
        extra += [op.query.model_dump(), options]  # type: ignore[list-item]
    text = json.dumps([base_url, cred_id, sent, broker, *extra], sort_keys=True, default=str)
    return hashlib.sha256(text.encode()).hexdigest()


def _check_args(base_url: str, op: OperationDef, args: dict[str, Any]) -> None:
    if op.query is not None:
        connectors.check_args(op, args)
    else:
        client.build_request(base_url, op, args)


def pick_mock(op: OperationDef, args: dict[str, Any], chosen: str | None) -> MockExample | None:
    """Odpowiedź MOCK: wybrana w ustawieniach usługi, potem pierwszy przykład z pasującą regułą, potem pierwszy przykład."""
    if not op.mock_examples:
        return None
    if chosen:
        named = next((m for m in op.mock_examples if m.name == chosen), None)
        if named is not None:
            return named
    for m in op.mock_examples:
        if m.when_field and str(_arg_value(args, m.when_field)) == m.when_equals:
            return m
    return next((m for m in op.mock_examples if not m.when_field), op.mock_examples[0])


def check_message(schema: dict[str, Any], value: Any, path: str = "") -> str | None:
    """Wiadomość względem schematu JSON: obiekty (wymagane pola, pola zagnieżdżone), listy i wartości proste.
    Zwraca opis pierwszego problemu z miejscem albo ``None``."""
    where = f"{path}: " if path else ""
    kind = schema.get("type")
    if kind == "object" or (kind is None and "properties" in schema):
        if not isinstance(value, dict):
            return f"{where}oczekiwano obiektu."
        for name in schema.get("required") or []:
            if name not in value:
                return f"brak pola {path + '.' if path else ''}{name}."
        props = schema.get("properties") or {}
        for name, sub in props.items():
            if name in value and isinstance(sub, dict):
                problem = check_message(sub, value[name], f"{path}.{name}" if path else name)
                if problem:
                    return problem
        return None
    if kind == "array" and isinstance(value, list) and isinstance(schema.get("items"), dict):
        for i, item in enumerate(value):
            problem = check_message(schema["items"], item, f"{path}.{i}" if path else str(i))
            if problem:
                return problem
        return None
    problem = client.check_value(schema, value)
    return f"{where}{problem}" if problem else None


def operations_of(svc: Service) -> dict[str, OperationDef]:
    return {name: OperationDef.model_validate(op) for name, op in svc.operations.items()}


def interfaces_of(
    bound: list[dict[str, Any]], operations: dict[str, OperationDef]
) -> list[dict[str, Any]]:
    """Interfejsy obiektów zewnętrznych usługi z tym, czego im brakuje. Bez dodatku lista jest pusta."""
    found = interfaces.port() if bound else None
    return [
        {**i, "problems": missing, "ready": not missing}
        for i in (bound if found else [])
        for missing in [interfaces.problems(found, i, operations)]
    ]


def may_write(actor: Principal, svc: Service, op_name: str) -> bool:
    """Operację zapisującą (bez znacznika „tylko odczyt”) wywołuje i podpina do skilla tylko ten, kto edytuje usługę:
    idzie z poświadczeniem właściciela. Odczyty wystarczy widzieć."""
    raw = svc.operations.get(op_name)
    return raw is None or bool(raw.get("read_only")) or access.can_edit(actor, svc.owner_id)


def _credential_ids(settings: dict[str, Any], active: str | None) -> set[str | None]:
    return {active} | {e.get("credential_id") for e in settings["environments"].values()}


def _bindings(
    settings: dict[str, Any], url: str | None, active: str | None
) -> set[tuple[str | None, str | None]]:
    """Pary (adres, poświadczenie) wszystkich środowisk usługi."""
    pairs = {(url, active)}
    for env in settings["environments"].values():
        # usługa z łącznikiem: o tym, dokąd idzie hasło, decydują też pola połączenia (np. wyłączony TLS)
        options = json.dumps(env["options"], sort_keys=True) if env.get("options") else ""
        pairs.add((f"{env.get('base_url')}{options}", env.get("credential_id")))
    return {pair for pair in pairs if pair[1]}


def to_dict(svc: Service, *, with_operations: bool = False) -> dict[str, Any]:
    ops = operations_of(svc)
    settings = settings_of(svc)
    bound = settings.pop("interfaces", [])
    out: dict[str, Any] = {
        "id": svc.id,
        "name": svc.name,
        "base_url": svc.base_url,
        "format": svc.format,
        "source_url": svc.source_url,
        "credential_id": svc.credential_id,
        "folder_id": svc.folder_id,
        **access.sharing(svc),
        "settings": settings,
        "interfaces": interfaces_of(bound, ops),
        "timeout_seconds": svc.timeout_seconds,
        "operation_count": len(ops),
        "enabled_count": sum(1 for o in ops.values() if o.enabled),
        "created_at": svc.created_at.isoformat(),
        "updated_at": svc.updated_at.isoformat(),
    }
    if with_operations:
        out["operations"] = [
            {
                "name": name,
                "title": op.title,
                "description": op.description,
                "protocol": op.protocol,
                "method": op.method,
                "headers": op.headers,
                "path": op.path,
                "params": [p.model_dump(by_alias=True) for p in op.params],
                "body_schema": op.body_schema,
                "body_required": op.body_required,
                "response_schema": op.response_schema,
                "response_example": op.response_example,
                "error_schema": op.error_schema,
                "error_example": op.error_example,
                "mock_examples": [m.model_dump() for m in op.mock_examples],
                "broker": op.broker.model_dump() if op.broker else None,
                "query": op.query.model_dump() if op.query else None,
                "read_only": op.read_only,
                "effect_class": op.effect_class,
                "fresh_seconds": op.fresh_seconds,
                "hold_minutes": op.hold_minutes,
                "control": op.control,
                "control_args": schema_controls(operation_shape(svc, name, op)),
                "enabled": op.enabled,
                "input_schema": op.input_schema(),
            }
            for name, op in ops.items()
        ]
    return out


def _audit(s: AsyncSession, actor: Principal, action: str, svc: Service, **data: Any) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="service",
        target_id=svc.id,
        data={"name": svc.name, **data},
    )


# ---------------------------------------------------------------- CRUD

#: operacja publikacji zakładana razem z usługą brokera, gdy podano temat albo kolejkę
DEFAULT_PUBLISH_OP = "publikuj"


def _publish_operation(kind: str, destination: str) -> dict[str, Any]:
    """Operacja publikacji do tematu (Kafka) albo kolejki przez domyślny exchange (RabbitMQ), od razu narzędzie."""
    where = "tematu" if kind == "kafka" else "kolejki"
    broker = (
        {"topic": destination} if kind == "kafka" else {"exchange": "", "routing_key": destination}
    )
    try:
        op = OperationDef.model_validate(
            {
                "title": f"Wyślij do {destination}",
                "description": f"Wysyła wiadomość JSON do {where} {destination}.",
                "protocol": brokers.BROKER_PROTOCOLS[kind],
                "broker": broker,
            }
        )
    except ValueError:
        message = "Nazwa tematu albo kolejki ma najwyżej 249 znaków."
        raise ValidationFailed(
            message, [Issue("services.broker_destination", message, "broker.destination")]
        ) from None
    return op.model_dump(by_alias=True)


async def create(
    s: AsyncSession,
    *,
    actor: Principal,
    definition: dict[str, Any] | None,
    name: str | None,
    base_url: str | None,
    source_url: str | None,
    credential_id: str | None,
    disabled: list[str] | None = None,
    settings: dict[str, Any] | None = None,
    broker: dict[str, Any] | None = None,
    external_data: bool = False,
    headers: dict[str, str] | None = None,
    connector: dict[str, Any] | None = None,
) -> Service:
    """Usługa z definicji (import), ręczna REST albo, z ``broker`` = ``{kind, tls, ca_pem, sasl_mechanism}``,
    usługa publikująca do tematu Kafki lub exchange RabbitMQ (adres w ``base_url``). ``connector`` =
    ``{id, options}`` zakłada usługę systemu z dodatku (np. bazy danych) z gotowymi operacjami."""
    broker_settings: dict[str, Any] | None = None
    connector_id: str | None = None
    if connector is not None:
        connector_id = str(connector.get("id") or "")
        found = connectors.get(connector_id)
        options, clean_url = connectors.clean_options(found, dict(connector.get("options") or {}))
        clean_name = _clean_name(name or "")
        operations: dict[str, Any] = connectors.default_operations()
        service_format = connectors.FORMAT
        settings = settings or {
            "active_environment": "test",
            "environments": {"test": {"options": options, "credential_id": credential_id}},
        }
    elif broker is not None:
        kind = str(broker.get("kind") or "")
        if kind not in brokers.BROKER_FORMATS:
            raise ValidationFailed(
                "Wybierz temat albo kolejkę.",
                [Issue("services.broker_kind", "Wybierz temat albo kolejkę.", "broker.kind")],
            )
        if not name or not base_url:
            raise ValidationFailed(
                "Podaj nazwę i adres brokera.",
                [Issue("services.manual_required", "Nazwa i adres są wymagane.", "base_url")],
            )
        broker_settings = brokers.clean_broker_settings(kind, broker)
        clean_name = _clean_name(name)
        clean_url = _clean_address(base_url, kind)
        operations = {}
        destination = str(broker.get("destination") or "").strip()
        if destination:
            operations[DEFAULT_PUBLISH_OP] = _publish_operation(kind, destination)
        service_format = kind
    elif definition is None:
        if not name or not base_url:
            raise ValidationFailed(
                "Podaj nazwę i adres usługi.",
                [
                    Issue(
                        "services.manual_required", "Nazwa i adres usługi są wymagane.", "base_url"
                    )
                ],
            )
        clean_name = _clean_name(name)
        clean_url = _clean_base_url(base_url)
        operations = {}
        service_format = "manual"
    else:
        clean_name = _clean_name(name or definition["title"] or "Usługa")
        service_format = definition["format"]
        if service_format == connectors.FORMAT:  # paczka z eksportu
            connector_id = str((settings or {}).get("connector") or "")
            clean_url = str(base_url or definition["base_url"])
        else:
            clean_url = _clean_base_url(base_url or definition["base_url"])
        off = set(disabled or [])
        operations = {
            n: {**op, "enabled": n not in off} for n, op in definition["operations"].items()
        }
    await _check_name_free(s, clean_name)
    normalized, active_url, active_credential = await _normalize_settings(
        s,
        settings,
        fallback_url=clean_url,
        fallback_credential=credential_id,
        fmt=service_format,
        connector=connector_id,
        fallback_broker=broker_settings,
        fallback_external=external_data,
        fallback_headers=headers,
    )
    await access.ensure_bindable(
        s, actor, Credential, _credential_ids(normalized, active_credential), "credential_id"
    )
    svc = Service(
        name=clean_name,
        base_url=active_url,
        format=service_format,
        source_url=source_url,
        credential_id=active_credential,
        operations=operations,
        settings=normalized,
        owner_id=actor.user_id,
    )
    s.add(svc)
    await s.flush()
    _audit(s, actor, "service.create", svc, operations=len(operations))
    return svc


async def get(s: AsyncSession, svc_id: str) -> Service:
    svc = await s.get(Service, svc_id)
    if svc is None:
        raise NotFound("usługa", svc_id)
    return svc


UNSET: Any = object()


async def update(
    s: AsyncSession,
    svc_id: str,
    *,
    actor: Principal,
    name: str | None = None,
    base_url: str | None = None,
    credential_id: str | None = UNSET,
    timeout_seconds: int | None = None,
    operations: dict[str, dict[str, bool]] | None = None,
    settings: Any = UNSET,
) -> Service:
    svc = await get(s, svc_id)
    before = _bindings(settings_of(svc), svc.base_url, svc.credential_id)
    changed: list[str] = []
    if name is not None:
        clean = _clean_name(name)
        await _check_name_free(s, clean, svc.id)
        svc.name, changed = clean, [*changed, "name"]
    if settings is not UNSET:
        previous = settings_of(svc)["environments"]
        if isinstance(settings, dict) and isinstance(settings.get("environments"), dict):
            for env_name, config in settings["environments"].items():
                old = previous.get(env_name)
                if (
                    isinstance(config, dict)
                    and config.get("enabled") is None
                    and old
                    and old["base_url"]
                ):
                    config["enabled"] = old["enabled"]
                if isinstance(config, dict) and config.get("options") is None and old:
                    config["options"] = old.get("options")
        normalized, active_url, active_credential = await _normalize_settings(
            s,
            settings,
            fallback_url=svc.base_url,
            fallback_credential=svc.credential_id,
            fmt=svc.format,
            connector=settings_of(svc).get("connector"),
            fallback_broker=settings_of(svc).get("broker"),
            fallback_external=settings_of(svc)["external_data"],
            fallback_headers=settings_of(svc)["headers"],
            fallback_interfaces=settings_of(svc).get("interfaces"),
        )
        svc.settings = normalized
        svc.base_url = active_url
        svc.credential_id = active_credential
        changed.append("settings")
    elif base_url is not None or credential_id is not UNSET:
        normalized = settings_of(svc)
        active = normalized["active_environment"]
        environment = dict(normalized["environments"][active])
        if base_url is not None:
            if svc.format == connectors.FORMAT:
                message = "Adres tej usługi wynika z ustawień połączenia środowiska."
                raise ValidationFailed(message, [Issue("services.base_url", message, "base_url")])
            environment["base_url"] = _clean_address(base_url, svc.format)
            svc.base_url = environment["base_url"]
            changed.append("base_url")
        if credential_id is not UNSET:
            await _check_credential(s, credential_id)
            environment["credential_id"] = credential_id
            svc.credential_id = credential_id
            changed.append("credential")
        normalized["environments"][active] = environment
        svc.settings = normalized
    if timeout_seconds is not None:
        if not 1 <= timeout_seconds <= 600:
            raise ValidationFailed(
                "Popraw limit czasu.",
                [Issue("services.timeout", "Limit czasu: 1–600 sekund.", "timeout_seconds")],
            )
        svc.timeout_seconds, changed = timeout_seconds, [*changed, "timeout"]
    if operations:
        ops = dict(svc.operations)
        for op_name, flags in operations.items():
            if op_name not in ops:
                raise NotFound("operacja usługi", op_name)
            query = ops[op_name].get("query")
            if query and query["mode"] != "free":
                # o tym, czy zapytanie tylko czyta, decyduje jego treść, nie przełącznik
                flags = {k: v for k, v in flags.items() if k != "read_only"}
            ops[op_name] = {
                **ops[op_name],
                **{k: bool(v) for k, v in flags.items() if k in ("enabled", "read_only")},
            }
        svc.operations, changed = ops, [*changed, "operations"]
    # poświadczenie zostaje bez sprawdzania tylko przy tym samym adresie, pod nowy wysyła je jego właściciel
    moved = _bindings(settings_of(svc), svc.base_url, svc.credential_id) - before
    await access.ensure_bindable(s, actor, Credential, [c for _u, c in moved], "credential_id")
    _audit(s, actor, "service.update", svc, changed=changed)
    return svc


async def add_operation(
    s: AsyncSession, svc_id: str, actor: Principal, name: str, operation: OperationDef
) -> Service:
    if not OP_NAME.fullmatch(name):
        raise ValidationFailed(
            "Popraw identyfikator operacji.",
            [Issue("services.operation_name", "Użyj małych liter, cyfr i podkreśleń.", "name")],
        )
    _check_hold(operation)
    svc = await get(s, svc_id)
    if name in svc.operations:
        raise Conflict("services.operation_exists", "Operacja o tym identyfikatorze już istnieje.")
    operation = _check_protocol(svc, operation)
    svc.operations = {**svc.operations, name: operation.model_dump(by_alias=True)}
    _audit(s, actor, "service.operation_create", svc, operation=name)
    return svc


async def update_operation(
    s: AsyncSession, svc_id: str, actor: Principal, name: str, operation: OperationDef
) -> Service:
    _check_hold(operation)
    svc = await get(s, svc_id)
    if name not in svc.operations:
        raise NotFound("operacja usługi", name)
    operation = _check_protocol(svc, operation)
    svc.operations = {**svc.operations, name: operation.model_dump(by_alias=True)}
    _audit(s, actor, "service.operation_update", svc, operation=name)
    return svc


def _check_hold(operation: OperationDef) -> None:
    if operation.hold_minutes and not operation.holds():
        raise ValidationFailed(
            "Popraw poczekalnię operacji.",
            [
                Issue(
                    "services.hold_class",
                    "Poczekalnia (hold_minutes) działa tylko dla operacji zapisu ze skutkiem nieodwracalnym "
                    "(effect_class irreversible).",
                    "hold_minutes",
                )
            ],
        )


def _check_protocol(svc: Service, operation: OperationDef) -> OperationDef:
    """Ręczna operacja: REST w usłudze HTTP, publikacja (``kafka``/``amqp``) w usłudze brokera tego rodzaju, zapytanie
    w usłudze z łącznikiem (wraca z parametrami i znacznikiem odczytu ustalonymi z treści)."""
    if svc.format == connectors.FORMAT:
        if operation.protocol != connectors.PROTOCOL:
            message = "Operacja tej usługi to zapytanie (protocol query)."
            raise ValidationFailed(
                message, [Issue("services.operation_protocol", message, "protocol")]
            )
        return connectors.settle(connectors.get(settings_of(svc)["connector"]), operation)
    wanted = brokers.BROKER_PROTOCOLS.get(svc.format, "rest")
    if operation.protocol != wanted:
        message = (
            "Operacja usługi HTTP musi być REST."
            if wanted == "rest"
            else "Operacja tej usługi publikuje wiadomość do brokera."
        )
        raise ValidationFailed(message, [Issue("services.operation_protocol", message, "protocol")])
    return operation


async def delete_operation(s: AsyncSession, svc_id: str, actor: Principal, name: str) -> None:
    svc = await get(s, svc_id)
    if name not in svc.operations:
        raise NotFound("operacja usługi", name)
    svc.operations = {key: value for key, value in svc.operations.items() if key != name}
    _audit(s, actor, "service.operation_delete", svc, operation=name)


def _slug(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name.lower().replace("ł", "l"))
    clean = re.sub(r"[^a-z0-9]+", "_", plain.encode("ascii", "ignore").decode()).strip("_")[:50]
    return clean if clean[:1].isalpha() else f"obiekt_{clean}".rstrip("_")


async def save_interface(
    s: AsyncSession,
    svc_id: str,
    actor: Principal,
    interface: interfaces.ObjectInterface,
    key: str | None = None,
) -> dict[str, Any]:
    """Zapis przypisań metod, także niepełny. Identyfikator powstaje z nazwy i zostaje, bo wskazują go obiekty."""
    interfaces.require_port()
    svc = await get(s, svc_id)
    if not interfaces.possible(svc.format):
        message = "Ta usługa nie potrzebuje interfejsu obiektu zewnętrznego."
        raise ValidationFailed(message, [Issue("services.interface", message, "name")])
    settings = settings_of(svc)
    bound: list[dict[str, Any]] = settings.get("interfaces", [])
    name = " ".join(interface.name.split())
    if not name or any(i["name"].lower() == name.lower() and i["id"] != key for i in bound):
        message = "Podaj nazwę, której nie ma inny interfejs tej usługi."
        raise ValidationFailed(message, [Issue("services.interface_name", message, "name")])
    if key is None:
        if len(bound) >= interfaces.MAX_INTERFACES:
            message = f"Usługa może mieć do {interfaces.MAX_INTERFACES} interfejsów."
            raise ValidationFailed(message, [Issue("services.interface", message, "name")])
        base = _slug(name)
        key, n = base, 2
        while key in {i["id"] for i in bound}:
            key, n = f"{base}_{n}", n + 1
        bound = [*bound, {"id": key}]
    elif key not in {i["id"] for i in bound}:
        raise NotFound("interfejs usługi", key)
    saved = {"id": key, **interface.model_dump(), "name": name}
    svc.settings = {**settings, "interfaces": [saved if i["id"] == key else i for i in bound]}
    _audit(s, actor, "service.interface_save", svc, interface=key)
    return saved


async def delete_interface(s: AsyncSession, svc_id: str, actor: Principal, key: str) -> None:
    svc = await get(s, svc_id)
    settings = settings_of(svc)
    bound = settings.pop("interfaces", [])
    left = [i for i in bound if i["id"] != key]
    if len(left) == len(bound):
        raise NotFound("interfejs usługi", key)
    svc.settings = {**settings, **({"interfaces": left} if left else {})}
    _audit(s, actor, "service.interface_delete", svc, interface=key)


async def _object_sources(s: AsyncSession) -> Any:
    """Warunek listy: system z dodatku albo usługa z kompletnym interfejsem obiektu zewnętrznego."""
    bound = await s.scalars(
        select(Service).where(cast(Service.settings, String).contains('"interfaces": [{'))
    )
    ids = [
        svc.id
        for svc in bound
        if interfaces.ready(settings_of(svc).get("interfaces", []), operations_of(svc))
    ]
    return or_(Service.format == connectors.FORMAT, Service.id.in_(ids))


async def delete(s: AsyncSession, svc_id: str, actor: Principal) -> None:
    svc = await get(s, svc_id)
    await s.delete(svc)
    _audit(s, actor, "service.delete", svc)


def _in_folder(model: Any, folder_id: str | None) -> Any:
    """Filtr folderu listy: ``root`` = bez folderu, brak = wszystkie."""
    if folder_id == "root":
        return model.folder_id.is_(None)
    return model.folder_id == folder_id


async def search(
    s: AsyncSession,
    q: str = "",
    limit: int = 50,
    offset: int = 0,
    folder_id: str | None = None,
    ids: list[str] | None = None,
    actor: Principal | None = None,
    scope: str = "all",
    fmt: str = "",
) -> tuple[list[Service], int]:
    stmt = select(Service)
    if fmt == OBJECT_SOURCES:
        stmt = stmt.where(await _object_sources(s))
    elif fmt:
        stmt = stmt.where(Service.format == fmt)
    if actor is not None:
        stmt = shared.apply_filters(stmt, Service, actor, scope=scope)
    if ids:
        stmt = stmt.where(Service.id.in_(ids))
    if folder_id:
        stmt = stmt.where(_in_folder(Service, folder_id))
    if q.strip():
        stmt = stmt.where(contains(Service.name, q))
    total = await s.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = await s.scalars(stmt.order_by(func.lower(Service.name)).limit(limit).offset(offset))
    return list(rows), int(total or 0)


async def credential_usage(s: AsyncSession, cred_id: str) -> list[str]:
    """Port A06 ``UsageCheck``: usługi korzystające z poświadczenia."""
    rows = await s.scalars(select(Service))
    return [
        UsageRef(f"usługa „{svc.name}”", f"/config/services/{svc.id}")
        for svc in rows
        if svc.credential_id == cred_id
        or any(
            environment.get("credential_id") == cred_id
            for environment in settings_of(svc)["environments"].values()
        )
    ]


# ---------------------------------------------------------------- wywołania


class ServiceGateway:
    """Wywołania usług (test, operacje) — jedyne miejsce łączące poświadczenie z żądaniem.

    Używane przez API (podgląd w UI) i przez bramę MCP (A08) dla agentów.
    """

    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        http: HttpFactory,
        credentials: CredentialStore,
    ) -> None:
        self.sessionmaker = sessionmaker
        self.http = http
        self.credentials = credentials
        self.tokens = TokenCache()
        #: powód, dla którego serwera MCP nie wolno uruchomić (np. wyłączony dodatek), wpinany w ``app/main.py``
        self.mcp_blocked: Callable[[Any], str | None] = lambda _server: None
        #: serwery MCP obsługiwane przez dodatki (``modules/addons/agent_servers.py``), wpinane w ``app/main.py``
        self.addon_mcp: Any = None
        #: połączenia z brokerami dla operacji publikacji (Kafka, RabbitMQ)
        self.brokers = brokers.BrokerPublisher(policy=http.policy)
        #: dziennik skutków (A41), wpinany w ``app/wiring.py``
        self.effects: EffectJournal | None = None
        #: poczekalnia skutków (A41), wpinana w ``app/wiring.py``
        self.waiting: EffectHold | None = None
        #: ślady odczytów (A44), wpinane w ``app/wiring.py``
        self.traces: trace.TraceStore | None = None
        #: obserwator pochodzenia argumentów (A46), wpinany w ``app/wiring.py``
        self.watch: ToolWatch | None = None

    async def credential_headers(self, cred_id: str) -> dict[str, str]:
        """Nagłówki z poświadczenia (np. dla serwera MCP przekazywanego do Claude CLI)."""
        cred = await self.credentials.resolve(cred_id)
        async with self.http.client(timeout=20) as c:
            return await credential_headers(cred, c, self.tokens)

    async def http_auth(self, cred_id: str) -> tuple[dict[str, str], SigV4Auth | None]:
        """Uwierzytelnienie dla żądań, które wysyła XBPM: stałe nagłówki albo podpisywacz SigV4."""
        cred = await self.credentials.resolve(cred_id)
        if cred.kind == SIGV4:
            return {}, SigV4Auth(cred.secret, cred.meta)
        async with self.http.client(timeout=20) as c:
            return await credential_headers(cred, c, self.tokens), None

    async def close(self) -> None:
        """Zamyka połączenia z brokerami (przy wyłączaniu serwera)."""
        await self.brokers.close()

    @staticmethod
    def _effect_call(
        svc_id: str,
        name: str,
        op_name: str,
        op: OperationDef,
        args: dict[str, Any],
        run_id: str | None,
        step_run_id: str | None,
        environment: str = "",
        used: str = "",
    ) -> EffectCall | None:
        """Skutek wywołania. Odczyt i próba spoza przebiegu nie są skutkami przebiegu."""
        if run_id is None or op.read_only:
            return None
        return EffectCall(
            run_id=run_id,
            step_run_id=step_run_id,
            service_id=svc_id,
            service_name=name,
            operation=op_name,
            title=op.title,
            effect_class=op.effect_class,
            args=args,
            started_at=utcnow(),
            environment=environment,
            used_environment=used,
        )

    @staticmethod
    def _effect_result(
        sent_at: datetime, ok: bool, status: int | None, raised: BaseException | None
    ) -> EffectResult | None:
        if not ok and raised is not None and not maybe_sent(raised):
            return None
        return EffectResult(
            outcome="done" if ok else "uncertain",
            status=status,
            error=raised.message if not ok and isinstance(raised, DomainError) else None,
            duration_ms=int((utcnow() - sent_at).total_seconds() * 1000),
        )

    async def _hold(
        self, call: EffectCall, base_url: str, op: OperationDef, scope: str, hold_id: str | None
    ) -> dict[str, Any] | None:
        """Odkłada operację do poczekalni po sprawdzeniu argumentów. Gdy się nie da, nic nie wychodzi."""
        if op.protocol in BROKER_OP_PROTOCOLS:
            if problem := _message_problem(op, call.args):
                raise DomainError("service.bad_args", f"Wiadomość: {problem}", status_code=422)
        else:
            _check_args(base_url, op, call.args)
        try:
            if self.waiting is None:
                raise RuntimeError("Poczekalnia nie jest wpięta")
            held = await self.waiting.hold(
                call, minutes=op.hold_minutes, scope=scope, effect_id=hold_id
            )
        except DomainError:
            raise
        except Exception as exc:
            log.exception("Nie odłożono operacji %s przebiegu %s", call.operation, call.run_id)
            raise DomainError(
                "service.hold_failed",
                "Nie udało się odłożyć operacji do poczekalni, więc nic nie zostało wysłane.",
                status_code=503,
            ) from exc
        return held_result(held) if held is not None else None

    async def _claim(self, release: Release | None) -> None:
        if release is not None:
            assert self.waiting is not None
            await self.waiting.claim(release.id)

    async def _broker_config(
        self,
        fmt: str,
        address: str,
        broker: dict[str, Any],
        cred_id: str | None,
        run_id: str | None,
    ) -> dict[str, Any]:
        cfg = brokers.connection_config(fmt, address, broker, cred_id)
        return await brokers.with_credential(
            cfg, self.credentials, self.http, self.tokens, run_id=run_id
        )

    async def _test_broker(self, svc: Service, address: str, cred_id: str | None) -> dict[str, Any]:
        destinations = [
            op.broker.model_dump() for op in operations_of(svc).values() if op.broker is not None
        ]
        started = time.monotonic()
        try:
            cfg = await self._broker_config(
                svc.format,
                address,
                settings_of(svc).get("broker") or {},
                cred_id,
                None,
            )
            await self.brokers.check(svc.format, cfg, destinations)
        except DomainError as exc:
            return {"ok": False, "message": exc.message, "status": None, "latency_ms": None}
        except Exception as exc:
            return {
                "ok": False,
                "message": f"Nie udało się połączyć z brokerem: {str(exc)[:300] or exc.__class__.__name__}",
                "status": None,
                "latency_ms": None,
            }
        return {
            "ok": True,
            "message": "Połączenie działa."
            + (" Miejsca docelowe operacji istnieją." if destinations else ""),
            "status": None,
            "latency_ms": int((time.monotonic() - started) * 1000),
        }

    async def _publish(
        self,
        svc_id: str,
        name: str,
        fmt: str,
        op_name: str,
        op: OperationDef,
        args: dict[str, Any],
        *,
        address: str,
        cred_id: str | None,
        broker: dict[str, Any],
        mock: bool,
        actor_type: str,
        actor_id: str | None,
        run_id: str | None,
        step_run_id: str | None,
        release: Release | None = None,
        environment: str = "",
        used: str = "",
    ) -> dict[str, Any]:
        """Publikacja wiadomości (argument ``body``) w temacie albo exchange operacji. Klucz z ``key`` albo z pola
        ``broker.key_field`` wiadomości. Każda wysyłka (także nieudana i MOCK) zostaje w audycie ``service.call``."""
        assert op.broker is not None
        message = args.get(BODY_ARG)
        problem = _message_problem(op, args)
        raw_key = args.get(KEY_ARG)
        if raw_key in (None, "") and op.broker.key_field:
            raw_key = (
                _arg_value(message, op.broker.key_field) if isinstance(message, dict) else None
            )
        key = None if raw_key in (None, "") else str(raw_key)[:200]
        headers = dict(op.broker.headers)
        if run_id:
            headers["abpm-run-id"] = run_id
        destination = (
            {"topic": op.broker.topic}
            if fmt == "kafka"
            else {"exchange": op.broker.exchange, "routing_key": op.broker.routing_key}
        )
        outcome: audit.Outcome = "success"
        placed: dict[str, Any] | None = None
        error: str | None = None
        sent_at: datetime | None = None
        raised: BaseException | None = None
        effect = (
            None
            if release
            else self._effect_call(
                svc_id, name, op_name, op, args, run_id, step_run_id, environment, used
            )
        )
        effect_id: str | None = None
        try:
            if problem:
                raise DomainError("service.bad_args", f"Wiadomość: {problem}", status_code=422)
            if mock:  # MOCK: nic nie wychodzi, wynik wyraźnie oznaczony
                placed = {**destination, "key": key}
                return {
                    "status": 200,
                    "ok": True,
                    "body": {"published": False, **placed},
                    "mock": True,
                    "mock_example": None,
                }
            cfg = await self._broker_config(fmt, address, broker, cred_id, run_id)
            await self._claim(release)
            effect_id = await note_begin(self.effects, effect)
            started = time.monotonic()
            sent_at = utcnow()
            placed = await self.brokers.publish(fmt, cfg, destination, message, key, headers)
            return {
                "status": 200,
                "ok": True,
                "content_type": "application/json",
                "body": {"published": True, **placed},
                "elapsed_ms": int((time.monotonic() - started) * 1000),
            }
        except DomainError as exc:
            outcome, error, raised = "failure", exc.message, exc
            raise
        except BaseException as exc:
            outcome, error, raised = "failure", str(exc)[:300] or exc.__class__.__name__, exc
            raise
        finally:
            if sent_at is not None:
                await note_finish(
                    self.effects,
                    effect_id,
                    effect,
                    self._effect_result(sent_at, placed is not None, None, raised),
                )
            async with self.sessionmaker() as s:
                audit.record(
                    s,
                    action="service.call",
                    actor_type=actor_type,
                    actor_id=actor_id,
                    outcome=outcome,
                    target_type="service",
                    target_id=svc_id,
                    run_id=run_id,
                    data={
                        "service": name,
                        "operation": op_name,
                        "environment": environment,
                        "status": None,
                        "args": args,
                        "mock": mock,
                        "published": placed,
                        "error": error,
                    },
                )
                await s.commit()

    async def _connect(
        self,
        connector: Any,
        options: dict[str, Any],
        cred_id: str | None,
        timeout: float,
        run_id: str | None = None,
        audit_in: AsyncSession | None = None,
        connector_id: str = "",
    ) -> connectors.Connection:
        catalog: dict[str, str] = {}
        if connectors.catalog_items(connector):
            async with self.sessionmaker() as s:
                custom = await settings.get_value(s, settings.CATALOG_COMMANDS)
            catalog = connectors.catalog_values(connector_id, connector, custom)
        return await connectors.connect(
            connector,
            options,
            cred_id,
            credentials=self.credentials,
            http=self.http,
            tokens=self.tokens,
            timeout=float(timeout),
            run_id=run_id,
            audit_in=audit_in,
            catalog=catalog,
        )

    async def connection(
        self,
        svc: Service,
        environment: str = "",
        run_id: str | None = None,
        audit_in: AsyncSession | None = None,
    ) -> tuple[Any, connectors.Connection]:
        """Łącznik i połączenie usługi dla pracy poza operacjami: lista tabel, kolumny, obiekty zewnętrzne."""
        connectors.closed_in_twin()
        cfg = settings_of(svc)
        if svc.format != connectors.FORMAT and not cfg.get("interfaces"):
            raise DomainError(
                "services.not_connector",
                f"Usługa „{svc.name}” nie ma tabel do przeglądania.",
                status_code=409,
            )
        if cfg["mock"]:
            raise DomainError(
                "services.connector_mock",
                f"Usługa „{svc.name}” działa w trybie MOCK, więc nie łączy się z systemem.",
                status_code=409,
            )
        address, cred_id = environment_of(svc, cfg, environment)
        if svc.format != connectors.FORMAT:
            return await self._interface(svc, cfg, address, cred_id, run_id, audit_in)
        options = cfg["environments"][environment or cfg["active_environment"]]["options"]
        connector = connectors.get(cfg["connector"])
        return connector, await self._connect(
            connector, options, cred_id, svc.timeout_seconds, run_id, audit_in, cfg["connector"]
        )

    async def _interface(
        self,
        svc: Service,
        cfg: dict[str, Any],
        address: str,
        cred_id: str | None,
        run_id: str | None,
        audit_in: AsyncSession | None,
    ) -> tuple[Any, connectors.Connection]:
        """Operacje usługi jako łącznik obiektów zewnętrznych. Wywołania idą bez osobnej sesji bazy, bo obiekt bywa
        czytany w środku transakcji przebiegu, a zapis rekordu ma wpis w audycie obiektu."""
        found = interfaces.require_port()
        operations = operations_of(svc)
        cred = (
            await self.credentials.resolve(cred_id, run_id=run_id, audit_in=audit_in)
            if cred_id
            else None
        )
        conn = connectors.Connection({}, cred, self.http, self.tokens, float(svc.timeout_seconds))

        async def call(name: str, args: dict[str, Any]) -> tuple[int, Any]:
            op = operations.get(name)
            if op is None or not op.enabled or op.holds():
                raise ServiceCallError(
                    f"Operacja „{name}” jest niedostępna. Popraw interfejs obiektu zewnętrznego usługi „{svc.name}”.",
                    code="service.operation_disabled",
                )
            result = await client.call(
                base_url=address,
                op=op,
                args=args,
                http=self.http,
                timeout=conn.timeout,
                credential=cred,
                tokens=self.tokens,
                service_headers=cfg["headers"],
            )
            if not result.ok and result.status not in (404, 410):
                said = redact_message(json.dumps(result.body, ensure_ascii=False, default=str))
                raise ServiceCallError(
                    f"Usługa „{svc.name}” odrzuciła operację „{op.title or name}” (kod {result.status}): {said[:300]}",
                    code="service.query_failed",
                )
            return result.status, result.body

        raw = {k: v.model_dump(by_alias=True) for k, v in operations.items()}
        bound = [
            {**i, "ready": not i["problems"]} for i in interfaces_of(cfg["interfaces"], operations)
        ]
        return found.open(bound, raw, call), conn

    async def _test_connector(self, svc: Service, environment: str) -> dict[str, Any]:
        started = time.monotonic()
        try:
            connector, conn = await self.connection(svc, environment)
            conn.timeout = min(conn.timeout, TEST_TIMEOUT)
            version = await connectors.guarded(conn, connector.test(conn))
        except DomainError as exc:
            return {"ok": False, "message": exc.message, "status": None, "latency_ms": None}
        return {
            "ok": True,
            "message": f"Połączenie działa. {str(version)[:200]}".strip(),
            "status": None,
            "latency_ms": int((time.monotonic() - started) * 1000),
        }

    async def test(self, svc: Service, environment: str = "") -> dict[str, Any]:
        """GET na adres bazowy z poświadczeniem: czy serwer odpowiada i przyjmuje dane logowania. Usługa brokera:
        połączenie i istnienie tematów albo exchange operacji."""
        world.forbid("services.test")
        if settings_of(svc)["mock"]:
            return {
                "ok": True,
                "message": "Tryb MOCK: usługa zwraca przykładowe odpowiedzi, bez połączenia.",
                "status": None,
                "latency_ms": None,
            }
        address, cred_id = svc.base_url, svc.credential_id
        if environment:
            config = settings_of(svc)["environments"][environment]
            if not config["base_url"]:
                return {
                    "ok": False,
                    "message": "To środowisko nie ma adresu.",
                    "status": None,
                    "latency_ms": None,
                }
            address, cred_id = config["base_url"], config["credential_id"]
        if svc.format in brokers.BROKER_FORMATS:
            return await self._test_broker(svc, address, cred_id)
        if svc.format == connectors.FORMAT:
            return await self._test_connector(svc, environment)
        op = OperationDef(method="GET", path="")
        started = time.monotonic()
        try:
            cred = await self.credentials.resolve(cred_id) if cred_id else None
            result = await client.call(
                base_url=address,
                op=op,
                args={},
                http=self.http,
                timeout=min(float(svc.timeout_seconds), TEST_TIMEOUT),
                credential=cred,
                tokens=self.tokens,
                service_headers=settings_of(svc)["headers"],
            )
        except DomainError as exc:
            return {"ok": False, "message": exc.message, "status": None, "latency_ms": None}
        latency = int((time.monotonic() - started) * 1000)
        status = result.status
        if status in (401, 403):
            message = (
                "Serwer odpowiada, ale odrzucił poświadczenie. Sprawdź dane logowania."
                if cred_id
                else "Serwer odpowiada, ale wymaga logowania. Dodaj poświadczenie."
            )
            return {"ok": False, "message": message, "status": status, "latency_ms": latency}
        if status >= 500:
            return {
                "ok": False,
                "message": f"Serwer zgłasza błąd (kod {status}). Spróbuj później.",
                "status": status,
                "latency_ms": latency,
            }
        return {
            "ok": True,
            "message": "Połączenie działa.",
            "status": status,
            "latency_ms": latency,
        }

    async def read(
        self,
        svc_id: str,
        op_name: str,
        args: dict[str, Any],
        *,
        fresh: bool,
        actor_type: str,
        actor_id: str | None,
        run_id: str | None,
        environment: str = "",
    ) -> dict[str, Any]:
        """Odczyt operacji z czasem ważności dla agenta: ślad (wynik ma wtedy ``trace``) albo zwykłe ``call``."""
        return await trace.read(
            self,
            svc_id,
            op_name,
            args,
            fresh=fresh,
            actor_type=actor_type,
            actor_id=actor_id,
            run_id=run_id,
            environment=environment,
        )

    async def call(
        self,
        svc_id: str,
        op_name: str,
        args: dict[str, Any],
        *,
        actor_type: str,
        actor_id: str | None,
        run_id: str | None = None,
        step_run_id: str | None = None,
        hold_id: str | None = None,
        release: Release | None = None,
        environment: str = "",
    ) -> dict[str, Any]:
        """Wywołuje operację w wybranym środowisku (puste = domyślne). ``run_id`` to przebieg agenta albo procesu, ``step_run_id`` rekord kroku procesu
        (gdy woła silnik). Każde wywołanie trafia do audytu, a zapis z przebiegu także do dziennika skutków.

        Operacja z poczekalnią (``OperationDef.holds``) wywołana z przebiegu nic nie wysyła i zwraca wynik z polem
        ``held``. ``hold_id`` to numer nadany przez wołającego. Wysyła ją potem poczekalnia, podając ``release``."""
        async with self.sessionmaker() as s:
            svc = await get(s, svc_id)
            raw = svc.operations.get(op_name)
            if raw is None:
                raise NotFound("operacja usługi", op_name)
            op = OperationDef.model_validate(raw)
            if not op.enabled:
                raise DomainError(
                    "service.operation_disabled",
                    f"Operacja „{op.title or op_name}” jest wyłączona w konfiguracji usługi.",
                    status_code=409,
                )
            timeout = svc.timeout_seconds
            cfg = settings_of(svc)
            base_url, cred_id = environment_of(svc, cfg, environment)
            used = environment or cfg["active_environment"]
            name, mock, chosen = svc.name, cfg["mock"], cfg["mock_active"].get(op_name)
            fmt, operations = svc.format, svc.operations
        # także w trybie MOCK: przykład odpowiedzi to nie wiedza bliźniaka o usłudze (model usług to etap 2)
        world.forbid(
            "services.call",
            f"Usługa „{name}”, operacja „{op.title or op_name}”: nieznane w bliźniaku.",
            code=world.UNKNOWN,
        )
        options = cfg["environments"][used].get("options") or {}
        scope = _sending_scope(base_url, cred_id, op, cfg.get("broker"), cfg["headers"], options)
        if release is not None:
            if mock or scope != release.scope:
                raise Conflict(
                    "service.changed",
                    f"Usługa „{name}” albo operacja „{op.title or op_name}” zmieniła się w czasie czekania.",
                )
        elif run_id and op.holds() and not mock:
            waiting = self._effect_call(
                svc_id, name, op_name, op, args, run_id, step_run_id, environment, used
            )
            assert waiting is not None
            held = await self._hold(waiting, base_url, op, scope, hold_id)
            if held is not None:
                return held
        if op.protocol in BROKER_OP_PROTOCOLS:
            return await self._publish(
                svc_id,
                name,
                fmt,
                op_name,
                op,
                args,
                address=base_url,
                cred_id=cred_id,
                broker=cfg.get("broker") or {},
                mock=mock,
                actor_type=actor_type,
                actor_id=actor_id,
                run_id=run_id,
                step_run_id=step_run_id,
                release=release,
                environment=environment,
                used=used,
            )
        outcome: audit.Outcome = "success"
        status: int | None = None
        sent_at: datetime | None = None
        accepted = False
        raised: BaseException | None = None
        write_id: str | None = None
        effect = (
            None  # wpis już jest i prowadzi go poczekalnia
            if release
            else self._effect_call(
                svc_id, name, op_name, op, args, run_id, step_run_id, environment, used
            )
        )
        effect_id: str | None = None
        try:
            mock_name: str | None = None
            if mock:
                picked = pick_mock(op, args, chosen)
                if picked is not None:
                    mock_name = picked.name
                    _check_args(base_url, op, args)
                    result = client.CallResult(
                        status=picked.status,
                        ok=picked.status < 400,
                        content_type="application/json",
                        body=picked.body,
                        elapsed_ms=0,
                    )
                elif op.response_example is None:
                    raise DomainError(
                        "service.mock_missing",
                        f"Operacja „{op.title or op_name}” nie ma przykładu poprawnej odpowiedzi, "
                        "a usługa działa w trybie MOCK.",
                        status_code=409,
                    )
                else:
                    # kontrola argumentów jak przy prawdziwym wywołaniu
                    _check_args(base_url, op, args)
                    result = client.CallResult(
                        status=200,
                        ok=True,
                        content_type="application/json",
                        body=op.response_example,
                        elapsed_ms=0,
                    )
            else:
                connection: connectors.Connection | None = None
                cred = None
                if op.query is not None:
                    connectors.check_args(op, args)
                    key = str(cfg.get("connector") or "")
                    connector = connectors.get(key)
                    connection = await self._connect(
                        connector, options, cred_id, timeout, run_id, connector_id=key
                    )
                elif cred_id:
                    cred = await self.credentials.resolve(cred_id, run_id=run_id)
                await self._claim(release)
                write_id = await trace.begin_write(self.traces, svc_id, op, operations, timeout)
                effect_id = await note_begin(self.effects, effect)
                sent_at = utcnow()
                result = (
                    await connectors.execute(connector, connection, op, args)
                    if connection is not None
                    else await client.call(
                        base_url=base_url,
                        op=op,
                        args=args,
                        http=self.http,
                        timeout=float(timeout),
                        credential=cred,
                        tokens=self.tokens,
                        service_headers=cfg["headers"],
                    )
                )
            status, accepted = result.status, result.ok
            if not result.ok:
                outcome = "failure"
            out = result.to_dict()
            if result.raw is not None:
                # plik z odpowiedzi trafia do magazynu, dalej krąży tylko jego opis (mały wynik kroku i odpowiedź agenta)
                async with self.sessionmaker() as s:
                    stored = await files.save(
                        s,
                        result.raw,
                        result.file_name or op_name,
                        result.content_type,
                        created_by=f"service:{svc_id}",
                    )
                    await s.commit()
                    out["body"] = {"$file": files.ref(stored)}
            if mock:  # wynik mocka zawsze oznaczony, żeby nikt nie wziął go za prawdziwą wysyłkę
                out["mock"] = True
                out["mock_example"] = mock_name
            return out
        except BaseException as exc:
            raised = exc
            if isinstance(exc, ServiceCallError):
                outcome = "failure"
            raise
        finally:
            if sent_at is not None:
                await trace.end_write(
                    self.traces, svc_id, op, write_id, status=status, raised=raised
                )
                await note_finish(
                    self.effects,
                    effect_id,
                    effect,
                    self._effect_result(sent_at, accepted, status, raised),
                )
            async with self.sessionmaker() as s:
                audit.record(
                    s,
                    action="service.call",
                    actor_type=actor_type,
                    actor_id=actor_id,
                    outcome=outcome,
                    target_type="service",
                    target_id=svc_id,
                    run_id=run_id,
                    data={
                        "service": name,
                        "operation": op_name,
                        "environment": environment or cfg["active_environment"],
                        "status": status,
                        "args": args,
                        "mock": mock,
                        "mock_example": mock_name,
                    },
                )
                await s.commit()
