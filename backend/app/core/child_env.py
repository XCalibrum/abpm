# SPDX-License-Identifier: LicenseRef-ABPM
"""Środowisko procesów potomnych (CLI agentów, serwery MCP stdio): tylko zmienne z listy dozwolonych.

Proces API ma w środowisku sekrety XBPM (``ABPM_SECRET_KEY``, ``ABPM_NODE_TOKEN``, adres bazy, hasło
pierwszego administratora) i często tokeny innych narzędzi. Agent z powłoką odczytałby je poleceniem
``env``, więc potomek dostaje tylko zmienne systemowe, ustawienia sieci i te, których potrzebuje jego
własne logowanie (np. ``ANTHROPIC_`` dla Claude CLI). Zmienne ``ABPM_`` nie przechodzą nigdy.
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Mapping

#: zmienne systemowe potrzebne do startu programów (Windows i POSIX)
SYSTEM = frozenset(
    {
        "PATH",
        "PATHEXT",
        "SYSTEMROOT",
        "SYSTEMDRIVE",
        "WINDIR",
        "COMSPEC",
        "TEMP",
        "TMP",
        "TMPDIR",
        "HOME",
        "USERPROFILE",
        "HOMEDRIVE",
        "HOMEPATH",
        "APPDATA",
        "LOCALAPPDATA",
        "PROGRAMDATA",
        "ALLUSERSPROFILE",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
        "PROGRAMW6432",
        "COMMONPROGRAMFILES",
        "COMMONPROGRAMFILES(X86)",
        "COMMONPROGRAMW6432",
        "PUBLIC",
        "USERNAME",
        "USERDOMAIN",
        "COMPUTERNAME",
        "OS",
        "PROCESSOR_ARCHITECTURE",
        "PROCESSOR_IDENTIFIER",
        "NUMBER_OF_PROCESSORS",
        "USER",
        "LOGNAME",
        "SHELL",
        "TERM",
        "TZ",
        "LANG",
        "LANGUAGE",
        "LC_ALL",
        "LC_CTYPE",
        "XDG_CONFIG_HOME",
        "XDG_DATA_HOME",
        "XDG_CACHE_HOME",
        "XDG_RUNTIME_DIR",
        # sieć firmowa: pośrednik i własne certyfikaty
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "NO_PROXY",
        "ALL_PROXY",
        "NODE_EXTRA_CA_CERTS",
        "SSL_CERT_FILE",
        "SSL_CERT_DIR",
        "REQUESTS_CA_BUNDLE",
        "PYTHONIOENCODING",
        "PYTHONUTF8",
    }
)
#: przedrostki zmiennych, których nigdy nie przekazujemy (nawet gdy pasują do listy wykonawcy)
FORBIDDEN_PREFIXES = ("ABPM_",)

#: logowanie i konfiguracja Claude CLI (klucz API, Bedrock, Vertex, ustawienia CLI)
CLAUDE_PREFIXES = (
    "ANTHROPIC_",
    "CLAUDE_CODE_",
    "CLAUDE_CONFIG_DIR",
    "AWS_",
    "GOOGLE_APPLICATION_CREDENTIALS",
    "GOOGLE_CLOUD_PROJECT",
    "CLOUD_ML_REGION",
    "VERTEX_REGION_",
    "DISABLE_",
)
#: logowanie Copilot CLI
COPILOT_PREFIXES = ("COPILOT_", "GH_TOKEN", "GH_HOST", "GITHUB_TOKEN")

#: logowanie Cursor CLI (klucz API, adres, konfiguracja)
CURSOR_PREFIXES = ("CURSOR_",)


def child_env(
    prefixes: Iterable[str] = (),
    extra: Mapping[str, str] | None = None,
    source: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Środowisko dla potomka: zmienne systemowe, zmienne o podanych przedrostkach i ``extra`` (te wygrywają)."""
    src = os.environ if source is None else source
    keep = tuple(p.upper() for p in prefixes)
    env = {
        k: v
        for k, v in src.items()
        if not k.upper().startswith(FORBIDDEN_PREFIXES)
        and (k.upper() in SYSTEM or (keep and k.upper().startswith(keep)))
    }
    env.update(extra or {})
    return env
