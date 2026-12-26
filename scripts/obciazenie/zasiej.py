# SPDX-License-Identifier: LicenseRef-ABPM
"""Zasiew PUSTEJ bazy zmyślonymi danymi do próby obciążeniowej.

Uruchamiać z katalogu ``backend`` (interpreter z venv):

    python ../scripts/obciazenie/zasiej.py C:/sciezka/proba.db [--skala 1.0]

Odmawia pracy, gdy plik bazy już istnieje albo nazywa się ``abpm.db``. Dane są zmyślone, konta mają hasło
``Proba-Obciazenia-2026`` (``admin``, ``autor``, ``pracownik``).
"""

from __future__ import annotations

import argparse
import asyncio
import random
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path.cwd()))

from sqlalchemy import insert

import app.models  # noqa: F401
from app.core.db import Base, create_engine
from modules.identity.security import hash_password
from modules.processes import ProcessSpec

PASSWORD = "Proba-Obciazenia-2026"  # noqa: S105 (konta w bazie probnej)
NOW = datetime.now(UTC)
rnd = random.Random(20261226)  # noqa: S311 (powtarzalne dane zmyslone)


def uid() -> str:
    return str(uuid.UUID(int=rnd.getrandbits(128), version=4))


def ago(days: float) -> datetime:
    return NOW - timedelta(days=days)


def spec_dict(name: str) -> dict[str, Any]:
    return ProcessSpec.model_validate(
        {
            "name": name,
            "pools": [{"id": "p1", "name": "System", "system": True}],
            "steps": [
                {"id": "w1", "kind": "wait", "title": "Poczekaj", "wait_minutes": 60, "pool": "p1"},
                {"id": "e1", "kind": "end", "title": "Koniec", "pool": "p1"},
            ],
            "edges": [{"id": "k1", "source": "w1", "target": "e1"}],
            "start": "w1",
        }
    ).model_dump(mode="json")


def chunks(rows: list[dict[str, Any]], n: int = 2000) -> list[list[dict[str, Any]]]:
    return [rows[i : i + n] for i in range(0, len(rows), n)]


async def put(conn: Any, table: str, rows: list[dict[str, Any]]) -> None:
    # executemany wymaga tych samych kluczy w każdym wierszu (brakujące są w kolumnach z NULL)
    keys = {k for r in rows for k in r}
    rows = [{**dict.fromkeys(keys), **r} for r in rows]
    for part in chunks(rows):
        await conn.execute(insert(Base.metadata.tables[table]), part)
    print(f"  {table}: {len(rows)}", flush=True)


async def seed(url: str, k: float) -> None:
    def n(x: int) -> int:
        return max(1, int(x * k))

    engine = create_engine(url)
    async with engine.begin() as conn:
        # -------------------------------------------------- konta
        pwd = hash_password(PASSWORD)
        users = []
        roles = []
        special = {"admin": "administrator", "autor": "process_author", "pracownik": "executor"}
        for name, role in special.items():
            i = uid()
            users.append(
                {"id": i, "username": name, "display_name": f"Konto {name}", "password_hash": pwd}
            )
            roles.append({"user_id": i, "role": role})
        ids = {u["username"]: u["id"] for u in users}
        for x in range(n(3000)):
            i = uid()
            users.append(
                {
                    "id": i,
                    "username": f"osoba{x:05d}",
                    "display_name": f"Osoba Testowa {x}",
                    "password_hash": None,
                }
            )
            roles.append({"user_id": i, "role": "executor"})
        others = [u["id"] for u in users[3:]]
        await put(conn, "users", users)
        await put(conn, "user_roles", roles)

        # -------------------------------------------------- agenci i procesy
        agents = []
        for x in range(n(500)):
            owner = ids["autor"] if x < 10 else rnd.choice(others)
            agents.append(
                {
                    "id": uid(),
                    "name": f"Agent próbny {x:04d}",
                    "spec": {"name": f"Agent próbny {x:04d}", "description": "zmyślony"},
                    "owner_id": owner,
                    "visibility": "public" if x % 2 else "private",
                    "tags": [],
                    "created_at": ago(100),
                    "updated_at": ago(rnd.random() * 90),
                }
            )
        await put(conn, "agents", agents)
        procs = []
        for x in range(n(500)):
            owner = ids["autor"] if x < 10 else rnd.choice(others)
            name = f"Proces próbny {x:04d}"
            procs.append(
                {
                    "id": uid(),
                    "name": name,
                    "spec": spec_dict(name),
                    "version": 1,
                    "published_version": 1,
                    "owner_id": owner,
                    "visibility": "public" if x % 2 == 0 else "private",
                    "tags": [],
                    "created_at": ago(100),
                    "updated_at": ago(rnd.random() * 90),
                }
            )
        await put(conn, "processes", procs)

        # -------------------------------------------------- przebiegi i kroki
        base_spec = spec_dict("Przebieg")
        runs: list[dict[str, Any]] = []
        steps: list[dict[str, Any]] = []
        total = n(40000)
        waiting = n(4000)
        for x in range(total):
            # konto „pracownik” ma swoje przebiegi tylko wśród najstarszych
            owner = ids["pracownik"] if x < 30 else rnd.choice(others)
            proc = procs[x % len(procs)]
            days = 200 - (x / total) * 199
            if total - waiting <= x:
                status, wake, step = "waiting_time", NOW + timedelta(days=30), "w1"
            else:
                status, wake, step = (
                    rnd.choice(["succeeded"] * 8 + ["failed", "cancelled"]),
                    None,
                    "e1",
                )
            run = uid()
            runs.append(
                {
                    "id": run,
                    "process_id": proc["id"],
                    "process_version": 1,
                    "name": proc["name"],
                    "spec": base_spec,
                    "status": status,
                    "current_step": step,
                    "input": f"Sprawa numer {x}",
                    "summary": f"Zgłoszenie {x}",
                    "state": {"results": [], "rounds": {}},
                    "wake_at": wake,
                    "owner_id": owner,
                    "created_at": ago(days),
                    "finished_at": None if wake else ago(days - 0.01),
                }
            )
            for q in range(5):
                steps.append(
                    {
                        "id": uid(),
                        "run_id": run,
                        "seq": q,
                        "step_id": "w1",
                        "title": f"Krok {q}",
                        "kind": "wait",
                        "status": "done",
                        "output": "Wynik kroku " + "lorem " * 30,
                        "note": "",
                        "voided": False,
                        "started_at": ago(days),
                        "finished_at": ago(days),
                    }
                )
        # jeden bardzo długi przebieg (setki kroków z uruchomieniami agenta)
        big = runs[0]
        big["owner_id"] = ids["pracownik"]
        agent_runs: list[dict[str, Any]] = []
        for q in range(5, 600):
            agent_run = uid()
            agent_runs.append(
                {
                    "id": agent_run,
                    "agent_id": agents[0]["id"],
                    "agent_version": 1,
                    "status": "succeeded",
                    "prompt": "zmyślone",
                    "workdir": "brak",
                    "session_id": uid(),
                    "owner_id": big["owner_id"],
                    "kind": "process",
                    "context_ref": big["id"],
                    "tokens": 100,
                    "usage": {},
                    "created_at": ago(199),
                    "finished_at": ago(199),
                }
            )
            steps.append(
                {
                    "id": uid(),
                    "run_id": big["id"],
                    "seq": q,
                    "step_id": "w1",
                    "title": f"Krok długi {q}",
                    "kind": "task",
                    "status": "done",
                    "agent_run_id": agent_run,
                    "output": "Wynik " + "ipsum " * 100,
                    "note": "",
                    "voided": False,
                    "started_at": ago(199),
                    "finished_at": ago(199),
                }
            )
        await put(conn, "process_runs", runs)
        await put(conn, "process_step_runs", steps)
        for x in range(n(60000)):
            owner = ids["pracownik"] if x < 40 else rnd.choice(others)
            agent_runs.append(
                {
                    "id": uid(),
                    "agent_id": agents[x % len(agents)]["id"],
                    "agent_version": 1,
                    "status": "succeeded",
                    "prompt": "zmyślone",
                    "workdir": "brak",
                    "session_id": uid(),
                    "owner_id": owner,
                    "kind": "chat",
                    "tokens": 100,
                    "usage": {},
                    "created_at": ago(150 - x / 500),
                    "finished_at": ago(150 - x / 500),
                }
            )
        await put(conn, "agent_runs", agent_runs)

        # -------------------------------------------------- zadania, wyniki, audyt, naprawy
        tasks = []
        for x in range(n(5000)):
            # zadania „pracownika” są najnowsze i jest ich mało: starsze, cudze nie mogą ich zasłonić
            mine = x >= n(5000) - 5
            run = runs[1 + x % 200]
            tasks.append(
                {
                    "id": uid(),
                    "run_id": run["id"],
                    "step_id": "w1",
                    "kind": "approval",
                    "title": f"Akceptacja {x}",
                    "body": "Kwota do zatwierdzenia",
                    "status": "open",
                    "owner_id": run["owner_id"],
                    "assignees": {
                        "user_ids": [ids["pracownik"] if mine else rnd.choice(others)],
                        "only": True,
                    },
                    "created_at": ago(100 - x / 100),
                }
            )
        await put(conn, "human_tasks", tasks)
        results = []
        for x in range(n(30000)):
            owner = ids["pracownik"] if x < 25 else rnd.choice(others)
            results.append(
                {
                    "id": uid(),
                    "run_id": runs[x % len(runs)]["id"],
                    "step_id": "w1",
                    "process_name": f"Proces próbny {x % 50:04d}",
                    "title": f"Wynik {x}",
                    "search_text": f"wynik {x} zmyślony",
                    "owner_id": owner,
                    "created_at": ago(150 - x / 300),
                }
            )
        await put(conn, "task_results", results)
        audit = []
        for x in range(n(200000)):
            audit.append(
                {
                    "id": uid(),
                    "ts": ago(200 - x / 1001),
                    "actor_type": "user",
                    "actor_id": rnd.choice(others),
                    "action": rnd.choice(["process.start", "task.complete", "auth.login"]),
                    "target_type": "process",
                    "target_id": procs[x % len(procs)]["id"],
                    "data": {"run": runs[x % len(runs)]["id"]},
                }
            )
        await put(conn, "audit_logs", audit)
        cases = []
        for x in range(n(3000)):
            proc = procs[0] if x < 10 else rnd.choice(procs[10:])
            cases.append(
                {
                    "id": uid(),
                    "kind": "step",
                    "status": "resolved" if x % 3 else "awaiting",
                    "process_id": proc["id"],
                    "process_name": proc["name"],
                    "run_id": runs[x]["id"],
                    "fingerprint": uid(),
                    "error": "Zmyślony błąd",
                    "issues": [],
                    "events": [],
                    "proposal": {},
                    "owner_id": proc["owner_id"],
                    "created_at": ago(100 - x / 100),
                }
            )
        await put(conn, "repair_cases", cases)

        # -------------------------------------------------- wyzwalacze
        services = []
        for x in range(n(200)):
            services.append(
                {
                    "id": uid(),
                    "name": f"Usługa {x:03d}",
                    "kind": "webhook",
                    "event_name": f"zdarzenie-{x}",
                    "enabled": True,
                    "config": {},
                    "owner_id": ids["autor"] if x < 3 else rnd.choice(others),
                    "visibility": "public" if x % 2 else "private",
                }
            )
        await put(conn, "trigger_services", services)
        events = []
        for x in range(n(100000)):
            events.append(
                {
                    "id": uid(),
                    "service_id": services[x % len(services)]["id"],
                    "event_name": "zdarzenie",
                    "payload": {"numer": x},
                    "status": "processed" if x % 20 else "failed",
                    "attempts": 1,
                    "runs": {},
                    "received_at": ago(60 - x / 2000),
                }
            )
        await put(conn, "trigger_events", events)

        # -------------------------------------------------- obiekty i rekordy
        obj = uid()
        fields = [
            {"key": "numer", "label": "Numer", "type": "number"},
            {"key": "nazwa", "label": "Nazwa", "type": "text"},
        ]
        await put(
            conn,
            "object_defs",
            [
                {
                    "id": obj,
                    "key": "faktura_probna",
                    "version": 1,
                    "published_version": 1,
                    "published_fields": fields,
                    "name": "Faktura próbna",
                    "description": "zmyślona",
                    "fields": fields,
                    "owner_id": ids["admin"],
                    "visibility": "public",
                    "tags": [],
                }
            ],
        )
        records = []
        for x in range(n(50000)):
            records.append(
                {
                    "id": uid(),
                    "object_id": obj,
                    "def_version": 1,
                    "data": {"numer": x, "nazwa": f"Kontrahent {x % 997}"},
                    "created_by": ids["admin"],
                    "created_at": ago(100 - x / 600),
                    "updated_at": ago(100 - x / 600),
                }
            )
        await put(conn, "object_records", records)

        # -------------------------------------------------- poczekalnia
        effects = []
        for x in range(n(5000)):
            run = runs[x % len(runs)]
            effects.append(
                {
                    "id": uid(),
                    "process_run_id": run["id"],
                    "service_id": uid(),
                    "service_name": "Usługa zmyślona",
                    "operation": "POST /wyslij",
                    "title": f"Wysyłka {x}",
                    "effect_class": "external",
                    "outcome": "waiting" if x % 2 else "sent",
                    "held": True,
                    "send_at": NOW + timedelta(days=1, seconds=x),
                    "started_at": ago(1),
                }
            )
        await put(conn, "effects", effects)
    await engine.dispose()


def migrate(url: str) -> None:
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(Path.cwd() / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path.cwd() / "alembic"))
    cfg.cmd_opts = argparse.Namespace(x=[f"url={url}"])
    command.upgrade(cfg, "head")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--skala", type=float, default=1.0)
    args = ap.parse_args()
    path = Path(args.db).resolve()
    if path.name == "abpm.db" or path.exists():
        raise SystemExit("Podaj ścieżkę nowego pliku bazy (nie abpm.db).")
    path.parent.mkdir(parents=True, exist_ok=True)
    url = f"sqlite+aiosqlite:///{path.as_posix()}"
    migrate(url)
    asyncio.run(seed(url, args.skala))
    print("gotowe", path)


if __name__ == "__main__":
    main()
