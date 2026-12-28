# SPDX-License-Identifier: LicenseRef-ABPM
"""Logika API ``/api/ext/v1``: te same funkcje widoczności i uprawnień co UI, żadnej osobnej logiki dostępu.

Proces widzi aplikacja tylko wtedy, gdy osoba widzi go w XBPM, proces jest opublikowany, ma kanał aplikacji
(„Dostępny w”) i globalny przełącznik integracji tego kanału jest włączony (Ustawienia, Integracje). Start idzie
przez silnik (``Engine.start``), który sam sprawdza widoczność i wersję.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from app.core.errors import Conflict, DomainError
from app.core.redaction import MASK, TOKEN_LITERAL, redact_text
from app.core.taint import CLEAN, foreign
from modules import (
    artifacts,
    audit,
    effects,
    engine,
    files,
    forms,
    human,
    objects,
    processes,
    settings,
)
from modules.engine import ProcessRun
from modules.external_api.clients import Client
from modules.human import HumanTask
from modules.identity import Permission, Principal
from modules.processes import ProcessSpec

#: pola, które aplikacja umie wypełnić w małym formularzu (reszta ma wartości domyślne albo zostaje pusta)
FILLABLE = frozenset(
    {"text", "textarea", "number", "date", "boolean", "choice", "multi", "amount", "record"}
)
TERMINAL = frozenset({"succeeded", "failed", "cancelled"})
MAX_TEXT = 20_000
MAX_FILES = 10
#: ile znaków wyniku i notatki kroku dostaje aplikacja (cały wynik przebiegu jest w ``result``)
STEP_TEXT = 4_000
#: rodzaje zadań, które osoba rozstrzyga w samej aplikacji (naprawy w XBPM); formularz tylko z polami, które
#: aplikacja umie pokazać (``form_support``)
INLINE_KINDS = frozenset(
    {"approval", "question", "review", "manual", "repair", "repair_process", "ack", "checkpoint"}
)
#: krótka treść zadania do powiadomienia systemowego (dymek na pulpicie)
SUMMARY_CHARS = 200
#: ile zadań aplikacja dostaje naraz (dalsze przez ``offset``, liczba wszystkich w ``total``)
TASKS_PAGE = 200
_MARKDOWN = re.compile(r"!\[[^\]]*\]\([^)]*\)|[*_`#>|]+|\[([^\]]*)\]\([^)]*\)")
#: formularz, którego aplikacja nie pokaże (rekord, obiekt, tabela w naprawie): zadanie zostaje w XBPM
UNSUPPORTED: Any = object()
#: pola formularza zadania, które aplikacja pokazuje i wypełnia (rekord i obiekt wymagają XBPM)
FORM_INPUTS = frozenset(
    {"text", "textarea", "number", "amount", "date", "boolean", "choice", "multi", "table"}
)
FORM_READONLY = frozenset({"status", "data", "json"})

#: globalny przełącznik integracji kanału (Ustawienia, zakładka „Integracje”): wyłączona integracja
#: chowa procesy tego kanału przed aplikacją (lista pusta, start 404)
CHANNEL_SWITCH = {
    "desktop": settings.EXT_CHANNELS_DESKTOP,
    "mail": settings.EXT_CHANNELS_MAIL,
    "salesforce": settings.EXT_CHANNELS_SALESFORCE,
    "mobile": settings.EXT_CHANNELS_MOBILE,
}


async def integration_off(s: AsyncSession, channel: str) -> bool:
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
    #: pliki wgrane wcześniej przez ``POST /v1/files`` (obrazy i dokumenty z promptu na pulpicie)
    files: list[str] = Field(default_factory=list, max_length=MAX_FILES)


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
    if await integration_off(s, channel):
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
    if spec.channel(client.channel) is None or await integration_off(s, client.channel):
        raise DomainError(
            "ext.channel",
            f"Proces „{spec.name}” nie jest dostępny w aplikacji {client.name}.",
            status_code=404,
        )
    text, values = _input(spec, client, body)
    attached = await _owned_files(s, p, client, body.files)
    # pracownik pisze w aplikacji sam, ale wiadomość z poczty napisał ktoś inny
    origin = CLEAN if body.mail is None else foreign("mail", client.name)
    run = await runner.start(
        s,
        p,
        process.id,
        text,
        "",
        values,
        {"kind": "app", "label": client.name, "origin": origin.to_dict()},
        files=attached,
    )
    audit.record(
        s,
        action="ext.run_start",
        actor_type="user",
        actor_id=p.user_id,
        target_type="process_run",
        target_id=run.id,
        data={"client": client.id, "process_id": process.id, "files": len(attached)},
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


def _step_text(text: str | None) -> str:
    """Wynik albo notatka kroku dla aplikacji: bez sekretów i najwyżej ``STEP_TEXT`` znaków."""
    clean = TOKEN_LITERAL.sub(MASK, redact_text(text or ""))
    return clean if len(clean) <= STEP_TEXT else clean[: STEP_TEXT - 1] + "…"


async def _run_parts(
    s: AsyncSession, run: ProcessRun
) -> tuple[dict[str, Any], list[tuple[str | None, dict[str, Any]]]]:
    """Szczegóły przebiegu i jego kroki razem z krokami gałęzi równoległych (nazwa gałęzi, krok), po kolei.
    Gałąź to część tego samego przebiegu, więc widzi ją ten, kto widzi przebieg."""
    full = await engine.detail(s, run)
    steps: list[tuple[str | None, dict[str, Any]]] = [(None, st) for st in full["steps"]]
    for b in full["branches"]:
        branch = await s.get(ProcessRun, b["id"])
        if branch is not None:
            part = await engine.detail(s, branch)
            steps += [(b["branch_name"] or b["name"], st) for st in part["steps"]]
    steps.sort(key=lambda item: item[1]["started_at"])
    return full, steps


def _step(branch: str | None, st: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": st["id"],
        "title": st["title"],
        "kind": st["kind"],
        "status": st["status"],
        "agent": st["agent"]["name"] if st["agent"] else None,
        "branch": branch,
        #: krok unieważniony przez wznowienie przebiegu od wcześniejszego miejsca
        "voided": st["voided"],
        "output": _step_text(st["output"]),
        "note": _step_text(st["note"]),
        "started_at": st["started_at"],
        "finished_at": st["finished_at"],
        "duration_ms": st["metrics"].get("duration_ms"),
        "files": [a["id"] for a in st["artifacts"] if a["kind"] == "file"],
    }


def _artifact(a: dict[str, Any]) -> dict[str, Any]:
    out = {"id": a["id"], "name": a["name"], "kind": a["kind"], "size": a["size"]}
    if a["kind"] == "link" and str(a["location"]).startswith(("https://", "http://")):
        out["url"] = a["location"]
    return out


async def run_detail(s: AsyncSession, run: ProcessRun, web: str) -> dict[str, Any]:
    full, steps = await _run_parts(s, run)
    return {
        **brief(run, web),
        "result": full["result"],
        "artifacts": [_artifact(a) for _, st in steps for a in st["artifacts"]],
        "steps": [_step(branch, st) for branch, st in steps],
    }


async def run_file(
    s: AsyncSession, run: ProcessRun, artifact_id: str, runs_dir: Path
) -> tuple[Path, str]:
    """Plik wyniku tego przebiegu (tylko taki, który pokazuje ``run_detail``), jako ścieżka i nazwa. Plik innego
    przebiegu, link i plik spoza katalogu roboczego dają 404."""
    _, steps = await _run_parts(s, run)
    found = {a["id"] for _, st in steps for a in st["artifacts"] if a["kind"] == "file"}
    if artifact_id not in found:
        raise DomainError("not_found", "Nie znaleziono: plik wyniku.", status_code=404)
    return await artifacts.file_path(s, runs_dir, artifact_id)


def effect_brief(e: dict[str, Any], web: str) -> dict[str, Any]:
    """Skutek w poczekalni na liście aplikacji (bez identyfikatorów kroków i węzłów)."""
    keys = ("id", "kind", "title", "service_name", "step_title", "args", "send_at")
    run = e["process_run_id"]
    return {
        **{k: e[k] for k in keys},
        "state": e["outcome"],
        "run_id": run,
        "url": f"{web}/runs/{run}" if run else None,
    }


async def waiting_effects(
    s: AsyncSession, p: Principal, client: Client, web: str, limit: int, offset: int
) -> dict[str, Any]:
    """Poczekalnia w aplikacji to decyzje, więc włącza ją ten sam przełącznik co zadania."""
    await _require(s, client, "tasks")
    page = await effects.list_waiting(s, p, limit=limit, offset=offset)
    return {**page, "items": [effect_brief(e, web) for e in page["items"]]}


async def stop_effect(
    s: AsyncSession,
    room: effects.WaitingRoom,
    p: Principal,
    client: Client,
    effect_id: str,
    web: str,
) -> dict[str, Any]:
    await _require(s, client, "tasks")
    effect = await effects.get_editable(s, p, effect_id)
    await room.stop(s, effect, p)
    return effect_brief(effects.to_dict(effect), web)


async def recent_runs(s: AsyncSession, p: Principal, web: str, limit: int) -> list[dict[str, Any]]:
    rows = await s.scalars(
        select(ProcessRun)
        .options(defer(ProcessRun.state), defer(ProcessRun.input), defer(ProcessRun.spec))
        .where(
            ProcessRun.owner_id == p.user_id,
            ProcessRun.parent_run_id.is_(None),
            ProcessRun.world_id.is_(None),
        )
        .order_by(ProcessRun.created_at.desc())
        .limit(max(1, min(limit, 50)))
    )
    return [brief(r, web) for r in rows]


def summary(body: str) -> str:
    """Treść zadania jako krótki zwykły tekst (bez Markdown i obrazów), do powiadomienia systemowego."""
    text = _MARKDOWN.sub(lambda m: m.group(1) or " ", body or "")
    text = " ".join(text.split())
    return text if len(text) <= SUMMARY_CHARS else text[: SUMMARY_CHARS - 1].rstrip() + "…"


async def _claims(s: AsyncSession, p: Principal, tasks: list[HumanTask]) -> dict[str, Any]:
    """Kto ma które zadanie („Biorę to”), wolne nie mają wpisu."""
    known = await human.claims.names(s, [h for t in tasks if (h := human.claims.holder(t))])
    return {t.id: c for t in tasks if (c := human.claims.to_dict(t, p, known))}


#: komunikaty 409 zadania dla aplikacji (bez odsyłania do XBPM, bo przejęcie jest też w aplikacji)
TASK_ERRORS = {
    "pl": {
        "human.claimed": "Zadanie ma teraz: {name}. Żeby odpowiedzieć, najpierw trzeba je przejąć. Wpisany tekst zostaje.",
        "human.closed": "To zadanie zostało już zamknięte.",
        "someone": "inna osoba",
    },
    "en": {
        "human.claimed": "{name} has this task now. Take it over to answer. Your text stays.",
        "human.closed": "This task is already closed.",
        "someone": "Another person",
    },
}


def task_error(err: Conflict, accept_language: str) -> Conflict:
    """Ten sam błąd (kod i status) z komunikatem po polsku albo po angielsku, zależnie od ``Accept-Language``
    aplikacji (bez nagłówka po polsku, jak dawniej)."""
    texts = TASK_ERRORS["en" if accept_language.strip().lower().startswith("en") else "pl"]
    if err.code not in texts:
        return err
    name = getattr(err, "holder_name", "") or texts["someone"]
    return Conflict(err.code, texts[err.code].format(name=name))


def task_brief(
    t: HumanTask, names: dict[str, str], web: str, claim: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Zadanie na liście aplikacji. ``notify`` = pokaż je jako powiadomienie systemowe (``title`` i ``summary``),
    ``claim`` = kto je przyjął (``None``, gdy wolne)."""
    return {
        "claim": claim,
        "id": t.id,
        "kind": t.kind,
        "title": t.title,
        "summary": summary(t.body),
        "notify": t.notify,
        "process_name": names.get(t.run_id, ""),
        "run_id": t.run_id,
        "created_at": t.created_at.isoformat(),
        "url": f"{web}/tasks?task={quote(t.id)}",
    }


async def open_tasks(
    s: AsyncSession,
    p: Principal,
    web: str,
    *,
    q: str = "",
    limit: int = TASKS_PAGE,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """Otwarte zadania, które ta osoba rozstrzyga (te same funkcje co lista „Zadania” w XBPM), najnowsze
    pierwsze. Aplikacja porównuje identyfikatory i powiadamia o nowych, ``url`` otwiera zadanie w XBPM.
    Zadanie przydzielone osobno innej osobie (krok z osobnym zadaniem dla każdego) nie trafia do aplikacji
    administratora, choć administrator je widzi w XBPM."""
    tasks = await human.list_tasks(s, viewer=p, own=True, q=q, limit=limit, offset=offset)
    names = await human.run_names(s, [t.run_id for t in tasks])
    held = await _claims(s, p, tasks)
    return [task_brief(t, names, web, held.get(t.id)) for t in tasks]


async def count_open_tasks(s: AsyncSession, p: Principal, q: str = "") -> int:
    return await human.count_tasks(s, human.TaskFilter(p, own=True, q=q))


async def read_record(
    s: AsyncSession, p: Principal, object_id: str, record_id: str
) -> dict[str, Any]:
    """Rekord obiektu z tą samą kontrolą co w UI (``record.view``). Pola poufne zawsze zamaskowane."""
    p.require(Permission.RECORD_VIEW)
    obj = await objects.get_live(s, object_id)
    rec = await objects.records.get_record(s, obj, record_id)
    data = objects.records.record_dict(rec)
    return {**data, "data": objects.records.masked(obj, data["data"])}


# --- funkcje włączane przez administratora (pulpit) ----------------------------------------------


#: funkcje aplikacji z klawiszami ustawień (pulpit i telefon, telefon ma też powiadomienia push)
FEATURE_KEYS: dict[str, dict[str, str]] = {
    "desktop": {
        "tasks": settings.EXT_DESKTOP_TASKS,
        "files": settings.EXT_DESKTOP_FILES,
        "agents": settings.EXT_DESKTOP_AGENTS,
    },
    "mobile": {
        "tasks": settings.EXT_MOBILE_TASKS,
        "files": settings.EXT_MOBILE_FILES,
        "agents": settings.EXT_MOBILE_AGENTS,
        "push": settings.EXT_MOBILE_PUSH,
    },
}


async def feature_on(s: AsyncSession, client: Client, name: str) -> bool:
    key = FEATURE_KEYS.get(client.channel, {}).get(name)
    return key is not None and bool(await settings.get_value(s, key))


async def features(s: AsyncSession, client: Client) -> dict[str, bool]:
    """Co administrator włączył dla tej aplikacji (zadania w aplikacji, pliki w prompcie, rozmowy z agentami,
    na telefonie też push). Tylko pulpit i telefon."""
    names = (
        ("tasks", "files", "agents", "push")
        if client.channel == "mobile"
        else ("tasks", "files", "agents")
    )
    return {n: await feature_on(s, client, n) for n in names}


async def _require(s: AsyncSession, client: Client, name: Literal["tasks", "files"]) -> None:
    if not (await features(s, client))[name]:
        raise DomainError("not_found", "Nie ma takiego adresu.", status_code=404)


# --- pliki z promptu -------------------------------------------------------------------------------


async def upload_file(
    s: AsyncSession,
    p: Principal,
    client: Client,
    name: str,
    content_type: str,
    data: bytes,
    ip: str | None,
) -> dict[str, Any]:
    """Plik z promptu aplikacji. Należy do osoby, która go wgrała, i tylko ona może go dołączyć do przebiegu."""
    await _require(s, client, "files")
    p.require(Permission.PROCESS_RUN)
    if not data:
        raise DomainError("ext.file_empty", "Plik jest pusty.", status_code=422)
    saved = await files.save(s, data, name, content_type, created_by=p.user_id)
    audit.record(
        s,
        action="ext.file_upload",
        actor_type="user",
        actor_id=p.user_id,
        target_type="file",
        target_id=saved.id,
        data={"client": client.id, "size": saved.size, "type": saved.content_type},
        ip=ip,
    )
    await s.commit()
    return files.ref(saved)


async def _owned_files(
    s: AsyncSession, p: Principal, client: Client, ids: list[str]
) -> list[dict[str, Any]]:
    """Opisy plików do dołączenia. Cudzy albo nieistniejący plik to 404, funkcja wyłączona to 404."""
    if not ids:
        return []
    await _require(s, client, "files")
    out: list[dict[str, Any]] = []
    for fid in dict.fromkeys(ids):
        f = await s.get(files.StoredFile, fid)
        if f is None or f.created_by != p.user_id:
            raise DomainError("not_found", "Nie znaleziono: plik.", status_code=404)
        out.append(files.ref(f))
    return out


# --- zadania w aplikacji -----------------------------------------------------------------------------

_FILE_LINK = re.compile(r"(?<![\w/])/api/files/([0-9a-f-]{32,36})")


def _own_links(text: str) -> str:
    """Pliki XBPM w treści zadania (``/api/files/ID``) mają w API aplikacji własny adres z tokenem."""
    return _FILE_LINK.sub(lambda m: f"/api/ext/v1/files/{m.group(1)}", text)


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "tak" if value else "nie"
    if isinstance(value, (list, tuple)):
        return ", ".join(_cell(v) for v in value)
    if isinstance(value, dict):
        if files.file_id(value) is not None:
            inner = value.get("$file", value)
            return str(inner.get("name") or "plik") if isinstance(inner, dict) else "plik"
        return ", ".join(f"{k}: {_cell(v)}" for k, v in value.items())
    text = str(value).replace("\r", "").replace("\n", " ").replace("|", "\\|").strip()
    return text[:400]


def _review_markdown(task: Any) -> str:
    """Dane do sprawdzenia (zadanie „podgląd”) jako tabele Markdown, żeby aplikacja pokazała je tak jak treść."""
    try:
        form = forms.Form.model_validate(task.form)
    except Exception:
        return ""
    prefill = task.prefill or {}
    rows: list[str] = []
    tables: list[str] = []
    for f in form.input_fields():
        value = prefill.get(f.key)
        label = _cell(f.label or f.key)
        if f.type == "table":
            data = value.get("rows") if isinstance(value, dict) else value
            if isinstance(data, list) and data and all(isinstance(r, dict) for r in data):
                cols = list(dict.fromkeys(k for r in data[:200] for k in r))[:12]
                head = "| " + " | ".join(_cell(c) for c in cols) + " |"
                sep = "|" + "---|" * len(cols)
                body = ["| " + " | ".join(_cell(r.get(c)) for c in cols) + " |" for r in data[:200]]
                tables.append("\n".join([f"**{label}**", "", head, sep, *body]))
            continue
        if value in (None, "", []):
            continue
        rows.append(f"| {label} | {_cell(value)} |")
    parts = []
    if rows:
        parts.append("\n".join(["| Pole | Wartość |", "|---|---|", *rows]))
    parts.extend(tables)
    return "\n\n".join(parts)


def _form_field(f: Any, locked: bool) -> dict[str, Any]:
    out: dict[str, Any] = {
        "key": f.key,
        "label": f.label or f.key,
        "type": f.type,
        "required": f.required,
        "help": f.help,
        "editable": not locked,
    }
    if f.options:
        out["options"] = [{"key": o.key, "label": o.label or o.key} for o in f.options]
    if f.type in ("number", "amount"):
        out.update(min=f.min, max=f.max, step_by=f.step_by, unit=f.unit)
    if f.type == "date":
        out.update(date_format=f.date_format, min_date=f.min_date, max_date=f.max_date)
    if f.type in ("text", "textarea"):
        out["max_length"] = f.max_length
    if f.type == "table":
        out.update(
            columns=[{"key": c.key, "label": c.label} for c in f.columns],
            select=f.select,
        )
    if f.type == "info":
        out["text"] = _own_links(f.value)
    return out


def form_view(task: Any) -> Any:
    """Formularz zadania manualnego, podglądu albo naprawy dla aplikacji: pola, wartości wstępne i to, co wolno
    zmienić. ``None``, gdy zadanie nie ma formularza, ``UNSUPPORTED``, gdy ma pole, którego aplikacja nie obsłuży
    (rekord, obiekt, tabela w naprawie): wtedy zadanie otwiera się w XBPM."""
    if task.kind not in ("manual", "review", "repair") or not task.form:
        return None
    try:
        form = forms.Form.model_validate(task.form)
    except Exception:
        return UNSUPPORTED
    if not form.all_fields():
        return None
    prefill = task.prefill or {}
    fields: list[dict[str, Any]] = []
    for f in form.all_fields():
        if f.type in ("spacer", "image", "object"):
            if f.type == "object":
                return UNSUPPORTED
            continue
        if f.type == "info":
            if f.value.strip():
                fields.append(_form_field(f, True))
            continue
        if f.type not in FORM_INPUTS and f.type not in FORM_READONLY:
            return UNSUPPORTED
        if task.kind == "repair" and f.type == "table":
            return UNSUPPORTED  # naprawa przyjmuje wiersze, nie ich numery
        if task.kind in ("manual", "repair"):
            locked = f.type in FORM_READONLY
        else:
            locked = (
                f.type in FORM_READONLY
                or form.read_only
                or (not f.editable and f.key not in (task.undecided or []))
            )
        fields.append(_form_field(f, locked))
    values = {
        k: prefill[k]
        for k in (f["key"] for f in fields)
        if k in prefill and prefill[k] not in (None, "")
    }
    return {"fields": fields, "values": values, "read_only": form.read_only}


async def task_detail(
    s: AsyncSession, p: Principal, client: Client, web: str, task_id: str
) -> dict[str, Any]:
    await _require(s, client, "tasks")
    task = await human.get(s, task_id, p)  # cudze zadanie = 404
    names = await human.run_names(s, [task.run_id])
    body = _own_links(task.body or "")
    form = form_view(task)
    if task.kind == "review" and form is None:
        extra = _review_markdown(task)
        body = f"{body}\n\n{extra}".strip()
    inline = task.kind in INLINE_KINDS and form is not UNSUPPORTED
    if form is UNSUPPORTED:
        form = None
    modes: list[str] | None = None
    if task.kind == "repair_process":
        meta = (task.prefill or {}).get("$repair") or {}
        modes = [
            m for m in meta.get("modes") or ["apply"] if m in ("run", "continue", "apply", "agent")
        ]
        changes = [c for c in meta.get("changes") or [] if isinstance(c, dict)]
        if changes:
            lines = [
                f"**{_cell(c.get('title'))}**\n\n- było: {_cell(c.get('before')) or '(puste)'}\n- będzie: {_cell(c.get('after'))}"
                for c in changes[:50]
            ]
            body = f"{body}\n\n**Proponowane zmiany**\n\n" + "\n\n".join(lines)
    decide = human.can_decide(task, p)
    held = await _claims(s, p, [task])
    return {
        "claim": held.get(task.id),
        # czy zadanie może rozstrzygnąć więcej niż jedna osoba (wtedy „Biorę to” ma sens)
        "shared": await human.claims.is_shared(s, task),
        "id": task.id,
        "kind": task.kind,
        "title": task.title,
        "body": body,
        "summary": summary(task.body),
        "notify": task.notify,
        "process_name": names.get(task.run_id, ""),
        "run_id": task.run_id,
        "created_at": task.created_at.isoformat(),
        "status": task.status,
        "can_decide": decide,
        "inline": inline,
        "form": form,
        "modes": modes,
        "repair": task.kind in ("repair", "repair_process"),
        "allow_reject": task.kind not in ("review", "ack")
        or (task.kind == "review" and task.allow_reject),
        "needs_reason": task.kind in ("approval", "review", "checkpoint") and not task.final,
        #: punkt kontrolny: lista poprawek „było, będzie”; ``approve`` przyjmuje wszystkie, ``values.accept`` wybrane
        "corrections": [
            {k: c.get(k) for k in ("id", "step_title", "label", "before", "after", "reason")}
            for c in human.checkpoint_corrections(task)
        ],
        "assistant": (task.assistant or {}).get("name") if task.assistant else None,
        "url": f"{web}/tasks?task={quote(task.id)}",
    }


class DecisionIn(BaseModel):
    decision: Literal["approve", "reject"] | None = None
    #: uwagi przy odrzuceniu albo odpowiedź na pytanie agenta
    text: str = Field(default="", max_length=MAX_TEXT)
    #: wartości pól formularza (zadanie manualne i podgląd z polami do poprawy); tabela = numery wierszy
    values: dict[str, Any] = Field(default_factory=dict, max_length=100)


class ClaimIn(BaseModel):
    #: przejęcie: identyfikator osoby z pola ``claim``, od której świadomie przejmujemy zadanie
    take_from: str | None = Field(default=None, max_length=36)


async def claim_task(
    s: AsyncSession,
    p: Principal,
    client: Client,
    task_id: str,
    take_from: str | None,
    ip: str | None,
    *,
    release: bool = False,
) -> dict[str, Any]:
    """„Biorę to” i „Oddaj” z aplikacji: te same reguły co w UI. Ponowne przyjęcie przez tę samą osobę
    przedłuża je (wygasa po 30 min bez aktywności)."""
    await _require(s, client, "tasks")
    p.require(Permission.TASK_WORK)
    task = await human.get_to_decide(s, task_id, p)
    before = human.claims.holder(task)
    if release:
        await human.claims.release(s, p, task)
    else:
        await human.claims.claim(s, p, task, take_from=take_from)
    if human.claims.holder(task) != before:
        audit.record(
            s,
            action="ext.task_release" if release else "ext.task_claim",
            actor_type="user",
            actor_id=p.user_id,
            target_type="task",
            target_id=task.id,
            run_id=task.run_id,
            data={"client": client.id},
            ip=ip,
        )
    await s.commit()
    held = await _claims(s, p, [task])
    return {"id": task.id, "claim": held.get(task.id)}


async def renew_claim(
    s: AsyncSession, p: Principal, client: Client, task_id: str
) -> dict[str, Any]:
    """Puls otwartego zadania: przedłuża przyjęcie tylko temu, kto je nadal ma. Po „Oddaj”, przejęciu albo
    zamknięciu nic nie zmienia i zwraca stan."""
    await _require(s, client, "tasks")
    p.require(Permission.TASK_WORK)
    task = await human.get_to_decide(s, task_id, p)
    await human.claims.renew(s, p, task)
    await s.commit()
    held = await _claims(s, p, [task])
    return {"id": task.id, "claim": held.get(task.id)}


async def decide_task(
    s: AsyncSession,
    p: Principal,
    client: Client,
    task_id: str,
    body: DecisionIn,
    ip: str | None,
) -> HumanTask:
    """Zatwierdzenie, odrzucenie albo odpowiedź: te same reguły co w UI (``human.complete``). Wołający po
    ``commit`` budzi nasłuchiwaczy zadań, czyli silnik wznawia przebieg."""
    await _require(s, client, "tasks")
    task = await human.get(s, task_id, p)
    if task.kind not in INLINE_KINDS or form_view(task) is UNSUPPORTED:
        raise DomainError(
            "ext.task_not_inline",
            "To zadanie wypełnia się w XBPM. Otwórz je w przeglądarce.",
            status_code=409,
        )
    done = await human.complete(
        s, p, task_id, decision=body.decision, text=body.text, values=body.values or None
    )
    audit.record(
        s,
        action="ext.task_decide",
        actor_type="user",
        actor_id=p.user_id,
        target_type="task",
        target_id=done.id,
        run_id=done.run_id,
        data={"client": client.id, "kind": done.kind, "decision": body.decision},
        ip=ip,
    )
    await s.commit()
    return done


async def _task_shows_file(s: AsyncSession, p: Principal, file_id: str) -> bool:
    """Plik jest w treści otwartego zadania, które ta osoba widzi (albo w jego danych, ``human.file_reader``)."""
    if await human.file_reader(s, p, file_id):
        return True
    found = select(HumanTask.id).where(HumanTask.body.like(f"%{file_id}%"), *human.visible_where(p))
    return await s.scalar(found.limit(1)) is not None


async def open_task_ids(s: AsyncSession, p: Principal) -> list[str]:
    """Identyfikatory otwartych zadań osoby (do strumienia zmian, bez treści)."""
    return sorted(await human.task_ids(s, human.TaskFilter(p, own=True)))


async def new_tasks(
    s: AsyncSession, p: Principal, web: str, ids: list[str]
) -> list[dict[str, Any]]:
    """Nowe zadania ze strumienia zmian (``tasks.new``), żeby aplikacja pokazała powiadomienie bez pytania o listę."""
    if not ids:
        return []
    rows = list(await s.scalars(select(HumanTask).where(HumanTask.id.in_(ids[:20]))))
    names = await human.run_names(s, [t.run_id for t in rows])
    held = await _claims(s, p, rows)
    return [task_brief(t, names, web, held.get(t.id)) for t in rows]


async def task_file(
    s: AsyncSession, p: Principal, client: Client, file_id: str
) -> tuple[Any, bytes]:
    """Obraz albo plik z treści zadania: tylko dla osoby, która widzi to zadanie (``human.file_reader``)
    albo sama go wgrała."""
    await _require(s, client, "tasks")
    f = await files.get(s, file_id)
    if f.created_by != p.user_id and not await _task_shows_file(s, p, file_id):
        raise DomainError("not_found", "Nie znaleziono: plik.", status_code=404)
    return await files.content(s, file_id)
