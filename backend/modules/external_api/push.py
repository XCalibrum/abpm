# SPDX-License-Identifier: LicenseRef-ABPM
"""Powiadomienia push dla aplikacji XBPM Mobile (Expo Push).

Telefon rejestruje token Expo (``PUT /api/ext/v1/push``). Węzeł prowadzący pracę w tle co kilkanaście sekund
przegląda urządzenia: nowe zadania z „powiadomieniem” i przebiegi uruchomione z telefonu, które się skończyły albo
czekają na osobę. Serwer wysyła krótkie żądanie HTTPS do Expo, a Expo przekazuje je do Apple (APNs) i Google (FCM),
więc serwer XBPM nie potrzebuje kluczy sklepów. Treść jest krótka (rodzaj i tytuł), szczegóły aplikacja pobiera sama.
Wszystko działa tylko wtedy, gdy administrator włączył API aplikacji, kanał telefonu i powiadomienia push.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

import httpx
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import world
from app.core.db import utcnow
from app.core.errors import DomainError
from modules import settings
from modules.engine import ProcessRun
from modules.external_api import api
from modules.external_api.clients import Client
from modules.external_api.models import ExtGrant, ExtPushDevice, ExtPushWatch
from modules.identity import User, principal_for

log = logging.getLogger("abpm.ext.push")

EXPO_URL = "https://exp.host/--/api/v2/push/send"
#: token z ``expo-notifications`` (``getExpoPushTokenAsync``)
TOKEN_RE = re.compile(r"^Expo(nent)?PushToken\[[A-Za-z0-9_-]{8,120}\]$")
TICK = 20.0
#: Expo przyjmuje do 100 wiadomości w jednym żądaniu
BATCH = 100
#: przebieg obserwowany dłużej niż dobę przestaje być obserwowany
WATCH_TTL = timedelta(days=1)
#: stany przebiegu, o których telefon dostaje powiadomienie
RUN_DONE = frozenset({"succeeded", "failed", "cancelled", "waiting_human"})
TITLE_CHARS = 120

TEXTS: dict[str, dict[str, str]] = {
    "pl": {
        "task": "Nowe zadanie",
        "succeeded": "Proces zakończony",
        "failed": "Proces nie powiódł się",
        "cancelled": "Proces przerwany",
        "waiting_human": "Proces czeka na Ciebie",
    },
    "en": {
        "task": "New task",
        "succeeded": "Process finished",
        "failed": "Process failed",
        "cancelled": "Process cancelled",
        "waiting_human": "A process is waiting for you",
    },
}

Sender = Callable[[list[dict[str, Any]]], Awaitable[list[dict[str, Any]]]]


class DeviceIn(BaseModel):
    token: str = Field(max_length=200)
    platform: str = Field(pattern=r"^(ios|android)$")
    locale: str = Field(default="pl", max_length=10)


def _lang(locale: str) -> str:
    return "en" if locale.lower().startswith("en") else "pl"


async def enabled(s: AsyncSession) -> bool:
    """API aplikacji, kanał telefonu i powiadomienia push włączone w Ustawieniach."""
    for key in (settings.EXT_ENABLED, settings.EXT_CHANNELS_MOBILE, settings.EXT_MOBILE_PUSH):
        if not await settings.get_value(s, key):
            return False
    return True


async def _require(s: AsyncSession, client: Client) -> None:
    if client.channel != "mobile" or not await api.feature_on(s, client, "push"):
        raise DomainError("not_found", "Nie ma takiego adresu.", status_code=404)


async def register(
    s: AsyncSession, user_id: str, grant_id: str, client: Client, body: DeviceIn
) -> None:
    """Token urządzenia dla tej zgody (jedna instalacja ma jeden token, poprzedni przepada)."""
    await _require(s, client)
    if not TOKEN_RE.match(body.token):
        raise DomainError("ext.push_token", "Nieprawidłowy token powiadomień.", status_code=422)
    await s.execute(
        delete(ExtPushDevice).where(
            (ExtPushDevice.grant_id == grant_id) | (ExtPushDevice.token == body.token)
        )
    )
    s.add(
        ExtPushDevice(
            token=body.token,
            grant_id=grant_id,
            user_id=user_id,
            platform=body.platform,
            locale=_lang(body.locale),
        )
    )
    await s.commit()


async def unregister(s: AsyncSession, grant_id: str) -> None:
    """Telefon nie chce już powiadomień (wylogowanie, wyłączenie w aplikacji)."""
    await s.execute(delete(ExtPushDevice).where(ExtPushDevice.grant_id == grant_id))
    await s.execute(delete(ExtPushWatch).where(ExtPushWatch.grant_id == grant_id))
    await s.commit()


async def watch(s: AsyncSession, client: Client, grant_id: str, run_id: str) -> None:
    """Przebieg uruchomiony z telefonu z zarejestrowanym tokenem: powiadom, gdy się skończy."""
    if client.channel != "mobile":
        return
    device = await s.scalar(select(ExtPushDevice).where(ExtPushDevice.grant_id == grant_id))
    if device is None:
        return
    s.add(ExtPushWatch(run_id=run_id, grant_id=grant_id))
    await s.commit()


def _message(device: ExtPushDevice, kind: str, body: str, data: dict[str, Any]) -> dict[str, Any]:
    return {
        "to": device.token,
        "title": TEXTS[device.locale if device.locale in TEXTS else "pl"][kind],
        "body": body[:TITLE_CHARS],
        "data": data,
        "sound": "default",
        "priority": "high",
        "channelId": "default",
    }


async def collect(s: AsyncSession) -> list[dict[str, Any]]:
    """Wiadomości do wysłania. Zapisuje, co już zostało zgłoszone (``seen_tasks``, usunięte obserwacje)."""
    if not await enabled(s):
        return []
    out: list[dict[str, Any]] = []
    devices = list(await s.scalars(select(ExtPushDevice)))
    tasks_on = bool(await settings.get_value(s, settings.EXT_MOBILE_TASKS))
    grants = {
        g.id: g
        for g in await s.scalars(
            select(ExtGrant).where(ExtGrant.id.in_([d.grant_id for d in devices]))
        )
    }
    principals: dict[str, Any] = {}
    for device in devices:
        grant = grants.get(device.grant_id)
        if not tasks_on or grant is None or "tasks.read" not in grant.scopes:
            continue
        if device.user_id not in principals:
            user = await s.get(User, device.user_id)
            principals[device.user_id] = (
                await principal_for(s, user) if user and user.is_active else None
            )
        p = principals[device.user_id]
        if p is None:
            continue
        ids = await api.open_task_ids(s, p)
        seen = device.seen_tasks
        if seen is not None:
            fresh = [i for i in ids if i not in seen]
            for task in await api.new_tasks(s, p, "", fresh):
                if task["notify"]:
                    msg = _message(
                        device, "task", task["title"], {"type": "task", "id": task["id"]}
                    )
                    out.append({**msg, "badge": len(ids)})
        if seen != ids:
            device.seen_tasks = ids
    by_grant = {d.grant_id: d for d in devices}
    old = utcnow() - WATCH_TTL
    for w in list(await s.scalars(select(ExtPushWatch))):
        run = await s.get(ProcessRun, w.run_id)
        owner = by_grant.get(w.grant_id)
        if run is None or owner is None or w.created_at < old:
            await s.delete(w)
            continue
        if run.status in RUN_DONE:
            out.append(_message(owner, run.status, run.name, {"type": "run", "id": run.id}))
            await s.delete(w)
    await s.commit()
    return out


async def expo_send(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Wysyła do Expo, zwraca bilety w tej samej kolejności (``status`` ok albo error z ``details.error``)."""
    world.forbid("push.send", "Bliźniak nie wysyła powiadomień.")
    tickets: list[dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=15) as http:
        for i in range(0, len(messages), BATCH):
            chunk = messages[i : i + BATCH]
            r = await http.post(
                EXPO_URL,
                json=chunk,
                headers={"Accept": "application/json", "Accept-Encoding": "gzip, deflate"},
            )
            r.raise_for_status()
            data = r.json().get("data")
            tickets.extend(data if isinstance(data, list) else [{}] * len(chunk))
    return tickets


async def tick(s: AsyncSession, send: Sender = expo_send) -> int:
    """Jeden przegląd: zbiera i wysyła wiadomości, usuwa tokeny, których Expo już nie zna. Zwraca liczbę wysłanych."""
    messages = await collect(s)
    if not messages:
        return 0
    try:
        tickets = await send(messages)
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("Expo Push odrzucił wysyłkę: %s", exc)
        return 0
    dead = {
        m["to"]
        for m, t in zip(messages, tickets, strict=False)
        if (t.get("details") or {}).get("error") == "DeviceNotRegistered"
    }
    if dead:
        await s.execute(delete(ExtPushDevice).where(ExtPushDevice.token.in_(dead)))
        await s.commit()
    return len(messages)


async def push_loop(sessionmaker: async_sessionmaker[AsyncSession]) -> None:
    """Co ``TICK`` sekund jeden przegląd (tylko węzeł prowadzący pracę w tle)."""
    while True:
        try:
            async with sessionmaker() as s:
                await tick(s)
        except Exception:
            log.exception("Przegląd powiadomień push zawiódł")
        await asyncio.sleep(TICK)
