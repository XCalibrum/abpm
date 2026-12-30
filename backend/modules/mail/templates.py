# SPDX-License-Identifier: LicenseRef-ABPM
"""Wiadomości systemowe: nazwy wstawek i gotowe teksty po polsku i angielsku.

Własny tekst administratora (w języku głównym) i jego tłumaczenia mają pierwszeństwo przed tymi.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

#: nazwa w tekście (po polsku) i jej angielski odpowiednik, oba działają w każdym języku
VARIABLES: dict[str, str] = {
    "nazwa": "name",
    "login": "login",
    "kod": "code",
    "link": "link",
    "usługa": "service",
    "ważny do": "valid until",
}


@dataclass(frozen=True)
class Text:
    subject: str
    body: str
    #: napis na przycisku, gdy {link} stoi w osobnym akapicie
    button: str


@dataclass(frozen=True)
class Template:
    key: str
    variables: tuple[str, ...]
    #: bez tych wstawek wiadomość byłaby bezużyteczna
    required: tuple[str, ...]
    builtin: dict[str, Text]


WELCOME = Template(
    key="welcome",
    variables=("nazwa", "login", "link", "ważny do"),
    required=("link",),
    builtin={
        "pl": Text(
            subject="Witaj w XBPM",
            body=(
                "## Witaj w XBPM, {nazwa}!\n\n"
                "Masz już konto. Ustaw hasło, żeby się zalogować.\n\n"
                "{link}\n\n"
                "Do logowania służy adres **{login}**.\n\n"
                "Link działa tylko raz i jest ważny do {ważny do}. Po tym czasie poproś administratora o nowy."
            ),
            button="Ustaw hasło",
        ),
        "en": Text(
            subject="Welcome to XBPM",
            body=(
                "## Welcome to XBPM, {name}!\n\n"
                "Your account is ready. Set a password to sign in.\n\n"
                "{link}\n\n"
                "You sign in with **{login}**.\n\n"
                "The link works only once and is valid until {valid until}. After that ask your administrator "
                "for a new one."
            ),
            button="Set password",
        ),
    },
)

PASSWORD = Template(
    key="password",
    variables=("nazwa", "login", "link", "ważny do"),
    required=("link",),
    builtin={
        "pl": Text(
            subject="XBPM: ustaw hasło",
            body=(
                "## Dzień dobry, {nazwa}!\n\n"
                "Ustaw hasło do konta w XBPM.\n\n"
                "{link}\n\n"
                "Do logowania służy adres **{login}**.\n\n"
                "Link działa tylko raz i jest ważny do {ważny do}.\n\n"
                "Jeśli ta wiadomość Cię nie dotyczy, zignoruj ją. Hasło się nie zmieni."
            ),
            button="Ustaw hasło",
        ),
        "en": Text(
            subject="XBPM: set your password",
            body=(
                "## Hello {name}!\n\n"
                "Set the password for your XBPM account.\n\n"
                "{link}\n\n"
                "You sign in with **{login}**.\n\n"
                "The link works only once and is valid until {valid until}.\n\n"
                "If this message is not for you, ignore it. The password stays the same."
            ),
            button="Set password",
        ),
    },
)

GUEST_CODE = Template(
    key="guest_code",
    variables=("nazwa", "usługa", "kod", "link", "ważny do"),
    required=("kod",),
    builtin={
        "pl": Text(
            subject="Twój kod dostępu: {usługa}",
            body=(
                "## Dzień dobry, {nazwa}!\n\n"
                "Oto kod dostępu do: **{usługa}**.\n\n"
                "{kod}\n\n"
                "{link}\n\n"
                "Kod działa tylko raz i jest ważny do {ważny do}.\n\n"
                "Jeśli ta wiadomość Cię nie dotyczy, zignoruj ją."
            ),
            button="Otwórz",
        ),
        "en": Text(
            subject="Your access code: {service}",
            body=(
                "## Hello {name}!\n\n"
                "Here is your access code for **{service}**.\n\n"
                "{code}\n\n"
                "{link}\n\n"
                "The code works only once and is valid until {valid until}.\n\n"
                "If this message is not for you, ignore it."
            ),
            button="Open",
        ),
    },
)

#: pierwsza wiadomość do gościa, z kodem, żeby mógł od razu wejść; następne to ``guest_code``
GUEST_WELCOME = Template(
    key="guest_welcome",
    variables=("nazwa", "usługa", "kod", "link", "ważny do"),
    required=("kod",),
    builtin={
        "pl": Text(
            subject="Zaproszenie: {usługa}",
            body=(
                "## Dzień dobry, {nazwa}!\n\n"
                "Zapraszamy do: **{usługa}**.\n\n"
                "{link}\n\n"
                "Twój kod dostępu:\n\n"
                "{kod}\n\n"
                "Kod działa tylko raz i jest ważny do {ważny do}.\n\n"
                "Jeśli ta wiadomość Cię nie dotyczy, zignoruj ją."
            ),
            button="Otwórz",
        ),
        "en": Text(
            subject="Invitation: {service}",
            body=(
                "## Hello {name}!\n\n"
                "You are invited to **{service}**.\n\n"
                "{link}\n\n"
                "Your access code:\n\n"
                "{code}\n\n"
                "The code works only once and is valid until {valid until}.\n\n"
                "If this message is not for you, ignore it."
            ),
            button="Open",
        ),
    },
)

#: w tej kolejności pokazuje je lista w Ustawieniach
TEMPLATES: dict[str, Template] = {t.key: t for t in (WELCOME, PASSWORD, GUEST_WELCOME, GUEST_CODE)}

_ALIASES = {alias.casefold(): name for name, en in VARIABLES.items() for alias in (name, en)}
PLACEHOLDER = re.compile(
    r"\{(" + "|".join(re.escape(a) for a in sorted(_ALIASES, key=len, reverse=True)) + r")\}",
    re.IGNORECASE,
)


def canonical(name: str) -> str:
    return _ALIASES[name.casefold()]


def used(text: str) -> set[str]:
    return {canonical(m) for m in PLACEHOLDER.findall(text)}


def missing(template: Template, body: str) -> list[str]:
    found = used(body)
    return [name for name in template.required if name not in found]
