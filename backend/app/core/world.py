# SPDX-License-Identifier: LicenseRef-ABPM
"""Zamknięty świat (bliźniak procesu, moduł ``twin``): kontekst, wirtualny zegar i blokada wyjścia na zewnątrz.

Kod wykonywany „w świecie” rozpoznaje się po ``ContextVar`` (dziedziczą go zadania asyncio i ``asyncio.to_thread``).
Poza światem żadna z tych funkcji nic nie zmienia: ``forbid`` milczy, a ``now`` to zwykły czas.

Są trzy warstwy, każda domyślnie zamknięta:

1. ``forbid`` na wejściu każdej znanej drogi wyjścia (HTTP, brokery, poczta, CLI, MCP, komendy lokalne, sejf).
2. Zapis do bazy tylko w tabelach z listy (``allow_tables``) i tylko w wierszach tego samego świata.
3. Hak audytu Pythona (``sys.addaudithook``): nowe gniazdo, zapytanie DNS, podproces i plik z serwera w sieci są
   odrzucane także wtedy, gdy ktoś doda nową drogę i zapomni o ``forbid``.

Haki warstwy 2 i 3 instaluje pierwsze wejście do świata, więc instalacja bez bliźniaka działa bez nich. Odmowa zostaje
w ``World.refused``, bo wiele miejsc łapie wyjątki szeroko. Silnik kończy próbę, gdy lista nie jest pusta.
"""

from __future__ import annotations

import asyncio
import os
import re
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import ORMExecuteState, Session

from app.core.db import utcnow
from app.core.errors import DomainError

CLOSED = "twin.closed"
UNKNOWN = "twin.unknown"


class WorldClosed(DomainError):
    """Krok próby chciał wyjść na zewnątrz albo zmienić coś poza próbą."""

    status_code = 409


@dataclass(eq=False)
class World:
    """Jedno wejście do świata: identyfikator, chwila na wirtualnym zegarze i odmowy z tego wejścia."""

    id: str
    now: datetime
    refused: list[dict[str, str]] = field(default_factory=list)


_current: ContextVar[World | None] = ContextVar("abpm_world", default=None)
#: powód wąskiego zwolnienia z haka audytu (połączenie z własną bazą, podproces skryptu bez sieci)
_exempt: ContextVar[str | None] = ContextVar("abpm_world_exempt", default=None)

_tables: set[str] = set()
_installed = False
_install_lock = threading.Lock()


def current() -> World | None:
    return _current.get()


def current_id() -> str | None:
    here = _current.get()
    return here.id if here else None


def now() -> datetime:
    """Czas procesu: wirtualny w bliźniaku, zwykły poza nim. Dzierżawy i blokady zostają na ``utcnow``."""
    here = _current.get()
    return here.now if here else utcnow()


@contextmanager
def entered(world: World | None) -> Iterator[World | None]:
    """Wykonuje blok w podanym świecie. ``None`` wychodzi ze świata (np. zwykły przebieg w tle)."""
    if world is not None:
        _install()
    token = _current.set(world)
    exempt = _exempt.set(None)
    try:
        yield world
    finally:
        _exempt.reset(exempt)
        _current.reset(token)


@contextmanager
def outside(reason: str) -> Iterator[None]:
    """Zwalnia blok z haka audytu. Tylko dla połączenia z bazą XBPM i procesu skryptu, który nie ma sieci."""
    token = _exempt.set(reason)
    try:
        yield
    finally:
        _exempt.reset(token)


def forbid(door: str, message: str | None = None, *, code: str = CLOSED) -> None:
    """Droga na zewnątrz ``door``: w świecie zapisuje odmowę i rzuca ``WorldClosed``, poza nim nic nie robi."""
    here = _current.get()
    if here is not None:
        raise _refuse(here, door, message, code)


def _refuse(here: World, door: str, message: str | None, code: str = CLOSED) -> WorldClosed:
    text = message or f"W bliźniaku ta droga jest zamknięta: {door}."
    if len(here.refused) < 50:
        here.refused.append({"code": code, "door": door, "message": text})
    return WorldClosed(code, text, technical=door)


def allow_tables(*names: str) -> None:
    """Tabele, do których wolno pisać w świecie. Moduł zgłasza własne, reszta bazy jest zamknięta."""
    _tables.update(names)


# --- warstwa 3: hak audytu Pythona -------------------------------------------------------------------------------

_BLOCKED = frozenset(
    {
        "socket.__new__",
        "socket.connect",
        "socket.bind",
        "socket.sendto",
        "socket.sendmsg",
        "socket.getaddrinfo",
        "socket.gethostbyname",
        "socket.gethostbyaddr",
        "socket.getnameinfo",
        "socket.getservbyname",
        "subprocess.Popen",
        "_winapi.CreateProcess",
        "_winapi.CreateNamedPipe",
        "_winapi.CreateFile",
        "os.system",
        "os.exec",
        "os.spawn",
        "os.posix_spawn",
        "os.fork",
        "os.forkpty",
        "os.startfile",
        "pty.spawn",
        "webbrowser.open",
        "urllib.Request",
        "http.client.connect",
        "smtplib.connect",
        "ftplib.connect",
        "imaplib.open",
        "poplib.connect",
        "nntplib.connect",
        "telnetlib.Telnet.open",
    }
)


def _remote_path(args: tuple[Any, ...]) -> bool:
    """Plik na serwerze w sieci (ścieżka UNC): otwarcie wysyła ruch SMB bez gniazda Pythona."""
    path = args[0] if args else None
    if isinstance(path, bytes):
        path = path.decode("utf-8", "replace")
    if not isinstance(path, str):
        return False
    head = path[:8].replace("/", "\\").upper()
    if head.startswith("\\\\?\\") or head.startswith(
        "\\\\.\\"
    ):  # ścieżka lokalna w długiej postaci
        return head.startswith("\\\\?\\UNC")
    return os.name == "nt" and head.startswith("\\\\")


def _audit(name: str, args: tuple[Any, ...]) -> None:
    if name == "socket.sendmsg" and args[1] is None:
        # Zapis do już połączonego gniazda (tak pisze asyncio na Linuksie, także do bazy XBPM). Zwykłe ``send`` nie
        # ma zdarzenia audytu, a nowe połączenie zatrzymują ``socket.__new__`` i ``socket.connect``.
        return
    if name in _BLOCKED or (name == "open" and _remote_path(args)):
        here = _current.get()
        if here is not None and _exempt.get() is None:
            raise _refuse(here, name, f"Bliźniak zatrzymał próbę wyjścia na zewnątrz ({name}).")


# --- warstwa 2: zapis w bazie ------------------------------------------------------------------------------------

_WRITE = re.compile(
    r"^\s*(?:insert\s+(?:or\s+\w+\s+)?into|replace\s+into|update(?:\s+or\s+\w+)?|delete\s+from)"
    r"\s+(?:only\s+)?[\"`]?(\w+)",
    re.IGNORECASE,
)
_READ = re.compile(
    r"^\s*(?:select|with|pragma|begin|savepoint|release|rollback|commit|set|show)\b", re.I
)
_WRITE_INSIDE = re.compile(
    r"\b(?:insert\s+into|delete\s+from|update\s+[\"`]?\w+[\"`]?\s+set)\b", re.I
)


def _guard_statement(
    conn: Any, cursor: Any, statement: str, parameters: Any, context: Any, executemany: bool
) -> None:
    here = _current.get()
    if here is None:
        return
    found = _WRITE.match(statement)
    if found:
        table = found.group(1).lower()
        if table not in _tables:
            raise _refuse(
                here, f"db:{table}", f"Bliźniak nie zapisuje danych poza próbą ({table})."
            )
    elif not _READ.match(statement) or _WRITE_INSIDE.search(statement):
        raise _refuse(here, "db", "Bliźniak zatrzymał nieznane polecenie bazy danych.")


def _guard_flush(session: Session, _context: Any, _instances: Any) -> None:
    """Nowy wiersz dostaje świat, zmieniany albo usuwany musi do niego należeć."""
    here = _current.get()
    if here is None:
        return
    for obj in session.new:
        if hasattr(obj, "world_id"):
            if obj.world_id is None:
                obj.world_id = here.id
            _same_world(here, obj)
    for obj in session.dirty:
        if hasattr(obj, "world_id") and session.is_modified(obj):
            _same_world(here, obj)
    for obj in session.deleted:
        if hasattr(obj, "world_id"):
            _same_world(here, obj)


def _same_world(here: World, obj: Any) -> None:
    if obj.world_id != here.id:
        door = f"db:{type(obj).__name__}"
        raise _refuse(here, door, "Bliźniak nie zmienia prawdziwych przebiegów ani zadań.")


def _guard_bulk(state: ORMExecuteState) -> None:
    """Zbiorcza zmiana (``update``, ``delete``) w świecie obejmuje tylko jego wiersze."""
    here = _current.get()
    if here is None or not (state.is_update or state.is_delete):
        return
    mapper = state.bind_mapper
    column = getattr(mapper.class_, "world_id", None) if mapper is not None else None
    if column is not None:
        statement: Any = state.statement
        state.statement = statement.where(column == here.id)


def unsupported() -> str:
    """Powód, dla którego hak audytu nie obejmie tego procesu. Pusty tekst: obejmie.

    Pętla zdarzeń w C (np. uvloop) otwiera gniazda i pyta DNS poza Pythonem, więc hak ich nie widzi."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return ""
    if isinstance(loop, asyncio.BaseEventLoop):
        return ""
    return "Bliźniak działa tylko na standardowej pętli zdarzeń asyncio, a serwer używa innej."


def _wrap_executor() -> None:
    """Praca w puli wątków (także zapytanie DNS z ``loop.getaddrinfo``) nie dziedziczy kontekstu, więc w świecie
    dostaje go wprost. ``asyncio.to_thread`` robi to samo z siebie."""
    original: Any = asyncio.BaseEventLoop.run_in_executor

    def run_in_executor(self: Any, executor: Any, func: Any, *args: Any) -> Any:
        if _current.get() is not None:
            func = partial(copy_context().run, func)
        return original(self, executor, func, *args)

    asyncio.BaseEventLoop.run_in_executor = run_in_executor  # type: ignore[assignment, method-assign]


def _install() -> None:
    global _installed
    if _installed:
        return
    with _install_lock:
        if _installed:
            return
        event.listen(Engine, "before_cursor_execute", _guard_statement)
        event.listen(Session, "before_flush", _guard_flush)
        event.listen(Session, "do_orm_execute", _guard_bulk)
        _wrap_executor()
        # haka nie da się zdjąć, poza światem kończy się na jednym sprawdzeniu nazwy
        sys.addaudithook(_audit)
        _installed = True
