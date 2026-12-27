# SPDX-License-Identifier: LicenseRef-ABPM
"""Wspólne pomocniki narzędzi Budowniczego: uprawnienia inicjatora i audyt zapisów agenta."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError, Issue
from modules import audit, identity, mcp_gateway


async def actor_for(
    s: AsyncSession, grant: mcp_gateway.Grant, permission: identity.Permission | None = None
) -> identity.Principal:
    """Człowiek z przepustki z wymaganym uprawnieniem; agent nigdy nie ma więcej niż on."""
    user = await s.get(identity.User, grant.user_id) if grant.user_id else None
    if user is None:
        raise DomainError(
            "builder.forbidden",
            "Ten przebieg nie ma człowieka-inicjatora, więc nie może zapisywać zasobów.",
        )
    principal = await identity.principal_for(s, user)
    identity.library.set_actor(s, principal.user_id)
    if permission is not None and not principal.can(permission):
        raise DomainError(
            "builder.forbidden",
            f"Użytkownik uruchamiający agenta nie ma uprawnienia {permission}. Zapis odrzucony.",
        )
    return principal


#: najwięcej zapisów Budowniczego w jednym przebiegu (ochrona przed zapętleniem agenta)
MAX_WRITES_PER_RUN = 50


async def ensure_quota(s: AsyncSession, grant: mcp_gateway.Grant) -> None:
    used = await s.scalar(
        select(func.count())
        .select_from(audit.AuditLog)
        .where(audit.AuditLog.run_id == grant.run_id, audit.AuditLog.action.like("builder.%"))
    )
    if (used or 0) >= MAX_WRITES_PER_RUN:
        raise DomainError(
            "builder.quota",
            f"Limit {MAX_WRITES_PER_RUN} zapisów na przebieg wyczerpany. Podsumuj i poproś człowieka o kontynuację.",
        )


LINKS = {
    "service": "/config/services/{}",
    "skill": "/config/skills/{}",
    "knowledge": "/config/knowledge/{}",
    "agent": "/agents/{}",
    "process": "/processes/{}",
    "object": "/config/objects/{}",
    "trigger": "/config/triggers/{}",
    "page": "/pages/{}",
    "form_template": "/forms/{}",
    "guide": "/guides/{}",
    "mcp": "/config/mcp/{}",
    "role": "/config/users/roles/{}",
}


def link_for(kind: str, target_id: str) -> str:
    """Adres zasobu w UI — agent wkleja go do podsumowania (A17 zbiera linki wewnętrzne)."""
    return LINKS[kind].format(target_id)


def audit_write(
    s: AsyncSession,
    grant: mcp_gateway.Grant,
    action: str,
    target_type: str,
    target_id: str | None,
    **data: Any,
) -> None:
    """Wpis ``builder.<zasób>.<akcja>`` z aktorem ``agent`` i ``run_id`` (bez wartości sekretów)."""
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.AGENT,
        actor_id=grant.agent_id,
        run_id=grant.run_id,
        target_type=target_type,
        target_id=target_id,
        data={"on_behalf_of": grant.user_id, **data},
    )


def explain(exc: DomainError) -> DomainError:
    """Błąd walidacji z listą pól — agent dostaje z niej komplet wskazówek do poprawy."""
    if not exc.issues:
        return exc
    lines = ". ".join(f"{i.path or '-'}: {i.message}" for i in exc.issues[:20])
    return DomainError(exc.code, f"{exc.message} Problemy: {lines}")


def parse[M: BaseModel](model: type[M], data: Any, what: str) -> M:
    """Walidacja Pydantic; błąd wraca do agenta z listą pól (ścieżka: komunikat)."""
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        issues = [
            Issue("builder.invalid", str(e["msg"]), ".".join(str(x) for x in e["loc"]))
            for e in exc.errors()
        ]
        raise explain(
            DomainError("builder.invalid", f"Niepoprawna specyfikacja: {what}.", issues=issues)
        ) from None
