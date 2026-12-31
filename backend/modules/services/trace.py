# SPDX-License-Identifier: LicenseRef-ABPM
"""Port śladów odczytu (A44): wspólny wynik operacji ``read_only`` dla agentów jednego właściciela.

``ServiceGateway.read`` pyta najpierw o ślad, a dopiero potem usługę. Każdy zapis w usłudze zgłasza swój początek
i koniec, więc odczyt rozpoczęty przed zapisem nie zostawi śladu po nim. Ślady trzyma moduł ``traces`` wpięty
w ``app/wiring.py``. Awaria magazynu śladów nigdy nie psuje wywołania: odczyt idzie wtedy wprost do usługi.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal, Protocol

from app.core.db import utcnow
from app.core.errors import DomainError
from app.core.redaction import redact
from modules import audit
from modules.services.client import MAX_TEXT_CHARS
from modules.services.effect import maybe_sent
from modules.services.models import Service
from modules.services.spec import OperationDef

if TYPE_CHECKING:
    from modules.services.catalog import ServiceGateway

log = logging.getLogger(__name__)

#: najdłuższe czekanie na odpowiedź, o którą pyta już inny agent (krócej, gdy krótszy jest limit czasu usługi)
MAX_WAIT = 30.0
POLL = 0.25
#: większy wynik (JSON w UTF-8) nie zostawia śladu
MAX_BYTES = 64 * 1024


@dataclass(frozen=True)
class Question:
    """Pytanie do usługi. ``scope`` zmienia się z każdą zmianą usługi, operacji albo poświadczenia."""

    run_id: str
    service_id: str
    operation: str
    args: dict[str, Any]
    scope: str
    ttl: int
    #: limit czasu usługi w sekundach
    timeout: int


@dataclass(frozen=True)
class Seen:
    """Ważny wynik wcześniejszego odczytu. ``read_at`` to chwila zadania pytania usłudze."""

    result: dict[str, Any]
    read_at: datetime


@dataclass(frozen=True)
class Ticket:
    """Prawo do zostawienia śladu: ten odczyt jest teraz „w toku”."""

    id: str


#: ktoś inny właśnie o to pyta
BUSY: Literal["busy"] = "busy"
Found = Seen | Ticket | Literal["busy"] | None


class TraceStore(Protocol):
    async def look(self, q: Question, *, fresh: bool) -> Found:
        """Ważny ślad, prawo do odczytu, ``BUSY`` albo ``None`` (odczyt bez śladu)."""

    async def keep(self, ticket: Ticket, result: dict[str, Any] | None) -> None:
        """Kończy odczyt „w toku”. ``None`` = bez śladu (błąd, przerwanie, wynik nie do powtórzenia)."""

    async def count_read(self, service_id: str, operation: str) -> None: ...

    async def begin_write(self, service_id: str, timeout: int) -> str: ...

    async def end_write(self, service_id: str, write_id: str | None, *, settled: bool) -> None: ...


def traced(op: OperationDef) -> bool:
    return op.fresh_arg() is not None


def any_traced(operations: dict[str, Any]) -> bool:
    return any(op.get("read_only") and op.get("fresh_seconds") for op in operations.values())


def settled(status: int | None, raised: BaseException | None) -> bool:
    """Czy zapis na pewno się skończył. Bez odpowiedzi, z kodem 5xx i 202 usługa może go wykonać dopiero później."""
    if status is not None:
        return status != 202 and status < 500
    return raised is not None and not maybe_sent(raised)


async def _question(
    gateway: ServiceGateway,
    svc_id: str,
    op_name: str,
    args: dict[str, Any],
    run_id: str,
    environment: str = "",
) -> tuple[Question, str] | None:
    """Pytanie i nazwa usługi. ``None``, gdy operacja nie zostawia śladów (wyłączona, MOCK, broker, bez czasu ważności)."""
    async with gateway.sessionmaker() as s:
        svc = await s.get(Service, svc_id)
        raw = svc.operations.get(op_name) if svc is not None else None
        if svc is None or raw is None:
            return None
        op = OperationDef.model_validate(raw)
        if not op.enabled or not traced(op) or (svc.settings or {}).get("mock"):
            return None
        name, timeout = svc.name, svc.timeout_seconds
        base_url: str | None = svc.base_url
        cred_id: str | None = svc.credential_id
        if environment:
            config = ((svc.settings or {}).get("environments") or {}).get(environment) or {}
            base_url, cred_id = config.get("base_url"), config.get("credential_id")
            if not base_url or config.get("enabled") is False:
                return None  # błąd zgłosi zaraz zwykłe wywołanie
        definition = [base_url, raw, svc.updated_at.isoformat(), cred_id, environment]
    try:
        version = await gateway.credentials.version(cred_id) if cred_id else None
    except DomainError:
        return None  # ten sam błąd zgłosi zaraz zwykłe wywołanie
    scope = json.dumps([definition, version], sort_keys=True, ensure_ascii=False, default=str)
    return Question(run_id, svc_id, op_name, args, scope, op.fresh_seconds, timeout), name


def _keepable(result: dict[str, Any] | None) -> dict[str, Any] | None:
    """Wynik do śladu, już po redakcji. Błąd, MOCK, plik, tekst ucięty i zbyt duży nie zostawiają śladu."""
    if result is None or not result.get("ok") or result.get("mock"):
        return None
    body = result.get("body")
    if isinstance(body, dict) and "$file" in body:
        return None
    if isinstance(body, str) and len(body) >= MAX_TEXT_CHARS:
        return None
    clean = {**result, "body": redact(body)}
    size = len(json.dumps(clean, ensure_ascii=False, default=str).encode())
    return clean if size <= MAX_BYTES else None


async def _look(store: TraceStore, q: Question, fresh: bool) -> Found:
    try:
        return await store.look(q, fresh=fresh)
    except Exception:
        log.warning("Ślady operacji %s niedostępne, pytam usługę", q.operation, exc_info=True)
        return None


async def read(
    gateway: ServiceGateway,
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
    """Odczyt dla agenta: ważny ślad albo wywołanie usługi. Trafienie ma w wyniku ``trace`` i własny wpis audytu."""
    store = gateway.traces
    q: Question | None = None
    found: Found = None
    if store is not None and run_id is not None:
        loop = asyncio.get_running_loop()
        give_up: float | None = None
        while True:
            # po każdym czekaniu od nowa: usługa, operacja albo poświadczenie mogły się zmienić
            asked = await _question(gateway, svc_id, op_name, args, run_id, environment)
            if asked is None:
                q, found = None, None
                break
            q, name = asked
            found = await _look(store, q, fresh)
            if isinstance(found, Seen):
                return await _hit(
                    gateway, q, name, found, actor_type, actor_id, give_up is not None
                )
            if found != BUSY:
                break
            give_up = give_up or loop.time() + min(q.timeout, MAX_WAIT)
            if loop.time() >= give_up:
                break
            await asyncio.sleep(POLL)
    result: dict[str, Any] | None = None
    try:
        result = await gateway.call(
            svc_id,
            op_name,
            args,
            actor_type=actor_type,
            actor_id=actor_id,
            run_id=run_id,
            environment=environment,
        )
        return result
    finally:
        if store is not None and q is not None:
            try:
                if isinstance(found, Ticket):
                    await store.keep(found, _keepable(result))
                await store.count_read(q.service_id, q.operation)
            except Exception:
                log.warning("Nie zapisano śladu operacji %s", op_name, exc_info=True)


async def _hit(
    gateway: ServiceGateway,
    q: Question,
    name: str,
    seen: Seen,
    actor_type: str,
    actor_id: str | None,
    waited: bool,
) -> dict[str, Any]:
    age = max(0, int((utcnow() - seen.read_at).total_seconds()))
    async with gateway.sessionmaker() as s:
        audit.record(
            s,
            action="service.trace_hit",
            actor_type=actor_type,
            actor_id=actor_id,
            target_type="service",
            target_id=q.service_id,
            run_id=q.run_id,
            data={
                "service": name,
                "operation": q.operation,
                "args": q.args,
                "read_at": seen.read_at.isoformat(),
                "age_seconds": age,
                "waited": waited,
            },
        )
        await s.commit()
    return {
        **seen.result,
        "trace": {
            "note": f"odczyt sprzed {age} s",
            "read_at": seen.read_at.isoformat(timespec="seconds"),
            "age_seconds": age,
        },
    }


async def begin_write(
    store: TraceStore | None,
    svc_id: str,
    op: OperationDef,
    operations: dict[str, Any],
    timeout: int,
) -> str | None:
    """Przed wysłaniem zapisu: zeruje ślady usługi i do końca zapisu nie pozwala zostawiać nowych."""
    if store is None or op.read_only or not any_traced(operations):
        return None
    try:
        return await store.begin_write(svc_id, timeout)
    except Exception:
        log.warning("Nie wyzerowano śladów usługi %s przed zapisem", svc_id, exc_info=True)
        return None


async def end_write(
    store: TraceStore | None,
    svc_id: str,
    op: OperationDef,
    write_id: str | None,
    *,
    status: int | None,
    raised: BaseException | None,
) -> None:
    """Po zapisie, także nieudanym. Bez ``write_id`` też zeruje: czas ważności mógł ktoś ustawić w trakcie zapisu."""
    if store is None or op.read_only:
        return
    try:
        await store.end_write(svc_id, write_id, settled=settled(status, raised))
    except Exception:
        log.warning("Nie wyzerowano śladów usługi %s po zapisie", svc_id, exc_info=True)
