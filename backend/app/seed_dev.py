# SPDX-License-Identifier: LicenseRef-ABPM
"""Konta przykładowe środowiska deweloperskiego z pliku ``.secret/logowanie.md`` (poza gitem).

Plik ma tabelę Markdown z kolumnami: Login, Hasło, Rola. Brakujące konta są zakładane,
istniejące zostają bez zmian (hasła zmienione w aplikacji nie wracają do tych z pliku).
Konto ``admin`` to użytkownik stuba: dostaje hasło z pliku, jeśli jeszcze go nie ma.
"""

from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from modules import identity
from modules.identity import sessions

log = logging.getLogger("abpm.seed")
DEFAULT_FILE = Path(__file__).resolve().parents[2] / ".secret" / "logowanie.md"


def parse_accounts(text: str) -> list[tuple[str, str, str]]:
    """Wiersze tabeli ``| login | hasło | rola | … |`` jako (login, hasło, rola)."""
    out: list[tuple[str, str, str]] = []
    for line in text.splitlines():
        cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
        if len(cells) < 3 or not line.lstrip().startswith("|"):
            continue
        login, password, role = cells[0], cells[1], cells[2]
        if login.lower() in ("login", "") or set(login) <= {"-", ":", " "}:
            continue
        if role in identity.Role._value2member_map_:
            out.append((login.lower(), password, role))
    return out


async def seed(
    sessionmaker: async_sessionmaker[AsyncSession], file: Path | None = None
) -> list[str]:
    """Zakłada brakujące konta; zwraca loginy utworzone lub uzupełnione o hasło."""
    path = file or DEFAULT_FILE
    if not path.is_file():
        return []
    touched: list[str] = []
    async with sessionmaker() as s:
        for login, password, role in parse_accounts(path.read_text(encoding="utf-8")):
            user = await s.scalar(select(identity.User).where(identity.User.username == login))
            if user is None:
                user = await identity.service.create_user(s, login, login, [role])
            elif user.password_hash:
                continue
            else:
                await identity.service.set_roles(s, user.id, [role])
            await sessions.set_password(s, user, password)
            touched.append(login)
        await s.commit()
    if touched:
        log.info("Konta deweloperskie z %s: %s", path.name, ", ".join(touched))
    return touched
