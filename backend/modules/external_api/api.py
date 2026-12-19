# SPDX-License-Identifier: LicenseRef-ABPM
"""Logika API ``/api/ext/v1``: te same funkcje widoczności i uprawnień co UI, żadnej osobnej logiki dostępu.

Proces widzi aplikacja tylko wtedy, gdy osoba widzi go w XBPM, proces jest opublikowany, ma kanał aplikacji
(„Dostępny w”) i globalny przełącznik integracji tego kanału jest włączony (Ustawienia, Integracje). Start idzie
przez silnik (``Engine.start``), który sam sprawdza widoczność i wersję.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from modules import audit, engine, human, objects, processes, settings
from modules.engine import ProcessRun
from modules.external_api.clients import Client
from modules.identity import Permission, Principal
from modules.processes import ProcessSpec

#: pola, które aplikacja umie wypełnić w małym formularzu (reszta ma wartości domyślne albo zostaje pusta)
FILLABLE = frozenset(
    {"text", "textarea", "number", "date", "boolean", "choice", "multi", "amount", "record"}
)
TERMINAL = frozenset({"succeeded", "failed", "cancelled"})
MAX_TEXT = 20_000

#: globalny przełącznik integracji kanału (Ustawienia, zakładka „Integracje”): wyłączona integracja
#: chowa procesy tego kanału przed aplikacją (lista pusta, start 404)
CHANNEL_SWITCH = {
    "desktop": settings.EXT_CHANNELS_DESKTOP,
    "mail": settings.EXT_CHANNELS_MAIL,
    "salesforce": settings.EXT_CHANNELS_SALESFORCE,
}


async def _integration_off(s: AsyncSession, channel: str) -> bool:
    """Czy globalny przełącznik integracji dla tego kanału jest wyłączony w Ustawieniach."""
    key = CHANNEL_SWITCH.get(channel)
    return key is not None and not bool(await settings.get_value(s, key))


class MailIn(BaseModel):
    subject: str = Field(default="", max_length=1000)
    body: str = Field(default="", max_length=MAX_TEXT)
    sender: str = Field(default="", max_length=320)
    #: nazwy załączników (treść plików przyjdzie w etapie poczty)
    attachments: list[str] = Field(default_factory=list, max_length=50)


class StartIn(BaseModel):
    process_id: str = Field(min_length=1, max_length=36)
    #: tekst z aplikacji (zaznaczenie na pulpicie, opis z rekordu Salesforce)
    text: str = Field(default="", max_length=MAX_TEXT)
    mail: MailIn | None = None
    values: dict[str, Any] = Field(default_factory=dict, max_length=50)


def _field(f: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "key": f.key,
        "label": f.label or f.key,
        "type": f.type,
        "required": f.required,
        "help": f.help,
    }
    if f.options:
        out["options"] = [{"key": o.key, "label": o.label or o.key} for o in f.options]
    if f.type == "record":
        out["object_id"] = f.object_id
    if f.value:
        out["default"] = f.value
    return out


async def _channel_specs(
    s: AsyncSession, p: Principal, channel: str
) -> list[tuple[Any, ProcessSpec]]:
    if await _integration_off(s, channel):
        return []
    visible = {x.id for x in await processes.list_processes(s, p)}
    out = []
    for process, raw in await processes.published_specs(s):
        if process.id not in visible:
            continue
        spec = ProcessSpec.model_validate(raw)
        if spec.channel(channel) is not None and spec.trigger.kind != "process":
            out.append((process, spec))
    return out


async def list_processes(s: AsyncSession, p: Principal, client: Client) -> list[dict[str, Any]]:
    items = []
    for process, spec in await _channel_specs(s, p, client.channel):
        ch = spec.channel(client.channel)
        assert ch is not None
        items.append(
            {
                "id": process.id,
                "name": spec.name,
                "description": spec.description,
                "input_key": ch.input_key,
                "mail": ch.mail.keys() if client.channel == "mail" else None,
                "show_result": ch.show_result,
                "inputs": [
                    _field(f) for f in spec.inputs.all_fields() if f.key and f.type in FILLABLE
                ],
            }
        )
    return items


def _input(spec: ProcessSpec, client: Client, body: StartIn) -> tuple[str, dict[str, Any]]:
    """Tekst i poczta trafiają do wskazanych w kanale parametrów, a reszta do danych wejściowych przebiegu."""
    ch = spec.channel(client.channel)
    assert ch is not None
    keys = {f.key for f in spec.inputs.all_fields() if f.key}
    values = {k: v for k, v in body.values.items() if k in keys}
    loose: list[str] = []
    if body.text.strip():
        if ch.input_key:
            values[ch.input_key] = body.text
        else:
            loose.append(body.text)
    if body.mail is not None:
        parts = {
            "subject": ("Temat", body.mail.subject),
            "body": ("Treść", body.mail.body),
            "sender": ("Nadawca", body.mail.sender),
            "attachments": ("Załączniki", ", ".join(body.mail.attachments)),
        }
        mapped = ch.mail.keys()
        for part, (label, value) in parts.items():
            if not value.strip():
                continue
            if part in mapped:
                values[mapped[part]] = value
            else:
                loose.append(f"{label}: {value}")
    return "\n\n".join(loose), values


async def start(
    s: AsyncSession,
    runner: engine.Engine,
    p: Principal,
    client: Client,
    body: StartIn,
    ip: str | None,
) -> ProcessRun:
    p.require(Permission.PROCESS_RUN)
    process = await processes.get_for(s, p, body.process_id)  # cudzy prywatny = 404
    spec = await processes.published_spec(s, process)
    if spec.channel(client.channel) is None or await _integration_off(s, client.channel):
        raise DomainError(
            "ext.channel",
            f"Proces „{spec.name}” nie jest dostępny w aplikacji {client.name}.",
            status_code=404,
        )
    text, values = _input(spec, client, body)
    run = await runner.start(
        s, p, process.id, text, "", values, {"kind": "app", "label": client.name}
    )
    audit.record(
        s,
        action="ext.run_start",
        actor_type="user",
        actor_id=p.user_id,
        target_type="process_run",
        target_id=run.id,
        data={"client": client.id, "process_id": process.id},
        ip=ip,
    )
    await s.commit()
    return run


async def get_run(s: AsyncSession, p: Principal, run_id: str) -> ProcessRun:
    run = await s.get(ProcessRun, run_id)
    if run is None or not await engine.visibility.can_access(s, p, run):
        raise DomainError("not_found", "Nie znaleziono: przebieg procesu.", status_code=404)
    return run


def brief(run: ProcessRun, web: str) -> dict[str, Any]:
    return {
        "id": run.id,
        "process_id": run.process_id,
        "name": run.name,
        "status": run.status,
        "summary": run.summary,
        "waiting_for_human": run.status == "waiting_human",
        "error": run.error if run.status == "failed" else None,
        "created_at": run.created_at.isoformat(),
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "url": f"{web}/runs/{run.id}",
    }


async def run_detail(s: AsyncSession, run: ProcessRun, web: str) -> dict[str, Any]:
    full = await engine.detail(s, run)
    files = [
        {"name": a["name"], "kind": a["kind"], "size": a["size"]}
        for st in full["steps"]
        for a in st["artifacts"]
    ]
    return {**brief(run, web), "result": full["result"], "artifacts": files}


async def recent_runs(s: AsyncSession, p: Principal, web: str, limit: int) -> list[dict[str, Any]]:
    rows = await s.scalars(
        select(ProcessRun)
        .where(ProcessRun.owner_id == p.user_id)
        .order_by(ProcessRun.created_at.desc())
        .limit(max(1, min(limit, 50)))
    )
    return [brief(r, web) for r in rows]


async def open_tasks(s: AsyncSession, p: Principal, web: str) -> list[dict[str, Any]]:
    """Otwarte zadania, które ta osoba rozstrzyga (te same funkcje co lista „Zadania” w XBPM), najnowsze
    pierwsze. Aplikacja porównuje identyfikatory i powiadamia o nowych, ``url`` otwiera zadanie w XBPM."""
    tasks = [t for t in await human.list_tasks(s, viewer=p) if human.can_decide(t, p)]
    names = await human.run_names(s, [t.run_id for t in tasks])
    return [
        {
            "id": t.id,
            "kind": t.kind,
            "title": t.title,
            "process_name": names.get(t.run_id, ""),
            "run_id": t.run_id,
            "created_at": t.created_at.isoformat(),
            "url": f"{web}/tasks?task={quote(t.id)}",
        }
        for t in tasks
    ]


async def read_record(
    s: AsyncSession, p: Principal, object_id: str, record_id: str
) -> dict[str, Any]:
    """Rekord obiektu z tą samą kontrolą co w UI (``object.manage``). Pola poufne zawsze zamaskowane."""
    p.require(Permission.OBJECT_MANAGE)
    obj = await objects.get_live(s, object_id)
    rec = await objects.records.get_record(s, obj, record_id)
    data = objects.records.record_dict(rec)
    return {**data, "data": objects.records.masked(obj, data["data"])}
