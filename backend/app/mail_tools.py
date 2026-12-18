# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzie MCP ``send_email``: agent wysyła wiadomość przez konfigurację SMTP systemu (Ustawienia → Poczta).

Dostaje je agent, którego skill ma grupę narzędzi wbudowanych ``mail``. Nadawca i serwer są z konfiguracji systemu,
agent podaje tylko odbiorców, DW, UDW, temat i treść. Limit wysyłek na przebieg i wpis w audycie chronią przed
zalaniem skrzynek. Odbiorcy tylko z domen dozwolonych w Ustawieniach (domyślnie domena nadawcy), żeby agent po
prompt injection nie wysłał danych na zewnątrz. Treść i adresy nie trafiają do audytu (liczby, domeny i temat).
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from app.core.outbound import HttpFactory
from modules import agents, audit, mail, mcp_gateway

TOOL = "send_email"
GROUP = "mail"
MAX_PER_RUN = 10
MAX_BODY = 200_000
MAX_SUBJECT = 300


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


def builtins(
    sessionmaker: async_sessionmaker[AsyncSession],
    http: HttpFactory,
    auth: mail.MailAuthPort,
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
            to, cc, bcc = _list(args.get("to")), _list(args.get("cc")), _list(args.get("bcc"))
            outside = sorted({a.strip() for a in [*to, *cc, *bcc] if not cfg.agent_may_write_to(a)})
            if outside:
                allowed_domains = ", ".join(cfg.agent_domain_list) or "brak"
                return (
                    f"Nie wysłano: agent pisze tylko do domen {allowed_domains}. Poza nimi: "
                    f"{', '.join(outside[:5])}. Administrator zmienia listę w Ustawieniach, w zakładce Poczta."
                )
            try:
                mailbox = (
                    await auth.resolve(cfg.credential_id, cfg.mailbox)
                    if cfg.credential_id
                    else None
                )
                count = await mail.send(
                    cfg,
                    http.policy,
                    to,
                    subject,
                    body,
                    mailbox,
                    cc=cc,
                    bcc=bcc,
                    reply_to=str(args.get("reply_to", "")),
                    html=bool(args.get("html", False)),
                )
            except DomainError as exc:
                return f"Nie wysłano: {exc.message}"
            sent[key] += 1
            audit.record(
                s,
                action="mail.agent_send",
                actor_type=audit.ActorType.AGENT,
                actor_id=grant.agent_id,
                run_id=grant.run_id,
                target_type="mail",
                target_id=None,
                data={
                    "on_behalf_of": grant.user_id,
                    "subject": subject[:120],
                    "to": len(to),
                    "cc": len(cc),
                    "bcc": len(bcc),
                    "domains": sorted({a.rsplit("@", 1)[-1].lower() for a in [*to, *cc, *bcc]}),
                },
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
