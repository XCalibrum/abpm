# SPDX-License-Identifier: LicenseRef-ABPM
"""Czasy i poprawność list na bazie z ``zasiej.py``, przez żywe API.

API (z katalogu ``backend``), węzeł ``standby``, więc bez pętli w tle i bez wywołań AI:

    ABPM_ENV=test ABPM_AUTH_ENABLED=true ABPM_NODE_ROLE=standby ABPM_DATA_DIR=C:/sciezka \
    ABPM_DATABASE_URL=sqlite+aiosqlite:///C:/sciezka/proba.db python -m uvicorn app.main:create_app --factory --port 8399

Potem: ``python ../scripts/obciazenie/zmierz.py [adres] [--tylko fragment]``. Wynik: kod, mediana z 3 prób (ms),
rozmiar odpowiedzi i liczba elementów (``pozycje/razem``), osobno dla administratora, autora i zwykłego konta.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from typing import Any

import httpx

PASSWORD = "Proba-Obciazenia-2026"  # noqa: S105 (konta w bazie probnej)
ACCOUNTS = ("admin", "autor", "pracownik")


def describe(payload: Any) -> str:
    if not isinstance(payload, dict):
        return ""
    for key in ("items", "queued"):
        if isinstance(payload.get(key), list):
            total = payload.get("total", payload.get("queued_total", "-"))
            return f"{len(payload[key])}/{total}"
    if "steps" in payload:
        return f"kroki={len(payload['steps'])}"
    return ""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("base", nargs="?", default="http://127.0.0.1:8399")
    ap.add_argument("--tylko", default="")
    args = ap.parse_args()
    clients: dict[str, httpx.Client] = {}
    for name in ACCOUNTS:
        c = httpx.Client(base_url=args.base + "/api", timeout=300)
        r = c.post("/auth/login", json={"username": name, "password": PASSWORD, "bearer": True})
        r.raise_for_status()
        c.headers["Authorization"] = f"Bearer {r.json()['token']}"
        clients[name] = c

    def first(path: str, pick: Any = lambda items: items[0]["id"]) -> str:
        return str(pick(clients["admin"].get(path).json()["items"]))

    obj = first("/objects")
    big = clients["pracownik"].get("/process-runs?limit=200").json()["items"][-1]["id"]
    service = first("/trigger-services")
    paths = [
        "/process-runs?limit=50",
        "/process-runs?limit=50&offset=30000",
        "/process-runs?limit=50&status=waiting_time",
        "/process-runs?limit=50&q=sprawa+numer+17",
        f"/process-runs/{big}",
        "/results?limit=20",
        "/results?limit=20&q=wynik+7",
        "/processes?limit=24",
        "/processes",
        "/agents?limit=24",
        "/agents",
        f"/objects/{obj}/records?limit=50",
        f"/objects/{obj}/records?limit=50&sort=numer&desc=true",
        f"/objects/{obj}/records?limit=50&filters="
        + json.dumps({"op": "and", "items": [{"field": "numer", "op": "eq", "value": 7}]}),
        "/users?limit=24",
        "/users?limit=50&q=osoba+testowa+17",
        "/audit?limit=50",
        "/audit?limit=50&offset=100000",
        "/audit?limit=50&action=auth.login",
        "/repair/cases",
        "/repair/cases?all=true",
        "/trigger-services",
        f"/trigger-services/{service}/events?limit=30",
        "/effects/waiting?limit=50",
        "/attention/groups",
        "/runs?limit=20",
        "/runs/queue",
        "/runs/activity?limit=50",
    ]
    print(f"{'adres':<60} {'konto':<10} {'kod':>4} {'ms':>8} {'KB':>8}  wynik")
    for path in paths:
        if args.tylko not in path:
            continue
        for name, c in clients.items():
            times = []
            for _ in range(3):
                started = time.perf_counter()
                r = c.get(path)
                times.append((time.perf_counter() - started) * 1000)
                if r.status_code != 200 or times[-1] > 8000:
                    break
            extra = describe(r.json()) if r.status_code == 200 else ""
            short = path if len(path) <= 60 else path[:57] + "..."
            print(
                f"{short:<60} {name:<10} {r.status_code:>4} {statistics.median(times):>8.0f}"
                f" {len(r.content) / 1024:>8.0f}  {extra}",
                flush=True,
            )


if __name__ == "__main__":
    main()
