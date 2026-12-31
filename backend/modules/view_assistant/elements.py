# SPDX-License-Identifier: LicenseRef-ABPM
"""Elementy list z folderami (etap 5): usunięcie, przeniesienie do folderu i kopia.

Czat wysyła to samo żądanie co ekran, z prawami człowieka, więc dostęp do konkretnego elementu (właściciel,
udostępnienie) sprawdza ten sam endpoint co przy klikaniu. Ruszyć można tylko pozycje listy, z której człowiek
napisał wiadomość.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from modules import audit, builder
from modules.view_assistant import system
from modules.view_assistant.models import ViewAction, ViewMessage


@dataclass(frozen=True)
class Kind:
    api: str
    label: str
    #: rodzaj dla sprawdzenia, czy coś go używa (pusto: pilnuje tego sam endpoint albo nic go nie wskazuje)
    uses: str = ""
    copies: bool = False


#: adres listy (bez parametrów) -> jej elementy
KINDS: dict[str, Kind] = {
    "/agents": Kind("/api/agents", "Agenci", "agent", copies=True),
    "/processes": Kind("/api/processes", "Procesy", "process", copies=True),
    "/config/skills": Kind("/api/skills", "Skille"),
    "/config/knowledge": Kind("/api/knowledge", "Wiedza"),
    "/forms": Kind("/api/form-templates", "Formularze"),
    "/guides": Kind("/api/guides", "Przewodniki"),
    "/config/objects": Kind("/api/objects", "Obiekty", "object"),
    "/config/pages": Kind("/api/pages", "Strony", "page"),
    "/config/credentials": Kind("/api/credentials", "Poświadczenia"),
    "/config/mcp": Kind("/api/mcp/servers", "MCP"),
    "/config/services": Kind("/api/services", "Usługi zewnętrzne", "service"),
    "/config/triggers": Kind("/api/trigger-services", "Wyzwalacze", "trigger"),
}

DELETE, MOVE, DUPLICATE = "delete", "move", "duplicate"


def bare(path: str) -> str:
    return path.split("#")[0].split("?")[0]


def of_screen(screen: dict[str, Any]) -> Kind | None:
    return KINDS.get(bare(screen["path"])) if screen["kind"] == "list" else None


def targets(msg: ViewMessage, ids: list[str]) -> list[dict[str, str]]:
    """Wskazane pozycje bieżącej listy jako {id, title}."""
    screen = msg.screen
    if bare(msg.origin["path"]) != bare(screen["path"]):
        raise DomainError(
            "view_assistant.other_screen",
            "Usuwać, przenosić i powielać można tylko na liście, z której człowiek napisał wiadomość. Poproś, "
            "żeby napisał ją jeszcze raz na tej liście.",
        )
    names = {i["id"]: i["name"] for i in screen["state"].get("items") or []}
    out = []
    for item in dict.fromkeys(ids):
        if item not in names:
            raise DomainError(
                "view_assistant.not_listed",
                "Tej pozycji nie ma na bieżącej stronie listy. Znajdź ją przez view_set (szukanie, folder, strona) i "
                "weź `id` z view_get.",
            )
        out.append({"id": item, "title": names[item]})
    return out


def folder(screen: dict[str, Any], wanted: str) -> tuple[str, str]:
    """Folder docelowy z ustawienia `folder` listy (id albo ścieżka nazw), pusty = katalog główny."""
    if not wanted:
        return "", ""
    params = screen["state"].get("params") or []
    options = next((p.get("options") or [] for p in params if p["key"] == "folder"), [])
    needle = wanted.casefold()
    for option in options:
        if option["value"] and (option["value"] == wanted or option["label"].casefold() == needle):
            return option["value"], option["label"]
    raise DomainError(
        "view_assistant.no_folder",
        "Nie ma takiego folderu. Dostępne są w ustawieniu `folder` z view_get, pusty to katalog główny.",
    )


async def ensure_unused(
    s: AsyncSession, app: Any, user_id: str, kind: Kind, items: list[dict[str, str]]
) -> None:
    """Element w użyciu nie zostanie usunięty. Nazwy tego, co go używa, dostaje tylko ktoś, kto element widzi."""
    if not kind.uses:
        return
    for item in items:
        seen = await system.perform(app, user_id, "GET", f"{kind.api}/{item['id']}", {}, None)
        if not seen["ok"]:
            raise DomainError(
                "view_assistant.not_done", f"„{item['title']}”: {system.error_message(seen)}"
            )
        if users := await builder.users_of(s, kind.uses, item["id"]):
            raise DomainError(
                "view_assistant.in_use",
                f"Nie usunięto niczego. „{item['title']}” jest w użyciu: {', '.join(users[:10])}. Najpierw trzeba "
                "to odpiąć albo usunąć.",
            )


async def perform(
    app: Any,
    user_id: str,
    kind: Kind,
    action: str,
    items: list[dict[str, str]],
    folder_id: str = "",
) -> tuple[list[dict[str, str]], str]:
    """Po kolei, do pierwszej odmowy. Zwraca to, co się udało, i powód przerwania."""
    done: list[dict[str, str]] = []
    for item in items:
        url = f"{kind.api}/{item['id']}"
        if action == DELETE:
            answer = await system.perform(app, user_id, "DELETE", url, {}, None)
        elif action == MOVE:
            body = {"folder_id": folder_id} if folder_id else {"clear_folder": True}
            answer = await system.perform(app, user_id, "PATCH", f"{url}/meta", {}, body)
        else:
            answer = await system.perform(app, user_id, "POST", f"{url}/duplicate", {}, None)
        if not answer["ok"]:
            return done, f"„{item['title']}”: {system.error_message(answer)}"[:500]
        made = answer.get("data")
        if action == DUPLICATE and isinstance(made, dict):
            item = {**item, "copy": str(made.get("name") or "")}
        done.append(item)
    return done, ""


def record(
    s: AsyncSession,
    msg: ViewMessage,
    run_id: str,
    kind: Kind,
    action: str,
    done: list[dict[str, str]],
) -> None:
    """Zmiany na liście w panelu i w audycie. Bez „Cofnij”, co panel mówi wprost przy usunięciu."""
    for item in done:
        s.add(
            ViewAction(
                message_id=msg.id,
                conversation_id=msg.conversation_id,
                user_id=msg.user_id,
                tab=msg.tab,
                type="change",
                op=action,
                status="final",
                payload={"object": kind.label, "title": item["title"], "element_id": item["id"]},
            )
        )
        audit.record(
            s,
            action=f"view_assistant.{action}",
            actor_type=audit.ActorType.AGENT,
            actor_id=msg.user_id,
            run_id=run_id,
            target_type="element",
            target_id=item["id"][:36],
            data={"path": kind.api},
        )


async def used(s: AsyncSession, message_id: str) -> int:
    """Ile elementów ta wiadomość już zmieniła albo czeka z nimi na człowieka."""
    rows = await s.scalars(
        select(ViewAction).where(
            ViewAction.message_id == message_id, ViewAction.type.in_(("change", "confirm"))
        )
    )
    return sum(1 if r.type == "change" else len(r.payload.get("items") or []) for r in rows)
