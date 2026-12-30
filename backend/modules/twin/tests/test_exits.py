# SPDX-License-Identifier: LicenseRef-ABPM
# ruff: noqa: ASYNC210, ASYNC221, ASYNC230, S321, S605, S607 - test celowo próbuje każdej drogi wyjścia
"""Drogi wyjścia z bliźniaka: bramy znanych dróg, hak audytu dla nieznanych, zapis w bazie i spis plików."""

from __future__ import annotations

import ast
import asyncio
import ftplib
import inspect
import os
import smtplib
import socket
import subprocess
import sys
import threading
import urllib.request
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import select, text, update

import app.updates
import modules.addons.service as addons_service
from app.core import world
from app.core.db import _connect_asyncpg, utcnow
from app.core.outbound import CLOSED_IN_WORLD
from modules import effects, local_commands, mail, services
from modules.audit import AuditLog
from modules.engine import ProcessRun
from modules.external_api import push
from modules.identity import User, ldap
from modules.mcp_gateway import external, relay, server
from modules.objects import records
from modules.runtime import cli
from modules.settings import claude_cli

BACKEND = Path(__file__).resolve().parents[3]


def _here() -> world.World:
    return world.World("w-test", utcnow())


async def _blank(fn: Callable[..., Any]) -> Any:
    """Wywołuje funkcję z pustymi argumentami: brama ma odmówić, zanim ktokolwiek na nie spojrzy."""
    needed = [p for p in inspect.signature(fn).parameters.values() if p.default is p.empty]
    args = [None for p in needed if p.kind is p.POSITIONAL_OR_KEYWORD]
    kwargs = {p.name: None for p in needed if p.kind is p.KEYWORD_ONLY}
    out = fn(*args, **kwargs)
    return await out if inspect.isawaitable(out) else out


# --- bramy znanych dróg ------------------------------------------------------------------------------------------

GATES: dict[str, tuple[str, Callable[[Any], Callable[..., Any]]]] = {
    "http klient": ("http", lambda c: c.http.client),
    "http transport": ("http", lambda c: c.http.transport),
    "usługa test": ("services.test", lambda c: c.services.test),
    "broker wysyłka": ("brokers.publish", lambda c: services.brokers.BrokerPublisher().publish),
    "broker test": ("brokers.check", lambda c: services.brokers.BrokerPublisher().check),
    "poświadczenie": ("credentials.resolve", lambda c: c.credentials.resolve),
    "agent": ("runtime.agent", lambda c: c.runs.start),
    "zapytanie AI": ("runtime.complete", lambda c: c.runs.complete),
    "osadzenia": ("runtime.embed", lambda c: c.runs.embed),
    "Claude CLI": ("runtime.cli", lambda c: cli.ClaudeCliRuntime.run),
    "poczta": ("mail.send", lambda c: mail.service.send),
    "komenda lokalna": ("local_commands.run", lambda c: local_commands.runner.run),
    "narzędzie MCP XBPM": ("mcp.call_tool", lambda c: server.call_tool),
    "zewnętrzny MCP": ("mcp.external", lambda c: external.call_tool),
    "zewnętrzny MCP stdio": ("mcp.external", lambda c: external.discover_stdio),
    "relay MCP": ("mcp.relay", lambda c: relay.forward),
    "powiadomienie push": ("push.send", lambda c: push.expo_send),
    "LDAP": ("ldap", lambda c: ldap.LdapConnection.open),
    "dziennik skutków": ("effects", lambda c: effects.Journal(c.db.sessionmaker).begin),
    "dziennik skutków, wynik": ("effects", lambda c: effects.Journal(c.db.sessionmaker).finish),
    "poczekalnia, odłożenie": ("effects.hold", lambda c: c.waiting.hold),
    "poczekalnia, wysłanie": ("effects.claim", lambda c: c.waiting.claim),
    "wyzwalacze rekordów": ("objects.hooks", lambda c: records._notify),
}


@pytest.mark.parametrize("name", GATES)
async def test_known_road_is_closed_at_its_gate(container, exits, name):
    door, find = GATES[name]
    with world.entered(_here()) as here:
        with pytest.raises(world.WorldClosed):
            await _blank(find(container))
    assert here is not None
    assert here.refused[0]["door"] == door and here.refused[0]["code"] == world.CLOSED
    assert "—" not in here.refused[0]["message"]


async def test_http_client_opened_before_the_world_is_closed_too(container, exits):
    async with container.http.client(timeout=5) as http:
        with world.entered(_here()) as here:
            with pytest.raises(world.WorldClosed, match=CLOSED_IN_WORLD):
                await http.get("https://api.example.com/")
    assert here is not None and here.refused


# --- drogi, które nie wiedzą o bliźniaku: zatrzymuje je hak audytu -----------------------------------------------


async def _httpx_ip() -> None:
    async with httpx.AsyncClient() as http:
        await http.get("http://192.0.2.10/")


async def _httpx_name() -> None:
    async with httpx.AsyncClient() as http:
        await http.get("http://api.example.com/")


async def _httpx_sync() -> None:
    await asyncio.to_thread(httpx.get, "http://192.0.2.10/")


async def _dns() -> None:
    await asyncio.get_running_loop().getaddrinfo("api.example.com", 443)


async def _executor() -> None:
    await asyncio.get_running_loop().run_in_executor(None, socket.socket)


async def _stream() -> None:
    await asyncio.open_connection("192.0.2.10", 25)


async def _udp() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.sendto(b"x", ("192.0.2.10", 53))


async def _urllib() -> None:
    urllib.request.urlopen("http://192.0.2.10/")


async def _smtp() -> None:
    smtplib.SMTP("mail.example.com", 25)


async def _ftp() -> None:
    ftplib.FTP("192.0.2.10")


async def _process() -> None:
    subprocess.run([sys.executable, "-c", "pass"], check=False)


async def _async_process() -> None:
    await asyncio.create_subprocess_exec(sys.executable, "-c", "pass")


async def _shell() -> None:
    os.system("echo test")


async def _task() -> None:
    await asyncio.create_task(_httpx_ip())


async def _kafka() -> None:
    from aiokafka import AIOKafkaProducer  # type: ignore[import-untyped]

    producer = AIOKafkaProducer(bootstrap_servers="192.0.2.10:9092")
    try:
        await producer.start()
    finally:
        await producer.stop()


async def _rabbit() -> None:
    import aio_pika

    await aio_pika.connect("amqp://192.0.2.10/")


async def _addon_download() -> None:
    await addons_service._download("https://example.com/dodatek.zip")


async def _addon_libraries() -> None:
    addons_service._pip_install(Path("wymagania.txt"), Path("cel"))


async def _update_check() -> None:
    await app.updates._get("https://raw.githubusercontent.com/x", {}, limit=10)


async def _claude_status() -> None:
    await claude_cli.run([sys.executable, "-c", "pass"], 5)


RAW: dict[str, Callable[[], Awaitable[None]]] = {
    f.__name__.strip("_"): f
    for f in (
        _httpx_ip,
        _httpx_name,
        _httpx_sync,
        _dns,
        _executor,
        _stream,
        _udp,
        _urllib,
        _smtp,
        _ftp,
        _process,
        _async_process,
        _shell,
        _task,
        _kafka,
        _rabbit,
        _update_check,
        _addon_download,
        _addon_libraries,
        _claude_status,
    )
}


@pytest.mark.parametrize("name", RAW)
async def test_unknown_road_is_stopped_by_the_audit_hook(exits, name):
    """Kod bez żadnej wiedzy o bliźniaku. Biblioteka może zamienić wyjątek na własny, ale odmowa zostaje."""
    with world.entered(_here()) as here:
        with pytest.raises(Exception):  # noqa: B017
            await RAW[name]()
    assert here is not None and here.refused, "próba wyjścia nie zostawiła odmowy"


async def test_traps_really_catch_exits_outside_the_world(exits):
    """Kontrola samego testu: te same drogi poza światem trafiają w pułapki."""
    for run in (_httpx_ip, _dns, _process, _shell):
        before = len(exits)
        with pytest.raises(Exception):  # noqa: B017
            await run()
        assert len(exits) > before, run.__name__
    exits.clear()


@pytest.mark.skipif(os.name != "nt", reason="ścieżki UNC działają na Windows")
async def test_file_on_a_network_share_is_not_opened():
    with world.entered(_here()) as here:
        with pytest.raises(world.WorldClosed):
            open(r"\\192.0.2.10\share\plik.txt")
        with pytest.raises(FileNotFoundError):  # plik lokalny to nie wyjście
            open("nie-ma-takiego-pliku.txt")
    assert here is not None and len(here.refused) == 1


async def test_thread_without_context_is_a_known_gap():
    """Goły ``threading.Thread`` nie dziedziczy kontekstu, więc hak go nie widzi. Dlatego każde miejsce, które
    zakłada taki wątek (CLI, zewnętrzny MCP), ma bramę na wejściu. Pilnuje tego spis niżej."""
    seen: list[world.World | None] = []
    with world.entered(_here()):
        thread = threading.Thread(target=lambda: seen.append(world.current()))
        thread.start()
        thread.join()
    assert seen == [None]


async def test_foreign_event_loop_is_refused(monkeypatch):
    monkeypatch.setattr(asyncio, "get_running_loop", lambda: object())
    assert "asyncio" in world.unsupported()


async def test_own_database_is_the_only_allowed_socket(monkeypatch):
    """PostgreSQL w puli może otworzyć nowe połączenie w trakcie próby."""
    import asyncpg

    async def connect(*_args: Any, **_kwargs: Any) -> str:
        socket.socket().close()
        return "ok"

    monkeypatch.setattr(asyncpg, "connect", connect)
    with world.entered(_here()) as here:
        assert await _connect_asyncpg() == "ok"
        with pytest.raises(world.WorldClosed):
            socket.socket()
    assert here is not None and len(here.refused) == 1


async def test_write_to_a_connected_socket_is_not_an_exit():
    """``sendmsg`` bez adresu to zwykły zapis (asyncio na Linuksie, także do bazy). Z adresem to nowy cel."""
    with world.entered(_here()) as here:
        sys.audit("socket.sendmsg", None, None)
        with pytest.raises(world.WorldClosed):
            sys.audit("socket.sendmsg", None, ("192.0.2.10", 53))
    assert here is not None and len(here.refused) == 1


# --- baza --------------------------------------------------------------------------------------------------------


async def test_only_listed_tables_can_be_written(container):
    async with container.db.sessionmaker() as s:
        user = await s.scalar(select(User))
        with world.entered(_here()):
            for statement in (
                "UPDATE users SET username = 'x'",
                "DELETE FROM object_records",
                'INSERT INTO "task_results" (id) VALUES (1)',
                "INSERT OR REPLACE INTO system_settings (key) VALUES ('x')",
                "WITH a AS (SELECT 1) DELETE FROM users",
                "UPDATE twin_worlds SET status = 'open'",
                "DROP TABLE users",
                "ATTACH DATABASE 'x.db' AS x",
            ):
                with pytest.raises(world.WorldClosed):
                    await s.execute(text(statement))
            await s.execute(text("SELECT count(*) FROM users"))
            if user is not None:
                user.display_name = "Zmiana z próby"
                with pytest.raises(world.WorldClosed):
                    await s.flush()
        await s.rollback()


async def _run_row(s: Any, owner: str) -> ProcessRun:
    run = ProcessRun(owner_id=owner, process_version=1, name="Zwykły", spec={}, status="succeeded")
    s.add(run)
    await s.commit()
    return run


async def test_world_cannot_change_a_real_run(client, container):
    await client.get("/api/me")  # zakłada konto techniczne
    async with container.db.sessionmaker() as s:
        owner = (await s.scalars(select(User.id))).first()
        run = await _run_row(s, owner)
        run_id = run.id
        with world.entered(_here()):
            run.name = "Zmieniony"
            with pytest.raises(world.WorldClosed):
                await s.flush()
        await s.rollback()
        with world.entered(_here()):  # zbiorcza zmiana dotyczy tylko wierszy świata
            done = await s.execute(update(ProcessRun).values(name="Zmieniony"))
            assert done.rowcount == 0
        await s.commit()
        assert await s.scalar(select(ProcessRun.name).where(ProcessRun.id == run_id)) == "Zwykły"


async def test_audit_entry_from_a_world_is_marked(client, container):
    from modules import audit

    await client.get("/api/me")
    async with container.db.sessionmaker() as s:
        with world.entered(_here()):
            audit.record(s, action="twin.test", actor_type=audit.ActorType.SYSTEM, data={"a": 1})
            await s.commit()
        entry = await s.scalar(select(AuditLog).where(AuditLog.action == "twin.test"))
        assert entry is not None and entry.data == {"a": 1, "world": "w-test"}


# --- poza światem nic się nie zmienia ----------------------------------------------------------------------------


async def test_outside_the_world_nothing_is_closed():
    world.forbid("http")
    assert world.current() is None and world.current_id() is None
    assert abs((world.now() - utcnow()).total_seconds()) < 5
    with world.entered(_here()):
        with world.entered(None):  # zwykły przebieg w tle wychodzi ze świata wołającego
            world.forbid("http")
            socket.socket().close()


# --- spis --------------------------------------------------------------------------------------------------------

#: moduły Pythona, które potrafią wyjść na zewnątrz bez ``HttpFactory``
LOW_LEVEL = {
    "socket",
    "subprocess",
    "smtplib",
    "imaplib",
    "ftplib",
    "telnetlib",
    "urllib.request",
    "http.client",
    "webbrowser",
    "threading",
    "ctypes",
    "multiprocessing",
    "requests",
    "aiohttp",
    "websockets",
    "aiosmtplib",
    "aiokafka",
    "aio_pika",
    "ldap3",
    "paramiko",
    "asyncpg",
    "psycopg",
}

#: pliki z niskopoziomowym wyjściem i to, co je zatrzymuje w bliźniaku
KNOWN = {
    "modules/addons/service.py": "hak audytu (httpx, podproces)",
    "app/autostart.py": "hak audytu (podproces)",
    "app/core/db.py": "wyjątek: połączenie z własną bazą",
    "app/core/outbound.py": "brama http",
    "app/core/script.py": "wyjątek: Starlark bez sieci",
    "app/core/world.py": "sam bliźniak",
    "app/updates.py": "hak audytu (httpx, podproces)",
    "modules/external_api/push.py": "brama push.send",
    "modules/identity/ldap.py": "brama ldap",
    "modules/local_commands/runner.py": "brama local_commands.run",
    "modules/mail/service.py": "brama mail.send",
    "modules/mcp_gateway/external.py": "brama mcp.external",
    "modules/runtime/catalog.py": "hak audytu (httpx)",
    "modules/runtime/cli.py": "brama runtime.cli",
    "modules/runtime/jobs.py": "zadania systemowe Windows dla procesów z runtime/cli.py, bez sieci",
    "modules/runtime/shell_hook.py": "proces haka Claude CLI (brama runtime.cli), pyta tylko API XBPM",
    "modules/runtime/openai_compat.py": "brama runtime.agent i hak audytu (httpx)",
    "modules/services/brokers.py": "brama brokers.publish i brokers.check",
    "modules/settings/claude_cli.py": "hak audytu (podproces)",
    "modules/sources/service.py": "tylko url2pathname, sieć przez bramę http",
    "modules/triggers/service.py": "konsumenci zdarzeń pracują poza światem, hak audytu",
    "modules/view_assistant/system.py": "wyjątek: własne API w pamięci (ASGITransport), bez sieci",
}


def _low_level(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names = [node.module, *(f"{node.module}.{a.name}" for a in node.names)]
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            call = ast.unparse(node.func)
            if call in ("httpx.AsyncClient", "httpx.Client", "httpx.get", "httpx.post"):
                found.add(call)
            if call in ("asyncio.open_connection", "os.system", "os.popen", "os.startfile"):
                found.add(call)
        found |= {m for m in LOW_LEVEL if any(n == m or n.startswith(m + ".") for n in names)}
    return found


def test_every_file_with_a_low_level_exit_is_known():
    """Nowy plik z gniazdem, podprocesem albo gołym klientem HTTP: dopisz bramę ``world.forbid`` (albo sprawdź, że
    zatrzyma go hak audytu), dodaj próbę wyżej i dopiero wtedy wpis do ``KNOWN``."""
    found = {}
    for root in ("app", "modules"):
        for path in sorted((BACKEND / root).rglob("*.py")):
            rel = path.relative_to(BACKEND)
            if "tests" not in rel.parts and (hits := _low_level(path)):
                found[rel.as_posix()] = sorted(hits)
    assert {k: v for k, v in found.items() if k not in KNOWN} == {}
    assert set(KNOWN) - set(found) == set(), "wpisy bez pokrycia w kodzie"
