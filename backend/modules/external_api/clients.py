# SPDX-License-Identifier: LicenseRef-ABPM
"""Klienci wbudowani (publiczni, bez sekretu) i zakresy dostępu.

Aplikacja na pulpicie odbiera kod na adresie loopback z dowolnym portem (RFC 8252 §7.3). Aplikacja na telefon ma
stały adres ze schematu prywatnego (RFC 8252 §7.1), zapisany tutaj. Pozostali klienci mają
adresy zwrotne zależne od organizacji (Microsoft 365, Google, Salesforce), więc wpisuje je administrator
w Ustawieniach. Adres zwrotny porównujemy dokładnie, znak po znaku.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit

from sqlalchemy.ext.asyncio import AsyncSession

from modules import settings
from modules.identity import Permission

#: adres zwrotny aplikacji XBPM Mobile (schemat = odwrócona domena, jeden ukośnik, RFC 8252 §7.1)
MOBILE_REDIRECT = "pl.calibrum.xbpm:/oauth"
#: strona XBPM Desktop jako PWA (serwowana pod adresem XBPM), jej adres to adres zwrotny
WEB_DESKTOP_PATH = "/desktop/"


@dataclass(frozen=True)
class Client:
    id: str
    name: str
    #: klucz ustawienia z adresami zwrotnymi (pusty = loopback)
    redirects_key: str = ""
    #: kanał procesu, który aplikacja pokazuje
    channel: str = ""
    #: stałe adresy zwrotne (aplikacja na telefon), mają pierwszeństwo przed ustawieniem i loopback
    fixed_redirects: tuple[str, ...] = ()
    #: ścieżka strony aplikacji webowej (PWA) serwowanej przez sam XBPM: adres zwrotny to jej adres na własnym źródle
    web_path: str = ""


CLIENTS: dict[str, Client] = {
    c.id: c
    for c in (
        Client("xbpm-desktop", "XBPM na pulpicie", channel="desktop"),
        # rozszerzenie VS Code: własna nazwa na ekranie zgody, reguły i przełączniki jak pulpit, adres loopback
        Client("xbpm-vscode", "XBPM w VS Code", channel="desktop"),
        Client(
            "xbpm-mobile", "XBPM w telefonie", channel="mobile", fixed_redirects=(MOBILE_REDIRECT,)
        ),
        Client(
            "xbpm-desktop-web",
            "XBPM Desktop w przeglądarce",
            channel="desktop",
            web_path=WEB_DESKTOP_PATH,
        ),
        Client("xbpm-outlook", "XBPM w Outlooku", settings.EXT_REDIRECTS_OUTLOOK, "mail"),
        Client("xbpm-gmail", "XBPM w Gmailu", settings.EXT_REDIRECTS_GMAIL, "mail"),
        Client(
            "xbpm-salesforce", "XBPM w Salesforce", settings.EXT_REDIRECTS_SALESFORCE, "salesforce"
        ),
    )
}

#: zakres → opis na ekranie zgody (co aplikacja będzie mogła zrobić w imieniu osoby)
SCOPES: dict[str, str] = {
    "processes.read": "Widzieć procesy, które możesz uruchomić w tej aplikacji",
    "runs.start": "Uruchamiać procesy w Twoim imieniu",
    "runs.read": "Widzieć stan i wyniki procesów uruchomionych przez Ciebie",
    "data.read": "Czytać rekordy obiektów, do których masz dostęp",
    "tasks.read": "Widzieć Twoje zadania w procesach i powiadamiać o nowych",
    "tasks.decide": "Zatwierdzać i odrzucać Twoje zadania w procesach",
    "files.write": "Dołączać pliki i obrazy do uruchamianych procesów",
    "agents.chat": "Rozmawiać w Twoim imieniu z agentami udostępnionymi w aplikacji",
    "pilots.use": "Widzieć Twoje piloty i naciskać ich przyciski w Twoim imieniu",
    "tester.control": "Wykonywać testy na tym komputerze, gdy włączysz na nim Kontrolę",
}


@dataclass(frozen=True)
class AddonAccess:
    """Dodatek z trasami dla aplikacji. Zakres i uprawnienie ustala platforma, nigdy sam dodatek."""

    #: klucz w ``features`` z ``GET /v1/me``
    feature: str
    scope: str
    permission: Permission
    #: kanały klientów, które mogą z niego korzystać
    channels: tuple[str, ...] = ("desktop", "mobile")


ADDON_ACCESS: dict[str, AddonAccess] = {
    "pilot": AddonAccess("pilot", "pilots.use", Permission.REMOTE_VIEW),
    # maszyna testowa: trasy dodatku sprawdzają jeszcze podpis klucza komputera i jego dopuszczenie
    "tester": AddonAccess("tester", "tester.control", Permission.TESTER_RUN, channels=("desktop",)),
}
DEFAULT_SCOPES = ("processes.read", "runs.start", "runs.read")
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "[::1]"})
LOOPBACK_PATH = "/callback"


def get(client_id: str) -> Client | None:
    return CLIENTS.get(client_id)


def _loopback(uri: str) -> bool:
    """``http://127.0.0.1:{port}/callback`` (albo ``[::1]``), bez zapytania i fragmentu. Nazwa ``localhost`` nie,
    bo może wskazywać inny adres (RFC 8252 §8.3)."""
    try:
        parts = urlsplit(uri)
        port = parts.port
    except ValueError:
        return False
    host = parts.netloc.rsplit(":", 1)[0] if port else parts.netloc
    return (
        parts.scheme == "http"
        and host in LOOPBACK_HOSTS
        and port is not None
        and parts.path == LOOPBACK_PATH
        and not parts.query
        and not parts.fragment
        and "@" not in parts.netloc
    )


def _own_web_page(uri: str, path: str, own_origins: frozenset[str]) -> bool:
    """``{źródło XBPM}{path}`` bez zapytania i fragmentu. Źródłem jest tylko adres samego XBPM, więc obca strona nie
    odbierze kodu (a PKCE i tak wiąże kod z aplikacją, która zaczęła logowanie)."""
    try:
        parts = urlsplit(uri)
    except ValueError:
        return False
    origin = f"{parts.scheme}://{parts.netloc}".lower()
    return (
        parts.scheme in ("http", "https")
        and origin in own_origins
        and parts.path == path
        and not parts.query
        and not parts.fragment
        and "@" not in parts.netloc
    )


async def redirect_allowed(
    s: AsyncSession, client: Client, uri: str, own_origins: frozenset[str] = frozenset()
) -> bool:
    if len(uri) > 500:
        return False
    if client.web_path:
        return _own_web_page(uri, client.web_path, own_origins)
    if client.fixed_redirects:
        return uri in client.fixed_redirects
    if not client.redirects_key:
        return _loopback(uri)
    return uri in settings.url_lines(await settings.get_value(s, client.redirects_key))


def parse_scopes(raw: str) -> list[str] | None:
    """Zakresy z parametru ``scope`` (pusty = domyślne). ``None``, gdy któryś jest nieznany."""
    wanted = list(dict.fromkeys(raw.split())) or list(DEFAULT_SCOPES)
    return wanted if all(x in SCOPES for x in wanted) else None
