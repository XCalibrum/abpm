# SPDX-License-Identifier: LicenseRef-ABPM
"""API usług zewnętrznych: podgląd importu, CRUD, test połączenia, próbne wywołanie operacji."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Forbidden, Issue, NotFound, ValidationFailed
from app.deps import db_session, get_container, page_params
from modules import audit, settings
from modules.identity import (
    Permission,
    Principal,
    ResourceMeta,
    access,
    audited_route,
    move_to_folder,
)
from modules.identity.deps import require, resource_guard
from modules.services import (
    OperationDef,
    catalog,
    connectors,
    interfaces,
    query_help,
    templates,
)
from modules.services.models import Service
from modules.services.spec import MAX_QUERY_CHARS, Environment

router = APIRouter(
    prefix="/services",
    tags=["services"],
    route_class=audited_route(Service),
    dependencies=[Depends(resource_guard(Service, "svc_id", "usługa", use=("test", "call")))],
)
manage = require(Permission.SERVICE_MANAGE)
view = require(Permission.SERVICE_VIEW)
MAX_TEXT = 2_100_000


class Source(BaseModel):
    """Skąd definicja: wklejony tekst / zawartość pliku albo adres."""

    text: str | None = Field(default=None, max_length=MAX_TEXT)
    url: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _one(self) -> Source:
        if not (self.text or self.url):
            raise ValueError("Wklej definicję, wskaż plik albo podaj adres.")
        return self


class EnvironmentConfigIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_url: str | None = Field(default=None, max_length=2000)
    credential_id: str | None = Field(default=None, max_length=36)
    #: brak = aktywne, gdy ma adres
    enabled: bool | None = None
    #: pola połączenia usługi z łącznikiem (adres wynika z nich)
    options: dict[str, Any] | None = Field(default=None, max_length=40)


class BrokerSettingsIn(BaseModel):
    """Połączenie usługi brokera: TLS (z opcjonalnym CA w PEM) i mechanizm SASL dla loginu Kafki."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["kafka", "rabbitmq"] | None = None
    tls: bool = False
    ca_pem: str | None = Field(default=None, max_length=20000)
    sasl_mechanism: Literal["PLAIN", "SCRAM-SHA-256", "SCRAM-SHA-512"] = "PLAIN"


class BrokerCreateIn(BrokerSettingsIn):
    """Nowa usługa brokera: z ``destination`` (temat albo kolejka) od razu powstaje operacja publikacji."""

    destination: str | None = Field(default=None, max_length=249)


class ServiceSettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active_environment: Environment = "test"
    #: MOCK: operacje zwracają przykład poprawnej odpowiedzi, bez wywołania API i uwierzytelniania
    mock: bool = False
    #: wybrany przykład MOCK per operacja (``{"operacja": "nazwa przykładu"}``), ma pierwszeństwo przed regułą
    mock_active: dict[str, str] = Field(default_factory=dict, max_length=300)
    #: „Dane z zewnątrz”: odpowiedzi niosą treść spoza firmy (poczta, zgłoszenia klientów). Brak = bez zmian
    external_data: bool | None = None
    #: stałe nagłówki każdego żądania usługi (bez sekretów). Brak = bez zmian
    headers: dict[str, str] | None = Field(default=None, max_length=20)
    environments: dict[Environment, EnvironmentConfigIn]
    #: tylko usługa brokera (Kafka, RabbitMQ)
    broker: BrokerSettingsIn | None = None


class ConnectorCreateIn(BaseModel):
    """Nowa usługa systemu z dodatku: identyfikator z ``GET /services/connectors`` i pola połączenia."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=3, max_length=80)
    options: dict[str, Any] = Field(default_factory=dict, max_length=40)


class QueryTextIn(BaseModel):
    text: str = Field(max_length=MAX_QUERY_CHARS)


class QueryTryIn(QueryTextIn):
    params: dict[str, Any] = Field(default_factory=dict, max_length=100)
    environment: Environment | None = None
    max_rows: int = Field(default=50, ge=1, le=500)


class QueryAssistIn(QueryTextIn):
    """Polecenie do AI przy edytorze zapytania i obecna treść."""

    instruction: str = Field(min_length=2, max_length=1000)
    environment: Environment | None = None
    #: obiekt zewnętrzny przyjmuje tylko odczyt bez parametrów
    read_only: bool = False
    no_params: bool = False
    locale: str = Field(default="pl", max_length=10)


class CreateIn(BaseModel):
    source: Source | None = None
    name: str | None = Field(default=None, max_length=200)
    base_url: str | None = Field(default=None, max_length=2000)
    credential_id: str | None = Field(default=None, max_length=36)
    disabled: list[str] = Field(default_factory=list, max_length=300)
    settings: ServiceSettingsIn | None = None
    #: usługa publikująca do tematu Kafki albo exchange RabbitMQ (adres brokera w ``base_url``)
    broker: BrokerCreateIn | None = None
    #: usługa systemu z dodatku (np. baza danych)
    connector: ConnectorCreateIn | None = None


class OperationFlags(BaseModel):
    enabled: bool | None = None
    read_only: bool | None = None


class UpdateIn(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    base_url: str | None = Field(default=None, max_length=2000)
    credential_id: str | None = Field(default=None, max_length=36)
    timeout_seconds: int | None = None
    operations: dict[str, OperationFlags] | None = Field(default=None, max_length=300)
    settings: ServiceSettingsIn | None = None

    @model_validator(mode="after")
    def _settings_not_null(self) -> UpdateIn:
        if "settings" in self.model_fields_set and self.settings is None:
            raise ValueError("Konfiguracja środowisk nie może być pusta")
        return self


class OperationCreateIn(BaseModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    operation: OperationDef


class CallIn(BaseModel):
    args: dict[str, Any] = Field(default_factory=dict)
    #: puste = środowisko domyślne usługi
    environment: Environment | None = None


class TemplateIn(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    credential_id: str | None = Field(default=None, max_length=36)


@router.get("/templates")
async def list_templates(_: Principal = Depends(manage)) -> dict[str, Any]:
    """Gotowe usługi do dodania jednym kliknięciem."""
    return {"items": templates.listing()}


@router.post("/templates/{template_id}", status_code=201)
async def create_from_template(
    template_id: str,
    body: TemplateIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    tpl = templates.TEMPLATES.get(template_id)
    if tpl is None:
        raise NotFound("szablon usługi", template_id)
    operations = {
        name: OperationDef.model_validate(op).model_dump(by_alias=True)
        for name, op in tpl["operations"].items()
    }
    environments: dict[str, dict[str, Any]] = {
        "test": {"base_url": tpl["base_url"], "credential_id": body.credential_id},
        "production": {"base_url": tpl["production_url"], "credential_id": None},
    }
    svc = await catalog.create(
        s,
        actor=p,
        definition={
            "title": tpl["title"],
            "base_url": tpl["base_url"],
            "format": "manual",
            "operations": operations,
        },
        name=body.name,
        base_url=None,
        source_url=None,
        credential_id=body.credential_id,
        settings={"active_environment": "test", "environments": environments},
    )
    await s.commit()
    return catalog.to_dict(svc, with_operations=True)


@router.get("/connectors")
async def list_connectors(
    _: Principal = Depends(view), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Systemy włączone w dodatkach, z którymi można założyć usługę. ``guide`` to domyślna instrukcja pomocy AI, a
    ``guide_custom`` wersja administratora."""
    custom = await settings.get_value(s, settings.QUERY_GUIDES)
    commands = await settings.get_value(s, settings.CATALOG_COMMANDS)
    return {
        "items": [
            {
                **connectors.to_dict(k, c, commands),
                "guide": query_help.guide_of(c),
                "guide_custom": custom.get(k, ""),
            }
            for k, c in connectors.available().items()
        ]
    }


class CatalogCommandIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field("", max_length=MAX_QUERY_CHARS * 2)


@router.put("/connectors/{connector_id}/catalog/{name}")
async def put_catalog_command(
    connector_id: str,
    name: str,
    body: CatalogCommandIn,
    p: Principal = Depends(require(Permission.SETTINGS_MANAGE)),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Polecenie listy tabel albo kolumn zmienione przez administratora, po sprawdzeniu przez łącznik. Pusta treść
    przywraca domyślne. Obowiązuje we wszystkich usługach tego systemu."""
    return await catalog.save_catalog_command(
        s, connector_id, name, body.text, user_id=p.user_id, username=p.username
    )


@router.get("/object-interface")
async def object_interface(_: Principal = Depends(view)) -> dict[str, Any]:
    """Metody, których obiekt zewnętrzny wymaga od usługi. Bez dodatku lista jest pusta."""
    found = interfaces.port()
    return {"methods": found.methods() if found else []}


@router.post("/connectors/{connector_id}/check")
async def check_query(
    connector_id: str, body: QueryTextIn, _: Principal = Depends(view)
) -> dict[str, Any]:
    """Sprawdzenie treści zapytania bez łączenia się z systemem."""
    return connectors.check(connectors.get(connector_id), body.text)


@router.post("/import/preview")
async def preview(body: Source, request: Request, _: Principal = Depends(manage)) -> dict[str, Any]:
    http = get_container(request).services.http
    return catalog.summary(await catalog.load_definition(body.text, body.url, http))


@router.get("")
async def list_services(
    q: str = "",
    limit: int = 50,
    offset: int = 0,
    folder_id: str | None = None,
    scope: str = "all",
    format: str = "",
    p: Principal = Depends(view),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    limit, offset = page_params(limit, offset, 100)
    rows, total = await catalog.search(
        s, q[:100], limit, offset, folder_id, actor=p, scope=scope, fmt=format[:40]
    )
    return {"items": [catalog.to_dict(r) for r in rows], "total": total}


@router.post("", status_code=201)
async def create_service(
    body: CreateIn,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    http = get_container(request).services.http
    definition = (
        await catalog.load_definition(body.source.text, body.source.url, http)
        if body.source
        else None
    )
    svc = await catalog.create(
        s,
        actor=p,
        definition=definition,
        name=body.name,
        base_url=body.base_url,
        source_url=body.source.url if body.source else None,
        credential_id=body.credential_id,
        disabled=body.disabled,
        settings=body.settings.model_dump() if body.settings else None,
        broker=body.broker.model_dump() if body.broker else None,
        connector=body.connector.model_dump() if body.connector else None,
    )
    await s.commit()
    return catalog.to_dict(svc, with_operations=True)


@router.get("/{svc_id}")
async def get_service(
    svc_id: str, _: Principal = Depends(view), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return catalog.to_dict(await catalog.get(s, svc_id), with_operations=True)


@router.patch("/{svc_id}/meta")
async def service_meta(
    svc_id: str,
    body: ResourceMeta,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Folder usługi (przeciągnięcie kafelka) i widoczność."""
    svc = await catalog.get(s, svc_id)
    await move_to_folder(s, p, svc, body)
    await s.commit()
    return catalog.to_dict(svc)


@router.patch("/{svc_id}")
async def update_service(
    svc_id: str,
    body: UpdateIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    fields = body.model_fields_set
    svc = await catalog.update(
        s,
        svc_id,
        actor=p,
        name=body.name,
        base_url=body.base_url,
        credential_id=body.credential_id if "credential_id" in fields else catalog.UNSET,
        timeout_seconds=body.timeout_seconds,
        operations={k: v.model_dump(exclude_none=True) for k, v in (body.operations or {}).items()},
        settings=(
            body.settings.model_dump()
            if "settings" in fields and body.settings is not None
            else catalog.UNSET
        ),
    )
    await s.commit()
    return catalog.to_dict(svc, with_operations=True)


@router.post("/{svc_id}/operations", status_code=201)
async def create_operation(
    svc_id: str,
    body: OperationCreateIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    svc = await catalog.add_operation(s, svc_id, p, body.name, body.operation)
    await s.commit()
    return catalog.to_dict(svc, with_operations=True)


@router.put("/{svc_id}/operations/{op_name}")
async def update_operation(
    svc_id: str,
    op_name: str,
    body: OperationDef,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    svc = await catalog.update_operation(s, svc_id, p, op_name, body)
    await s.commit()
    return catalog.to_dict(svc, with_operations=True)


@router.delete("/{svc_id}/operations/{op_name}", status_code=204)
async def delete_operation(
    svc_id: str,
    op_name: str,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    await catalog.delete_operation(s, svc_id, p, op_name)
    await s.commit()


class InterfaceTryIn(BaseModel):
    interface: interfaces.ObjectInterface
    environment: Environment | None = None


@router.get("/{svc_id}/interfaces/suggestions")
async def suggest_interfaces(
    svc_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Przypisania metod odgadnięte z adresów operacji usługi oraz strony i pola z nazw ich argumentów."""
    operations = catalog.operations_of(await _editable(s, p, svc_id))
    raw = {k: v.model_dump(by_alias=True) for k, v in operations.items() if v.enabled}
    found = interfaces.require_port()
    return {
        "items": found.suggest(raw),
        "guesses": {k: found.guess(op) for k, op in raw.items() if op["read_only"]},
    }


@router.post("/{svc_id}/interfaces/try")
async def try_interface(
    svc_id: str,
    body: InterfaceTryIn,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Próba listy z niezapisanego interfejsu: kolumny i proponowane pole z identyfikatorem. Tylko czyta."""
    svc = await _editable(s, p, svc_id)
    s.expunge(svc)
    svc.settings = {
        **catalog.settings_of(svc),
        "interfaces": [{"id": "proba", **body.interface.model_dump()}],
    }
    found = interfaces.require_port()
    missing = interfaces.problems(found, svc.settings["interfaces"][0], catalog.operations_of(svc))
    if "list" in missing:
        raise ValidationFailed(
            missing["list"], [Issue("services.interface", missing["list"], "methods.list")]
        )
    await s.close()
    connector, conn = await get_container(request).services.connection(svc, body.environment or "")
    return await connectors.describe(connector, conn, "proba")


@router.post("/{svc_id}/interfaces", status_code=201)
async def create_interface(
    svc_id: str,
    body: interfaces.ObjectInterface,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    await catalog.save_interface(s, svc_id, p, body)
    await s.commit()
    return catalog.to_dict(await catalog.get(s, svc_id), with_operations=True)


@router.put("/{svc_id}/interfaces/{key}")
async def update_interface(
    svc_id: str,
    key: str,
    body: interfaces.ObjectInterface,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    await catalog.save_interface(s, svc_id, p, body, key)
    await s.commit()
    return catalog.to_dict(await catalog.get(s, svc_id), with_operations=True)


@router.delete("/{svc_id}/interfaces/{key}", status_code=204)
async def delete_interface(
    svc_id: str, key: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> None:
    await catalog.delete_interface(s, svc_id, p, key)
    await s.commit()


@router.delete("/{svc_id}", status_code=204)
async def delete_service(
    svc_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> None:
    await catalog.delete(s, svc_id, p)
    await s.commit()


@router.post("/{svc_id}/test")
async def test_service(
    svc_id: str,
    request: Request,
    environment: Environment | None = None,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    svc = await catalog.get(s, svc_id)
    await s.close()
    return await get_container(request).services.test(svc, environment or "")


@router.post("/{svc_id}/operations/{op_name}/call")
async def call_operation(
    svc_id: str,
    op_name: str,
    body: CallIn,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Próbne wywołanie operacji z UI (widok zaawansowany) — tak samo jak zrobi to agent."""
    if not catalog.may_write(p, await catalog.get(s, svc_id), op_name):
        raise Forbidden("Operację zapisującą wywołuje tylko właściciel usługi.")
    await s.close()
    return await get_container(request).services.call(
        svc_id,
        op_name,
        body.args,
        actor_type="user",
        actor_id=p.user_id,
        environment=body.environment or "",
    )


async def _editable(s: AsyncSession, p: Principal, svc_id: str) -> Service:
    """Dowolne zapytanie idzie z poświadczeniem usługi i omija wyłączone operacje, więc tylko dla jej właściciela."""
    svc = await catalog.get(s, svc_id)
    access.ensure_edit(p, svc, "usługa")
    return svc


@router.get("/{svc_id}/resources")
async def list_resources(
    svc_id: str,
    request: Request,
    q: str = "",
    limit: int = 50,
    offset: int = 0,
    environment: Environment | None = None,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Tabele, widoki, kolekcje albo indeksy systemu."""
    limit, offset = page_params(limit, offset, 100)
    svc = await _editable(s, p, svc_id)
    await s.close()
    connector, conn = await get_container(request).services.connection(svc, environment or "")
    return await connectors.resources(connector, conn, q, limit, offset)


@router.get("/{svc_id}/resources/describe")
async def describe_resource(
    svc_id: str,
    request: Request,
    name: str,
    environment: Environment | None = None,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Kolumny i klucz tabeli."""
    svc = await _editable(s, p, svc_id)
    await s.close()
    connector, conn = await get_container(request).services.connection(svc, environment or "")
    return await connectors.describe(connector, conn, name)


@router.post("/{svc_id}/query")
async def try_query(
    svc_id: str,
    body: QueryTryIn,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Próba zapytania z edytora, zanim stanie się operacją. Tylko odczyt: zmiany danych próbuje się na operacji."""
    svc = await _editable(s, p, svc_id)
    _audit_try(s, p, svc, body)
    await s.commit()
    connector, conn = await get_container(request).services.connection(svc, body.environment or "")
    return await connectors.run_text(
        connector, conn, body.text, body.params, max_rows=body.max_rows, read_only=True
    )


@router.post("/{svc_id}/assist-query")
async def assist_query(
    svc_id: str,
    body: QueryAssistIn,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """AI pisze albo poprawia zapytanie. Dostaje nazwy tabel i kolumn, bez danych, a wynik trafia tylko do edytora."""
    svc = await _editable(s, p, svc_id)
    custom = (await settings.get_value(s, settings.QUERY_GUIDES)).get(
        svc.settings.get("connector"), ""
    )
    saved = [
        op.query.text
        for op in catalog.operations_of(svc).values()
        if op.query is not None and op.query.mode == "saved"
    ]
    await s.close()
    c = get_container(request)
    connector, conn = await c.services.connection(svc, body.environment or "")
    default = query_help.guide_of(connector)
    described = await query_help.schema(connector, conn, body.text, body.instruction, saved)

    async def ask(instruction: str, text: str, *, context: str, system: str) -> str:
        return await c.runs.assist_text(
            instruction, text, "plain", p.user_id, context=context, system=system
        )

    return await query_help.write(
        connector,
        described,
        ask,
        guide=custom.strip() or default.get(body.locale) or next(iter(default.values())),
        instruction=body.instruction,
        text=body.text,
        read_only=body.read_only,
        no_params=body.no_params,
    )


def _audit_try(s: AsyncSession, p: Principal, svc: Service, body: QueryTryIn) -> None:
    audit.record(
        s,
        action="service.query_try",
        actor_type=audit.ActorType.USER,
        actor_id=p.user_id,
        target_type="service",
        target_id=svc.id,
        data={"service": svc.name, "query": body.text[:2000], "environment": body.environment},
    )
