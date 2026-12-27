# SPDX-License-Identifier: LicenseRef-ABPM
"""Import i eksport serwerów MCP (plik ``mcpServers``): podgląd bez zapisu, zapis wybranych, eksport bez sekretów.

Podgląd niczego nie zapisuje ani nie uruchamia. Import serwerów stdio wymaga jawnego zatwierdzenia poleceń
(``confirm_commands``), bo polecenie działa potem na serwerze XBPM. Jawny token z nagłówka trafia do nowego
poświadczenia ``bearer``, nigdy do serwera.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Issue, NotFound, ValidationFailed
from app.core.outbound import OutboundDenied, OutboundPolicy
from modules import audit, credentials
from modules.credentials import Credential
from modules.identity import Principal, access
from modules.mcp_gateway import external
from modules.mcp_gateway.interchange import ServerDraft, parse, placeholder_name, render
from modules.mcp_gateway.models import McpServer

ACTIONS = ("create", "skip", "replace", "rename")


async def _by_name(s: AsyncSession) -> dict[str, McpServer]:
    return {x.name.lower(): x for x in await s.scalars(select(McpServer))}


async def _credentials_by_placeholder(s: AsyncSession, actor: Principal) -> dict[str, Credential]:
    rows = await s.scalars(select(Credential))
    return {
        placeholder_name(c.name): c
        for c in rows
        if access.can_view(actor, c.owner_id, c.visibility, c.id)
    }


def _check(draft: ServerDraft, policy: OutboundPolicy) -> str | None:
    """Błąd blokujący import serwera (walidacja jak przy ręcznym dodaniu, SSRF dla adresu)."""
    try:
        external.validate(
            name=draft.name,
            transport=draft.transport,
            command=draft.command,
            args=draft.args,
            env={k: v or "" for k, v in draft.env.items()},
            url=draft.url,
        )
        if draft.url:
            replace(policy, allow_loopback=True).precheck(draft.url)
    except ValidationFailed as exc:
        return " ".join(i.message for i in exc.issues) or exc.message
    except OutboundDenied as exc:
        return f"Adres jest zablokowany: {exc.message}"
    return None


def _credential_view(draft: ServerDraft, by_ph: dict[str, Credential]) -> dict[str, Any] | None:
    if draft.bearer_secret:
        return {"status": "new", "name": f"MCP {draft.name}"}
    if draft.bearer_ref:
        cred = by_ph.get(draft.bearer_ref)
        if cred:
            return {"status": "existing", "id": cred.id, "name": cred.name}
        return {"status": "missing", "name": draft.bearer_ref}
    return None


async def preview(
    s: AsyncSession, actor: Principal, payload: Any, policy: OutboundPolicy
) -> dict[str, Any]:
    drafts, notes = parse(payload)
    existing = await _by_name(s)
    by_ph = await _credentials_by_placeholder(s, actor)
    items = []
    for n, d in enumerate(drafts):
        conflict = existing.get(d.name.lower())
        items.append(
            {
                "index": n,
                "name": d.name,
                "transport": d.transport,
                "command": d.command,
                "args": d.args,
                "url": d.url,
                "env_names": sorted(d.env),
                "missing_env": d.missing_env,
                "credential": _credential_view(d, by_ph),
                "conflict_id": conflict.id if conflict else None,
                "warnings": d.warnings,
                "error": _check(d, policy),
            }
        )
    return {"items": items, "warnings": notes}


async def _free_name(s: AsyncSession, base: str, taken: dict[str, Any]) -> str:
    n = 2
    while f"{base} ({n})".lower() in taken:
        n += 1
    return f"{base} ({n})"


async def _new_credential(s: AsyncSession, actor: Principal, draft: ServerDraft) -> Credential:
    base = f"MCP {draft.name}"[:100]
    names = {c.lower() for c in await s.scalars(select(Credential.name))}
    name, n = base, 2
    while name.lower() in names:
        name, n = f"{base} ({n})", n + 1
    return await credentials.create(
        s, name=name, kind="bearer", secret={"token": draft.bearer_secret}, meta=None, actor=actor
    )


async def apply(
    s: AsyncSession,
    actor: Principal,
    payload: Any,
    *,
    choices: list[dict[str, Any]] | None,
    confirm_commands: bool,
    policy: OutboundPolicy,
) -> dict[str, Any]:
    """Zapis wybranych serwerów. Bez ``choices``: nowe tworzone, kolizje pomijane.

    Element ``choices``: ``{"index", "action": create|skip|replace|rename, "env": {NAZWA: wartość}, "credential_id"}``.
    Zwraca ``created``/``replaced``/``skipped`` (nazwy), ``missing`` (nazwa → brakujące wartości) i ``ids`` zapisanych.
    """
    drafts, _notes = parse(payload)
    existing = await _by_name(s)
    by_ph = await _credentials_by_placeholder(s, actor)
    plan: dict[int, dict[str, Any]] = {}
    for c in choices if choices is not None else [{"index": i} for i in range(len(drafts))]:
        idx = c.get("index")
        if not isinstance(idx, int) or not 0 <= idx < len(drafts):
            raise ValidationFailed(
                "Popraw wybór serwerów.",
                [Issue("mcp.import", "Niepoprawny numer serwera.", "choices")],
            )
        plan[idx] = c
    issues: list[Issue] = []
    selected: list[tuple[ServerDraft, dict[str, Any], str]] = []
    skipped: list[str] = []
    for i, d in enumerate(drafts):
        choice = plan.get(i)
        conflict = existing.get(d.name.lower())
        action = (choice or {}).get("action") or ("skip" if conflict else "create")
        if choice is None or action == "skip" or action not in ACTIONS:
            skipped.append(d.name)
            continue
        if action == "create" and conflict:
            skipped.append(d.name)
            continue
        error = _check(d, policy)
        if action == "replace" and conflict and not access.can_edit(actor, conflict.owner_id):
            error = "Serwer o tej nazwie należy do innej osoby. Wybierz inną nazwę albo pomiń."
        if error:
            issues.append(Issue("mcp.import", f"{d.name}: {error}", str(i)))
        selected.append((d, choice, action))
    if issues:
        raise ValidationFailed("Nie da się zaimportować serwerów MCP.", issues)
    if any(d.transport == "stdio" for d, _, _ in selected) and not confirm_commands:
        raise ValidationFailed(
            "Zatwierdź polecenia serwerów MCP.",
            [
                Issue(
                    "mcp.confirm",
                    "Import uruchomi polecenia na serwerze XBPM. Zatwierdź je.",
                    "confirm_commands",
                )
            ],
        )
    created: list[str] = []
    replaced: list[str] = []
    missing: dict[str, list[str]] = {}
    ids: list[str] = []
    for d, choice, action in selected:
        filled = {str(k): str(v) for k, v in (choice.get("env") or {}).items() if v}
        env = {k: filled.get(k) or v for k, v in d.env.items()}
        raw_cred = choice.get("credential_id")
        cred_id = raw_cred if isinstance(raw_cred, str) and raw_cred else None
        if cred_id is None and d.bearer_secret:
            cred_id = (await _new_credential(s, actor, d)).id
        elif cred_id is None and d.bearer_ref and d.bearer_ref in by_ph:
            cred_id = by_ph[d.bearer_ref].id
        gaps = sorted(k for k, v in env.items() if not v)
        if d.bearer_ref and not cred_id:
            gaps.append(f"poświadczenie {d.bearer_ref}")
        if action == "replace" and d.name.lower() in existing:
            srv = existing[d.name.lower()]
            kept = external.open_env(srv)
            merged = {k: v or kept.get(k, "") for k, v in env.items()}
            gaps = [g for g in gaps if not merged.get(g)]
            if not cred_id and srv.credential_id and d.transport == "http":
                cred_id = srv.credential_id
                gaps = [g for g in gaps if not g.startswith("poświadczenie")]
            srv = await external.update(
                s,
                actor,
                srv.id,
                name=srv.name,
                transport=d.transport,
                command=d.command,
                args=d.args,
                env=merged,
                url=d.url,
                credential_id=cred_id,
            )
            replaced.append(srv.name)
        else:
            name = d.name
            if name.lower() in existing:
                name = await _free_name(s, d.name, existing)
            srv = await external.create(
                s,
                actor,
                name=name,
                transport=d.transport,
                command=d.command,
                args=d.args,
                env={k: v or "" for k, v in env.items()},
                url=d.url,
                credential_id=cred_id,
            )
            existing[srv.name.lower()] = srv
            created.append(srv.name)
        if gaps:
            missing[srv.name] = gaps
        ids.append(srv.id)
    audit.record(
        s,
        action="mcp.import",
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="mcp_server",
        target_id=None,
        data={"created": len(created), "replaced": len(replaced), "skipped": len(skipped)},
    )
    return {
        "created": created,
        "replaced": replaced,
        "skipped": skipped,
        "missing": missing,
        "ids": ids,
    }


async def export(s: AsyncSession, actor: Principal, ids: list[str] | None) -> dict[str, Any]:
    stmt = select(McpServer).order_by(func.lower(McpServer.name))
    if ids:
        stmt = stmt.where(McpServer.id.in_(ids))
    clause = access.visible_clause(McpServer, actor)
    if clause is not None:
        stmt = stmt.where(clause)
    # serwery dodatków nie mają konfiguracji, którą dałoby się przenieść
    servers = [x for x in await s.scalars(stmt) if x.transport != external.ADDON]
    if ids and not servers:
        raise NotFound("serwer MCP", ",".join(ids[:5]))
    cred_ids = [x.credential_id for x in servers if x.credential_id]
    names = {
        c.id: c.name for c in await s.scalars(select(Credential).where(Credential.id.in_(cred_ids)))
    }
    audit.record(
        s,
        action="mcp.export",
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="mcp_server",
        target_id=None,
        data={"servers": len(servers)},
    )
    return render(servers, names)
