# SPDX-License-Identifier: LicenseRef-ABPM
"""Wysyłka poczty przez istniejące konto SMTP (XBPM nie jest serwerem poczty).

Logowanie (Poświadczenie z sejfu: hasło albo token XOAUTH2) idzie tylko po zweryfikowanym TLS; bez szyfrowania wolno łączyć się wyłącznie z serwerem na tej
samej maszynie. Adres serwera przechodzi tę samą kontrolę co inne połączenia wychodzące (metadane chmury i
link-local zablokowane), a połączenie idzie pod sprawdzony adres IP.
"""

from __future__ import annotations

import asyncio
import ipaddress
import re
import smtplib
import socket
import ssl
from dataclasses import dataclass, field, replace
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from typing import TYPE_CHECKING, Any, Protocol
from urllib.parse import urlsplit

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import world
from app.core.db import utcnow
from app.core.errors import DomainError
from app.core.outbound import OutboundDenied, OutboundPolicy
from modules.mail.models import MailSettings

if TYPE_CHECKING:
    from modules.mail.render import Rich

ROW_ID = "default"
TIMEOUT = 20.0
MAX_RECIPIENTS = 20
SECURITY = ("starttls", "ssl", "none")
TEXT_KEYS = (
    "host",
    "username",
    "from_address",
    "from_name",
    "app_url",
    "ca_cert",
    "credential_id",
    "agent_domains",
)
#: po zmianie któregoś z nich poświadczenie trzeba wskazać ponownie
DESTINATION_KEYS = ("host", "port", "security", "ca_cert")
_ADDRESS = re.compile(
    r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+"
)
_HOST = re.compile(r"[A-Za-z0-9._:-]+")
_DOMAIN = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+")


def _invalid(reason: str) -> DomainError:
    return DomainError("mail.bad_config", reason, status_code=422)


def normalize_address(value: str) -> str:
    """Adres e-mail małymi literami; ``mail.bad_address``, gdy to nie jest pojedynczy adres."""
    address = value.strip().lower()
    if len(address) > 254 or not _ADDRESS.fullmatch(address):
        raise DomainError("mail.bad_address", "Podaj poprawny adres e-mail.", status_code=422)
    return address


@dataclass(frozen=True)
class MailAuth:
    """Dane logowania do skrzynki, żyją tylko w pamięci na czas wysyłki."""

    username: str
    password: str = field(default="", repr=False)
    #: niepusty = logowanie XOAUTH2 zamiast hasła
    token: str = field(default="", repr=False)


class MailAuthPort(Protocol):
    """Poświadczenia z sejfu. Implementacja w ``app/mail_auth.py``; ``principal`` to ``identity.Principal``."""

    #: rodzaje poświadczeń, którymi da się zalogować do skrzynki
    kinds: tuple[str, ...]

    async def check(self, s: AsyncSession, principal: Any, credential_id: str) -> None: ...

    async def describe(self, s: AsyncSession, credential_id: str) -> dict[str, str] | None: ...

    async def resolve(self, credential_id: str, mailbox: str) -> MailAuth: ...


@dataclass(frozen=True)
class MailConfig:
    host: str = ""
    port: int = 587
    security: str = "starttls"
    #: konto skrzynki dla XOAUTH2 (puste = adres nadawcy); przy „Login i hasło” login jest w poświadczeniu
    username: str = ""
    credential_id: str = ""
    from_address: str = ""
    from_name: str = ""
    app_url: str = ""
    ca_cert: str = ""
    self_reset: bool = False
    #: domeny, do których agent może wysłać e-mail (po przecinku, ``*`` = wszystkie, puste = domena nadawcy)
    agent_domains: str = ""
    #: poczekalnia (A41): ile minut wiadomość agenta czeka przed wysłaniem (0 = wychodzi od razu)
    hold_minutes: int = 0

    @property
    def agent_domain_list(self) -> list[str]:
        found = [d.strip().lower().lstrip("@") for d in self.agent_domains.split(",") if d.strip()]
        if found:
            return found
        return [self.from_address.rsplit("@", 1)[-1].lower()] if "@" in self.from_address else []

    def agent_may_write_to(self, address: str) -> bool:
        """Agent pisze tylko do adresów z dozwolonych domen (także subdomen), żeby nie wysyłał danych na zewnątrz."""
        domains = self.agent_domain_list
        if "*" in domains:
            return True
        host = address.strip().lower().rsplit("@", 1)[-1]
        return any(host == d or host.endswith(f".{d}") for d in domains)

    @property
    def mailbox(self) -> str:
        return self.username or self.from_address

    @property
    def can_send(self) -> bool:
        return bool(self.host and self.from_address)

    @property
    def can_send_links(self) -> bool:
        """Link w wiadomości buduje się z adresu aplikacji z konfiguracji, nigdy z nagłówka żądania."""
        return self.can_send and bool(self.app_url)


async def get_row(s: AsyncSession) -> MailSettings | None:
    return await s.get(MailSettings, ROW_ID)


def _config(row: MailSettings | None) -> MailConfig:
    if row is None:
        return MailConfig()
    data = row.config
    return MailConfig(
        **{k: str(data.get(k, "")) for k in TEXT_KEYS},
        port=int(data.get("port", 587)),
        security=str(data.get("security", "starttls")),
        self_reset=bool(data.get("self_reset", False)),
        hold_minutes=int(data.get("hold_minutes", 0)),
    )


async def load(s: AsyncSession) -> MailConfig:
    return _config(await get_row(s))


def to_dict(row: MailSettings | None) -> dict[str, Any]:
    cfg = _config(row)
    return {
        **{k: getattr(cfg, k) for k in TEXT_KEYS},
        "port": cfg.port,
        "security": cfg.security,
        "self_reset": cfg.self_reset,
        "hold_minutes": cfg.hold_minutes,
        "can_send": cfg.can_send,
        "can_send_links": cfg.can_send_links,
    }


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _tls(ca_cert: str) -> ssl.SSLContext:
    try:
        return ssl.create_default_context(cadata=ca_cert or None)
    except (ssl.SSLError, ValueError) as exc:
        raise _invalid("Certyfikat CA musi być w formacie PEM.") from exc


def _validate(cfg: MailConfig) -> None:
    """Sprawdza to, co wpisano. Pola mogą być jeszcze puste (formularz zapisuje po jednym)."""
    # jeden dwukropek to dopisany port, kilka to adres IPv6
    if cfg.host and (not _HOST.fullmatch(cfg.host) or cfg.host.count(":") == 1):
        raise _invalid("Podaj sam adres serwera, np. smtp.firma.pl (port jest w osobnym polu).")
    if cfg.security not in SECURITY:
        raise _invalid("Nieznany rodzaj szyfrowania.")
    if cfg.security == "none" and cfg.host and not _is_loopback(cfg.host):
        raise _invalid("Bez szyfrowania można łączyć się tylko z serwerem na tej samej maszynie.")
    if not 1 <= cfg.port <= 65535:
        raise _invalid("Port musi być liczbą od 1 do 65535.")
    if cfg.from_address:
        normalize_address(cfg.from_address)
    if any(c in cfg.from_name for c in "\r\n"):
        raise _invalid("Nazwa nadawcy musi być w jednej linii.")
    if cfg.app_url:
        url = urlsplit(cfg.app_url)
        if url.scheme not in ("http", "https") or not url.hostname or url.username:
            raise _invalid("Podaj adres aplikacji, np. https://xbpm.firma.pl.")
        if url.query or url.fragment:
            raise _invalid("Adres aplikacji nie może zawierać znaków ? ani #.")
        if url.scheme == "http" and not _is_loopback(url.hostname):
            raise _invalid("Adres aplikacji musi zaczynać się od https://.")
    for domain in cfg.agent_domain_list if cfg.agent_domains.strip() else []:
        if domain != "*" and not _DOMAIN.fullmatch(domain):
            raise _invalid(
                f"Popraw domenę „{domain}”, np. firma.pl (kilka po przecinku, * = wszystkie)."
            )
    _tls(cfg.ca_cert)


async def save(s: AsyncSession, changes: dict[str, Any]) -> tuple[MailSettings, list[str]]:
    """Zapis częściowy. Pusty ``credential_id`` odłącza poświadczenie. Czy wolno je wskazać, sprawdza wywołujący."""
    row = await get_row(s)
    if row is None:
        row = MailSettings(id=ROW_ID, config={})
        s.add(row)
    before = to_dict(row)
    config = dict(row.config)
    for key in TEXT_KEYS:
        if key in changes:
            config[key] = str(changes[key]).strip()
    if "app_url" in changes:
        config["app_url"] = str(config["app_url"]).rstrip("/")
    for key in ("port", "security", "self_reset", "hold_minutes"):
        if key in changes:
            config[key] = changes[key]
    # sekret poświadczenia wybrano dla konkretnego serwera: po jego zmianie nie wolno go wysłać gdzie indziej
    moved = any(config.get(k, before[k]) != before[k] for k in DESTINATION_KEYS)
    if moved and "credential_id" not in changes:
        config["credential_id"] = ""
    row.config = config
    _validate(_config(row))
    row.updated_at = utcnow()
    await s.flush()
    after = to_dict(row)
    changed = [k for k in after if after[k] != before[k]]
    return row, changed


class _Plain(smtplib.SMTP):
    """Łączy się ze sprawdzonym adresem IP, a nazwa serwera zostaje dla TLS."""

    def __init__(self, host: str, address: str) -> None:
        super().__init__(timeout=TIMEOUT)
        self._host = host
        self.address = address

    def _get_socket(self, host: str, port: int, timeout: float) -> socket.socket:
        return socket.create_connection((self.address, port), timeout)


class _Implicit(_Plain):
    def __init__(self, host: str, address: str, context: ssl.SSLContext) -> None:
        super().__init__(host, address)
        self.context = context

    def _get_socket(self, host: str, port: int, timeout: float) -> socket.socket:
        raw = super()._get_socket(host, port, timeout)
        return self.context.wrap_socket(raw, server_hostname=self._host)


def _authenticate(client: smtplib.SMTP, auth: MailAuth) -> None:
    if not auth.token:
        client.login(auth.username, auth.password)
        return
    client.ehlo_or_helo_if_needed()
    line = f"user={auth.username}\x01auth=Bearer {auth.token}\x01\x01"
    # po odmowie serwer pyta jeszcze raz (opis błędu): odpowiadamy pustą linią i dostajemy 535
    client.auth("XOAUTH2", lambda challenge=None: "" if challenge else line)


def _deliver(
    cfg: MailConfig, address: str, message: EmailMessage | None, auth: MailAuth | None
) -> None:
    context = _tls(cfg.ca_cert)
    client = (
        _Implicit(cfg.host, address, context)
        if cfg.security == "ssl"
        else _Plain(cfg.host, address)
    )
    try:
        code, reply = client.connect(cfg.host, cfg.port)
        if code != 220:
            raise smtplib.SMTPConnectError(code, reply)
        if cfg.security == "starttls":
            client.starttls(
                context=context
            )  # bez STARTTLS po stronie serwera: błąd, nie jawny tekst
        if auth:
            _authenticate(client, auth)
        if message is not None:
            client.send_message(message)
    finally:
        client.close()


class MailRefused(DomainError):
    """Serwer odmówił przed przyjęciem treści, więc wiadomość na pewno nie wyszła."""


def maybe_sent(exc: BaseException) -> bool:
    """Czy po tym błędzie wiadomość mogła wyjść. Pozostałe błędy ``mail.*`` powstają przed połączeniem."""
    if isinstance(exc, MailRefused):
        return False
    return not isinstance(exc, DomainError) or exc.code == "mail.send_failed"


def _failed(reason: str, exc: Exception, *, refused: bool = False) -> DomainError:
    return (MailRefused if refused else DomainError)(
        "mail.send_failed",
        f"Nie udało się wysłać wiadomości. {reason}",
        technical=f"{type(exc).__name__}: {exc}"[:300],
        status_code=502,
    )


def _addresses(value: str | list[str] | None) -> list[str]:
    if not value:
        return []
    items = [value] if isinstance(value, str) else value
    return list(dict.fromkeys(normalize_address(a) for a in items))


def check_message(
    cfg: MailConfig,
    to: str | list[str],
    cc: list[str] | None,
    bcc: list[str] | None,
    subject: str,
) -> tuple[list[str], list[str], list[str]]:
    """Odbiorcy, DW i UDW bez powtórzeń albo błąd, zanim cokolwiek wyjdzie."""
    if not cfg.can_send:
        raise _invalid("Uzupełnij serwer SMTP i adres nadawcy w Ustawieniach, w zakładce Poczta.")
    _validate(cfg)
    recipients = _addresses(to)
    copies = [a for a in _addresses(cc) if a not in recipients]
    hidden = [a for a in _addresses(bcc) if a not in recipients and a not in copies]
    if not recipients:
        raise DomainError(
            "mail.bad_address", "Podaj co najmniej jednego odbiorcę.", status_code=422
        )
    if len(recipients) + len(copies) + len(hidden) > MAX_RECIPIENTS:
        raise DomainError(
            "mail.too_many",
            f"Jedna wiadomość może mieć najwyżej {MAX_RECIPIENTS} adresatów.",
            status_code=422,
        )
    if "\r" in subject or "\n" in subject:
        raise DomainError("mail.bad_subject", "Temat musi być w jednej linii.", status_code=422)
    return recipients, copies, hidden


async def send(
    cfg: MailConfig,
    policy: OutboundPolicy,
    to: str | list[str],
    subject: str,
    body: str,
    auth: MailAuth | None = None,
    *,
    cc: list[str] | None = None,
    bcc: list[str] | None = None,
    reply_to: str = "",
    html: bool = False,
    rich: Rich | None = None,
) -> int:
    """Wysyła wiadomość (tekst albo HTML), zwraca liczbę adresatów. Błędy serwera → ``mail.send_failed`` (502)."""
    world.forbid("mail.send", "Bliźniak nie wysyła poczty.")
    recipients, copies, hidden = check_message(cfg, to, cc, bcc, subject)
    message = EmailMessage()
    message["From"] = formataddr((cfg.from_name, cfg.from_address))
    message["To"] = ", ".join(recipients)
    if copies:
        message["Cc"] = ", ".join(copies)
    if hidden:
        message["Bcc"] = ", ".join(hidden)
    if reply_to.strip():
        message["Reply-To"] = normalize_address(reply_to)
    message["Subject"] = subject
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = make_msgid(domain=cfg.from_address.rsplit("@", 1)[-1])
    message["Auto-Submitted"] = "auto-generated"
    if rich is None:
        message.set_content(body, subtype="html" if html else "plain")
    else:
        _set_rich(message, body, rich)
    await deliver(cfg, policy, message, auth)
    return len(recipients) + len(copies) + len(hidden)


def _set_rich(message: EmailMessage, text: str, rich: Rich) -> None:
    """Tekst i HTML obok siebie, a obrazki, do których HTML się odwołuje, razem z nim."""
    message.set_content(text)
    message.add_alternative(rich.html, subtype="html")
    part = message.get_body(("html",))
    if part is None:  # właśnie dodana wyżej
        return
    for cid, picture in rich.images:
        maintype, subtype = picture.content_type.split("/", 1)
        part.add_related(
            picture.data,
            maintype,
            subtype,
            cid=f"<{cid}>",
            disposition="inline",
            filename=f"{cid.split('@')[0]}.{subtype}",
        )


async def resolve_host(policy: OutboundPolicy, host: str, port: int) -> str:
    """Sprawdzony adres serwera pocztowego (sieć firmowa i ta maszyna wolno, metadane chmury i link-local nie).
    Połączenie ma iść pod ten adres, a nazwa ``host`` zostaje dla TLS."""
    if not _HOST.fullmatch(host) or host.count(":") == 1:
        raise _invalid("Podaj sam adres serwera, np. poczta.firma.pl (port jest w osobnym polu).")
    netloc = f"[{host}]" if ":" in host else host
    allowed = replace(policy, allow_private=True, allow_loopback=True)
    addresses = await allowed.aresolve(f"https://{netloc}:{port}")
    return addresses[0] if addresses else host


async def deliver(
    cfg: MailConfig, policy: OutboundPolicy, message: EmailMessage | None, auth: MailAuth | None
) -> None:
    """Gotowa wiadomość tym samym transportem co poczta systemowa: sekret tylko po zweryfikowanym TLS.
    ``message=None`` sprawdza samo połączenie i logowanie."""
    world.forbid("mail.send", "Bliźniak nie wysyła poczty.")
    _validate(cfg)
    try:
        address = await resolve_host(policy, cfg.host, cfg.port)
        async with asyncio.timeout(TIMEOUT * 2):
            await asyncio.to_thread(_deliver, cfg, address, message, auth)
    except OutboundDenied as exc:
        raise _failed(exc.message, exc, refused=True) from exc
    except smtplib.SMTPAuthenticationError as exc:
        raise _failed(
            "Serwer odrzucił logowanie do skrzynki. Sprawdź poświadczenie.", exc, refused=True
        ) from exc
    except ssl.SSLCertVerificationError as exc:
        raise _failed("Certyfikat serwera pocztowego nie jest zaufany.", exc, refused=True) from exc
    except smtplib.SMTPNotSupportedError as exc:
        raise _failed(
            "Serwer nie obsługuje wybranego szyfrowania albo logowania. Sprawdź port i szyfrowanie.",
            exc,
            refused=True,
        ) from exc
    except (smtplib.SMTPSenderRefused, smtplib.SMTPRecipientsRefused) as exc:
        raise _failed("Serwer odrzucił adres nadawcy albo odbiorcy.", exc, refused=True) from exc
    except (smtplib.SMTPException, OSError, TimeoutError, ValueError) as exc:
        raise _failed("Sprawdź adres serwera, port i szyfrowanie.", exc) from exc
