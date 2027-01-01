# SPDX-License-Identifier: LicenseRef-ABPM
"""Usługi wyzwalające: zapis zdarzeń (idempotentny), uruchamianie procesów, harmonogram i konsumenci Kafki.

Zasada odporności: zdarzenie jest najpierw zapisane w bazie (``TriggerEvent``), dopiero potem przetwarzane — restart
albo awaria w połowie nie gubi go, a ponawianie nie startuje drugi raz procesu, który już wystartował
(``TriggerEvent.runs``). Harmonogram żyje w bazie (``ScheduleState``) i terminy przejmuje się atomowo.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import json
import logging
import secrets
import ssl
import weakref
from collections.abc import AsyncGenerator, Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, cast

from sqlalchemy import delete, func, select, type_coerce, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import crypto, listing
from app.core.db import UTCDateTime, utcnow
from app.core.errors import Conflict, DomainError, NotFound
from app.core.locks import cluster_lock
from app.core.outbound import HttpFactory
from app.core.taint import CLEAN
from modules import audit, credentials, files, forms, pages
from modules.credentials import CredentialStore, UsageRef
from modules.engine import Engine
from modules.forms import Form
from modules.identity import Principal, access, folders, new_id
from modules.processes import Process, ProcessSpec, published_specs
from modules.services import PLAINTEXT_REFUSED, TokenCache, kafka_security_options, local_servers
from modules.services import check_broker_targets as check_targets
from modules.triggers import contract, conversation, cron, formtrigger, inbound, records
from modules.triggers.models import ScheduleState, TriggerEvent, TriggerService
from modules.triggers.oauth import JwtVerifier, clean_auth

log = logging.getLogger("abpm.triggers")

KINDS = ("webhook", "soap", "kafka", "rabbitmq", "schedule", "form")
#: rodzaje przyjmujące żądania HTTP na adres z tokenem
TOKEN_KINDS = ("webhook", "soap", "form")
#: rodzaje ze stałym połączeniem (konsument tylko na węźle prowadzącym pracę w tle)
LISTENERS = ("kafka", "rabbitmq", "addon")
#: źródłem zdarzeń jest dodatek (np. urządzenie w UDM). Taką usługę zakłada tylko dodatek (``save_addon``), dlatego
#: nie ma jej w ``KINDS``: ekran usług i narzędzia Budowniczego zmieniają jej nazwę, zdarzenie i stan, nie źródło
ADDON = "addon"
#: „Strona”: link publiczny i urządzenia jednej strony. Prowadzi je człowiek z ``object.manage``, dlatego nie ma jej
#: w ``KINDS`` (narzędzia Budowniczego i import paczek jej nie zakładają ani nie włączają). Czy link jest włączony,
#: wie tylko publikacja w module ``pages``, kolumna ``enabled`` nic tu nie znaczy
PAGE = "page"
PAGE_REFUSED = "Usługę „Strona” włącza i zmienia tylko człowiek w Usługach wyzwalających."
MAX_ATTEMPTS = 5
#: statusy zdarzenia: ``pending`` (czeka na start), ``done``, ``failed``, ``unmatched`` (brak procesu,
#: który na nie czeka) i ``rejected`` (wiadomość nieprzyjęta, np. zły format)
EVENT_STATUSES = ("pending", "done", "failed", "unmatched", "rejected", "repair", "verified")
REPLAYABLE = ("failed", "unmatched")
MAX_PAYLOAD = 256 * 1024
TICK_SECONDS = 15
#: tyle nieudanych prób połączenia z rzędu, zanim stan słuchacza pokaże błąd
FAIL_LIMIT = 3
#: jak często konsument w odstępie między próbami sprawdza prośbę o ponowne połączenie
RETRY_POLL_SECONDS = 1.0
MAX_PAYLOAD_TEXT = 8000


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def _seal_token(service_id: str, token: str) -> str:
    return crypto.seal(token, f"trigger:{service_id}")[crypto.SEALED]


def stored_token(svc: TriggerService) -> str | None:
    """Token webhooka do ponownego pokazania (zaszyfrowany w bazie). Starsze usługi mają tylko skrót, więc ``None``."""
    sealed = svc.config.get("token_sealed")
    if not sealed:
        return None
    try:
        return str(crypto.unseal({crypto.SEALED: sealed}, f"trigger:{svc.id}"))
    except Exception:
        return None


def to_dict(svc: TriggerService, *, full: bool = False) -> dict[str, Any]:
    """Bez ``full`` kontrakt SOAP nie niesie treści plików WSDL i XSD (do 2 MB na usługę, a lista odświeża się co
    kilka sekund)."""
    cfg = {k: v for k, v in svc.config.items() if k not in ("token_hash", "token_sealed")}
    if not full and (agreed := cfg.get("contract")):
        cfg["contract"] = {k: v for k, v in agreed.items() if k not in ("wsdl", "xsd")}
    return {
        "id": svc.id,
        "name": svc.name,
        "kind": svc.kind,
        "event_name": svc.event_name,
        "enabled": svc.enabled,
        "folder_id": svc.folder_id,
        "page_id": svc.page_id,
        "object_id": svc.object_id,
        **access.sharing(svc),
        #: webhook utworzony przed zapamiętywaniem tokena nie ma adresu do pokazania (trzeba wygenerować nowy)
        "address_available": svc.kind not in TOKEN_KINDS or stored_token(svc) is not None,
        "config": cfg,
        "last_error": svc.last_error,
        "listener": listener_status(svc),
        "created_at": svc.created_at.isoformat(),
    }


def listener_status(svc: TriggerService) -> dict[str, Any] | None:
    """Stan słuchacza kolejki lub tematu: ``stopped`` (wyłączony), ``connecting``, ``connected``, ``waiting`` (dodatek czeka,
    powód w ``error``) albo ``error``."""
    if svc.kind not in LISTENERS:
        return None
    if not svc.enabled:
        state = "stopped"
    elif svc.listener_state == "waiting":
        state = "waiting"
    elif svc.listener_state == "error" or (svc.last_error and svc.listener_state != "connected"):
        state = "error"
    elif svc.listener_state == "connected":
        state = "connected"
    else:  # ``retry`` to prośba o natychmiastową próbę, widoczna jak łączenie
        state = "connecting"
    since = svc.listener_since.isoformat() if svc.listener_since else None
    note = svc.last_error if state in ("error", "waiting") else None
    return {"state": state, "since": since, "error": note}


def _not_page(svc: TriggerService) -> None:
    if svc.kind == PAGE:
        raise DomainError("triggers.page", PAGE_REFUSED, status_code=422)


async def create_page_service(
    s: AsyncSession, actor: Principal, *, name: str, page_id: str
) -> TriggerService:
    """Usługa „Strona”. Niczego nie udostępnia: link włącza dopiero zapis zgody (``pages.save_publication``)."""
    await pages.get(s, page_id)
    other = await s.scalar(select(TriggerService).where(TriggerService.page_id == page_id))
    if other is not None:
        seen = access.can_view(actor, other.owner_id, other.visibility, other.id)
        raise Conflict(
            "triggers.page_taken",
            f"Ta strona ma już usługę „{other.name}”. Otwórz ją."
            if seen
            else "Ta strona ma już usługę innej osoby. Poproś ją albo administratora.",
        )
    await _check_name(s, name)
    svc = TriggerService(
        id=new_id(),
        name=name,
        kind=PAGE,
        event_name="",
        enabled=True,
        page_id=page_id,
        config={},
        owner_id=actor.user_id,
    )
    s.add(svc)
    await s.flush()
    return svc


async def describe_pages(s: AsyncSession, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Dokłada usługom „Strona” nazwę strony i stan z publikacji (jedyne źródło prawdy o linku), a usługom „Rekord
    zewnętrzny” obiekt i stan odpytywania."""
    for item in items:
        if item["kind"] != PAGE:
            continue
        state = await pages.publication_state(s, item["page_id"])
        item["enabled"] = state.pop("enabled")
        item["page"] = state
    return await records.describe(s, items)


#: co jeszcze znika razem z usługą (np. jej goście), wołane z jej id przed usunięciem, bez ``commit``
DELETE_HOOKS: list[Callable[[AsyncSession, str], Awaitable[None]]] = []


async def _forget(s: AsyncSession, service_id: str) -> None:
    for hook in DELETE_HOOKS:
        await hook(s, service_id)


async def page_service_id(s: AsyncSession, page_id: str) -> str | None:
    """Usługa „Strona” tej strony (po jej id goście mają swoją listę)."""
    found: str | None = await s.scalar(
        select(TriggerService.id).where(TriggerService.page_id == page_id)
    )
    return found


async def on_page_deleted(s: AsyncSession, page_id: str) -> None:
    """Strona znika razem ze swoją usługą (publikację i urządzenia usuwa moduł stron)."""
    for service_id in await s.scalars(
        select(TriggerService.id).where(TriggerService.page_id == page_id)
    ):
        await _forget(s, service_id)
    await s.execute(delete(TriggerService).where(TriggerService.page_id == page_id))


async def set_enabled(s: AsyncSession, service_id: str, enabled: bool) -> TriggerService:
    """Start albo stop słuchacza (lub webhooka). Konsument rusza albo staje w najbliższym cyklu pętli."""
    svc = await get(s, service_id)
    _not_page(svc)
    if svc.enabled != enabled:
        svc.enabled = enabled
        svc.listener_state = "connecting" if enabled else None
        svc.listener_since = utcnow()
        if not enabled:
            svc.last_error = None
    await s.flush()
    return svc


async def set_external(s: AsyncSession, service_id: str, external: bool) -> TriggerService:
    """Dostępność z zewnątrz przez most (aplikacja ``bridge``). Tylko rodzaje z adresem HTTP."""
    svc = await get(s, service_id)
    _not_page(svc)
    if svc.kind not in TOKEN_KINDS:
        raise DomainError(
            "triggers.kind",
            "Z zewnątrz mogą być dostępne tylko webhook, odbiornik SOAP i formularz.",
            status_code=422,
        )
    rest = {k: v for k, v in svc.config.items() if k != "external"}
    if svc.kind == "form":
        formtrigger.clean({**rest, "external": external})  # logowanie wyklucza dostęp z zewnątrz
    svc.config = {**rest, "external": True} if external else rest
    await s.flush()
    return svc


async def request_reconnect(s: AsyncSession) -> int:
    """Budzi konsumentów czekających na kolejną próbę połączenia (znacznik ``retry`` w bazie, bo konsument
    może działać na innym węźle). Stan i błąd zostają, dopóki próba się nie rozstrzygnie."""
    rows = await s.scalars(
        select(TriggerService).where(
            TriggerService.kind.in_(LISTENERS),
            TriggerService.enabled.is_(True),
            TriggerService.listener_state.in_(("connecting", "error")),
        )
    )
    count = 0
    for svc in rows:
        svc.listener_state = "retry"
        count += 1
    await s.flush()
    return count


SASL_MECHANISMS = ("PLAIN", "SCRAM-SHA-256", "SCRAM-SHA-512")
#: poświadczenia ogólne (A06) do brokerów: login i hasło, stały token albo OAuth2 (client credentials)
BROKER_CREDENTIALS = ("basic", "bearer", "oauth2_client_credentials", "oauth2_jwt")


async def _check_credential(s: AsyncSession, kind: str, config: dict[str, Any]) -> None:
    """Słuchacz przyjmuje poświadczenie z loginem i hasłem, tokenem albo OAuth2, a podpis webhooka klucz API
    albo token."""
    if signature := config.get("signature"):
        cred = await credentials.get(s, signature["credential_id"])
        if cred.kind not in inbound.SIGNATURE_CREDENTIALS:
            raise DomainError(
                "triggers.credential_kind",
                "Sekret podpisu trzymaj w poświadczeniu typu klucz API albo token.",
                status_code=422,
            )
    if kind not in LISTENERS or not config.get("credential_id"):
        return
    cred = await credentials.get(s, str(config["credential_id"]))
    if cred.kind not in BROKER_CREDENTIALS:
        raise DomainError(
            "triggers.credential_kind",
            "Wybierz poświadczenie z loginem i hasłem, tokenem albo OAuth2.",
            status_code=422,
        )


def _check_ca(ca_pem: str) -> str:
    try:
        ssl.create_default_context(cadata=ca_pem)
    except (ssl.SSLError, ValueError) as exc:
        raise DomainError(
            "triggers.kafka_security", "Certyfikat CA nie jest poprawnym PEM.", status_code=422
        ) from exc
    return ca_pem


def _clean_config(kind: str, config: dict[str, Any]) -> dict[str, Any]:
    if kind == "kafka":
        return _kafka_config(config)
    if kind == "rabbitmq":
        return _rabbit_config(config)
    if kind == "schedule":
        return _schedule_config(config)
    if kind == "form":
        return formtrigger.clean(config)
    extra = inbound.clean(config) if kind == "webhook" else {}
    if kind == "soap" and (agreed := contract.clean(config.get("contract"))):
        extra["contract"] = agreed
    if config.get("external") is True:
        extra["external"] = True
    return {"auth": clean_auth(config.get("auth")), **extra}


def _kafka_config(config: dict[str, Any]) -> dict[str, Any]:
    """Kafka: serwery, temat, grupa, TLS (z opcjonalnym CA) i opcjonalne poświadczenie. Login i hasło dają
    SASL PLAIN albo SCRAM (``sasl_mechanism``), token albo OAuth2 dają SASL OAUTHBEARER."""
    out: dict[str, Any] = {
        k: str(config.get(k, "")).strip() for k in ("bootstrap_servers", "topic", "group_id")
    }
    if not all(out.values()):
        raise DomainError(
            "triggers.kafka_config",
            "Podaj serwery, temat i grupę konsumentów.",
            status_code=422,
        )
    # dawny zapis: security_protocol z SSL oznaczał TLS
    tls = config.get("tls")
    out["tls"] = bool(tls) if tls is not None else "SSL" in str(config.get("security_protocol"))
    ca_pem = str(config.get("ca_pem") or "").strip()
    if out["tls"] and ca_pem:
        out["ca_pem"] = _check_ca(ca_pem)
    credential_id = str(config.get("credential_id") or "").strip()
    if credential_id:
        mechanism = str(config.get("sasl_mechanism") or "PLAIN").strip()
        if mechanism not in SASL_MECHANISMS:
            raise DomainError(
                "triggers.kafka_security", "Nieznany mechanizm SASL.", status_code=422
            )
        if mechanism == "PLAIN" and not out["tls"] and not local_servers(out["bootstrap_servers"]):
            raise DomainError("triggers.kafka_plaintext", PLAINTEXT_REFUSED, status_code=422)
        out.update(credential_id=credential_id, sasl_mechanism=mechanism)
    return out


def _rabbit_config(config: dict[str, Any]) -> dict[str, Any]:
    """RabbitMQ: adres ``amqp://`` albo ``amqps://`` bez loginu i hasła (te tylko w poświadczeniu), kolejka,
    opcjonalnie exchange i routing key (powiązanie kolejki) oraz prefetch (ile wiadomości naraz)."""
    url = str(config.get("url", "")).strip()
    queue = str(config.get("queue", "")).strip()
    if not url.startswith(("amqp://", "amqps://")) or not queue:
        raise DomainError(
            "triggers.rabbit_config",
            "Podaj adres (amqp:// albo amqps://) i nazwę kolejki.",
            status_code=422,
        )
    if "@" in url.split("://", 1)[1].split("/", 1)[0]:
        raise DomainError(
            "triggers.rabbit_config",
            "Usuń login i hasło z adresu. Wybierz poświadczenie.",
            status_code=422,
        )
    try:
        prefetch = int(config.get("prefetch") or 10)
    except (TypeError, ValueError):
        prefetch = 10
    out: dict[str, Any] = {
        "url": url[:500],
        "queue": queue[:255],
        "exchange": str(config.get("exchange") or "").strip()[:255],
        "routing_key": str(config.get("routing_key") or "").strip()[:255],
        "prefetch": max(1, min(prefetch, 1000)),
    }
    if config.get("credential_id"):
        out["credential_id"] = str(config["credential_id"])
    return out


def _schedule_config(config: dict[str, Any]) -> dict[str, Any]:
    """Harmonogram: wyrażenie cron (5 pól). Procesy czekają na jego zdarzenie jak na każde inne."""
    expr = " ".join(str(config.get("cron") or "").split())
    try:
        cron.parse(expr)
    except cron.CronError as exc:
        raise DomainError(
            "triggers.cron",
            f"Podaj harmonogram w formacie cron (np. 0 8 * * 1-5). {exc}",
            status_code=422,
        ) from None
    return {"cron": expr}


def _sample_from_contract(config: dict[str, Any]) -> None:
    """Odbiornik SOAP z kontraktem: przykładem (drzewo pól w procesie) są pola z kontraktu."""
    if agreed := config.get("contract"):
        config["sample"] = {"kind": "json", "json": contract.sample(agreed)}


def _event_name(event_name: str) -> str:
    if not event_name.strip():
        raise DomainError(
            "triggers.event_name", "Podaj nazwę publikowanego zdarzenia.", status_code=422
        )
    return event_name.strip()


def _form_event(name: str) -> str:
    """Formularz nie publikuje zdarzenia dla innych procesów, ale wpisy dziennika potrzebują nazwy."""
    return f"formularz: {name}"[:120]


async def _check_form_process(s: AsyncSession, kind: str, config: dict[str, Any]) -> None:
    if kind == "form" and await s.get(Process, config["process_id"]) is None:
        raise DomainError("triggers.form_process", "Wybrany proces nie istnieje.", status_code=422)


async def credential_usage(s: AsyncSession, cred_id: str) -> list[str]:
    """Port A06 ``UsageCheck``: usługi wyzwalające korzystające z poświadczenia."""
    rows = await s.scalars(select(TriggerService))
    return [
        UsageRef(f"usługa wyzwalająca „{r.name}”", f"/config/triggers/{r.id}")
        for r in rows
        if cred_id in credential_ids(r.config)
    ]


def credential_ids(config: dict[str, Any]) -> list[str]:
    """Poświadczenia wskazane w konfiguracji usługi: brokera i podpisu webhooka."""
    signature = config.get("signature")
    found = (
        config.get("credential_id"),
        signature.get("credential_id") if isinstance(signature, dict) else None,
    )
    return [str(x) for x in found if x]


#: pola konfiguracji, które mówią, dokąd idzie sekret poświadczenia brokera
DESTINATION_KEYS = ("bootstrap_servers", "url")


async def check_credentials(
    s: AsyncSession,
    actor: Principal,
    config: dict[str, Any],
    current: dict[str, Any] | None = None,
) -> None:
    """Poświadczenia konfiguracji podpina ich właściciel (``access.ensure_bindable``). Zapisane wcześniej zostają bez
    sprawdzania tylko przy niezmienionym adresie brokera."""
    same_place = current is not None and all(
        str(config.get(k) or "").strip() == str(current.get(k) or "").strip()
        for k in DESTINATION_KEYS
    )
    await access.ensure_bindable(
        s,
        actor,
        credentials.Credential,
        credential_ids(config),
        "config.credential_id",
        credential_ids(current) if current is not None and same_place else [],
    )


async def _check_name(s: AsyncSession, name: str, except_id: str | None = None) -> None:
    stmt = select(TriggerService.id).where(TriggerService.name == name)
    if except_id:
        stmt = stmt.where(TriggerService.id != except_id)
    if await s.scalar(stmt):
        raise Conflict("triggers.exists", "Usługa wyzwalająca o tej nazwie już istnieje.")


async def create(
    s: AsyncSession,
    actor: Principal,
    *,
    name: str,
    kind: str,
    event_name: str,
    config: dict[str, Any],
    enabled: bool,
) -> tuple[TriggerService, str | None]:
    """Nowa usługa. Dla webhooka zwraca też token (widoczny tylko teraz — w bazie zostaje jego skrót)."""
    if kind not in KINDS:
        raise DomainError("triggers.kind", "Nieznany rodzaj usługi wyzwalającej.", status_code=422)
    await _check_name(s, name)
    event_name = _form_event(name) if kind == "form" else _event_name(event_name)
    cfg = _clean_config(kind, config)
    await _check_credential(s, kind, cfg)
    await _check_form_process(s, kind, cfg)
    _sample_from_contract(cfg)
    token = None
    service_id = new_id()
    if kind in TOKEN_KINDS:
        token = new_token()
        cfg["token_hash"] = hash_token(token)
        cfg["token_sealed"] = _seal_token(service_id, token)
    svc = TriggerService(
        id=service_id,
        name=name,
        kind=kind,
        event_name=event_name,
        enabled=enabled,
        config=cfg,
        owner_id=actor.user_id,
    )
    s.add(svc)
    await s.flush()
    return svc, token


async def get(s: AsyncSession, service_id: str) -> TriggerService:
    svc = await s.get(TriggerService, service_id)
    if svc is None:
        raise NotFound("usługa wyzwalająca", service_id)
    return svc


async def update_service(
    s: AsyncSession,
    service_id: str,
    *,
    name: str,
    event_name: str,
    config: dict[str, Any],
    enabled: bool,
) -> TriggerService:
    svc = await get(s, service_id)
    await _check_name(s, name, svc.id)
    if svc.kind == PAGE:  # zmienia się tylko nazwa, resztę trzyma publikacja strony
        svc.name = name
        await s.flush()
        return svc
    if svc.kind == records.RECORD:  # obiekt i pole należą do obiektu, tu tylko odstęp odpytywania
        svc.name, svc.event_name = name, _event_name(event_name)
        svc.config = records.clean_config(svc.config, config)
        await set_enabled(s, svc.id, enabled)
        return svc
    event_name = _form_event(name) if svc.kind == "form" else _event_name(event_name)
    # źródło usługi z dodatku zmienia tylko dodatek
    new_cfg = dict(svc.config) if svc.kind == ADDON else _clean_config(svc.kind, config)
    await _check_credential(s, svc.kind, new_cfg)
    await _check_form_process(s, svc.kind, new_cfg)
    if svc.kind in TOKEN_KINDS:
        new_cfg["token_hash"] = svc.config.get("token_hash", "")
        if svc.config.get("token_sealed"):
            new_cfg["token_sealed"] = svc.config["token_sealed"]
    if svc.config.get("sample"):  # przykładowe żądanie zmienia się osobno (``set_sample``)
        new_cfg["sample"] = svc.config["sample"]
    _sample_from_contract(new_cfg)
    svc.name, svc.event_name, svc.config = name, event_name, new_cfg
    await set_enabled(s, svc.id, enabled)
    return svc


async def save_addon(
    s: AsyncSession,
    actor: Principal,
    addon_id: str,
    *,
    service_id: str | None,
    name: str,
    event_name: str,
    source: dict[str, Any],
    label: str,
    path: str,
    sample: dict[str, Any] | None,
) -> TriggerService:
    """Usługa, której zdarzenia daje dodatek. ``source`` rozumie tylko dodatek, ``label`` i ``path`` prowadzą
    z ekranu usług do jego strony. Zmienić można wyłącznie usługę tego samego dodatku."""
    event_name = _event_name(event_name)
    config: dict[str, Any] = {"addon": addon_id, "source": source, "label": label, "path": path}
    if cleaned := clean_sample({"kind": "json", "json": sample} if sample else None):
        config["sample"] = cleaned
    if service_id is None:
        await _check_name(s, name)
        svc = TriggerService(
            id=new_id(),
            name=name,
            kind=ADDON,
            event_name=event_name,
            enabled=True,
            config=config,
            owner_id=actor.user_id,
        )
        s.add(svc)
    else:
        svc = await get(s, service_id)
        if svc.kind != ADDON or svc.config.get("addon") != addon_id:
            raise NotFound("usługa wyzwalająca", service_id)
        await _check_name(s, name, svc.id)
        if "sample" not in config and svc.config.get("sample"):
            config["sample"] = svc.config["sample"]
        svc.name, svc.event_name, svc.config = name, event_name, config
    await s.flush()
    return svc


async def addon_services(s: AsyncSession, addon_id: str) -> list[TriggerService]:
    rows = await s.scalars(
        select(TriggerService).where(TriggerService.kind == ADDON).order_by(TriggerService.name)
    )
    return [r for r in rows if r.config.get("addon") == addon_id]


async def event_runs(s: AsyncSession, service_id: str, dedupe_key: str) -> list[str]:
    """Przebiegi uruchomione przez zdarzenie o tym kluczu (np. dodatek pokazuje je przy swoim wpisie)."""
    event = await s.scalar(
        select(TriggerEvent).where(
            TriggerEvent.service_id == service_id, TriggerEvent.dedupe_key == dedupe_key
        )
    )
    return list(event.runs.values()) if event is not None else []


SAMPLE_KINDS = ("json", "file", "files")
MAX_SAMPLE_FILES = 20


def _sample_file(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict) or not str(raw.get("name", "")).strip():
        raise DomainError("triggers.sample", "Plik przykładu musi mieć nazwę.", status_code=422)
    try:
        size = max(0, int(raw.get("size") or 0))
    except (TypeError, ValueError):
        size = 0
    return {
        "name": str(raw["name"]).strip()[:200],
        "content_type": str(raw.get("content_type") or "application/octet-stream")[:120],
        "size": size,
    }


def clean_sample(raw: Any) -> dict[str, Any] | None:
    """Przykładowe żądanie zdarzenia: treść JSON, jeden plik albo lista plików (nazwa, typ, rozmiar).
    ``None`` usuwa przykład."""
    if raw is None:
        return None
    kind = raw.get("kind") if isinstance(raw, dict) else None
    if kind not in SAMPLE_KINDS:
        raise DomainError(
            "triggers.sample", "Przykład to treść JSON, plik albo lista plików.", status_code=422
        )
    if kind == "json":
        body = raw.get("json")
        if not isinstance(body, dict | list):
            raise DomainError(
                "triggers.sample",
                "Treść przykładu musi być obiektem albo listą JSON.",
                status_code=422,
            )
        if len(json.dumps(body, ensure_ascii=False).encode()) > MAX_PAYLOAD:
            raise DomainError("triggers.too_large", "Zbyt duży przykład.", status_code=413)
        return {"kind": "json", "json": body}
    files = raw.get("files") if kind == "files" else [raw.get("file")]
    if not isinstance(files, list) or not files or len(files) > MAX_SAMPLE_FILES:
        raise DomainError(
            "triggers.sample",
            f"Dodaj od 1 do {MAX_SAMPLE_FILES} plików przykładu.",
            status_code=422,
        )
    cleaned = [_sample_file(f) for f in files]
    return (
        {"kind": "files", "files": cleaned}
        if kind == "files"
        else {"kind": "file", "file": cleaned[0]}
    )


def _file_ref(f: dict[str, Any]) -> dict[str, Any]:
    return {"$file": {"id": "", **f}}


def sample_payload(sample: dict[str, Any] | None) -> dict[str, Any] | None:
    """Ładunek zdarzenia w kształcie, jaki da prawdziwe żądanie: JSON jak jest, plik jako ``{"file": {"$file": …}}``,
    lista plików jako ``{"files": [{"$file": …}, …]}`` (tak zapisuje je webhook przyjmujący pliki)."""
    if not sample:
        return None
    if sample["kind"] == "json":
        body = sample["json"]
        return body if isinstance(body, dict) else {"value": body}
    if sample["kind"] == "file":
        return {"file": _file_ref(sample["file"])}
    return {"files": [_file_ref(f) for f in sample["files"]]}


def sample_from_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Przykład z prawdziwego ładunku (``zapamiętaj ostatnie żądanie``): pliki zostają plikami."""
    keys = set(payload)
    if keys == {"file"} and isinstance(payload["file"], dict) and "$file" in payload["file"]:
        inner = payload["file"]["$file"]
        return clean_sample({"kind": "file", "file": inner}) or {}
    if keys == {"files"} and isinstance(payload["files"], list):
        refs = [f.get("$file") for f in payload["files"] if isinstance(f, dict)]
        if refs and all(isinstance(r, dict) for r in refs):
            return clean_sample({"kind": "files", "files": refs}) or {}
    return clean_sample({"kind": "json", "json": payload}) or {}


async def set_sample(s: AsyncSession, service_id: str, sample: Any) -> TriggerService:
    svc = await get(s, service_id)
    _not_page(svc)
    cfg = {k: v for k, v in svc.config.items() if k != "sample"}
    cleaned = clean_sample(sample)
    if cleaned:
        cfg["sample"] = cleaned
    svc.config = cfg
    await s.flush()
    return svc


async def form_payload(
    s: AsyncSession, service_id: str, items: list[tuple[str, Any]]
) -> dict[str, Any]:
    """Ładunek z formularza multipart: pola tekstowe pod swoimi nazwami, pliki w magazynie plików jako
    ``file`` (jeden) albo ``files`` (kilka), w kształcie ``{"$file": {id, name, content_type, size}}``."""
    payload: dict[str, Any] = {}
    refs: list[dict[str, Any]] = []
    for key, value in items:
        if getattr(value, "filename", None) is not None and hasattr(value, "read"):
            data = await value.read(files.MAX_FILE_BYTES + 1)
            stored = await files.save(
                s,
                data,
                value.filename or "plik",
                getattr(value, "content_type", "") or "",
                created_by=f"trigger:{service_id}",
            )
            refs.append({"$file": files.ref(stored)})
            continue
        text = str(value)[:MAX_PAYLOAD_TEXT]
        if key in payload:
            current = payload[key]
            payload[key] = [*current, text] if isinstance(current, list) else [current, text]
        else:
            payload[key] = text
    if len(refs) == 1:
        payload["file"] = refs[0]
    elif refs:
        payload["files"] = refs
    return payload


async def list_services(s: AsyncSession) -> list[TriggerService]:
    return list(await s.scalars(select(TriggerService).order_by(TriggerService.name)))


@dataclass
class ServicePage:
    listed: listing.Listed[TriggerService]
    #: rodzaje występujące wśród usług zakresu (przed szukaniem i filtrami), do listy filtra. Usługi dodatków
    #: osobno dla każdego dodatku jako ``addon:<id>``
    kinds: list[str]


def _shown_kind(row: Any) -> str:
    return f"{row.kind}:{row.addon}" if row.kind == "addon" and row.addon else str(row.kind)


async def page_services(
    s: AsyncSession,
    actor: Principal,
    *,
    scope: str = "all",
    folder_id: str | None = None,
    ids: list[str] | None = None,
    kind: str = "",
    event: str = "",
    has_event: bool = False,
    in_folder: str | None = None,
    q: str = "",
    letter: str = "",
    sort: listing.SortKey = "name",
    direction: listing.SortDir | None = None,
    limit: int | None = None,
    offset: int = 0,
    only_kind: str = "",
    page_id: str = "",
) -> ServicePage:
    """Strona listy usług wyzwalających. Uprawnienia i filtry po kolumnach w SQL, czyli przed stroną."""
    stmt = select(
        TriggerService.id,
        TriggerService.name,
        TriggerService.folder_id,
        TriggerService.created_at,
        TriggerService.updated_at,
        TriggerService.kind,
        TriggerService.config["addon"].as_string().label("addon"),
    ).order_by(func.lower(TriggerService.name))
    clause = access.visible_clause(TriggerService, actor)
    if clause is not None:
        stmt = stmt.where(clause)
    if scope == "mine":
        stmt = stmt.where(TriggerService.owner_id == actor.user_id)
    elif scope == "public":
        stmt = stmt.where(TriggerService.visibility == "public")
    if folder_id == "root":
        stmt = stmt.where(TriggerService.folder_id.is_(None))
    elif folder_id:
        stmt = stmt.where(TriggerService.folder_id == folder_id)
    if ids is not None:
        stmt = stmt.where(TriggerService.id.in_(ids))
    if event:
        stmt = stmt.where(TriggerService.event_name == event)
    if has_event:
        stmt = stmt.where(TriggerService.event_name != "")
    if only_kind:
        stmt = stmt.where(TriggerService.kind == only_kind)
    if page_id:
        stmt = stmt.where(TriggerService.page_id == page_id)
    rows: list[Any] = list((await s.execute(stmt)).all())
    found = listing.arrange(
        rows,
        known_folders=(
            [f.id for f in await folders.list_for(s, actor, "triggers")] if in_folder else ()
        ),
        in_folder=in_folder,
        q=q,
        #: „addon” to usługi wszystkich dodatków, „addon:<id>” tylko jednego
        match=(lambda r: not {r.kind, _shown_kind(r)}.isdisjoint(listing.picked(kind)))
        if kind
        else None,
        letter=letter,
        sort=sort,
        direction=direction,
        limit=limit,
        offset=offset,
    )
    page = listing.Listed(
        await listing.load_in_order(s, TriggerService, [r.id for r in found.items]),
        found.total,
        found.letters,
        found.folder_counts,
        found.all_total,
    )
    return ServicePage(page, sorted({_shown_kind(r) for r in rows}))


async def delete_service(s: AsyncSession, service_id: str, actor: Principal | None = None) -> None:
    """Usługa razem z jej zapisanymi zdarzeniami. Usługę „Strona” usuwa tylko człowiek (``actor``): razem z nią
    przestają działać link i urządzenia."""
    svc = await get(s, service_id)
    if svc.kind == records.RECORD:
        raise DomainError("triggers.record", records.REFUSED, status_code=422)
    if svc.kind == PAGE:
        if actor is None:
            _not_page(svc)
        else:
            await pages.remove_publication(s, actor, str(svc.page_id))
    await s.execute(delete(TriggerEvent).where(TriggerEvent.service_id == svc.id))
    await s.execute(delete(ScheduleState).where(ScheduleState.service_id == svc.id))
    await _forget(s, svc.id)
    await s.delete(svc)
    await s.flush()


async def last_payload(s: AsyncSession, service_id: str) -> dict[str, Any] | None:
    event = await s.scalar(
        select(TriggerEvent)
        .where(
            TriggerEvent.service_id == service_id,
            TriggerEvent.status.notin_(("rejected", "verified")),
        )
        .order_by(TriggerEvent.received_at.desc(), TriggerEvent.id.desc())
        .limit(1)
    )
    return event.payload if event is not None else None


def event_to_dict(e: TriggerEvent, names: dict[str, str] | None = None) -> dict[str, Any]:
    """Wpis dziennika zdarzeń: status, powód, pochodzenie, uruchomione przebiegi i treść."""
    names = names or {}
    return {
        "id": e.id,
        "status": e.status,
        "attempts": e.attempts,
        "error": e.error,
        "source": e.dedupe_key,
        "method": e.method,
        "runs": list(e.runs.values()),
        "started": [
            {"process_id": pid, "process": names.get(pid, ""), "run_id": rid}
            for pid, rid in e.runs.items()
        ],
        "payload": e.payload,
        "received_at": e.received_at.isoformat(),
        "processed_at": e.processed_at.isoformat() if e.processed_at else None,
    }


async def list_events(
    s: AsyncSession,
    service_id: str,
    statuses: list[str] | None = None,
    limit: int = 30,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    """Dziennik zdarzeń usługi od najnowszych (z nazwami procesów przy przebiegach) i liczba wszystkich."""
    where = [TriggerEvent.service_id == service_id]
    wanted = [x for x in statuses or [] if x in EVENT_STATUSES]
    if wanted:
        where.append(TriggerEvent.status.in_(wanted))
    total = await s.scalar(select(func.count()).select_from(TriggerEvent).where(*where)) or 0
    rows = list(
        await s.scalars(
            select(TriggerEvent)
            .where(*where)
            .order_by(TriggerEvent.received_at.desc(), TriggerEvent.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    ids = {pid for e in rows for pid in e.runs}
    names: dict[str, str] = {}
    if ids:
        found = await s.execute(select(Process.id, Process.name).where(Process.id.in_(ids)))
        names = {pid: name for pid, name in found}
    items = [event_to_dict(e, names) for e in rows]
    return items, total


async def queue_replay(s: AsyncSession, service_id: str, event_ids: list[str] | None = None) -> int:
    """Zdarzenia nieudane i bez odbiorcy wracają do kolejki (``pending``, bez prób). Przetworzy je pętla wyzwalaczy
    w najbliższym cyklu. Bez ``event_ids`` wszystkie takie zdarzenia usługi (najwyżej 500)."""
    query = select(TriggerEvent).where(
        TriggerEvent.service_id == service_id, TriggerEvent.status.in_(REPLAYABLE)
    )
    if event_ids:
        query = query.where(TriggerEvent.id.in_(event_ids))
    rows = list(await s.scalars(query.order_by(TriggerEvent.received_at).limit(500)))
    for row in rows:
        row.status, row.attempts, row.error, row.processed_at = "pending", 0, None, None
    await s.flush()
    return len(rows)


async def event_stats(s: AsyncSession, service_ids: list[str]) -> dict[str, dict[str, Any]]:
    """Ostatnie 24 h każdej usługi: liczba zdarzeń wg statusu i czas ostatniego odebranego."""
    if not service_ids:
        return {}
    since = utcnow() - timedelta(hours=24)
    out: dict[str, dict[str, Any]] = {sid: {"counts": {}, "last_at": None} for sid in service_ids}
    rows = await s.execute(
        select(TriggerEvent.service_id, TriggerEvent.status, func.count())
        .where(TriggerEvent.service_id.in_(service_ids), TriggerEvent.received_at >= since)
        .group_by(TriggerEvent.service_id, TriggerEvent.status)
    )
    for sid, status, count in rows:
        out[sid]["counts"][status] = count
    last = await s.execute(
        select(
            TriggerEvent.service_id, type_coerce(func.max(TriggerEvent.received_at), UTCDateTime())
        )
        .where(TriggerEvent.service_id.in_(service_ids))
        .group_by(TriggerEvent.service_id)
    )
    for sid, at in last:
        out[sid]["last_at"] = at.isoformat() if at else None
    return out


def upcoming_runs(expr: str, tz: str, count: int = 3) -> list[str]:
    """Najbliższe terminy wyrażenia cron (ISO, UTC), np. do podglądu w formularzu. Zły cron = pusta lista."""
    out: list[str] = []
    at = utcnow()
    try:
        for _ in range(max(1, min(count, 10))):
            at = cron.next_run(expr, at, tz)
            out.append(at.isoformat())
    except cron.CronError:
        return []
    return out


async def schedule_info(
    s: AsyncSession, services: list[TriggerService], tz: str
) -> dict[str, dict[str, Any]]:
    """Dla usług „Harmonogram”: następne uruchomienie (``next_at``), poprzedni termin (``prev_at``, do paska
    postępu odliczania), ostatnie uruchomienie (``last_at``) Wyłączona usługa nie ma terminu."""
    wanted = [v for v in services if v.kind == "schedule"]
    if not wanted:
        return {}
    states = {
        st.service_id: st
        for st in await s.scalars(
            select(ScheduleState).where(ScheduleState.service_id.in_([v.id for v in wanted]))
        )
    }
    now = utcnow()
    out: dict[str, dict[str, Any]] = {}
    for v in wanted:
        expr = str(v.config.get("cron") or "")
        state = states.get(v.id)
        last_at = state.last_at if state else None
        next_at = prev_at = None
        if v.enabled:
            try:
                fresh = state is None or state.schedule != expr
                due = cron.next_run(expr, now, tz) if fresh else state.next_at  # type: ignore[union-attr]
                # poprzedni termin: ostatnie uruchomienie albo termin o jeden okres wcześniej
                period = cron.next_run(expr, due, tz) - due
                prev_at = last_at if last_at and last_at < due else due - period
                next_at = due
            except cron.CronError:
                pass
        out[v.id] = {
            "next_at": next_at.isoformat() if next_at else None,
            "prev_at": prev_at.isoformat() if prev_at else None,
            "last_at": last_at.isoformat() if last_at else None,
        }
    return out


async def sample_for_event(
    s: AsyncSession, event_name: str, actor: Principal | None = None
) -> dict[str, Any] | None:
    """Ładunek z przykładu pierwszej usługi publikującej zdarzenie (do drzewa pól startu procesu). Bez przykładu
    ostatnia przyjęta wiadomość tego zdarzenia (np. temat Kafki, któremu nikt nie wkleił przykładu)."""
    rows = list(
        await s.scalars(
            select(TriggerService)
            .where(TriggerService.event_name == event_name)
            .order_by(TriggerService.created_at)
        )
    )
    if actor is not None:
        rows = [r for r in rows if access.can_view(actor, r.owner_id, r.visibility, r.id)]
    for svc in rows:
        payload = sample_payload(svc.config.get("sample"))
        if payload is not None:
            # webhook rozbijający paczkę daje procesowi pojedynczy element, nie całe żądanie
            items = inbound.split_items(payload, svc.config.get("split", ""))
            return items[0] if items else payload
    if not rows:
        return None
    last = await s.scalar(
        select(TriggerEvent)
        .where(
            TriggerEvent.service_id.in_([r.id for r in rows]),
            TriggerEvent.status.notin_(("rejected", "verified")),
        )
        .order_by(TriggerEvent.received_at.desc(), TriggerEvent.id.desc())
        .limit(1)
    )
    return dict(last.payload) if last is not None else None


async def rotate_token(s: AsyncSession, service_id: str) -> str:
    svc = await get(s, service_id)
    if svc.kind not in TOKEN_KINDS:
        raise DomainError(
            "triggers.kind", "Token ma tylko webhook i odbiornik SOAP.", status_code=422
        )
    token = new_token()
    svc.config = {
        **svc.config,
        "token_hash": hash_token(token),
        "token_sealed": _seal_token(svc.id, token),
    }
    await s.flush()
    return token


async def listening_processes(s: AsyncSession, svc: TriggerService) -> list[dict[str, Any]]:
    """Procesy z bloczkiem startowym „Zdarzenie” o nazwie zdarzenia usługi (w wersji opublikowanej albo w szkicu).
    ``inactive`` mówi, dlaczego usługa procesu nie uruchomi: ``unpublished`` (brak opublikowanej wersji),
    ``draft`` (start ustawiony tylko w szkicu) albo ``None``."""
    if svc.kind == PAGE:
        return []
    if svc.kind == "form":
        process = await s.get(Process, str(svc.config.get("process_id") or ""))
        if process is None:
            return []
        inactive = "unpublished" if process.published_version is None else None
        return [{"id": process.id, "name": process.name, "inactive": inactive}]

    def waits(spec: dict[str, Any]) -> bool:
        trigger = spec.get("trigger") or {}
        return trigger.get("kind") == "event" and trigger.get("event") == svc.event_name

    live = {p.id for p, spec in await published_specs(s) if waits(spec)}
    found: list[dict[str, Any]] = []
    for p in await s.scalars(select(Process).order_by(Process.name)):
        if svc.visibility != "public" and p.owner_id != svc.owner_id:
            continue
        if p.id in live:
            inactive = None
        elif waits(p.spec or {}):
            inactive = "unpublished" if p.published_version is None else "draft"
        else:
            continue
        found.append({"id": p.id, "name": p.name, "inactive": inactive})
    return found


async def find_by_token(
    s: AsyncSession, token: str, kind: str = "webhook"
) -> TriggerService | None:
    """Usługa po skrócie tokenu wprost w SQL (bez wczytywania wszystkich usług). Skrót losowego tokenu niczego nie
    zdradza przy porównaniu w bazie, a ostateczne porównanie i tak jest w stałym czasie."""
    wanted = hash_token(token)
    rows = await s.scalars(
        select(TriggerService).where(
            TriggerService.kind == kind,
            TriggerService.enabled.is_(True),
            TriggerService.config["token_hash"].as_string() == wanted,
        )
    )
    return next(
        (r for r in rows if hmac.compare_digest(str(r.config.get("token_hash", "")), wanted)), None
    )


async def ingest(
    s: AsyncSession,
    svc: TriggerService,
    payload: dict[str, Any],
    dedupe_key: str | None,
    method: str | None = None,
) -> tuple[TriggerEvent, bool]:
    """Zapisuje zdarzenie. ``(zdarzenie, nowe)``: ta sama para (usługa, klucz) zwraca poprzedni zapis."""
    if dedupe_key:
        existing = await s.scalar(
            select(TriggerEvent).where(
                TriggerEvent.service_id == svc.id, TriggerEvent.dedupe_key == dedupe_key
            )
        )
        if existing is not None:
            return existing, False
    event = TriggerEvent(
        service_id=svc.id,
        event_name=svc.event_name,
        dedupe_key=dedupe_key,
        payload=payload,
        method=method,
    )
    s.add(event)
    try:
        await s.commit()
    except IntegrityError:  # wyścig dwóch dostaw tego samego zdarzenia
        await s.rollback()
        again = await s.scalar(
            select(TriggerEvent).where(
                TriggerEvent.service_id == svc.id, TriggerEvent.dedupe_key == dedupe_key
            )
        )
        if again is None:
            raise
        return again, False
    return event, True


_MISSING = object()
#: pola tekstowe: liczba albo wartość logiczna ze zdarzenia (np. ``"id": 5``) staje się tekstem
_TEXT_TYPES = ("text", "textarea")


def _fit(value: Any, kind: str) -> Any:
    """Wartość ze zdarzenia dopasowana do pola: prosta do zwykłego pola, lista obiektów do tabeli,
    ``_MISSING`` gdy nie pasuje."""
    if kind == "table":
        ok = isinstance(value, list) and all(isinstance(x, dict) for x in value)
        return value if ok else _MISSING
    if kind == "record" and isinstance(value, dict):
        return value  # pola nowego rekordu obiektu
    if not isinstance(value, str | int | float | bool):
        return _MISSING
    if kind in _TEXT_TYPES and not isinstance(value, str):
        return str(value).lower() if isinstance(value, bool) else str(value)
    return value


def _flat(value: Any, prefix: str = "") -> dict[str, Any]:
    """Wiersz zdarzenia spłaszczony do ścieżek ``a.b`` (same wartości proste)."""
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            out.update(_flat(v, f"{prefix}.{k}" if prefix else str(k)))
        return out
    if isinstance(value, str | int | float | bool):
        return {prefix: value}
    return {}


def _norm(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


def _cell_value(row: dict[str, Any], flat: dict[str, Any], column: Any, explicit: str) -> Any:
    """Wartość kolumny z wiersza zdarzenia: ścieżka wskazana wprost, potem klucz albo etykieta kolumny
    (na dowolnym poziomie zagnieżdżenia, bez względu na wielkość liter)."""
    if explicit:
        return _dig(row, explicit)
    wanted = {_norm(column.key), _norm(column.label)} - {""}
    for path, value in flat.items():
        if _norm(path) in wanted:
            return value
    for path, value in flat.items():
        if _norm(path.rsplit(".", 1)[-1]) in wanted:
            return value
    return None


def _map_rows(
    rows: list[dict[str, Any]], field: Any, explicit: dict[str, str]
) -> list[dict[str, Any]]:
    """Wiersze zdarzenia przełożone na kolumny tabeli parametru. Wiersz bez żadnej dopasowanej wartości
    odpada, żeby tabela nie została po cichu pusta (wtedy walidacja startu zgłosi brak danych)."""
    columns = list(field.columns)
    if not columns:
        return rows
    mapped: list[dict[str, Any]] = []
    for row in rows:
        flat = _flat(row)
        cells = {
            c.key: v
            for c in columns
            if (v := _cell_value(row, flat, c, explicit.get(c.key, ""))) is not None
        }
        if cells:
            mapped.append(cells)
    return mapped


def _scalar_inputs(spec: ProcessSpec, payload: dict[str, Any]) -> dict[str, Any]:
    """Pola zdarzenia o kluczach zgodnych z parametrami wejściowymi procesu (wartości proste, a do tabeli lista
    obiektów)."""
    fields = {f.key: f for f in spec.inputs.all_fields()}
    fitted = {k: _fit(v, fields[k].type) for k, v in payload.items() if k in fields}
    out = {k: v for k, v in fitted.items() if v is not _MISSING}
    for k, v in list(out.items()):
        if fields[k].type == "table":
            out[k] = _map_rows(v, fields[k], {})
    return {k: v for k, v in out.items() if not (fields[k].type == "table" and not v)}


def _dig(payload: Any, path: str) -> Any:
    """Wartość pola zagnieżdżonego zdarzenia po ścieżce ``a.b.0.c`` (brak = ``None``)."""
    cur = payload
    for part in path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return None
    return cur


def event_params(spec: ProcessSpec, payload: dict[str, Any]) -> dict[str, Any]:
    """Parametry startu ze zdarzenia: stałe z bloczka startowego, pola wskazane odwołaniem ``{"event": "a.b"}``
    (nieistniejące pole = pominięte, walidacja startu zgłosi brak wymaganego), a na końcu pola o zgodnych kluczach."""
    out: dict[str, Any] = {}
    fields = {f.key: f for f in spec.inputs.all_fields()}
    for key, value in spec.trigger.params.items():
        if isinstance(value, dict) and "event" in value:
            path = str(value["event"]).strip()
            kind = fields[key].type if key in fields else ""
            found = _fit(_dig(payload, path), kind) if path else _MISSING
            if found is not _MISSING and kind == "table":
                cols = value.get("columns")
                explicit = (
                    {str(k): str(v).strip() for k, v in cols.items()}
                    if isinstance(cols, dict)
                    else {}
                )
                found = _map_rows(cast("list[dict[str, Any]]", found), fields[key], explicit)
                if not found:
                    continue
            if found is not _MISSING:
                out[key] = found
        else:
            out[key] = value
    return {**out, **_scalar_inputs(spec, payload)}


def _form_params(
    spec: ProcessSpec, payload: dict[str, Any], config: dict[str, Any]
) -> dict[str, Any]:
    """Parametry startu z odpowiedzi na formularz: mapowanie pól na parametry procesu, wartości dopasowane do rodzaju
    parametru (np. liczba jako tekst)."""
    kinds = {f.key: f.type for f in spec.inputs.all_fields()}
    mapped = formtrigger.start_params(spec, payload, dict(config.get("mapping") or {}))
    fitted = {k: _fit(v, kinds.get(k, "")) for k, v in mapped.items()}
    return {k: v for k, v in fitted.items() if v is not _MISSING}


def _event_text(name: str, payload: dict[str, Any]) -> str:
    body = json.dumps(payload, ensure_ascii=False, indent=2)
    if len(body) > MAX_PAYLOAD_TEXT:
        body = body[:MAX_PAYLOAD_TEXT] + "\n…"
    return f"Zdarzenie „{name}”:\n\n{body}"


def _owner(user_id: str) -> Principal:
    return Principal(
        user_id=user_id, username="", display_name="", permissions=frozenset({"process.run"})
    )


def _backoff(attempts: int) -> timedelta:
    if attempts == 0:
        return timedelta(0)  # świeże zdarzenie (np. po restarcie) — od razu
    return timedelta(seconds=min(5 * 2**attempts, 300))


ConsumerFactory = Callable[[dict[str, Any]], Any]


AddonStream = Callable[[str, dict[str, Any]], AsyncGenerator[dict[str, Any] | None, None]]


class Triggers:
    """Silnik wyzwalaczy: przetwarzanie zdarzeń, harmonogram i konsumenci Kafki (jeden węzeł „primary”)."""

    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        engine: Engine,
        timezone: str = "Europe/Warsaw",
        consumer_factory: ConsumerFactory | None = None,
        http: HttpFactory | None = None,
        credential_store: CredentialStore | None = None,
        rabbit_factory: Callable[[dict[str, Any]], Any] | None = None,
    ) -> None:
        self.credential_store = credential_store
        self.http = http or HttpFactory()
        self.tokens = TokenCache()
        self.verifier = JwtVerifier(http)
        self.sessionmaker = sessionmaker
        self.engine = engine
        self.timezone = timezone
        self.consumer_factory = consumer_factory or _aiokafka_consumer
        self.rabbit_factory: Callable[[dict[str, Any]], Any] = rabbit_factory or _aio_pika_consumer
        self._consumers: dict[str, tuple[str, asyncio.Task[None]]] = {}
        #: zdarzenia z dodatku: ``(id dodatku, źródło)`` → strumień (podłącza moduł ``addons`` na węźle „primary”)
        self.addon_stream: AddonStream | None = None
        #: wersja zainstalowanego dodatku: jego aktualizacja uruchamia słuchaczy od nowa
        self.addon_version: Callable[[str], str] = lambda _addon_id: ""
        self.addon_enabled: Callable[[str], bool] = lambda _addon_id: True
        self._background: set[asyncio.Task[None]] = set()
        #: blokada na zdarzenie: przetwarzanie w tle i ``retry_pending`` nie uruchamiają procesu dwa razy
        self._locks: weakref.WeakValueDictionary[str, asyncio.Lock] = weakref.WeakValueDictionary()
        #: pierwszy odstęp ponownego łączenia z Kafką i RabbitMQ (s), potem podwajany do 60 s
        self.retry_delay = 2.0
        #: asystent napraw: ``await hook(event_id=…, process_id=…, process_name=…, owner_id=…, payload=…, text=…,
        #: values=…, source=…, error=…)``; ``True`` = sprawa przejęła zdarzenie (czeka na decyzję człowieka)
        self.start_failure_hooks: list[Callable[..., Awaitable[bool]]] = []

    # ------------------------------------------------------------------ zdarzenia

    def dispatch_soon(self, event_id: str) -> None:
        task = asyncio.create_task(self.dispatch(event_id))
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def wait(self) -> None:
        """Testy: poczekaj na przetworzenie zdarzeń w tle."""
        while self._background:
            await asyncio.gather(*list(self._background), return_exceptions=True)

    async def receive(
        self,
        svc_id: str,
        payload: dict[str, Any],
        dedupe_key: str | None,
        method: str | None = None,
    ) -> tuple[str, bool]:
        """Przyjmuje zdarzenie ze źródła: zapis (idempotentny) i uruchomienie przetwarzania."""
        async with self.sessionmaker() as s:
            svc = await get(s, svc_id)
            event, fresh = await ingest(s, svc, payload, dedupe_key, method)
            event_id = event.id
        if fresh:
            self.dispatch_soon(event_id)
        return event_id, fresh

    async def deliver(
        self,
        svc_id: str,
        config: dict[str, Any],
        payload: dict[str, Any],
        header_key: str | None,
        method: str | None = None,
    ) -> dict[str, Any]:
        """Żądanie webhooka (albo testowe) jako zdarzenia: jedno, a przy włączonym rozbiciu po jednym na element
        listy. Klucz duplikatu bierze się z pola ładunku, w drugiej kolejności z nagłówka."""
        split = str(config.get("split") or "")
        items = inbound.split_items(payload, split)
        if len(items) > inbound.MAX_ITEMS:
            raise DomainError(
                "triggers.too_large", "Zbyt wiele elementów w paczce.", status_code=413
            )
        if not items:
            # nadawca dostaje potwierdzenie, żeby nie ponawiał bez końca, a ślad zostaje w dzienniku
            await self.record_rejected(svc_id, f"Brak elementów w polu „{split}”.", payload, method)
            return {"event_id": None, "duplicate": False, "events": 0}
        results = []
        for n, item in enumerate(items):
            key = inbound.field_key(item, config["dedupe"]) if config.get("dedupe") else None
            if key is None and header_key:
                key = f"{header_key}:{n}" if split else header_key
            results.append(await self.receive(svc_id, item, key and key[:200], method))
        out: dict[str, Any] = {
            "event_id": results[0][0],
            "duplicate": not any(fresh for _, fresh in results),
        }
        if split:
            out["events"] = len(results)
        return out

    async def dispatch(self, event_id: str) -> None:
        """Jedno przetwarzanie zdarzenia naraz: kolejne wywołanie czeka i widzi już nowy status."""
        lock = self._locks.setdefault(event_id, asyncio.Lock())
        async with lock, cluster_lock(self.sessionmaker, f"trigger-event:{event_id}"):
            await self._dispatch(event_id)

    async def _dispatch(self, event_id: str) -> None:
        """Uruchamia procesy nasłuchujące tego zdarzenia; błąd jednego nie blokuje pozostałych, a ponowienie
        pomija te, które już wystartowały."""
        async with self.sessionmaker() as s:
            event = await s.get(TriggerEvent, event_id)
            if event is None or event.status != "pending":
                return
            svc = await s.get(TriggerService, event.service_id)
            if svc is None:
                return
            owner, name, payload = svc.owner_id, event.event_name, dict(event.payload)
            done = dict(event.runs)
            scheduled = svc.kind == "schedule"
            private = svc.visibility != "public"
            svc_name, expr = svc.name, str(svc.config.get("cron") or "")
            form_cfg = dict(svc.config) if svc.kind == "form" else None
            listeners = [
                (p.id, p.name, ProcessSpec.model_validate(spec))
                for p, spec in await published_specs(s)
                if (
                    p.id == form_cfg.get("process_id")
                    if form_cfg is not None
                    else (not private or p.owner_id == owner)
                    and (spec.get("trigger") or {}).get("kind") == "event"
                    and (spec.get("trigger") or {}).get("event") == name
                )
            ]
        if not listeners and not done:
            # brak odbiorcy to też ślad: zdarzenie zostaje w dzienniku z powodem i da się je przetworzyć ponownie
            async with self.sessionmaker() as s:
                row = await s.get(TriggerEvent, event_id)
                if row is not None:
                    row.attempts += 1
                    row.status, row.processed_at = "unmatched", utcnow()
                    row.error = (
                        "Proces tego formularza nie jest opublikowany."
                        if form_cfg is not None
                        else f"Żaden opublikowany proces nie czeka na zdarzenie „{name}”."
                    )
                    await s.commit()
            return
        errors: list[str] = []
        waiting: list[str] = []  # procesy, których start przejął asystent napraw
        #: błąd przejściowy (np. baza, sieć) jest ponawiany, błąd danych albo procesu kończy próby od razu
        transient = False
        for pid, pname, spec in listeners:
            if pid in done:
                continue
            values = (
                _form_params(spec, payload, form_cfg)
                if form_cfg is not None
                else event_params(spec, payload)
            )
            source: dict[str, Any]
            if form_cfg is not None:
                text = f"Formularz „{svc_name}”:\n{forms.summarize(Form.model_validate(form_cfg['form']), payload)}"
                guest = payload.get(formtrigger.GUEST_KEY)
                if isinstance(guest, dict):
                    # kto pisze, wiemy z kodu, ale nazwa bywa z pola rekordu: stoi pod ostrzeżeniem, jak dane
                    who = " ".join(filter(None, [guest.get("name"), f"<{guest.get('email')}>"]))
                    text = f"Gość zalogowany kodem (dane): {who}\n\n{text}"
                if form_cfg.get("login_required") is not True:
                    text = f"{conversation.UNTRUSTED}\n\n{text}"
                chat = conversation.transcript(conversation.history_of(payload))
                if chat:
                    text = f"{chat}\n\nNowe pytanie. {text}"
                values = conversation.inject(
                    values, payload, form_cfg, {f.key: f.type for f in spec.inputs.all_fields()}
                )
                source = {"kind": "web_form", "label": svc_name, "payload": payload}
                if form_cfg.get("login_required") is True:  # wypełnił go zalogowany pracownik
                    source["origin"] = CLEAN.to_dict()
            elif scheduled:
                text = f"Uruchomienie z harmonogramu „{svc_name}” ({expr})."
                source = {"kind": "schedule", "label": svc_name, "payload": payload}
            else:
                text = _event_text(name, payload)
                source = {"kind": "event", "label": name, "payload": payload}
            try:
                async with self.sessionmaker() as s:
                    run = await self.engine.start(s, _owner(owner), pid, text, "", values, source)
                    done[pid] = run.id
            except Exception as exc:
                if isinstance(exc, DomainError) and await self._repair_hook(
                    event_id,
                    pid,
                    pname,
                    owner,
                    payload,
                    text,
                    values,
                    source,
                    exc,
                ):
                    waiting.append(pname)
                    continue
                message = exc.message if isinstance(exc, DomainError) else str(exc)
                if isinstance(exc, DomainError):
                    details = [i.message for i in exc.issues if i.message != message][:3]
                    if details:
                        message = f"{message} ({'; '.join(details)})"
                transient = transient or not (
                    isinstance(exc, DomainError) and exc.status_code < 500
                )
                errors.append(f"{pname}: {message}")
                log.warning("Zdarzenie %s: proces %s nie wystartował: %s", event_id, pname, message)
            async with (
                self.sessionmaker() as s
            ):  # zapamiętaj od razu — restart nie uruchomi go drugi raz
                row = await s.get(TriggerEvent, event_id)
                if row is not None:
                    row.runs = dict(done)
                    await s.commit()
        async with self.sessionmaker() as s:
            row = await s.get(TriggerEvent, event_id)
            if row is None:
                return
            row.attempts += 1
            if errors:
                row.error = "; ".join(errors)[:2000]
                row.status = "pending" if transient and row.attempts < MAX_ATTEMPTS else "failed"
                if row.status == "failed":
                    row.processed_at = utcnow()
            elif waiting:
                row.error = f"Czeka na decyzję w zadaniu naprawy: {', '.join(waiting)}."
                row.status, row.processed_at = "repair", None
            else:
                row.error, row.status, row.processed_at = None, "done", utcnow()
            await s.commit()

    async def _repair_hook(
        self,
        event_id: str,
        pid: str,
        pname: str,
        owner: str,
        payload: dict[str, Any],
        text: str,
        values: dict[str, Any],
        source: dict[str, Any],
        error: DomainError,
    ) -> bool:
        """Błąd danych albo procesu przy starcie trafia do asystenta napraw (jeśli jest i go przejmie)."""
        if error.status_code >= 500 or not self.start_failure_hooks:
            return False
        for hook in self.start_failure_hooks:
            try:
                if await hook(
                    event_id=event_id,
                    process_id=pid,
                    process_name=pname,
                    owner_id=owner,
                    payload=payload,
                    text=text,
                    values=values,
                    source=source,
                    error=error,
                ):
                    return True
            except Exception:
                log.exception("Asystent napraw zawiódł dla zdarzenia %s", event_id)
        return False

    async def repair_done(
        self,
        event_id: str,
        process_id: str,
        run_id: str | None,
        reason: str = "",
        failed: bool = False,
    ) -> None:
        """Rozstrzygnięcie sprawy naprawy: przebieg wystartował (``run_id``) albo człowiek odrzucił zdarzenie."""
        async with self.sessionmaker() as s:
            row = await s.get(TriggerEvent, event_id)
            if row is None:
                return
            if run_id:
                row.runs = {**row.runs, process_id: run_id}
            if row.status != "repair":
                await s.commit()
                return
            row.status, row.processed_at = (
                "done" if run_id else ("failed" if failed else "rejected"),
                utcnow(),
            )
            row.error = None if run_id else (reason or "Odrzucone po błędzie.")[:2000]
            await s.commit()

    async def replay(self, event_id: str) -> None:
        """Ponowne przetworzenie zdarzenia nieudanego albo bez odbiorcy (np. po poprawieniu procesu). Procesy, które
        już wystartowały z tego zdarzenia, nie startują drugi raz."""
        async with self.sessionmaker() as s:
            row = await s.get(TriggerEvent, event_id)
            if row is None:
                raise NotFound("zdarzenie", event_id)
            if row.status not in REPLAYABLE:
                raise Conflict(
                    "triggers.not_replayable",
                    "Przetworzyć ponownie można zdarzenie nieudane albo bez odbiorcy.",
                )
            row.status, row.attempts, row.error, row.processed_at = "pending", 0, None, None
            await s.commit()
        await self.dispatch(event_id)

    async def record_rejected(
        self,
        svc_id: str,
        reason: str,
        payload: dict[str, Any] | None = None,
        method: str | None = None,
    ) -> None:
        """Wiadomość, której nie dało się przyjąć (zły format, za duża, bez autoryzacji, ponad limit), zostaje
        w dzienniku zdarzeń z powodem. Proces z niej nie startuje."""
        async with self.sessionmaker() as s:
            svc = await s.get(TriggerService, svc_id)
            if svc is None:
                return
            s.add(
                TriggerEvent(
                    service_id=svc.id,
                    event_name=svc.event_name,
                    payload=payload or {},
                    method=method,
                    status="rejected",
                    error=reason[:2000],
                    processed_at=utcnow(),
                )
            )
            await s.commit()

    async def record_verified(
        self, svc_id: str, params: dict[str, Any], method: str = "GET"
    ) -> None:
        """Udane potwierdzenie adresu (GET od dostawcy) zostaje w dzienniku jako zdarzenie „potwierdzone”.
        Proces z niego nie startuje, a jego treść nie służy za próbkę danych."""
        async with self.sessionmaker() as s:
            svc = await s.get(TriggerService, svc_id)
            if svc is None:
                return
            s.add(
                TriggerEvent(
                    service_id=svc.id,
                    event_name=svc.event_name,
                    payload=params,
                    method=method,
                    status="verified",
                    processed_at=utcnow(),
                )
            )
            await s.commit()

    async def retry_pending(self) -> int:
        """Po restarcie i po błędach: przetwarza zdarzenia czekające (z odstępem rosnącym z liczbą prób)."""
        now = utcnow()
        async with self.sessionmaker() as s:
            rows = list(
                await s.scalars(select(TriggerEvent).where(TriggerEvent.status == "pending"))
            )
            due = [e.id for e in rows if e.received_at + _backoff(e.attempts) <= now]
        for event_id in due:
            await self.dispatch(event_id)
        return len(due)

    # ------------------------------------------------------------------ harmonogram

    async def schedule_tick(self) -> int:
        """Usługi „Harmonogram”, którym minął termin, uruchamiają swój proces. Zaległe uruchomienia (np. serwer stał)
        wykonują się raz, następny termin liczy się od teraz. Termin przejmuje się atomowo, więc drugi węzeł go nie
        powtórzy. Każde uruchomienie to wpis w dzienniku zdarzeń usługi (parametry, przebieg albo błąd)."""
        now = utcnow()
        fired = 0
        async with self.sessionmaker() as s:
            plans = [
                (v.id, str(v.config.get("cron") or ""))
                for v in await s.scalars(
                    select(TriggerService).where(
                        TriggerService.kind == "schedule", TriggerService.enabled.is_(True)
                    )
                )
            ]
        for sid, expr in plans:
            try:
                upcoming = cron.next_run(expr, now, self.timezone)
            except cron.CronError:
                continue
            async with self.sessionmaker() as s:
                state = await s.get(ScheduleState, sid)
                if state is None or state.schedule != expr:
                    if state is None:
                        s.add(ScheduleState(service_id=sid, schedule=expr, next_at=upcoming))
                    else:
                        state.schedule, state.next_at = expr, upcoming
                    try:
                        await s.commit()
                    except IntegrityError:
                        await s.rollback()  # drugi węzeł założył stan pierwszy
                    continue
                if state.next_at > now:
                    continue
                slot = state.next_at
                claimed = await s.execute(
                    update(ScheduleState)
                    .where(ScheduleState.service_id == sid, ScheduleState.next_at == slot)
                    .values(next_at=upcoming, last_at=now)
                )
                await s.commit()
                if getattr(claimed, "rowcount", 0) != 1:
                    continue  # termin przejął inny węzeł
            event_id = await self._fire(sid, f"schedule:{slot.isoformat()}")
            if event_id:
                await self.dispatch(event_id)
                fired += 1
        return fired

    async def _fire(self, service_id: str, dedupe_key: str) -> str | None:
        """Zdarzenie harmonogramu w dzienniku: ładunek to nazwa usługi i czas uruchomienia."""
        async with self.sessionmaker() as s:
            svc = await s.get(TriggerService, service_id)
            if svc is None or svc.kind != "schedule":
                return None
            payload = {
                "harmonogram": svc.name,
                "uruchomiono": utcnow().isoformat(timespec="seconds"),
            }
            event, fresh = await ingest(s, svc, payload, dedupe_key, "SCHEDULE")
            return event.id if fresh else None

    async def run_now(self, service_id: str) -> str:
        """„Uruchom teraz”: uruchomienie poza harmonogramem (termin następnego się nie zmienia), też w dzienniku."""
        async with self.sessionmaker() as s:
            svc = await get(s, service_id)
            if svc.kind != "schedule":
                raise DomainError(
                    "triggers.kind", "Uruchomić teraz można tylko harmonogram.", status_code=422
                )
        event_id = await self._fire(service_id, f"now:{new_id()}")
        if event_id is None:
            raise NotFound("usługa wyzwalająca", service_id)
        await self.dispatch(event_id)
        return event_id

    # ------------------------------------------------------------------ Kafka

    async def reconcile_consumers(self) -> None:
        """Konsument na każdą włączoną usługę Kafka i RabbitMQ. Zmiana konfiguracji albo poświadczenia restartuje go,
        wyłączenie zatrzymuje. Sekret otwiera się (z audytem użycia) dopiero przy uruchomieniu konsumenta, a co cykl
        sprawdzana jest tylko wersja poświadczenia."""
        async with self.sessionmaker() as s:
            services = list(
                await s.scalars(
                    select(TriggerService).where(
                        TriggerService.kind.in_(LISTENERS), TriggerService.enabled.is_(True)
                    )
                )
            )
        wanted: dict[str, tuple[str, dict[str, Any]]] = {}
        for v in services:
            cfg = {**v.config, "kind": v.kind}
            if v.kind == ADDON and not self.addon_enabled(str(cfg["addon"])):
                await self._set_state(v.id, "error", "Dodatek jest wyłączony.")
                continue  # bez nasłuchu do czasu włączenia
            if v.kind == ADDON:  # zmiana opisu albo przykładu nie zrywa nasłuchu
                cfg = {k: cfg[k] for k in ("kind", "addon", "source")}
            try:
                version = await self._credential_version(cfg)
            except Exception as exc:
                await self._credential_failed(v.id, exc)
                continue
            # podpis obejmuje wersję poświadczenia i skrót hasła z dawnego zapisu, więc ich zmiana restartuje konsumenta
            sig = json.dumps(
                {
                    "credential_version": version,
                    "addon_version": self.addon_version(str(cfg["addon"]))
                    if v.kind == ADDON
                    else "",
                    **{k: (hash_token(x) if k in SECRET_KEYS else x) for k, x in cfg.items()},
                },
                sort_keys=True,
            )
            wanted[v.id] = (sig, cfg)
        for sid in list(self._consumers):
            sig, task = self._consumers[sid]
            if sid not in wanted or wanted[sid][0] != sig or task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                del self._consumers[sid]
        for sid, (sig, cfg) in wanted.items():
            if sid not in self._consumers:
                try:
                    cfg = await self._with_credentials(cfg)
                except Exception as exc:
                    await self._credential_failed(sid, exc)
                    continue
                work = {"rabbitmq": self._consume_rabbit, ADDON: self._consume_addon}.get(
                    str(cfg.get("kind")), self._consume
                )
                self._consumers[sid] = (sig, asyncio.create_task(work(sid, cfg)))

    async def _credential_failed(self, svc_id: str, exc: Exception) -> None:
        message = exc.message if isinstance(exc, DomainError) else str(exc)
        await self._set_state(svc_id, "error", f"Poświadczenie: {message}"[:500])

    async def _credential_version(self, cfg: dict[str, Any]) -> str:
        """Wersja poświadczenia usługi bez otwierania sekretu. Zły rodzaj, brak albo pusty sekret zgłasza błąd."""
        if not cfg.get("credential_id") or self.credential_store is None:
            return ""
        kind, version = await self.credential_store.version(str(cfg["credential_id"]))
        _check_broker_kind(kind)
        return version

    async def _with_credentials(self, cfg: dict[str, Any]) -> dict[str, Any]:
        """Dokłada dane z poświadczenia (tylko w pamięci konsumenta, nigdy do bazy). Login i hasło wprost,
        token albo OAuth2 jako ``_token`` (funkcja zwracająca ważny token) i ``auth`` = ``token``."""
        if not cfg.get("credential_id") or self.credential_store is None:
            return cfg
        cred = await self.credential_store.resolve(str(cfg["credential_id"]))
        if cred.kind == "basic":
            return {
                **cfg,
                "auth": "login",
                "sasl_plain_username": cred.secret.get("username", ""),
                "sasl_plain_password": cred.secret.get("password", ""),
            }
        _check_broker_kind(cred.kind)

        async def token() -> str:
            if cred.kind == "bearer":
                return cred.secret.get("token", "")
            async with self.http.client(timeout=15) as client:
                return await self.tokens.token(cred, client)

        return {**cfg, "auth": "token", "_token": token}

    async def check_rabbit(self, config: dict[str, Any]) -> None:
        """Test połączenia z formularza: łączy się i sprawdza kolejkę (bez pobierania wiadomości)."""
        cfg = await self._with_credentials(_rabbit_config(config))
        await check_targets(self.http.policy, "rabbitmq", cfg)
        try:
            await asyncio.wait_for(self.rabbit_factory(cfg).check(), timeout=10)
        except TimeoutError:
            raise DomainError(
                "triggers.rabbit_unreachable",
                "Kolejka nie odpowiada w 10 s. Sprawdź adres i dostęp z serwera XBPM.",
                status_code=422,
            ) from None
        except DomainError:
            raise
        except Exception as exc:
            raise DomainError(
                "triggers.rabbit_unreachable",
                f"Nie udało się połączyć z kolejką: {str(exc)[:300] or exc.__class__.__name__}",
                status_code=422,
            ) from None

    async def _consume_rabbit(self, svc_id: str, cfg: dict[str, Any]) -> None:
        """Konsument kolejki: zdarzenie zapisane = potwierdzenie (ack). Wiadomość, która nie jest JSON,
        jest odrzucana bez ponowienia (``reject``) z wpisem w audycie. Zerwane połączenie: ponowienie z odstępem."""
        delay, failures = self.retry_delay, 0
        while True:
            consumer = self.rabbit_factory(cfg)
            try:
                if failures < FAIL_LIMIT:
                    await self._set_state(svc_id, "connecting", None)
                await check_targets(self.http.policy, "rabbitmq", cfg)
                await consumer.start()
                await self._set_state(svc_id, "connected", None)
                delay, failures = self.retry_delay, 0
                async for msg in consumer:
                    payload = _parse_rabbit(msg.body)
                    if payload is None:
                        await msg.reject()
                        await self._audit_rejected(svc_id, msg)
                        await self.record_rejected(
                            svc_id,
                            "Treść wiadomości nie jest poprawnym JSON.",
                            {
                                "value": (msg.body or b"").decode("utf-8", "replace")[
                                    :MAX_PAYLOAD_TEXT
                                ]
                            },
                        )
                        continue
                    key = f"amqp:{msg.message_id}" if msg.message_id else None
                    await self.receive(svc_id, payload, key, "AMQP")
                    await msg.ack()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                failures += 1
                await self._failed(svc_id, exc, failures)
                log.warning("Konsument kolejki %s: %s", svc_id, exc)
            finally:
                with contextlib.suppress(Exception):
                    await consumer.stop()
            delay = await self._wait_retry(svc_id, delay)

    async def _consume_addon(self, svc_id: str, cfg: dict[str, Any]) -> None:
        """Słuchacz źródła z dodatku. Strumień oddaje ``None``, gdy źródło jest gotowe, potem ładunki zdarzeń.
        Koniec strumienia to zerwane źródło: łączymy się ponownie z rosnącym odstępem."""
        delay, failures = self.retry_delay, 0
        addon_id = str(cfg["addon"])
        while True:
            try:
                if failures < FAIL_LIMIT:
                    await self._set_state(svc_id, "connecting", None)
                if self.addon_stream is None:
                    raise DomainError("triggers.addon", "Dodatki nie są dostępne na tym serwerze.")
                stream = self.addon_stream(addon_id, dict(cfg["source"]))
                async with contextlib.aclosing(stream):
                    async for payload in stream:
                        if payload is None:
                            await self._set_state(svc_id, "connected", None)
                            delay, failures = self.retry_delay, 0
                            continue
                        #: dodatek czeka z nasłuchem i mówi na co (np. żaden proces nie używa zdarzenia)
                        if "_waiting" in payload:
                            note = str(payload["_waiting"])[:500]
                            await self._set_state(svc_id, "waiting", note)
                            continue
                        #: stały identyfikator wiadomości u źródła: powtórzona dostawa nie uruchomi procesu drugi raz
                        key = payload.pop("_dedupe", None)
                        await self.receive(
                            svc_id,
                            payload,
                            str(key)[:200] if key else None,
                            addon_id.upper()[:16],
                        )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                failures += 1
                await self._failed(svc_id, exc, failures)
                log.warning("Źródło z dodatku %s (%s): %s", addon_id, svc_id, exc)
            delay = await self._wait_retry(svc_id, delay)

    async def _audit_rejected(self, svc_id: str, msg: Any) -> None:
        async with self.sessionmaker() as s:
            audit.record(
                s,
                action="trigger.message_rejected",
                actor_type=audit.ActorType.SYSTEM,
                actor_id=f"trigger:{svc_id}",
                target_type="trigger_service",
                target_id=svc_id,
                data={
                    "reason": "Treść wiadomości nie jest poprawnym JSON.",
                    "message_id": str(msg.message_id or "")[:200],
                    "size": len(msg.body or b""),
                },
            )
            await s.commit()

    async def _set_state(self, svc_id: str, state: str, message: str | None) -> None:
        async with self.sessionmaker() as s:
            svc = await s.get(TriggerService, svc_id)
            if svc is None:
                return
            if svc.listener_state != state or svc.last_error != message:
                if svc.listener_state != state and not (
                    svc.listener_state == "retry" and state == "connecting"
                ):
                    svc.listener_since = utcnow()
                svc.listener_state, svc.last_error = state, message
                await s.commit()

    async def _consume(self, svc_id: str, cfg: dict[str, Any]) -> None:
        delay, failures = self.retry_delay, 0
        while True:
            consumer = self.consumer_factory(cfg)
            try:
                if failures < FAIL_LIMIT:
                    await self._set_state(svc_id, "connecting", None)
                await check_targets(self.http.policy, "kafka", cfg)
                await consumer.start()
                await _check_topic(consumer, cfg["topic"])
                await self._set_state(svc_id, "connected", None)
                delay, failures = self.retry_delay, 0
                async for msg in consumer:
                    payload = _parse_message(msg.value)
                    key = f"{msg.topic}:{msg.partition}:{msg.offset}"
                    await self.receive(
                        svc_id, payload, key, "KAFKA"
                    )  # zapis zdarzenia → dopiero potem potwierdzenie offsetu
                    await consumer.commit()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                failures += 1
                await self._failed(svc_id, exc, failures)
                log.warning("Konsument Kafki %s: %s", svc_id, exc)
            finally:
                with contextlib.suppress(Exception):
                    await consumer.stop()
            delay = await self._wait_retry(svc_id, delay)

    async def _failed(self, svc_id: str, exc: Exception, failures: int) -> None:
        """Pojedyncza nieudana próba to nadal łączenie. Błąd widać dopiero po ``FAIL_LIMIT`` próbach z rzędu."""
        if failures >= FAIL_LIMIT:
            await self._set_state(svc_id, "error", str(exc)[:500] or exc.__class__.__name__)
        else:
            await self._set_state(svc_id, "connecting", None)

    async def _wait_retry(self, svc_id: str, delay: float) -> float:
        """Odstęp przed kolejną próbą (rosnący do 60 s), przerywany prośbą ``retry`` z ekranu usług.
        Zwraca odstęp na następny raz."""
        loop = asyncio.get_running_loop()
        end = loop.time() + delay
        while (left := end - loop.time()) > 0:
            await asyncio.sleep(min(left, RETRY_POLL_SECONDS))
            async with self.sessionmaker() as s:
                svc = await s.get(TriggerService, svc_id)
                if svc is not None and svc.listener_state == "retry":
                    return delay
        return min(delay * 2, 60.0)

    # ------------------------------------------------------------------ pętla

    async def tick(self) -> None:
        await self.reconcile_consumers()
        await self.retry_pending()
        await self.schedule_tick()
        await self.record_tick()

    async def record_tick(self, now: datetime | None = None) -> int:
        """Usługi „Rekord zewnętrzny”, których termin minął: odpytanie obiektu i start procesów dla zmian."""
        started = 0
        for sid in await records.due(self.sessionmaker, now or utcnow()):
            try:
                fresh = await records.poll(self.sessionmaker, sid)
            except Exception:
                log.exception("Odpytanie rekordów usługi %s zawiodło", sid)
                continue
            for event_id in fresh:
                await self.dispatch(event_id)
                started += 1
        return started

    async def loop(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception:
                log.exception("Cykl wyzwalaczy zawiódł")
            await asyncio.sleep(TICK_SECONDS)

    async def shutdown(self) -> None:
        for _, task in self._consumers.values():
            task.cancel()
        await asyncio.gather(*(t for _, t in self._consumers.values()), return_exceptions=True)
        self._consumers.clear()
        # przetwarzanie zdarzeń w tle: przerwane wraca jako „pending” i dokończy je ``retry_pending``
        background = list(self._background)
        for task in background:
            task.cancel()
        await asyncio.gather(*background, return_exceptions=True)


def _check_broker_kind(kind: str) -> None:
    if kind not in BROKER_CREDENTIALS:
        raise DomainError(
            "triggers.credential_kind",
            "Wybierz poświadczenie z loginem i hasłem, tokenem albo OAuth2.",
        )


async def _check_topic(consumer: Any, topic: str) -> None:
    """Temat musi istnieć na brokerze (bez tego konsument czekałby w ciszy jako połączony)."""
    topics = getattr(consumer, "topics", None)
    if topics is not None and topic not in await topics():
        raise DomainError("triggers.kafka_topic", f"Temat „{topic}” nie istnieje na serwerze.")


def _parse_message(raw: bytes | str | None) -> dict[str, Any]:
    """Wiadomość Kafki → ładunek zdarzenia: obiekt JSON jak jest, inny JSON/tekst jako ``{"value": …}``."""
    text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else (raw or "")
    try:
        data = json.loads(text)
    except ValueError:
        return {"value": text[:MAX_PAYLOAD_TEXT]}
    return data if isinstance(data, dict) else {"value": data}


SECRET_KEYS = ("sasl_plain_password",)


def _parse_rabbit(raw: bytes | None) -> dict[str, Any] | None:
    """Treść wiadomości RabbitMQ: obiekt JSON (inny JSON jako ``{"value": …}``), tekst spoza JSON = ``None``."""
    try:
        data = json.loads((raw or b"").decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) else {"value": data}


class _AioPikaConsumer:
    """Kolejka RabbitMQ przez aio-pika: ``start``, iteracja po wiadomościach (``body``, ``message_id``, ``ack``,
    ``reject``), ``stop`` i ``check`` (test połączenia)."""

    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.connection: Any = None
        self.queue: Any = None

    async def _open(self) -> None:
        import aio_pika  # import leniwy: środowiska bez RabbitMQ nie płacą za bibliotekę

        login = self.cfg.get("sasl_plain_username") or "guest"
        password = self.cfg.get("sasl_plain_password") or "guest"
        if self.cfg.get("_token"):  # wtyczka OAuth 2 w RabbitMQ: token jako hasło, login dowolny
            login, password = "abpm", await self.cfg["_token"]()
        self.connection = await aio_pika.connect(
            self.cfg["url"],
            login=login,
            password=password,
            timeout=10,
        )
        channel = await self.connection.channel()
        await channel.set_qos(prefetch_count=int(self.cfg.get("prefetch") or 10))
        try:  # kolejka musi istnieć: deklaracja pasywna niczego nie zakłada
            self.queue = await channel.declare_queue(self.cfg["queue"], passive=True)
        except aio_pika.exceptions.ChannelNotFoundEntity:
            raise DomainError(
                "triggers.rabbit_queue",
                f"Kolejka „{self.cfg['queue']}” nie istnieje na serwerze.",
            ) from None
        if self.cfg.get("exchange"):
            await self.queue.bind(
                self.cfg["exchange"], routing_key=self.cfg.get("routing_key") or ""
            )

    async def start(self) -> None:
        await self._open()

    async def check(self) -> None:
        try:
            await self._open()
        finally:
            await self.stop()

    def __aiter__(self) -> Any:
        return self._messages()

    async def _messages(self) -> Any:
        async with self.queue.iterator() as it:
            async for message in it:
                yield _AioPikaMessage(message)

    async def stop(self) -> None:
        if self.connection is not None:
            await self.connection.close()
            self.connection = None


class _AioPikaMessage:
    def __init__(self, message: Any) -> None:
        self._m = message
        self.body: bytes = message.body
        self.message_id: str | None = message.message_id

    async def ack(self) -> None:
        await self._m.ack()

    async def reject(self) -> None:
        await self._m.reject(requeue=False)


def _aio_pika_consumer(cfg: dict[str, Any]) -> Any:
    return _AioPikaConsumer(cfg)


def _aiokafka_consumer(cfg: dict[str, Any]) -> Any:
    # import leniwy: środowiska bez Kafki nie płacą za bibliotekę
    from aiokafka import AIOKafkaConsumer  # type: ignore[import-untyped]

    return AIOKafkaConsumer(
        cfg["topic"],
        bootstrap_servers=cfg["bootstrap_servers"],
        group_id=cfg["group_id"],
        enable_auto_commit=False,
        auto_offset_reset="latest",
        **kafka_security_options(cfg),
    )
