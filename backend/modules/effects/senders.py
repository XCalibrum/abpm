# SPDX-License-Identifier: LicenseRef-ABPM
"""Wysyłka operacji usługi z poczekalni: ponowne sprawdzenie uprawnień i zwykłe ``ServiceGateway.call``."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from modules import agents, audit, engine, services
from modules.effects.models import Effect
from modules.effects.waiting import Item, Reply
from modules.engine import ProcessRun
from modules.identity import User
from modules.runtime import AgentRun


async def agent_of(s: AsyncSession, effect: Effect) -> agents.ResolvedAgentSpec:
    """Bieżąca definicja agenta, który odłożył skutek. Odebrane mu od tamtej pory narzędzia przepadają."""
    run = await s.get(AgentRun, effect.agent_run_id) if effect.agent_run_id else None
    agent = await s.get(agents.Agent, run.agent_id) if run is not None else None
    if run is None or agent is None:
        raise DomainError("effects.no_agent", "Agent, który to zlecił, już nie istnieje.")
    if effect.process_run_id is None and run.owner_id:
        owner = await s.get(User, run.owner_id)
        if owner is None or not owner.is_active:
            raise DomainError("effects.no_owner", "Konto osoby, która to zleciła, jest wyłączone.")
    return await agents.resolve(s, agents.AgentSpec.model_validate(agent.spec))


class ServiceSender:
    """Rodzaj ``service``. Usługę, operację, adres i poświadczenie sprawdza brama tuż przed wysłaniem."""

    def __init__(self, gateway: services.ServiceGateway) -> None:
        self.gateway = gateway

    async def check(self, s: AsyncSession, effect: Effect) -> None:
        svc = await services.get(s, effect.service_id)
        if effect.agent_run_id:
            spec = await agent_of(s, effect)
            allowed = await agents.effective_tools(s, spec)
            if not any(
                (t.service_id, t.operation) == (effect.service_id, effect.operation)
                for t in allowed
            ):
                raise DomainError("effects.no_tool", "Agent nie ma już dostępu do tej operacji.")
        run = await s.get(ProcessRun, effect.process_run_id) if effect.process_run_id else None
        if run is not None and not effect.agent_run_id:
            await engine.Engine.check_usable(s, run, svc, "Usługa")

    async def send(self, item: Item) -> Reply:
        out: dict[str, Any] = await self.gateway.call(
            item.service_id,
            item.operation,
            item.args,
            actor_type=audit.ActorType.AGENT if item.agent_id else audit.ActorType.SYSTEM,
            actor_id=item.agent_id,
            run_id=item.run_id,
            step_run_id=item.step_run_id,
            release=services.Release(item.id, item.scope),
            environment=item.environment,
        )
        return Reply(ok=bool(out.get("ok")), status=out.get("status"), response=out)

    def maybe_sent(self, exc: BaseException) -> bool:
        return services.maybe_sent(exc)
