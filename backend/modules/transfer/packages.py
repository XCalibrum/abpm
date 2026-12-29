# SPDX-License-Identifier: LicenseRef-ABPM
"""Paczki współdzielenia (``abpm.package/1``): wiele elementów w jednym pliku, zapisane w systemie.

Paczka to lista wpisów ``{kind, name, file}``, gdzie ``file`` to zwykły eksport elementu (``abpm.<rodzaj>/1``).
Odwołania między elementami paczki działają tak jak przy pojedynczym imporcie: wpisy są tworzone w kolejności
zależności, a każde odwołanie jest szukane po nazwie w instalacji docelowej, więc trafia we właśnie utworzony
element albo w ten, który już tam był. Jeden element, który się nie uda, nie zatrzymuje reszty.
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import begin_write
from app.core.errors import DomainError, Forbidden, Issue, NotFound, ValidationFailed
from app.version import VERSION, parse
from modules import (
    agents,
    credentials,
    guides,
    local_commands,
    mcp_gateway,
    objects,
    pages,
    processes,
    services,
    triggers,
)
from modules.identity import Permission, Principal, access
from modules.transfer import service
from modules.transfer.models import TransferPackage

PACKAGE_FORMAT = "abpm.package/1"
KIND_SINCE = service.KIND_SINCE
BASE_VERSION = service.BASE_VERSION
min_version = service.min_version


#: kolejność tworzenia: najpierw to, na co wskazują inne elementy
ORDER = (
    "credential",
    "object",
    "service",
    "mcp",
    "command",
    "knowledge",
    "skill",
    "agent",
    "process",
    "trigger",
    "page",
    "guide",
)
MAX_ITEMS = 200
_MODELS: dict[str, tuple[Any, str]] = {
    "skill": (agents.LibrarySkill, "name"),
    "knowledge": (agents.LibraryKnowledge, "title"),
    "agent": (agents.Agent, "name"),
    "process": (processes.Process, "name"),
    "service": (services.Service, "name"),
    "mcp": (mcp_gateway.McpServer, "name"),
    "object": (objects.ObjectDef, "name"),
    "page": (pages.Page, "name"),
    "credential": (credentials.Credential, "name"),
    "trigger": (triggers.TriggerService, "name"),
    "guide": (guides.Guide, "name"),
    "command": (local_commands.LocalCommand, "id"),
}
_GUARDED = (
    "service",
    "mcp",
    "knowledge",
    "credential",
    "trigger",
    "guide",
    "skill",
    "agent",
    "process",
)
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def _bad(code: str, message: str, path: str = "") -> ValidationFailed:
    return ValidationFailed("Popraw plik paczki.", [Issue(code, message, path)])


def _check(actor: Principal, kind: str) -> None:
    perm = service.PERMISSIONS.get(kind)
    if perm is None:
        raise NotFound("rodzaj elementu", kind)
    actor.require(perm)


async def list_items(
    s: AsyncSession, actor: Principal, kind: str, q: str, limit: int, offset: int
) -> dict[str, Any]:
    """Elementy jednego rodzaju do wyboru w paczce: z szukaniem i stronami, tylko widoczne dla użytkownika."""
    _check(actor, kind)
    model, column = _MODELS[kind]
    col = getattr(model, column)
    where = []
    if kind in _GUARDED:
        clause = access.visible_clause(model, actor)
        if clause is not None:
            where.append(clause)
    if q.strip():
        where.append(func.lower(col).contains(q.strip().lower(), autoescape=True))
    total = await s.scalar(select(func.count()).select_from(model).where(*where)) or 0
    rows = await s.scalars(
        select(model).where(*where).order_by(func.lower(col)).limit(limit).offset(offset)
    )
    return {
        "items": [{"kind": kind, "id": r.id, "name": str(getattr(r, column))} for r in rows],
        "total": total,
    }


async def _file_of(
    s: AsyncSession, actor: Principal, kind: str, item_id: str, with_comments: bool = False
) -> dict[str, Any]:
    _check(actor, kind)
    return await service.export_item(s, kind, item_id, actor, with_comments=with_comments)


def _page_names(file: dict[str, Any]) -> set[str]:
    """Strony, na które wskazuje strona (nadrzędna i otwierane kliknięciem): w pliku są po nazwie."""
    names = {str(file.get("parent_name") or "")}
    names |= {
        str(c.get("open_page_name") or "")
        for c in file.get("components") or []
        if isinstance(c, dict)
    }
    return names - {""}


def _object_keys(file: dict[str, Any]) -> set[str]:
    """Klucze obiektów, na które wskazuje strona (``object_key`` w komponentach i listach powiązanych)."""
    keys: set[str] = set()
    for c in file.get("components") or []:
        if isinstance(c, dict):
            if c.get("object_key"):
                keys.add(str(c["object_key"]))
            for rel in c.get("related") or []:
                if isinstance(rel, dict) and rel.get("object_key"):
                    keys.add(str(rel["object_key"]))
    return keys


async def resolve(
    s: AsyncSession, actor: Principal, selection: list[dict[str, str]], with_dependencies: bool
) -> dict[str, Any]:
    """Zbiera wybrane elementy i (opcjonalnie) wszystko, na co wskazują. ``external`` to zależności, których nie da się
    spakować (elementy niewidoczne dla użytkownika albo bez uprawnień): trzeba je mieć po stronie docelowej.
    Poświadczenia jadą w paczce jako szablony, bez sekretów."""
    if not selection:
        raise _bad("transfer.empty", "Wybierz co najmniej jeden element.", "items")
    if len(selection) > MAX_ITEMS:
        raise _bad(
            "transfer.too_many", f"W paczce może być najwyżej {MAX_ITEMS} elementów.", "items"
        )
    entries: dict[tuple[str, str], dict[str, Any]] = {}
    external: dict[tuple[str, str], dict[str, str]] = {}
    queue: list[tuple[str, str, bool]] = [
        (i.get("kind", ""), i.get("id", ""), False) for i in selection
    ]
    keys_to_ids = await objects.ids_by_key(s)
    with_comments = {(i.get("kind", ""), i.get("id", "")) for i in selection if i.get("comments")}
    while queue:
        kind, item_id, dep = queue.pop(0)
        if (kind, item_id) in entries:
            continue
        try:
            file = await _file_of(s, actor, kind, item_id, (kind, item_id) in with_comments)
        except (NotFound, Forbidden):
            if not dep:
                raise
            continue
        name = _name_of(kind, file)
        entries[(kind, item_id)] = {
            "kind": kind,
            "id": item_id,
            "name": name,
            "dependency": dep,
            "file": file,
        }
        if not with_dependencies:
            continue
        for ref in file.get("refs") or []:
            rk, rid = str(ref["kind"]), str(ref["id"])
            if rk in service.KINDS and actor.can(service.PERMISSIONS[rk]):
                queue.append((rk, rid, True))
            else:
                external[(rk, str(ref["name"]))] = {"kind": rk, "name": str(ref["name"])}
        if kind == "page" and (names := _page_names(file)):
            linked = await s.scalars(select(pages.Page.id).where(pages.Page.name.in_(names)))
            queue.extend(("page", pid, True) for pid in linked)
        for key in _object_keys(file):
            if key in keys_to_ids:
                queue.append(("object", keys_to_ids[key], True))
        for command_id in _command_ids(file) if kind == "skill" else ():
            if actor.can(service.PERMISSIONS["command"]):
                queue.append(("command", command_id, True))
            else:
                external[("command", command_id)] = {"kind": "command", "name": command_id}
    ordered = sorted(entries.values(), key=lambda e: (ORDER.index(e["kind"]), e["name"].lower()))
    return {"items": ordered, "external": list(external.values())}


def _command_ids(file: dict[str, Any]) -> list[str]:
    """Komendy lokalne skilla (``cmd:<id>`` w narzędziach wbudowanych): jadą w paczce razem z nim."""
    tools = file.get("builtin_tools") or []
    prefix = local_commands.SKILL_PREFIX
    return [t.removeprefix(prefix) for t in tools if isinstance(t, str) and t.startswith(prefix)]


def _name_of(kind: str, file: dict[str, Any]) -> str:
    if kind == "command":
        return str(file.get("id") or "")
    return str(file.get("title") if kind == "knowledge" else file.get("name") or "")


def _summary(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "kind": e["kind"],
            "name": e["name"],
            "dependency": bool(e.get("dependency")),
            "comments": len((e.get("file") or {}).get("comments") or []),
        }
        for e in entries
    ]


def to_summary(pkg: TransferPackage) -> dict[str, Any]:
    return {
        "id": pkg.id,
        "name": pkg.name,
        "description": pkg.description,
        "items": pkg.items,
        "owner_id": pkg.owner_id,
        "created_at": pkg.created_at.isoformat(),
    }


async def create(
    s: AsyncSession,
    actor: Principal,
    name: str,
    description: str,
    selection: list[dict[str, str]],
    with_dependencies: bool,
) -> tuple[TransferPackage, list[dict[str, str]]]:
    name = name.strip()
    if not name:
        raise _bad("transfer.name_required", "Podaj nazwę paczki.", "name")
    found = await resolve(s, actor, selection, with_dependencies)
    payload = {
        "format": PACKAGE_FORMAT,
        "name": name,
        "description": description.strip(),
        "min_version": min_version(e["kind"] for e in found["items"]),
        "items": [
            {"kind": e["kind"], "name": e["name"], "file": e["file"]} for e in found["items"]
        ],
    }
    pkg = TransferPackage(
        name=name,
        description=description.strip(),
        owner_id=actor.user_id,
        items=_summary(found["items"]),
        payload=payload,
    )
    s.add(pkg)
    await s.flush()
    return pkg, found["external"]


async def update(
    s: AsyncSession,
    actor: Principal,
    package_id: str,
    name: str,
    description: str,
    remove: list[int],
    selection: list[dict[str, str]],
    with_dependencies: bool,
) -> tuple[TransferPackage, list[dict[str, str]]]:
    """Zmiana zapisanej paczki: nazwa, opis, usunięcie elementów (po pozycji) i dodanie nowych (z zależnościami)."""
    pkg = await get(s, actor, package_id)
    name = name.strip()
    if not name:
        raise _bad("transfer.name_required", "Podaj nazwę paczki.", "name")
    entries = [e for n, e in enumerate(pkg.payload.get("items", [])) if n not in set(remove)]
    summary = [e for n, e in enumerate(pkg.items) if n not in set(remove)]
    external: list[dict[str, str]] = []
    if selection:
        found = await resolve(s, actor, selection, with_dependencies)
        external = found["external"]
        have = {(e["kind"], e["name"]) for e in entries}
        fresh = [e for e in found["items"] if (e["kind"], e["name"]) not in have]
        entries += [{"kind": e["kind"], "name": e["name"], "file": e["file"]} for e in fresh]
        summary += _summary(fresh)
    if not entries:
        raise _bad("transfer.empty", "Paczka musi zawierać co najmniej jeden element.", "items")
    pkg.name = name
    pkg.description = description.strip()
    pkg.items = summary
    pkg.payload = {
        **pkg.payload,
        "name": pkg.name,
        "description": pkg.description,
        "min_version": min_version(e["kind"] for e in entries),
        "items": entries,
    }
    await s.flush()
    return pkg, external


async def get(s: AsyncSession, actor: Principal, package_id: str) -> TransferPackage:
    pkg = await s.get(TransferPackage, package_id)
    if pkg is None or not (access.is_admin(actor) or pkg.owner_id == actor.user_id):
        raise NotFound("paczka", package_id)
    return pkg


async def list_packages(s: AsyncSession, actor: Principal) -> list[TransferPackage]:
    stmt = select(TransferPackage).order_by(TransferPackage.created_at.desc())
    if not access.is_admin(actor):
        stmt = stmt.where(TransferPackage.owner_id == actor.user_id)
    return list(await s.scalars(stmt))


def _entries(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if payload.get("format") != PACKAGE_FORMAT:
        raise _bad("transfer.bad_format", f"Oczekiwano formatu {PACKAGE_FORMAT}.", "format")
    needed = str(payload.get("min_version") or "")
    if parse(needed) and parse(needed) > parse(VERSION):
        raise _bad(
            "transfer.too_new",
            f"Paczka wymaga XBPM w wersji {needed} lub nowszej, a tu działa {VERSION}."
            " Zaktualizuj XBPM i wgraj paczkę ponownie.",
            "min_version",
        )
    raw = payload.get("items")
    if not isinstance(raw, list) or not raw:
        raise _bad("transfer.empty", "Paczka jest pusta.", "items")
    if len(raw) > MAX_ITEMS:
        raise _bad(
            "transfer.too_many", f"W paczce może być najwyżej {MAX_ITEMS} elementów.", "items"
        )
    out: list[dict[str, Any]] = []
    for n, e in enumerate(raw):
        if not isinstance(e, dict):
            raise _bad(
                "transfer.bad_item", f"Element {n + 1} paczki jest niepoprawny.", f"items.{n}"
            )
        name = str(e.get("name", "")).strip()
        label = f"„{name}”" if name else f"numer {n + 1}"
        if e.get("kind") not in service.KINDS:
            raise _bad(
                "transfer.unknown_kind",
                f"Element {label} ma rodzaj „{e.get('kind')}”, którego ta wersja XBPM ({VERSION})"
                " nie zna. Zaktualizuj XBPM do nowszej wersji i wgraj paczkę ponownie.",
                f"items.{n}.kind",
            )
        if not isinstance(e.get("file"), dict) or not name:
            raise _bad(
                "transfer.bad_item",
                f"Element {label} paczki jest niepoprawny: brakuje nazwy albo treści („file”).",
                f"items.{n}",
            )
        out.append({"kind": e["kind"], "name": str(e["name"]), "file": e["file"]})
    return sorted(out, key=lambda e: ORDER.index(e["kind"]))


async def inspect(s: AsyncSession, actor: Principal, payload: dict[str, Any]) -> dict[str, Any]:
    """Podgląd przed importem: co powstanie, co już jest i czego w paczce brakuje (a nie ma też w instalacji)."""
    entries = _entries(payload)
    known = {(k, n) for k, n in (await service.catalog(s)).values()}
    in_package = {(e["kind"], e["name"]) for e in entries}
    package_keys = {_key_of(e) for e in entries if e["kind"] == "object"}
    object_ids = await objects.ids_by_key(s)
    items: list[dict[str, Any]] = []
    missing: dict[tuple[str, str], dict[str, str]] = {}
    for e in entries:
        exists = (e["kind"], e["name"]) in known
        items.append(
            {
                "kind": e["kind"],
                "name": e["name"],
                "status": "exists" if exists else "new",
                "allowed": actor.can(service.PERMISSIONS[e["kind"]]),
                "comments": len(e["file"].get("comments") or []),
                **_command_of(e),
            }
        )
        if exists:
            continue
        for ref in e["file"].get("refs") or []:
            if not isinstance(ref, dict):
                continue
            pair = (str(ref.get("kind")), str(ref.get("name")))
            if pair not in known and pair not in in_package:
                missing[pair] = {"kind": pair[0], "name": pair[1]}
        for key in _object_keys(e["file"]) - package_keys - set(object_ids):
            missing[("object", key)] = {"kind": "object", "name": key}
        for command_id in _command_ids(e["file"]) if e["kind"] == "skill" else ():
            pair = ("command", command_id)
            if pair not in known and pair not in in_package:
                missing[pair] = {"kind": "command", "name": command_id}
    return {
        "name": str(payload.get("name", "")),
        "description": str(payload.get("description", "")),
        "items": items,
        "missing": list(missing.values()),
    }


def _command_of(entry: dict[str, Any]) -> dict[str, str]:
    """Serwer MCP stdio i komenda lokalna uruchomią to polecenie na serwerze: podgląd pokazuje je przed importem
    w całości (komenda lokalna z katalogiem roboczym, gdy go ma)."""
    file = entry["file"]
    args = file.get("args") if isinstance(file.get("args"), list) else []
    if entry["kind"] == "command":
        line = " ".join([str(file.get("executable") or ""), *(str(a) for a in args)]).strip()
        cwd = str(file.get("cwd") or "")
        return {"command": f"{line}  ({cwd})" if cwd else line}
    if entry["kind"] != "mcp" or file.get("transport") != "stdio":
        return {}
    return {"command": " ".join([str(file.get("command") or ""), *(str(a) for a in args)]).strip()}


def _key_of(entry: dict[str, Any]) -> str:
    return str(entry["file"].get("key", ""))


def _why(exc: Exception) -> str:
    if isinstance(exc, ValidationFailed) and exc.issues:
        return " ".join(i.message for i in exc.issues)
    if isinstance(exc, DomainError):
        return str(exc)
    return "Nie udało się utworzyć elementu."


async def import_package(
    s: AsyncSession, actor: Principal, payload: dict[str, Any]
) -> list[dict[str, Any]]:
    """Tworzy elementy paczki po kolei. Zwraca wynik dla każdego: ``created``, ``skipped`` (już jest) albo ``failed``."""
    entries = _entries(payload)
    results: list[dict[str, Any]] = []
    imported_pages: list[tuple[dict[str, Any], dict[str, Any]]] = []
    await begin_write(s)
    for e in entries:
        kind, name, file = e["kind"], e["name"], e["file"]
        row: dict[str, Any] = {"kind": kind, "name": name}
        if not actor.can(service.PERMISSIONS[kind]):
            results.append(
                {**row, "status": "failed", "message": "Brak uprawnień do tego rodzaju elementów."}
            )
            continue
        known = {(k, n) for k, n in (await service.catalog(s)).values()}
        if (kind, name) in known:
            results.append(
                {**row, "status": "skipped", "message": "Taki element już jest, zostaje bez zmian."}
            )
            continue
        try:
            async with s.begin_nested():
                made = await service.import_item(s, actor, kind, file)
                if kind == "object":
                    await objects.publish(s, actor, made["id"], "Import paczki")
                elif kind == "process" and actor.can(Permission.PROCESS_PUBLISH):
                    await processes.publish_process(s, actor, made["id"], "Import paczki")
        except DomainError as exc:  # jeden element nie zatrzymuje reszty
            results.append({**row, "status": "failed", "message": _why(exc)})
            continue
        results.append({**row, "status": "created", "id": made["id"], "message": ""})
        if kind == "page":
            imported_pages.append((results[-1], file))
    # strony publikujemy na końcu: mogą wskazywać na siebie nawzajem
    for row, file in imported_pages:
        try:
            async with s.begin_nested():
                await pages.link_imported(s, row["id"], file)
                await pages.publish(s, actor, row["id"], "Import paczki")
        except DomainError as exc:
            row["message"] = _why(exc)
    return results
