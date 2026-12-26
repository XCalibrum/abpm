# SPDX-License-Identifier: LicenseRef-ABPM
"""Pomiar „wyniku z dowodem” (plan 10) na prawdziwym modelu Haiku, przez działającą aplikację.

Agent pobiera dane przez operację usługi (atrapa na 127.0.0.1) i pisze zestawienie. Każde zadanie idzie dwa razy:
bez pola „Wynik z dowodem” i z nim. Dane są zmyślone i losowane z ustalonego ziarna, więc poprawne wartości są znane.

Zadania i sposób liczenia są zapisane w gicie przed pierwszym uruchomieniem.

Uruchomienie: osobne API na pustej bazie (``ABPM_OUTBOUND_ALLOW_LOOPBACK=true``), potem
``python scripts/pomiary/dowod.py http://127.0.0.1:8299/api [liczba zadań]``.
"""

from __future__ import annotations

import json
import random
import re
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

OUT = (
    Path(__file__).resolve().parents[2]
    / "todo"
    / "przyszlosc"
    / "pomiary"
    / "dowod-haiku.json"
)
DATA_PORT = 8393
FAMILIES = ("faktury", "zamowienie", "budzet", "godziny")
NAMES = ("Lipa", "Modrzew", "Jawor", "Grab", "Olcha", "Wiąz", "Cis", "Buk")


def pl(value: float, places: int = 2) -> str:
    return f"{value:,.{places}f}".replace(",", " ").replace(".", ",")


def amount(rng: random.Random, low: int, high: int) -> float:
    return rng.randrange(low * 100, high * 100, 5) / 100


def task(i: int) -> dict[str, Any]:
    """Dane, polecenie i poprawne wartości zadania ``i``."""
    rng = random.Random(1000 + i)
    family = FAMILIES[i % len(FAMILIES)]
    day = date(2026, 9, 1) + timedelta(days=rng.randrange(60))
    truth: list[float] = []
    dates: list[date] = []
    if family == "faktury":
        rows = []
        for n in range(rng.randrange(4, 8)):
            issued = day + timedelta(days=rng.randrange(40))
            rows.append(
                {
                    "number": f"FV/{n + 1}/{rng.choice(NAMES)}",
                    "gross": amount(rng, 300, 9000),
                    "issued": issued.isoformat(),
                    "term_days": rng.choice([7, 14, 21, 30]),
                    "paid": rng.random() < 0.4,
                }
            )
        rows[0]["paid"] = False
        data = {"invoices": rows}
        unpaid = [r for r in rows if not r["paid"]]
        oldest = min(unpaid, key=lambda r: r["issued"])
        due = date.fromisoformat(oldest["issued"]) + timedelta(days=oldest["term_days"])
        total = sum(r["gross"] for r in unpaid)
        truth += [
            total,
            len(unpaid),
            len(rows),
            len(rows) - len(unpaid),
            sum(r["gross"] for r in rows),
            total / len(unpaid),
            max(r["gross"] for r in unpaid),
        ]
        truth += [r[k] for r in rows for k in ("gross", "term_days")]
        dates += [
            due,
            *(date.fromisoformat(r["issued"]) for r in rows),
            *(
                date.fromisoformat(r["issued"]) + timedelta(days=r["term_days"])
                for r in rows
            ),
        ]
        ask = (
            "Podaj, ile faktur jest niezapłaconych, ich łączną kwotę i termin płatności najstarszej "
            "niezapłaconej (data wystawienia plus liczba dni)."
        )
    elif family == "zamowienie":
        lines = [
            {
                "product": f"Część {rng.choice(NAMES)} {n}",
                "qty": rng.randrange(2, 40),
                "unit_price": amount(rng, 5, 400),
            }
            for n in range(rng.randrange(3, 6))
        ]
        ship = day + timedelta(days=rng.randrange(5, 20))
        data = {
            "order": {
                "ordered": day.isoformat(),
                "delivery_days": (ship - day).days,
                "vat_percent": 23,
                "lines": lines,
            }
        }
        values = [x["qty"] * x["unit_price"] for x in lines]
        net = sum(values)
        truth += [
            net,
            net * 0.23,
            net * 1.23,
            23,
            len(lines),
            sum(x["qty"] for x in lines),
            *values,
        ]
        truth += [x[k] for x in lines for k in ("qty", "unit_price")] + [
            (ship - day).days
        ]
        dates += [day, ship]
        ask = "Podaj wartość netto, VAT, kwotę brutto i przewidywany dzień dostawy."
    elif family == "budzet":
        cats = [
            {"name": name, "plan": amount(rng, 2000, 40000)}
            for name in rng.sample(NAMES, rng.randrange(3, 6))
        ]
        for c in cats:
            c["spent"] = round(c["plan"] * rng.uniform(0.4, 1.3), 2)
        data = {"budget": {"as_of": day.isoformat(), "categories": cats}}
        plan = sum(c["plan"] for c in cats)
        spent = sum(c["spent"] for c in cats)
        truth += [
            plan,
            spent,
            plan - spent,
            spent - plan,
            spent / plan * 100,
            100 - spent / plan * 100,
            len(cats),
            sum(c["spent"] > c["plan"] for c in cats),
        ]
        for c in cats:
            diff = c["spent"] - c["plan"]
            truth += [
                c["plan"],
                c["spent"],
                diff,
                -diff,
                c["spent"] / c["plan"] * 100,
                abs(diff) / c["plan"] * 100,
            ]
        dates += [day]
        ask = (
            "Podaj łączny plan i wydatki, jaki procent planu wydano, oraz które kategorie przekroczyły plan "
            "i o ile."
        )
    else:
        rate = rng.choice([90, 120, 150, 180])
        people = [
            {
                "person": f"Osoba {name}",
                "hours": rng.randrange(8, 120),
                "rate": rate + rng.choice([0, 30]),
            }
            for name in rng.sample(NAMES, rng.randrange(3, 6))
        ]
        budget = rng.randrange(20, 90) * 1000
        data = {
            "project": {
                "budget": budget,
                "report_date": day.isoformat(),
                "people": people,
            }
        }
        costs = [p["hours"] * p["rate"] for p in people]
        cost = sum(costs)
        hours = sum(p["hours"] for p in people)
        truth += [
            cost,
            hours,
            budget - cost,
            cost - budget,
            cost / budget * 100,
            100 - cost / budget * 100,
            budget,
            len(people),
            cost / hours,
            *costs,
        ]
        truth += [p[k] for p in people for k in ("hours", "rate")]
        dates += [day]
        ask = "Podaj łączną liczbę godzin, koszt zespołu i ile budżetu zostało (kwota i procent)."
    return {
        "id": i,
        "family": family,
        "data": data,
        "ask": ask,
        "truth": truth,
        "dates": [d.isoformat() for d in dates],
    }


NUMBER = re.compile(
    r"(?<![\w/.,])-?\d{1,3}(?:[  ]\d{3})+(?:[.,]\d+)?|(?<![\w/.,])-?\d+(?:[.,]\d+)?"
)
DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b|\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b")


def known(text: str, t: dict[str, Any]) -> bool:
    """Czy wartość z tekstu zgadza się z którąś poprawną (liczba z dokładnością zapisu albo data)."""
    if m := DATE.search(text):
        y, mo, d = (m[1], m[2], m[3]) if m[1] else (m[6], m[5], m[4])
        return f"{y}-{int(mo):02d}-{int(d):02d}" in t["dates"]
    m = NUMBER.search(text)
    if not m:
        return False
    raw = m[0].replace(" ", "").replace(" ", "").replace(",", ".")
    places = len(raw.split(".")[1]) if "." in raw else 0
    value = abs(float(raw))
    return any(abs(value - abs(v)) <= 0.5 * 10**-places + 1e-6 for v in t["truth"])


def wrong_values(result: str, t: dict[str, Any]) -> list[str]:
    """Daty i liczby z wyniku, których nie ma wśród poprawnych. Małe liczby całkowite (do 12) pomijane: to
    zwykle numeracja. Do przejrzenia ręcznie: agent mógł policzyć coś spoza listy."""
    text = re.sub(r"```.*?```", " ", result, flags=re.DOTALL)
    text = re.sub(r"\b(?:FV/\S+|[Cc]zęść \S+ \d+)", " ", text)
    out = [m[0] for m in DATE.finditer(text) if not known(m[0], t)]
    text = DATE.sub(" ", text)
    for m in NUMBER.finditer(text):
        raw = m[0]
        if re.fullmatch(r"\d{1,2}", raw) and int(raw) <= 12:
            continue
        if not known(raw, t):
            out.append(raw)
    return out


TASKS: dict[str, dict[str, Any]] = {}


class Data(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        t = TASKS.get(self.path.rsplit("/", 1)[-1])
        body = json.dumps(t["data"] if t else {}, ensure_ascii=False).encode()
        self.send_response(200 if t else 404)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        pass


def call(api: str, method: str, path: str, body: Any = None) -> Any:
    req = urllib.request.Request(
        api + path,
        method=method,
        headers={"content-type": "application/json"},
        data=None if body is None else json.dumps(body).encode(),
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        text = r.read()
    return json.loads(text) if text else None


def setup(api: str) -> str:
    svc = call(
        api,
        "POST",
        "/services",
        {"name": "Dane pomiaru", "base_url": f"http://127.0.0.1:{DATA_PORT}"},
    )
    call(
        api,
        "POST",
        f"/services/{svc['id']}/operations",
        {
            "name": "dane",
            "operation": {
                "title": "Pobierz dane zadania",
                "method": "GET",
                "path": "/zadania/{id}",
                "read_only": True,
                "params": [{"name": "id", "location": "path", "required": True}],
            },
        },
    )
    skill = call(
        api,
        "POST",
        "/skills",
        {"name": "Dane", "tools": [{"service_id": svc["id"], "operation": "dane"}]},
    )
    return skill["id"]


def run_one(api: str, skill: str, t: dict[str, Any], proof: bool) -> dict[str, Any]:
    # osobny agent na każdy przebieg: pamięć jednego nie podpowiada drugiemu
    agent = call(
        api,
        "POST",
        "/agents",
        {
            "name": f"Analityk {t['id']} {int(proof)} {int(time.time())}",
            "role": "Analityk finansowy",
            "model": "haiku",
            "skills": [skill],
        },
    )["id"]
    name = f"Zadanie {t['id']} {'z dowodem' if proof else 'bez'} {int(time.time())}"
    pid = call(api, "POST", "/processes", {"name": name})["id"]
    step = {
        "id": "s",
        "pool": "a",
        "kind": "task",
        "title": "Zestawienie",
        "proof": proof,
        "instructions": f"Pobierz dane narzędziem (id = {t['id']}). {t['ask']} Odpowiedz po polsku krótkim "
        "zestawieniem dla kierownika, najwyżej 8 zdań.",
    }
    call(
        api,
        "PUT",
        f"/processes/{pid}",
        {
            "name": name,
            "start": "s",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [step, {"id": "e", "pool": "a", "kind": "end", "title": "Koniec"}],
            "edges": [{"id": "x", "source": "s", "target": "e"}],
        },
    )
    call(api, "POST", f"/processes/{pid}/publish", {})
    rid = call(api, "POST", "/process-runs", {"process_id": pid})["id"]
    for _ in range(400):
        run = call(api, "GET", f"/process-runs/{rid}")
        if run["status"] in ("succeeded", "failed", "cancelled", "waiting_human"):
            break
        time.sleep(1.5)
    s = run["steps"][0]
    result = run.get("result") or ""
    verdict = s.get("proof")
    flags = [u["text"] for u in (verdict or {}).get("unproven", [])]
    return {
        "task": t["id"],
        "family": t["family"],
        "with_proof": proof,
        "status": run["status"],
        "result": result,
        "proof": verdict,
        "metrics": s.get("metrics"),
        "false_flags": [f for f in flags if known(f, t)],
        "true_flags": [f for f in flags if not known(f, t)],
        "wrong": wrong_values(result, t),
    }


def main() -> None:
    api = sys.argv[1]
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    for i in range(count):
        TASKS[str(i)] = task(i)
    server = ThreadingHTTPServer(("127.0.0.1", DATA_PORT), Data)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    skill = setup(api)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    lock = threading.Lock()

    def go(job: tuple[int, bool]) -> None:
        try:
            row = run_one(api, skill, TASKS[str(job[0])], job[1])
        except Exception as exc:  # noqa: BLE001  jeden nieudany przebieg nie przerywa pomiaru
            row = {
                "task": job[0],
                "with_proof": job[1],
                "status": "error",
                "error": str(exc)[:500],
            }
        with lock:
            rows.append(row)
            OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
            print(len(rows), row["task"], row["with_proof"], row["status"], flush=True)

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(go, [(i, p) for i in range(count) for p in (False, True)]))
    server.shutdown()


if __name__ == "__main__":
    main()
