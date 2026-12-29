# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzie MCP ``send_email``: agent wysyła wiadomość przez konfigurację SMTP systemu (Ustawienia → Poczta).

Dostaje je agent, którego skill ma grupę narzędzi wbudowanych ``mail``. Nadawca i serwer są z konfiguracji systemu,
agent podaje tylko odbiorców, DW, UDW, temat i treść. Limit wysyłek na przebieg i wpis w audycie chronią przed
zalaniem skrzynek. Odbiorcy tylko z domen dozwolonych w Ustawieniach (domyślnie domena nadawcy), żeby agent po
prompt injection nie wysłał danych na zewnątrz. Treść i adresy nie trafiają do audytu (liczby, domeny i temat).

Każda wiadomość jest skutkiem przebiegu (A41). Przy włączonej poczekalni agent dostaje numer zamiast potwierdzenia, a
wysyła ją później ``MailSender`` po ponownym sprawdzeniu agenta, konfiguracji i domen.
"""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import replace
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import utcnow
from app.core.errors import DomainError
from app.core.outbound import HttpFactory
from app.mail_content import MailContent
from modules import agents, audit, effects, mail, mcp_gateway, services

log = logging.getLogger(__name__)

TOOL = "send_email"
GROUP = "mail"
MAX_PER_RUN = 10
MAX_BODY = 200_000
MAX_SUBJECT = 300
#: skutek poczty w dzienniku: „usługą” jest skrzynka systemu
SERVICE_ID = "mail"
SERVICE_NAME = "Poczta"


def tools_for(spec: agents.ResolvedAgentSpec) -> list[str]:
    return [TOOL] if GROUP in spec.builtin_tools else []


def _list(value: Any) -> list[str]:
    """Adresy jako lista: tekst rozdzielony przecinkiem albo średnikiem też jest przyjmowany."""
    if value is None or value == "":
        return []
    if isinstance(value, str):
        return [a for a in value.replace(";", ",").split(",") if a.strip()]
    if isinstance(value, list):
        return [str(a) for a in value if str(a).strip()]
    raise DomainError("mail.bad_address", "Adresy podaj jako listę tekstów.", status_code=422)


def _outside(cfg: mail.MailConfig, args: dict[str, Any]) -> list[str]:
    """Adresy spoza domen, do których agent może pisać."""
    given = [*_list(args.get("to")), *_list(args.get("cc")), *_list(args.get("bcc"))]
    return sorted({a.strip() for a in given if not cfg.agent_may_write_to(a)})


async def _deliver(
    cfg: mail.MailConfig,
    http: HttpFactory,
    mailbox: mail.MailAuth | None,
    args: dict[str, Any],
    framed: tuple[str, mail.Rich] | None = None,
) -> int:
    body = str(args.get("body", ""))
    text, rich = framed or (body, None)
    return await mail.send(
        cfg,
        http.policy,
        _list(args.get("to")),
        str(args.get("subject", "")).strip(),
        text,
        mailbox,
        cc=_list(args.get("cc")),
        bcc=_list(args.get("bcc")),
        reply_to=str(args.get("reply_to", "")),
        html=bool(args.get("html", False)),
        rich=rich,
    )


async def _framed(
    content: MailContent | None, s: AsyncSession, args: dict[str, Any]
) -> tuple[str, mail.Rich] | None:
    """Ramka i stopka systemu, gdy administrator je włączył dla wiadomości agentów."""
    if content is None:
        return None
    return await content.framed(s, str(args.get("body", "")), is_html=bool(args.get("html", False)))


def _audit(
    s: AsyncSession, args: dict[str, Any], *, agent_id: str | None, run_id: str | None, **data: Any
) -> None:
    to, cc, bcc = _list(args.get("to")), _list(args.get("cc")), _list(args.get("bcc"))
    audit.record(
        s,
        action="mail.agent_send",
        actor_type=audit.ActorType.AGENT,
        actor_id=agent_id,
        run_id=run_id,
        target_type="mail",
        target_id=None,
        data={
            **data,
            "subject": str(args.get("subject", "")).strip()[:120],
            "to": len(to),
            "cc": len(cc),
            "bcc": len(bcc),
            "domains": sorted({a.rsplit("@", 1)[-1].lower() for a in [*to, *cc, *bcc]}),
        },
    )


def _effect(
    grant: mcp_gateway.Grant, subject: str, args: dict[str, Any]
) -> services.EffectCall | None:
    if grant.run_id is None:
        return None
    return services.EffectCall(
        run_id=grant.run_id,
        step_run_id=None,
        service_id=SERVICE_ID,
        service_name=SERVICE_NAME,
        operation=TOOL,
        title=subject[:200],
        effect_class="irreversible",
        args=args,
        started_at=utcnow(),
        kind="mail",
    )


def _timed(result: services.EffectResult, started: datetime) -> services.EffectResult:
    return replace(result, duration_ms=int((utcnow() - started).total_seconds() * 1000))


class MailSender:
    """Rodzaj ``mail`` w poczekalni: wiadomość agenta, której minął czas czekania."""

    def __init__(
        self,
        waiting: effects.WaitingRoom,
        http: HttpFactory,
        auth: mail.MailAuthPort,
        content: MailContent | None = None,
    ) -> None:
        self.waiting, self.http, self.auth, self.content = waiting, http, auth, content

    async def check(self, s: AsyncSession, effect: effects.Effect) -> None:
        spec = await effects.agent_of(s, effect)
        if GROUP not in spec.builtin_tools:
            raise DomainError("mail.no_tool", "Agent nie ma już włączonego wysyłania e-maili.")
        if not (await mail.load(s)).can_send:
            raise DomainError("mail.bad_config", "Poczta nie jest skonfigurowana.")

    async def send(self, item: effects.Item) -> effects.Reply:
        async with self.waiting.sessionmaker() as s:
            cfg = await mail.load(s)
            framed = await _framed(self.content, s, item.args)
        if outside := _outside(cfg, item.args):
            raise DomainError(
                "mail.domain", f"Agent nie może już pisać do: {', '.join(outside[:5])}."
            )
        mailbox = (
            await self.auth.resolve(cfg.credential_id, cfg.mailbox) if cfg.credential_id else None
        )
        await self.waiting.claim(item.id)
        await _deliver(cfg, self.http, mailbox, item.args, framed)
        try:
            async with self.waiting.sessionmaker() as s:
                _audit(s, item.args, agent_id=item.agent_id, run_id=item.run_id, effect=item.id)
                await s.commit()
        except Exception:  # wiadomość już wyszła, więc brak wpisu nie może zrobić z niej niepewnej
            log.exception("Nie zapisano audytu wiadomości %s", item.id)
        return effects.Reply(ok=True)

    def maybe_sent(self, exc: BaseException) -> bool:
        return mail.maybe_sent(exc)


def builtins(
    sessionmaker: async_sessionmaker[AsyncSession],
    http: HttpFactory,
    auth: mail.MailAuthPort,
    journal: services.EffectJournal | None = None,
    waiting: effects.WaitingRoom | None = None,
    content: MailContent | None = None,
) -> dict[str, mcp_gateway.BuiltinTool]:
    sent: Counter[str] = Counter()

    async def allowed(s: AsyncSession, grant: mcp_gateway.Grant) -> bool:
        if not grant.agent_id:
            return False
        agent = await agents.get(s, grant.agent_id)
        spec = await agents.resolve(s, agents.AgentSpec.model_validate(agent.spec))
        return GROUP in spec.builtin_tools

    async def send_email(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        key = grant.run_id or grant.id
        subject = str(args.get("subject", "")).strip()
        body = str(args.get("body", ""))
        if not subject or not body.strip():
            return "Podaj temat (subject) i treść (body)."
        if len(subject) > MAX_SUBJECT or len(body) > MAX_BODY:
            return "Temat albo treść jest za długa."
        if sent[key] >= MAX_PER_RUN:
            return f"Limit {MAX_PER_RUN} wiadomości na jedno uruchomienie jest wykorzystany."
        async with sessionmaker() as s:
            if not await allowed(s, grant):
                return "Ten agent nie ma włączonego wysyłania e-maili."
            cfg = await mail.load(s)
            if not cfg.can_send:
                return "Poczta nie jest skonfigurowana. Administrator uzupełnia ją w Ustawieniach, w zakładce Poczta."
            if outside := _outside(cfg, args):
                allowed_domains = ", ".join(cfg.agent_domain_list) or "brak"
                return (
                    f"Nie wysłano: agent pisze tylko do domen {allowed_domains}. Poza nimi: "
                    f"{', '.join(outside[:5])}. Administrator zmienia listę w Ustawieniach, w zakładce Poczta."
                )
            framed = await _framed(content, s, args)
        call = _effect(grant, subject, args)
        effect_id: str | None = None
        started = utcnow()
        try:
            if cfg.hold_minutes:
                to, cc, bcc = (_list(args.get(k)) for k in ("to", "cc", "bcc"))
                mail.check_message(cfg, to, cc, bcc, subject)
                if call is None or waiting is None:
                    return "Nie wysłano: wiadomości czekają w poczekalni, a to działa tylko w uruchomieniu agenta."
                held = await waiting.hold(call, minutes=cfg.hold_minutes)
                if held is not None:
                    sent[key] += 1
                    return services.held_message(services.held_result(held)["held"])
            mailbox = (
                await auth.resolve(cfg.credential_id, cfg.mailbox) if cfg.credential_id else None
            )
            effect_id = await services.note_begin(journal, call)
            count = await _deliver(cfg, http, mailbox, args, framed)
        except DomainError as exc:
            uncertain = services.EffectResult(outcome="uncertain", error=exc.message)
            await services.note_finish(
                journal,
                effect_id,
                call,
                _timed(uncertain, started) if mail.maybe_sent(exc) else None,
            )
            return f"Nie wysłano: {exc.message}"
        await services.note_finish(
            journal, effect_id, call, _timed(services.EffectResult(outcome="done"), started)
        )
        sent[key] += 1
        async with sessionmaker() as s:
            _audit(
                s, args, agent_id=grant.agent_id, run_id=grant.run_id, on_behalf_of=grant.user_id
            )
            await s.commit()
        return f"Wysłano wiadomość „{subject}” do {count} adresatów."

    addresses = {
        "type": "array",
        "items": {"type": "string"},
        "maxItems": mail.service.MAX_RECIPIENTS,
    }
    return {
        TOOL: mcp_gateway.BuiltinTool(
            name=TOOL,
            description=(
                "Wysyła e-mail przez konto SMTP skonfigurowane w systemie. Nadawcę ustala system. Podaj odbiorców (to), "
                "opcjonalnie DW (cc) i UDW (bcc), temat (subject) i treść (body). Treść jest zwykłym tekstem, a przy "
                "html=true HTML. Do 20 adresatów w wiadomości i 10 wiadomości na uruchomienie. Wysyłaj tylko to, o co "
                "poprosił użytkownik albo proces."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "to": {**addresses, "minItems": 1, "description": "Odbiorcy"},
                    "cc": {**addresses, "description": "DW (do wiadomości)"},
                    "bcc": {**addresses, "description": "UDW (ukryte do wiadomości)"},
                    "subject": {"type": "string", "description": "Temat w jednej linii"},
                    "body": {"type": "string", "description": "Treść wiadomości"},
                    "html": {"type": "boolean", "description": "Treść jest HTML-em"},
                    "reply_to": {"type": "string", "description": "Adres do odpowiedzi"},
                },
                "required": ["to", "subject", "body"],
            },
            handler=send_email,
            read_only=False,
        )
    }
