# SPDX-License-Identifier: LicenseRef-ABPM
"""Port ``mail.MailAuthPort``: logowanie do skrzynki Poświadczeniem z sejfu.

Siedzi w ``app``, bo ``mail`` nie może zależeć od poświadczeń i usług (cykl przez ``identity``).
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError, Issue, ValidationFailed
from app.core.outbound import HttpFactory
from modules import credentials, identity, mail, services

#: „Login i hasło” to zwykłe logowanie SMTP, pozostałe dają token dla XOAUTH2
KINDS: tuple[str, ...] = (
    "basic",
    "bearer",
    "oauth2_client_credentials",
    "oauth2_jwt",
    "oauth2_browser",
)
TOKEN_TIMEOUT = 15.0


class CredentialMailAuth:
    kinds: tuple[str, ...] = KINDS

    def __init__(self, store: credentials.CredentialStore, http: HttpFactory) -> None:
        self.store = store
        self.http = http
        self.tokens = services.TokenCache()

    async def check(self, s: AsyncSession, p: identity.Principal, credential_id: str) -> None:
        """Wybór poświadczenia to wysłanie jego sekretu na serwer poczty, stąd dodatkowe uprawnienie."""
        p.require(identity.Permission.CREDENTIAL_MANAGE)
        await identity.access.ensure_bindable(
            s, p, credentials.Credential, [credential_id], "credential_id"
        )
        cred = await credentials.get(s, credential_id)
        if cred.kind not in KINDS:
            message = "Do skrzynki pasuje poświadczenie „Login i hasło”, „Token” albo OAuth2."
            raise ValidationFailed(message, [Issue("mail.credential", message, "credential_id")])

    async def describe(self, s: AsyncSession, credential_id: str) -> dict[str, str] | None:
        row = await s.get(credentials.Credential, credential_id) if credential_id else None
        return {"id": row.id, "name": row.name, "kind": row.kind} if row else None

    async def resolve(self, credential_id: str, mailbox: str) -> mail.MailAuth:
        cred = await self.store.resolve(credential_id)
        if cred.kind == "basic":
            return mail.MailAuth(cred.secret["username"], password=cred.secret["password"])
        if cred.kind == "bearer":
            return mail.MailAuth(mailbox, token=cred.secret["token"])
        if cred.kind == "oauth2_browser":  # sejf sam odświeża token z logowania w przeglądarce
            return mail.MailAuth(mailbox, token=cred.secret["access_token"])
        if cred.kind not in KINDS:
            raise DomainError("mail.credential", "To poświadczenie nie pasuje do skrzynki.")
        async with self.http.client(timeout=TOKEN_TIMEOUT) as client:
            return mail.MailAuth(mailbox, token=await self.tokens.token(cred, client))


async def credential_usage(s: AsyncSession, credential_id: str) -> list[str]:
    """Blokuje usunięcie poświadczenia, którym loguje się poczta."""
    return (
        [credentials.UsageRef("Poczta (SMTP)", "/settings?tab=mail")]
        if (await mail.load(s)).credential_id == credential_id
        else []
    )
