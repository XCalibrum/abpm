# SPDX-License-Identifier: LicenseRef-ABPM
"""CRUD listy komend lokalnych z audytem oraz opis narzędzia MCP dla agenta."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import DomainError, Issue
from modules import audit
from modules.local_commands.models import LocalCommand
from modules.local_commands.spec import SKILL_PREFIX, CommandSpec, tool_name


def not_found(command_id: str) -> DomainError:
    return DomainError(
        "local_commands.not_found",
        f"Nie ma komendy „{command_id}”.",
        technical=command_id,
        status_code=404,
    )


def parse(data: Any, *, command_id: str | None = None) -> CommandSpec:
    if isinstance(data, dict) and command_id is not None:
        data = {**data, "id": command_id}
    try:
        return CommandSpec.model_validate(data)
    except ValidationError as exc:
        issues = [
            Issue(
                "local_commands.invalid",
                str(e["msg"]).removeprefix("Value error, "),
                ".".join(str(x) for x in e["loc"]),
            )
            for e in exc.errors()
        ]
        raise DomainError(
            "local_commands.invalid",
            "Komenda ma błędy: " + " ".join(i.message for i in issues[:3]),
            issues=issues,
            status_code=422,
        ) from exc


def _spec(row: LocalCommand) -> CommandSpec:
    return CommandSpec.model_validate({**row.spec, "id": row.id, "enabled": row.enabled})


async def list_commands(s: AsyncSession, *, only_enabled: bool = False) -> list[CommandSpec]:
    rows = (await s.execute(select(LocalCommand).order_by(LocalCommand.id))).scalars()
    out = [_spec(r) for r in rows]
    return [c for c in out if c.enabled] if only_enabled else out


async def get(s: AsyncSession, command_id: str) -> CommandSpec:
    row = await s.get(LocalCommand, command_id)
    if row is None:
        raise not_found(command_id)
    return _spec(row)


async def existing_ids(s: AsyncSession, *, only_enabled: bool = True) -> set[str]:
    return {c.id for c in await list_commands(s, only_enabled=only_enabled)}


async def save(
    s: AsyncSession,
    spec: CommandSpec,
    *,
    create: bool,
    user_id: str,
    username: str,
    commit: bool = True,
    action: str = "",
) -> CommandSpec:
    """Zapis wpisu z audytem. ``commit=False``: tylko ``flush`` (import paczki działa w punkcie zapisu)."""
    row = await s.get(LocalCommand, spec.id)
    if create and row is not None:
        raise DomainError(
            "local_commands.exists", f"Komenda „{spec.id}” już istnieje.", status_code=409
        )
    if not create and row is None:
        raise not_found(spec.id)
    body = spec.model_dump(exclude={"id", "enabled"})
    before = None if row is None else row.spec
    if row is None:
        row = LocalCommand(id=spec.id, spec=body, enabled=spec.enabled)
        s.add(row)
    row.spec, row.enabled = body, spec.enabled
    row.updated_at, row.updated_by = utcnow(), username
    audit.record(
        s,
        action=action or ("local_command.create" if create else "local_command.update"),
        actor_type=audit.ActorType.USER,
        actor_id=user_id,
        target_type="local_command",
        target_id=spec.id,
        data={"executable": spec.executable, "args": spec.args, "before": before},
    )
    if commit:
        await s.commit()
    else:
        await s.flush()
    return spec


async def delete(s: AsyncSession, command_id: str, *, user_id: str) -> None:
    """Usuwa komendę. Wpis ``cmd:<id>`` w skillach zostaje martwy i jest pomijany przy uruchomieniu."""
    row = await s.get(LocalCommand, command_id)
    if row is None:
        raise not_found(command_id)
    await s.delete(row)
    audit.record(
        s,
        action="local_command.delete",
        actor_type=audit.ActorType.USER,
        actor_id=user_id,
        target_type="local_command",
        target_id=command_id,
        data={},
    )
    await s.commit()


def export_spec(cmd: CommandSpec) -> dict[str, Any]:
    """Plik eksportu bez stanu włączenia. Import tworzy komendę włączoną: administrator widzi linię komendy w podglądzie."""
    return cmd.model_dump(exclude={"enabled"})


def describe_tool(cmd: CommandSpec) -> tuple[str, str, dict[str, Any]]:
    """Nazwa, opis i schemat argumentów narzędzia MCP dla komendy."""
    props: dict[str, Any] = {}
    for p in cmd.params:
        prop: dict[str, Any] = {"type": "string", "description": p.description or p.name}
        if p.choices:
            prop["enum"] = p.choices
        props[p.name] = prop
    schema = {
        "type": "object",
        "properties": props,
        "required": [p.name for p in cmd.params if p.required and not p.default],
        "additionalProperties": False,
    }
    description = (
        f"{cmd.name}. {cmd.description}".strip()
        + " Uruchamia stałą komendę lokalną na serwerze XBPM i zwraca kod wyjścia oraz jej wynik."
    )
    return tool_name(cmd.id), description, schema


def is_skill_ref(value: str) -> bool:
    return value.startswith(SKILL_PREFIX)
