# SPDX-License-Identifier: LicenseRef-ABPM
"""API tożsamości: logowanie, bieżący użytkownik i (dla administratora) użytkownicy z uprawnieniami."""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import listing
from app.core.db import utcnow
from app.core.errors import DomainError, Forbidden, NotFound
from app.core.ratelimit import RateLimiter
from app.deps import client_ip, db_session, get_container
from app.wiring import Container
from modules import audit, mail
from modules.identity import folders, groups, idp, passwords, service, sessions
from modules.identity import roles as role_store
from modules.identity.deps import COOKIE, current_user, require, session_token
from modules.identity.library import audited_route
from modules.identity.models import Folder, User, UserPermission
from modules.identity.service import Permission, Principal, Role

router = APIRouter(tags=["identity"], route_class=audited_route(Folder))
manage_users = require(Permission.USER_MANAGE)
log = logging.getLogger("abpm.identity")
#: publiczne trasy linku do hasła: (limit, okno w sekundach) na adres IP
_LIMITS = {"link": (30, 60.0), "forgot": (5, 600.0)}
#: nieudane logowania z jednego adresu IP (zgadywanie haseł wielu kont naraz): (limit, okno w sekundach)
IP_FAILURES = (50, 600.0)
#: blokada konta (z wielu adresów naraz) dopiero po tylu seriach błędów, ile wynosi ``login_max_failures`` z jednego
ACCOUNT_FACTOR = 10


def _me(p: Principal, auth_enabled: bool) -> dict[str, Any]:
    return {
        "id": p.user_id,
        "username": p.username,
        "display_name": p.display_name,
        "is_technical": p.is_technical,
        "permissions": sorted(p.permissions),
        "roles": sorted(p.roles),
        "auth_enabled": auth_enabled,
        "source": p.source,
        "must_change_password": p.must_change_password,
    }


@router.get("/me")
async def me(request: Request, p: Principal = Depends(current_user)) -> dict[str, Any]:
    return _me(p, get_container(request).settings.auth_enabled)


@router.get("/me/permissions")
async def my_permissions(p: Principal = Depends(current_user)) -> dict[str, Any]:
    """Role i uprawnienia bieżącego użytkownika (UI pokazuje tylko to, co serwer i tak dopuści)."""
    return {"roles": sorted(p.roles), "permissions": sorted(p.permissions)}


class LoginIn(BaseModel):
    #: nazwa użytkownika albo adres e-mail
    username: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=200)
    #: true = hasło sprawdza dostawca tożsamości (logowanie domenowe)
    domain: bool = False
    #: true = token sesji także w odpowiedzi (klient API bez ciasteczek, nagłówek ``Authorization: Bearer``).
    #: Przeglądarka go nie potrzebuje: sesja jest w ciasteczku HttpOnly, którego skrypt strony nie przeczyta.
    bearer: bool = False


class PasswordIn(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


@router.get("/auth/status")
async def auth_status(request: Request, s: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    """Publiczne: czy UI ma pokazać logowanie, logowanie domenowe (tylko nazwa) i reset hasła."""
    enabled = get_container(request).settings.auth_enabled
    domain = await idp.enabled_domain(s) if enabled else None
    reset = False
    if enabled:
        cfg = await mail.load(s)
        reset = cfg.self_reset and cfg.can_send_links
    return {
        "auth_enabled": enabled,
        **({"domain": domain} if domain else {}),
        **({"password_reset": True} if reset else {}),
    }


def _throttle(request: Request) -> idp.Throttle:
    throttle: idp.Throttle | None = getattr(request.app.state, "idp_throttle", None)
    if throttle is None:
        throttle = request.app.state.idp_throttle = idp.Throttle()
    return throttle


async def _domain_login(request: Request, s: AsyncSession, body: LoginIn) -> tuple[str, User]:
    container = get_container(request)
    settings = container.settings
    row = await idp.get_row(s)
    if row is None or not row.enabled:
        raise DomainError("auth.no_domain", "Logowanie domenowe jest wyłączone.", status_code=400)
    cfg = idp.snapshot(row)
    await s.commit()  # nie trzymamy transakcji, gdy czekamy na IdP

    # limit liczony po znormalizowanym loginie: „jan”, „jan@domena” i „DOMENA\jan” to jedna osoba
    throttle, key = _throttle(request), idp.throttle_key(body.username, cfg.domain)
    window = settings.login_lock_minutes * 60
    if throttle.blocked(key, settings.login_max_failures, window):
        raise DomainError(
            "auth.locked",
            f"Za dużo błędnych prób. Spróbuj za {settings.login_lock_minutes} minut.",
            status_code=429,
        )
    # próbę liczymy przed pytaniem do IdP, żeby równoległe żądania nie omijały limitu
    throttle.failure(key, window)
    try:
        found = await idp.authenticate(cfg, body.username, body.password, container.http)
    except idp.BadCredentials:
        raise sessions.AuthRequired(sessions.BAD_LOGIN) from None
    except DomainError:
        throttle.undo(key)  # awaria IdP to nie błędne hasło
        raise
    throttle.clear(key)
    user, event = await idp.provision(s, cfg, found)
    if not user.is_active:
        raise sessions.AuthRequired("Konto jest nieaktywne.")
    if event:
        audit.record(
            s,
            action=f"user.{event}",
            actor_type=audit.ActorType.USER,
            actor_id=user.id,
            target_type="user",
            target_id=user.id,
            data={"username": user.username, "domain": cfg.domain, "role": cfg.default_role},
            ip=client_ip(request),
        )
    return await sessions.start_session(s, settings, user, domain=True), user


@router.post("/auth/login")
async def login(
    body: LoginIn, request: Request, response: Response, s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    settings = get_container(request).settings
    ip_key = f"ip:{client_ip(request) or '?'}"
    if _throttle(request).blocked(ip_key, *IP_FAILURES):
        raise DomainError(
            "auth.locked",
            "Za dużo nieudanych logowań z tego adresu. Spróbuj za kilka minut.",
            status_code=429,
        )
    # login z jednego adresu ma własny limit: obcy adres nie zablokuje konta, a nieistniejące konto dostaje tę samą
    # odpowiedź co istniejące (bez wyliczania kont)
    name = body.username.strip().lower()[:200]
    window = settings.login_lock_minutes * 60
    keys = (
        (f"login:{name}|{ip_key}", settings.login_max_failures),
        (f"login:{name}", settings.login_max_failures * ACCOUNT_FACTOR),
    )
    if not body.domain and any(_throttle(request).blocked(k, n, window) for k, n in keys):
        _throttle(request).failure(ip_key, IP_FAILURES[1])
        raise DomainError(
            "auth.locked",
            f"Za dużo błędnych prób. Spróbuj za {settings.login_lock_minutes} minut.",
            status_code=429,
        )
    try:
        if body.domain:
            token, user = await _domain_login(request, s, body)
        else:
            token, user = await sessions.login(
                s, settings, body.username, body.password, account_factor=ACCOUNT_FACTOR
            )
    except DomainError as exc:
        if exc.code in ("auth.required", "auth.locked"):
            _throttle(request).failure(ip_key, IP_FAILURES[1])
        if exc.code == "auth.required" and not body.domain:
            for key, _limit in keys:
                _throttle(request).failure(key, window)
        audit.record(
            s,
            action="user.login_failed",
            actor_type=audit.ActorType.USER,
            outcome="failure",
            target_type="user",
            data={"username": body.username[:80], "code": exc.code, "domain": body.domain},
            ip=client_ip(request),
        )
        await s.commit()
        raise
    audit.record(
        s,
        action="user.login",
        actor_type=audit.ActorType.USER,
        actor_id=user.id,
        target_type="user",
        target_id=user.id,
        data={"domain": body.domain},
        ip=client_ip(request),
    )
    await s.commit()
    response.set_cookie(
        COOKIE,
        token,
        max_age=settings.session_hours * 3600,
        httponly=True,
        samesite="lax",
        secure=settings.secure_cookies,
        path="/",
    )
    principal = await service.principal_for(s, user)
    if body.domain:
        principal = replace(principal, must_change_password=False)
    return {**_me(principal, True), **({"token": token} if body.bearer else {})}


@router.post("/auth/logout", status_code=204)
async def logout(
    request: Request, response: Response, s: AsyncSession = Depends(db_session)
) -> None:
    await sessions.logout(s, get_container(request).settings, session_token(request))
    await s.commit()
    response.delete_cookie(COOKIE, path="/")


@router.post("/auth/password", status_code=204)
async def change_password(
    body: PasswordIn,
    request: Request,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> None:
    user = await _get_user(s, p.user_id)
    settings = get_container(request).settings
    await sessions.change_password(
        s, user, body.current_password, body.new_password, session_token(request), settings
    )
    audit.record(
        s,
        action="user.password_change",
        actor_type=audit.ActorType.USER,
        actor_id=p.user_id,
        target_type="user",
        target_id=p.user_id,
    )
    await s.commit()


class ProviderIn(BaseModel):
    """Zapis częściowy: tylko przysłane pola. ``client_secret`` pusty usuwa sekret."""

    enabled: bool | None = None
    kind: Literal["ldap", "oidc"] | None = None
    domain: str | None = Field(default=None, max_length=120, pattern=r"^[\w. -]*$")
    default_role: str | None = Field(default=None, max_length=36)
    url: str | None = Field(default=None, max_length=300)
    user_template: str | None = Field(default=None, max_length=300)
    base_dn: str | None = Field(default=None, max_length=300)
    issuer: str | None = Field(default=None, max_length=300)
    client_id: str | None = Field(default=None, max_length=200)
    client_secret: str | None = Field(default=None, max_length=1000)
    ca_cert: str | None = Field(default=None, max_length=20000)


@router.get("/auth/provider")
async def get_provider(
    _: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return idp.to_dict(await idp.get_row(s))


@router.put("/auth/provider")
async def put_provider(
    body: ProviderIn, p: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    row, changed = await idp.save(s, body.model_dump(mode="json", exclude_none=True))
    audit.record(
        s,
        action="identity_provider.update",
        actor_type=audit.ActorType.USER,
        actor_id=p.user_id,
        target_type="identity_provider",
        target_id=row.id,
        data={"fields": changed, "enabled": row.enabled, "domain": row.domain},
    )
    out = idp.to_dict(row)
    await s.commit()
    return out


@router.post("/auth/provider/test", status_code=204)
async def test_provider(
    request: Request,
    kind: Literal["ldap", "oidc"] | None = None,
    _: Principal = Depends(manage_users),
    s: AsyncSession = Depends(db_session),
) -> None:
    """``kind`` sprawdza ustawienia drugiego rodzaju, zanim się na niego przełączymy."""
    row = await idp.get_row(s)
    if row is None:
        raise DomainError(
            "identity.bad_provider", "Najpierw uzupełnij konfigurację.", status_code=422
        )
    cfg = idp.snapshot(row)
    if kind:
        cfg = replace(cfg, kind=kind)
    await s.commit()
    await idp.check(cfg, get_container(request).http)


# --- poczta i link do ustawienia hasła ----------------------------------------------------------


class MailIn(BaseModel):
    """Zapis częściowy: tylko przysłane pola."""

    host: str | None = Field(default=None, max_length=200)
    port: int | None = Field(default=None, ge=1, le=65535)
    security: Literal["starttls", "ssl", "none"] | None = None
    username: str | None = Field(default=None, max_length=254)
    #: pusty odłącza poświadczenie
    credential_id: str | None = Field(default=None, max_length=36)
    from_address: str | None = Field(default=None, max_length=254)
    from_name: str | None = Field(default=None, max_length=120)
    app_url: str | None = Field(default=None, max_length=300)
    agent_domains: str | None = Field(default=None, max_length=1000)
    ca_cert: str | None = Field(default=None, max_length=20000)
    self_reset: bool | None = None
    #: poczekalnia wiadomości agentów w minutach (0 = wychodzą od razu)
    hold_minutes: int | None = Field(default=None, ge=0, le=1440)


class MailTestIn(BaseModel):
    to: str = Field(min_length=3, max_length=254)


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class NewPasswordIn(TokenIn):
    new_password: str = Field(min_length=1, max_length=200)


class ForgotIn(BaseModel):
    login: str = Field(min_length=1, max_length=254)
    #: język ekranu logowania, w nim pójdzie wiadomość
    locale: str = Field(default="", max_length=16)


class TemplateTextIn(BaseModel):
    subject: str | None = Field(default=None, max_length=1000)
    body: str | None = Field(default=None, max_length=50_000)


class MailDesignIn(BaseModel):
    logo_id: str | None = Field(default=None, max_length=36)
    header_id: str | None = Field(default=None, max_length=36)
    color: str | None = Field(default=None, max_length=20)
    footer: str | None = Field(default=None, max_length=20_000)
    agent_frame: bool | None = None
    templates: dict[str, TemplateTextIn] | None = Field(default=None, max_length=10)


#: klucze z ``mail.TEMPLATES``
TemplateKey = Literal["welcome", "password", "guest_welcome", "guest_code"]


class MailPreviewIn(BaseModel):
    template: TemplateKey
    locale: str = Field(default="", max_length=16)
    theme: Literal["light", "dark"] = "light"


class MailDesignTestIn(BaseModel):
    template: TemplateKey
    locale: str = Field(default="", max_length=16)
    to: str = Field(min_length=3, max_length=254)


def _limit(request: Request, name: str) -> None:
    limiters: dict[str, RateLimiter] = getattr(request.app.state, "password_limits", None) or {}
    request.app.state.password_limits = limiters
    limiter = limiters.setdefault(name, RateLimiter(*_LIMITS[name]))
    if not limiter.allow(client_ip(request) or "?"):
        raise DomainError(
            "auth.too_many", "Za dużo prób. Spróbuj ponownie za kilka minut.", status_code=429
        )


async def _mail_out(
    container: Container, s: AsyncSession, row: mail.MailSettings | None
) -> dict[str, Any]:
    out = mail.to_dict(row)
    out["credential"] = await container.mail_auth.describe(s, out["credential_id"])
    return out


@router.get("/auth/mail")
async def get_mail(
    request: Request, _: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return await _mail_out(get_container(request), s, await mail.get_row(s))


@router.put("/auth/mail")
async def put_mail(
    body: MailIn,
    request: Request,
    p: Principal = Depends(manage_users),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    container = get_container(request)
    if body.credential_id:
        await container.mail_auth.check(s, p, body.credential_id)
    row, changed = await mail.save(s, body.model_dump(exclude_none=True))
    audit.record(
        s,
        action="mail_settings.update",
        actor_type=audit.ActorType.USER,
        actor_id=p.user_id,
        target_type="mail_settings",
        target_id=row.id,
        data={"fields": changed},
    )
    out = await _mail_out(container, s, row)
    await s.commit()
    return out


async def _post(
    container: Container,
    cfg: mail.MailConfig,
    to: str,
    subject: str,
    text: str,
    rich: mail.Rich | None = None,
) -> None:
    """Wysyłka z logowaniem wskazanym poświadczeniem (bez niego serwer przyjmuje bez logowania)."""
    auth = None
    if cfg.credential_id:
        auth = await container.mail_auth.resolve(cfg.credential_id, cfg.mailbox)
    await mail.send(cfg, container.http.policy, to, subject, text, auth, rich=rich)


@router.post("/auth/mail/test", status_code=204)
async def test_mail(
    body: MailTestIn,
    request: Request,
    _: Principal = Depends(manage_users),
    s: AsyncSession = Depends(db_session),
) -> None:
    cfg = await mail.load(s)
    await s.commit()  # nie trzymamy transakcji, gdy czekamy na serwer poczty
    await _post(
        get_container(request),
        cfg,
        body.to,
        "XBPM: wiadomość testowa",
        "Konfiguracja poczty w XBPM działa.\n",
    )


async def _design_out(container: Container, s: AsyncSession, design: mail.Design) -> dict[str, Any]:
    return {
        "design": asdict(design),
        "default_color": mail.DEFAULT_COLOR,
        "company_logo_id": await container.mail_content.company_logo(s),
        "main_language": await container.mail_content.main_language(s),
        "templates": [
            {
                "key": t.key,
                "variables": list(t.variables),
                "required": list(t.required),
                "defaults": {
                    locale: {"subject": text.subject, "body": text.body}
                    for locale, text in t.builtin.items()
                },
            }
            for t in mail.TEMPLATES.values()
        ],
    }


@router.get("/auth/mail/design")
async def get_mail_design(
    request: Request, _: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    out = await _design_out(get_container(request), s, await mail.load_design(s))
    await s.commit()  # pierwszy odczyt języków dosiewa wbudowane
    return out


@router.put("/auth/mail/design")
async def put_mail_design(
    body: MailDesignIn,
    request: Request,
    p: Principal = Depends(manage_users),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    design, changed = await mail.save_design(s, body.model_dump(exclude_none=True))
    audit.record(
        s,
        action="mail_design.update",
        actor_type=audit.ActorType.USER,
        actor_id=p.user_id,
        target_type="mail_settings",
        target_id="default",
        data={"fields": changed},
    )
    out = await _design_out(get_container(request), s, design)
    await s.commit()
    return out


async def _sample(
    container: Container, s: AsyncSession, key: str, locale: str, theme: str = ""
) -> mail.Composed:
    """Wiadomość ze zmyślonymi danymi, do podglądu i próby."""
    cfg = await mail.load(s)
    locale = locale or await container.mail_content.main_language(s)
    values = mail.sample_values(locale, cfg.app_url)
    return await container.mail_content.compose(s, key, values, [locale], theme=theme)


@router.post("/auth/mail/design/preview")
async def preview_mail(
    body: MailPreviewIn,
    request: Request,
    _: Principal = Depends(manage_users),
    s: AsyncSession = Depends(db_session),
) -> dict[str, str]:
    composed = await _sample(get_container(request), s, body.template, body.locale, body.theme)
    await s.commit()
    return {"subject": composed.subject, "html": composed.preview_html(), "text": composed.text}


@router.post("/auth/mail/design/test", status_code=204)
async def test_mail_design(
    body: MailDesignTestIn,
    request: Request,
    _: Principal = Depends(manage_users),
    s: AsyncSession = Depends(db_session),
) -> None:
    container = get_container(request)
    cfg = await mail.load(s)
    composed = await _sample(container, s, body.template, body.locale)
    await s.commit()  # nie trzymamy transakcji, gdy czekamy na serwer poczty
    await _post(container, cfg, body.to, composed.subject, composed.text, composed.rich)


async def _links_config(s: AsyncSession) -> mail.MailConfig:
    cfg = await mail.load(s)
    if not cfg.can_send_links:
        raise DomainError(
            "identity.mail_missing",
            "Uzupełnij serwer SMTP, adres nadawcy i adres aplikacji w Ustawieniach, w zakładce Poczta.",
            status_code=400,
        )
    return cfg


async def _send_link(
    container: Container,
    s: AsyncSession,
    cfg: mail.MailConfig,
    user: User,
    hours: int,
    locale: str = "",
    template: str = "password",
) -> None:
    """Zapisuje link i wysyła go poza transakcją. Nieudana wysyłka unieważnia link."""
    address = passwords.ensure_can_receive(user)
    token = await passwords.issue(s, container.settings, user, hours)
    content = container.mail_content
    values = {
        "nazwa": user.display_name,
        "login": address,
        "link": f"{cfg.app_url}{passwords.PAGE_PATH}#{token}",
        "ważny do": content.when(
            utcnow() + timedelta(hours=hours), locale or await content.main_language(s)
        ),
    }
    composed = await content.compose(s, template, values, [locale])
    await s.commit()
    try:
        await _post(container, cfg, address, composed.subject, composed.text, composed.rich)
    except DomainError:
        await passwords.revoke(s, container.settings, token)
        await s.commit()
        raise


@router.post("/users/{user_id}/password-link", status_code=204)
async def send_password_link(
    user_id: str,
    request: Request,
    p: Principal = Depends(manage_users),
    s: AsyncSession = Depends(db_session),
) -> None:
    cfg = await _links_config(s)
    user = await _get_user(s, user_id)
    await _ensure_manageable(s, p, user)
    await _send_link(get_container(request), s, cfg, user, passwords.ADMIN_HOURS)
    _audit(s, p, "user.password_link", user)
    await s.commit()


async def _forgot(container: Container, login_name: str, ip: str | None, locale: str) -> None:
    """Działa po wysłaniu odpowiedzi, więc czas żądania nie zdradza, czy konto istnieje."""
    async with container.db.sessionmaker() as s:
        cfg = await mail.load(s)
        if not (cfg.self_reset and cfg.can_send_links):
            return
        user = await sessions.find_by_login(s, login_name)
        if user is None or not user.is_active or user.auth_source != "local" or not user.email:
            return
        if await passwords.recently_issued(s, user.id):
            return
        try:
            await _send_link(container, s, cfg, user, passwords.SELF_HOURS, locale)
        except DomainError as exc:
            log.warning("Nie wysłano linku do hasła: %s %s", exc.code, exc.technical)
            return
        audit.record(
            s,
            action="user.password_forgot",
            actor_type=audit.ActorType.USER,
            actor_id=user.id,
            target_type="user",
            target_id=user.id,
            ip=ip,
        )
        await s.commit()


@router.post("/auth/forgot", status_code=204)
async def forgot_password(body: ForgotIn, request: Request, tasks: BackgroundTasks) -> None:
    """Publiczne. Zawsze ta sama odpowiedź, żeby nie dało się sprawdzać, kto ma konto."""
    _limit(request, "forgot")
    tasks.add_task(_forgot, get_container(request), body.login, client_ip(request), body.locale)


@router.post("/auth/password-link/check")
async def check_password_link(
    body: TokenIn, request: Request, s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Publiczne: czy link jest ważny i dla jakiego loginu (pokazuje go strona ustawiania hasła)."""
    _limit(request, "link")
    user, row = await passwords.find(s, get_container(request).settings, body.token)
    return {"login": user.email or user.username, "expires_at": row.expires_at}


@router.post("/auth/password-link/use", status_code=204)
async def use_password_link(
    body: NewPasswordIn, request: Request, s: AsyncSession = Depends(db_session)
) -> None:
    """Publiczne: ustawia hasło z linku. Nie loguje, użytkownik robi to sam nowym hasłem."""
    _limit(request, "link")
    user = await passwords.consume(
        s, get_container(request).settings, body.token, body.new_password
    )
    audit.record(
        s,
        action="user.password_set_by_link",
        actor_type=audit.ActorType.USER,
        actor_id=user.id,
        target_type="user",
        target_id=user.id,
        ip=client_ip(request),
    )
    await s.commit()


# --- użytkownicy --------------------------------------------------------------------------------


class UserIn(BaseModel):
    #: można pominąć, gdy jest e-mail (nazwa powstaje z adresu)
    username: str = Field(default="", max_length=80, pattern=r"^([a-zA-Z0-9._-]{2,})?$")
    email: str = Field(default="", max_length=254)
    display_name: str = Field(default="", max_length=160)
    roles: list[str] = Field(default_factory=lambda: [Role.EXECUTOR.value], max_length=20)
    password: str | None = Field(default=None, max_length=200)
    domain_only: bool = False
    #: zamiast hasła tymczasowego wyślij e-mail z linkiem do ustawienia hasła
    send_link: bool = False


class RolesIn(BaseModel):
    roles: list[str] = Field(max_length=20)


class UserUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=160)
    #: pusty usuwa adres
    email: str | None = Field(default=None, max_length=254)
    domain_only: bool | None = None
    is_active: bool | None = None
    #: nowy szablon ról (nadpisuje uprawnienia ustawione ręcznie)
    roles: list[str] | None = Field(default=None, max_length=20)
    #: zestaw uprawnień konta (zastępuje szablon ról)
    permissions: list[str] | None = None
    #: true: uprawnienia zawsze jak w roli, false: kopia zestawu z roli do ręcznej edycji
    sync_role: bool | None = None


async def _user(s: AsyncSession, u: User) -> dict[str, Any]:
    principal = await service.principal_for(s, u)
    return {
        "id": u.id,
        "username": u.username,
        "display_name": u.display_name,
        "email": u.email,
        #: konto połączone z osobą w domenie (logowanie domenowe zadziała także po wyłączeniu wymuszenia)
        "linked": bool(u.external_id),
        "is_active": u.is_active,
        "locked": bool(u.locked_until and u.locked_until > utcnow()),
        "has_password": bool(u.password_hash),
        "source": u.auth_source,
        "domain": u.auth_domain,
        "roles": sorted(principal.roles),
        "permissions": sorted(principal.permissions),
        "custom_permissions": u.custom_permissions,
        "must_change_password": u.must_change_password,
    }


def _audit(s: AsyncSession, actor: Principal, action: str, target: User, **data: Any) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="user",
        target_id=target.id,
        data={"username": target.username, **data},
    )


async def _ensure_grantable(s: AsyncSession, actor: Principal, roles: set[str]) -> None:
    """Nowo nadawane role nie mogą wykraczać poza uprawnienia nadającego (nieznane odrzuci serwis)."""
    permissions = await service.role_permissions(s, frozenset(roles))
    if Role.ADMINISTRATOR in roles:
        permissions |= {"*"}
    role_store.ensure_can_grant(actor, permissions)


async def _ensure_manageable(s: AsyncSession, actor: Principal, user: User) -> None:
    """Cudzego konta nie zmienia ktoś z mniejszymi uprawnieniami (hasłem czy e-mailem przejąłby je).

    Liczą się też uprawnienia konta wyłączonego, bo można je włączyć z powrotem."""
    if user.id == actor.user_id:
        return
    roles = await service.roles_of(s, user.id)
    if Role.ADMINISTRATOR.value in roles:
        held = frozenset({"*"})
    elif user.custom_permissions:
        held = frozenset(
            await s.scalars(
                select(UserPermission.permission).where(UserPermission.user_id == user.id)
            )
        )
    else:
        held = await service.role_permissions(s, roles)
    if not all(actor.can(permission) for permission in held):
        raise Forbidden("To konto ma uprawnienia, których nie masz, więc nie możesz go zmieniać.")


async def _get_user(s: AsyncSession, user_id: str) -> User:
    user = await s.get(User, user_id)
    if user is None:
        raise NotFound("użytkownik", user_id)
    return user


class RoleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=80)
    description: str = Field(default="", max_length=500)
    permissions: list[str] = Field(default_factory=list, max_length=100)


class RoleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    permissions: list[str] | None = Field(default=None, max_length=100)
    #: przywraca roli wbudowanej nazwę, opis i uprawnienia z programu
    reset: bool = False


def _role(role: role_store.RoleInfo, users: int = 0) -> dict[str, Any]:
    return {
        "role": role.key,
        "name": role.name,
        "description": role.description,
        "permissions": sorted(role.permissions),
        "builtin": role.builtin,
        "changed": role.changed,
        "locked": role.key == Role.ADMINISTRATOR,
        "deletable": role.key not in role_store.UNDELETABLE,
        "users": users,
    }


def _audit_role(s: AsyncSession, actor: Principal, action: str, key: str, **data: Any) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="role",
        target_id=key,
        data=data,
    )


@router.get("/role-options")
async def role_options(
    q: str = "",
    ids: str = "",
    assignable: Literal["all", "domain"] = "all",
    limit: int = Query(default=200, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Nazwy ról do wyboru (udostępnianie stron, źródeł wiedzy, konta), stronami i z szukaniem. Bez uprawnień.

    ``assignable=domain`` zostawia role, które mogą dostać nowe konta domenowe."""
    items = await role_store.list_roles(s)
    if assignable == "domain":
        items = [r for r in items if not role_store.is_administrative(r.permissions)]
    wanted = {i for i in ids.split(",") if i}
    if wanted:
        items = [r for r in items if r.key in wanted]
    needle = q.strip().lower()
    if needle:
        items = [r for r in items if needle in r.label.lower() or needle in r.key]
    return {
        "items": [
            {"id": r.key, "name": r.name, "builtin": r.builtin}
            for r in items[offset : offset + limit]
        ],
        "total": len(items),
    }


@router.get("/roles")
async def list_roles(
    _: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    counts = await role_store.user_counts(s)
    return {"items": [_role(r, counts.get(r.key, 0)) for r in await role_store.list_roles(s)]}


@router.get("/roles/{key}")
async def get_role(
    key: str, _: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    role = await role_store.get_role(s, key)
    return _role(role, (await role_store.user_counts(s)).get(key, 0))


@router.post("/roles", status_code=201)
async def create_role(
    body: RoleIn, p: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    role = await role_store.create_role(s, p, body.name, body.description, body.permissions)
    _audit_role(s, p, "role.create", role.key, name=role.name, permissions=sorted(role.permissions))
    await s.commit()
    return _role(role)


@router.patch("/roles/{key}")
async def update_role(
    key: str,
    body: RoleUpdate,
    p: Principal = Depends(manage_users),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    role = await role_store.update_role(
        s,
        p,
        key,
        name=body.name,
        description=body.description,
        permissions=body.permissions,
        reset=body.reset,
    )
    _audit_role(s, p, "role.update", key, permissions=sorted(role.permissions), reset=body.reset)
    out = _role(role, (await role_store.user_counts(s)).get(key, 0))
    await s.commit()
    return out


@router.delete("/roles/{key}", status_code=204)
async def delete_role(
    key: str, p: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> None:
    affected = await role_store.delete_role(s, p, key)
    _audit_role(s, p, "role.delete", key, users=affected)
    await s.commit()


@router.get("/permissions")
async def list_permissions(_: Principal = Depends(manage_users)) -> dict[str, Any]:
    return {
        "groups": [
            {"group": g, "permissions": [p.value for p in perms]}
            for g, perms in service.PERMISSION_GROUPS.items()
        ]
    }


@dataclass(frozen=True)
class _UserRow:
    """Konto jako wiersz stronicowanej listy (``app.core.listing``): tylko to, po czym się szuka i sortuje."""

    id: str
    name: str
    username: str
    email: str
    created_at: datetime
    folder_id: str | None = None

    @property
    def updated_at(self) -> datetime:
        return self.created_at

    def matches(self, needle: str) -> bool:
        return any(needle in text for text in (self.username, self.name.lower(), self.email))


@router.get("/users")
async def list_users(
    q: str = "",
    letter: str = "",
    limit: int = Query(default=listing.MAX_PAGE, ge=1, le=listing.MAX_PAGE),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(manage_users),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Strona kont po nazwie (kont mogą być tysiące): ``q`` = fragment nazwy, loginu albo e-maila, ``letter`` =
    pierwsza litera nazwy. ``total`` to wszyscy pasujący, ``letters`` litery pasujących z liczbą kont."""
    found = await s.execute(
        select(User.id, User.display_name, User.username, User.email, User.created_at)
    )
    rows = [_UserRow(i, name, login, email or "", at) for i, name, login, email, at in found]
    needle = q.strip().lower()
    page = listing.arrange(
        rows,
        match=(lambda r: r.matches(needle)) if needle else None,
        letter=letter,
        limit=limit,
        offset=offset,
    )
    ids = [r.id for r in page.items]
    users = {u.id: u for u in await s.scalars(select(User).where(User.id.in_(ids)))}
    return {
        "items": [await _user(s, users[i]) for i in ids],
        "total": page.total,
        "letters": page.letters,
    }


@router.get("/user-options")
async def user_options(
    _: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Co formularz konta może zaproponować: wysyłkę linku i wymuszenie logowania domenowego."""
    cfg = await mail.load(s)
    return {"mail_ready": cfg.can_send_links, "domain": await idp.enabled_domain(s)}


@router.get("/users/{user_id}")
async def get_user(
    user_id: str, _: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return await _user(s, await _get_user(s, user_id))


@router.post("/users", status_code=201)
async def create_user(
    body: UserIn,
    request: Request,
    p: Principal = Depends(manage_users),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Bez hasła w ciele konto dostaje hasło tymczasowe (wraca raz w odpowiedzi), chyba że ma dostać link
    e-mailem albo loguje się tylko przez domenę. Nieudana wysyłka nie cofa konta (``mail_error``)."""
    email = mail.normalize_address(body.email) if body.email.strip() else None
    if not body.username and not email:
        raise DomainError("identity.no_login", "Podaj adres e-mail albo login.", status_code=422)
    cfg: mail.MailConfig | None = None
    if body.send_link and not body.domain_only:
        cfg = await _links_config(s)
        if not email:
            raise DomainError(
                "identity.no_email", "Najpierw uzupełnij adres e-mail konta.", status_code=400
            )
    await _ensure_grantable(s, p, set(body.roles))
    user = await service.create_user(s, body.username, body.display_name, body.roles, email)
    temp: str | None = None
    if body.domain_only:
        await passwords.set_domain_only(s, user, True, p.user_id)
    elif body.password:
        await sessions.set_password(s, user, body.password)
        user.must_change_password = True
    elif cfg is None:
        temp = await sessions.reset_password(s, user)
    _audit(s, p, "user.create", user, roles=body.roles)
    await s.commit()
    extra: dict[str, Any] = {"temporary_password": temp} if temp else {}
    if cfg is not None:
        try:
            await _send_link(
                get_container(request),
                s,
                cfg,
                user,
                passwords.ADMIN_HOURS,
                template="welcome",
            )
        except DomainError as exc:
            extra["mail_error"] = exc.message
        else:
            _audit(s, p, "user.password_link", user)
            await s.commit()
            extra["link_sent"] = True
    return {**await _user(s, user), **extra}


@router.put("/users/{user_id}/roles")
async def set_roles(
    user_id: str,
    body: RolesIn,
    p: Principal = Depends(manage_users),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    await _ensure_manageable(s, p, await _get_user(s, user_id))
    await _ensure_grantable(s, p, set(body.roles) - await service.roles_of(s, user_id))
    roles = await service.set_roles(s, user_id, body.roles)
    if user_id != p.user_id:
        await sessions.end_sessions(s, user_id)
    _audit(s, p, "user.update", await _get_user(s, user_id), roles=sorted(roles))
    await s.commit()
    return {"id": user_id, "roles": sorted(roles)}


@router.patch("/users/{user_id}")
async def update_user(
    user_id: str,
    body: UserUpdate,
    p: Principal = Depends(manage_users),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    user = await _get_user(s, user_id)
    await _ensure_manageable(s, p, user)
    changed: list[str] = []
    if body.display_name is not None:
        user.display_name = body.display_name.strip() or user.username
        changed.append("display_name")
    if body.email is not None:
        email = mail.normalize_address(body.email) if body.email.strip() else None
        if email != user.email:
            if email:
                await service.ensure_email_free(s, email, user.id)
            user.email = email
            await sessions.forget_links(s, user.id)  # link ze starego adresu przestaje działać
            changed.append("email")
    if body.domain_only is not None and body.domain_only != (user.auth_source == "domain"):
        await passwords.set_domain_only(s, user, body.domain_only, p.user_id)
        changed.append("domain_only")
    if body.is_active is not None and body.is_active != user.is_active:
        if not body.is_active:
            if user_id == p.user_id:
                raise DomainError(
                    "identity.self_disable", "Nie możesz wyłączyć własnego konta.", status_code=400
                )
            await service.ensure_not_last_admin(s, user_id)
            await sessions.end_sessions(s, user_id)
            await sessions.forget_links(s, user_id)
        user.is_active = body.is_active
        changed.append("is_active")
    if body.roles is not None:
        if user_id == p.user_id and Role.ADMINISTRATOR not in body.roles:
            raise DomainError(
                "identity.self_demote",
                "Nie możesz odebrać sobie roli administratora.",
                status_code=400,
            )
        await _ensure_grantable(s, p, set(body.roles) - await service.roles_of(s, user_id))
        await service.set_roles(s, user_id, body.roles)
        changed.append("roles")
    if body.permissions is not None:
        held = (await service.principal_for(s, user)).permissions
        role_store.ensure_can_grant(p, set(body.permissions) & service.KNOWN_PERMISSIONS - held)
        await service.set_permissions(s, user_id, body.permissions)
        changed.append("permissions")
    if body.sync_role is not None and body.sync_role == user.custom_permissions:
        if body.sync_role:  # powrót do roli może dać więcej niż konto ma teraz
            held = (await service.principal_for(s, user)).permissions
            granted = await service.role_permissions(s, await service.roles_of(s, user_id))
            role_store.ensure_can_grant(p, granted - held)
        await service.set_role_sync(s, user_id, body.sync_role)
        changed.append("sync_role")
    if {"roles", "permissions", "sync_role"} & set(changed) and user_id != p.user_id:
        await sessions.end_sessions(s, user_id)
    await s.flush()
    _audit(s, p, "user.update", user, fields=changed)
    out = await _user(s, user)
    await s.commit()
    return out


@router.post("/users/{user_id}/unlock", status_code=204)
async def unlock_user(
    user_id: str,
    request: Request,
    p: Principal = Depends(manage_users),
    s: AsyncSession = Depends(db_session),
) -> None:
    user = await _get_user(s, user_id)
    await _ensure_manageable(s, p, user)
    user.failed_logins = 0
    user.locked_until = None
    for name in {user.username, user.email or ""} - {""}:
        _throttle(request).clear_prefix(f"login:{name.lower()}")
    _audit(s, p, "user.unlock", user)
    await s.commit()


@router.post("/users/{user_id}/reset-password")
async def reset_password(
    user_id: str, p: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Hasło tymczasowe wraca raz w odpowiedzi i nie trafia do audytu ani logów."""
    if user_id == p.user_id:
        raise DomainError(
            "identity.self_reset", "Własne hasło zmieniasz w profilu.", status_code=400
        )
    user = await _get_user(s, user_id)
    await _ensure_manageable(s, p, user)
    temp = await sessions.reset_password(s, user)
    _audit(s, p, "user.reset_password", user)
    await s.commit()
    return {"temporary_password": temp}


class SetPasswordIn(BaseModel):
    password: str = Field(min_length=1, max_length=200)


@router.post("/users/{user_id}/password", status_code=204)
async def set_user_password(
    user_id: str,
    body: SetPasswordIn,
    p: Principal = Depends(manage_users),
    s: AsyncSession = Depends(db_session),
) -> None:
    """Hasło nadane przez administratora. Po zalogowaniu nim użytkownik musi ustawić własne."""
    if user_id == p.user_id:
        raise DomainError(
            "identity.self_reset", "Własne hasło zmieniasz w profilu.", status_code=400
        )
    user = await _get_user(s, user_id)
    await _ensure_manageable(s, p, user)
    await sessions.set_password(s, user, body.password)
    user.must_change_password = True
    await sessions.end_sessions(s, user_id)
    _audit(s, p, "user.password_set", user)
    await s.commit()


# --- foldery -----------------------------------------------------------------------------------


class FolderIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    #: każdy rodzaj zasobów ma własne drzewo folderów
    scope: Literal[
        "agents",
        "processes",
        "skills",
        "knowledge",
        "services",
        "credentials",
        "mcp",
        "triggers",
        "objects",
        "pages",
        "forms",
        "guides",
        "library",
        "results",
    ]
    parent_id: str | None = Field(default=None, max_length=36)


class FolderUpdate(BaseModel):
    """Zmiana nazwy i/albo przeniesienie (``parent_id`` albo ``to_root``)."""

    name: str | None = Field(default=None, min_length=1, max_length=60)
    parent_id: str | None = Field(default=None, max_length=36)
    to_root: bool = False


@router.get("/folders")
async def list_folders(
    scope: str | None = None,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    return {"items": [folders.to_dict(f, p) for f in await folders.list_for(s, p, scope)]}


@router.post("/folders", status_code=201)
async def create_folder(
    body: FolderIn, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    folder = await folders.create(s, p, body.name, body.scope, body.parent_id)
    await s.commit()
    return folders.to_dict(folder, p)


@router.put("/folders/{folder_id}")
async def update_folder(
    folder_id: str,
    body: FolderUpdate,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    folder = await folders.update(
        s, p, folder_id, name=body.name, parent_id=body.parent_id, to_root=body.to_root
    )
    await s.commit()
    return folders.to_dict(folder, p)


@router.delete("/folders/{folder_id}", status_code=204)
async def delete_folder(
    folder_id: str, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> None:
    """Usuwa folder; jego zasoby wracają do katalogu głównego (nic poza folderem nie jest usuwane)."""
    await folders.delete(s, p, folder_id)
    await s.commit()


# --- grupy użytkowników --------------------------------------------------------------------------


class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=300)
    user_ids: list[str] = Field(default_factory=list, max_length=groups.MAX_MEMBERS)


class GroupUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=300)
    user_ids: list[str] | None = Field(default=None, max_length=groups.MAX_MEMBERS)


def _audit_group(s: AsyncSession, actor: Principal, action: str, group: Any) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="group",
        target_id=group.id,
        data={"name": group.name},
    )


@router.get("/groups")
async def list_groups(
    q: str = "",
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(manage_users),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    return await groups.find(s, q, limit, offset)


@router.get("/groups/{group_id}")
async def get_group(
    group_id: str, _: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return await groups.to_dict(s, await groups.get(s, group_id), members=True)


@router.post("/groups", status_code=201)
async def create_group(
    body: GroupIn, p: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    group = await groups.create(s, body.name, body.description, body.user_ids)
    _audit_group(s, p, "group.create", group)
    out = await groups.to_dict(s, group, members=True)
    await s.commit()
    return out


@router.patch("/groups/{group_id}")
async def update_group(
    group_id: str,
    body: GroupUpdate,
    p: Principal = Depends(manage_users),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    group = await groups.update(
        s, group_id, name=body.name, description=body.description, user_ids=body.user_ids
    )
    _audit_group(s, p, "group.update", group)
    out = await groups.to_dict(s, group, members=True)
    await s.commit()
    return out


@router.delete("/groups/{group_id}", status_code=204)
async def delete_group(
    group_id: str, p: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> None:
    group = await groups.delete_group(s, group_id)
    _audit_group(s, p, "group.delete", group)
    await s.commit()
