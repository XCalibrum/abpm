# SPDX-License-Identifier: LicenseRef-ABPM
"""Pomiar 03 (wspólny umysł): delegacja z opisem, rozwidlenie sesji i ciąg kroków jednego agenta. Tylko Haiku przez CLI.

python -X utf8 umysl.py podzadania [powtórzenia]   # trzy podzadania: opis, opis z wiedzą, rozwidlenie
python -X utf8 umysl.py kroki [powtórzenia]        # cztery kroki tego samego agenta: nowe sesje albo rozwidlenie
python -X utf8 umysl.py mcp [powtórzenia]          # co ze zmian konfiguracji MCP psuje wspólny początek
python -X utf8 umysl.py wyniki
"""

from __future__ import annotations

import os
import random
import re
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import wspolne as w
from atrapa_mcp import Server

SYSTEM = (
    "Jesteś agentem zakupów w firmie. Odpowiadasz krótko, liczysz dokładnie i nie zmyślasz danych."
)
# pierwsza próba szła na 120 dostawcach (ok. 11 tys. tokenów), dalsze na 60, żeby zmieścić się w budżecie
COUNT = int(os.environ.get("POMIARY_DOSTAWCY", "60"))
FIELDS = (
    "input",
    "cache_write",
    "cache_read",
    "output",
    "thinking",
    "seconds",
    "api_seconds",
    "turns",
    "text",
)
REGIONS = ["północ", "południe", "wschód", "zachód"]


def world(seed: str, count: int) -> tuple[str, list[dict[str, Any]]]:
    """Zmyślona kartoteka. Ziarno stoi na początku tekstu, więc powtórzenia nie dzielą cache między sobą."""
    r = random.Random(seed)  # noqa: S311
    rows = [
        {
            "nr": f"D{i + 1:03d}",
            "nazwa": f"{r.choice(['Alfa', 'Borsuk', 'Cyprys', 'Dąb', 'Echo', 'Fala'])} {r.choice(['Demo', 'Przykład', 'Makieta'])} {i + 1}",
            "region": r.choice(REGIONS),
            "ocena": r.randint(40, 99),
            "spoznienia": r.randint(0, 25),
            "zalegle": r.randrange(500, 40000, 50),
            "certyfikat": f"2027-{r.randint(1, 12):02d}-{r.randint(1, 28):02d}",
        }
        for i in range(count)
    ]
    lines = [f"Kartoteka dostawców, wydanie {seed}-{r.randint(10**8, 10**9)}."]
    lines += [
        f"{x['nr']} {x['nazwa']}: region {x['region']}, ocena {x['ocena']}, spóźnione dostawy {x['spoznienia']}, "
        f"zaległe faktury {x['zalegle']} PLN, certyfikat ważny do {x['certyfikat']}."
        for x in rows
    ]
    return "\n".join(lines), rows


def tasks(rows: list[dict[str, Any]]) -> tuple[str, list[tuple[str, str]]]:
    """Ustalenia z rozmowy oraz trzy podzadania z odpowiedzią policzoną kodem."""
    region = REGIONS[len(rows) % 4]
    skip = rows[3]["nr"]
    live = [x for x in rows if x["nr"] != skip]
    agreed = (
        f"Ustalenia: dostawcę {skip} pomijamy we wszystkich analizach, bo kończy współpracę. "
        "Za słabą ocenę uznajemy wartość poniżej 60. Certyfikat uznajemy za krótki, gdy kończy się przed 2027-04-01."
    )
    late = max(
        (x for x in live if x["region"] == region), key=lambda x: (x["spoznienia"], x["zalegle"])
    )
    trio = [rows[3], rows[7], rows[11]]
    due = sum(x["zalegle"] for x in trio if x["nr"] != skip)
    weak = sorted(x["nr"] for x in live if x["ocena"] < 60 and x["certyfikat"] < "2027-04-01")
    return agreed, [
        (
            f"Podaj numer dostawcy z regionu {region} z największą liczbą spóźnionych dostaw (przy remisie z większą zaległością).",
            late["nr"],
        ),
        (
            f"Podaj sumę zaległych faktur dostawców {', '.join(x['nr'] for x in trio)} z uwzględnieniem ustaleń.",
            str(due),
        ),
        (
            "Podaj numery dostawców, którzy mają jednocześnie słabą ocenę i krótki certyfikat, rosnąco, po przecinku.",
            ",".join(weak),
        ),
    ]


END = " Ostatnia linia odpowiedzi ma mieć postać `WYNIK: <odpowiedź>`."


def ok(text: str, expected: str) -> bool:
    tail = text.rsplit("WYNIK:", 1)[-1] if "WYNIK:" in text else ""
    tail = re.sub(r"\([^)]*\)", "", tail)
    clean = (
        tail.replace("PLN", "")
        .replace("`", "")
        .replace("*", "")
        .replace(" ", "")
        .replace("\u00a0", "")
        .strip()
        .rstrip(".")
    )
    return clean == expected or (not expected and clean.lower() in ("brak", "", "-"))


def keep(res: dict[str, Any]) -> dict[str, Any]:
    return {k: res[k] for k in FIELDS}


def subtasks(reps: int) -> None:
    log = w.Log("03-podzadania.jsonl")
    for rep in range(reps):
        if f"{rep}/podsumowanie" in log.rows:
            continue
        stamp = f"P{rep}-{int(time.time())}"
        doc, rows = world(stamp, COUNT)
        agreed, todo = tasks(rows)
        parent = w.claude(
            f"{doc}\n\n{agreed}\n\nPotwierdź jednym zdaniem, że znasz kartotekę i ustalenia.",
            append_system=SYSTEM,
            keep=True,
        )
        log.add(f"{rep}/rodzic", rep=rep, way="rodzic", **keep(parent))
        sid = parent["session"]
        listed = "\n".join(f"{i}. {q}" for i, (q, _) in enumerate(todo, 1))

        def describe(
            extra: str, sid: str = sid, listed: str = listed
        ) -> tuple[dict[str, Any], list[str]]:
            res = w.claude(
                f"Zlecasz trzy podzadania trzem sub-agentom, którzy nie widzą tej rozmowy.\n{listed}\n{extra} Napisz dla każdego kompletny "
                'opis zadania. Odpowiedz wyłącznie JSON: {"zadania": ["...", "...", "..."]}.',
                append_system=SYSTEM,
                resume=sid,
                fork=True,
                keep=True,
            )
            got = (w.find_json(res["text"]) or {}).get("zadania") or []
            return res, [str(g) for g in got][:3]

        ways = {
            "opis": "Sub-agent nie ma dostępu do kartoteki, więc opis musi zawierać potrzebne dane i ustalenia.",
            "opis_wiedza": "Sub-agent ma dostęp do tej samej kartoteki (sam ją przeczyta), ale nie zna ustaleń.",
        }
        for way, extra in ways.items():
            t0 = time.time()
            desc, texts = describe(extra)
            log.add(f"{rep}/{way}/opis", rep=rep, way=way, part="opis", **keep(desc))
            prompts = [
                t + ("\n\n" + doc if way == "opis_wiedza" else "") + "\n\n" + END for t in texts
            ]
            with ThreadPoolExecutor(3) as pool:
                got = list(pool.map(lambda p: w.claude(p, append_system=SYSTEM), prompts))
            for i, res in enumerate(got):
                log.add(
                    f"{rep}/{way}/{i}",
                    rep=rep,
                    way=way,
                    part="dziecko",
                    good=ok(res["text"], todo[i][1]),
                    expected=todo[i][1],
                    **keep(res),
                )
            log.add(
                f"{rep}/{way}/czas",
                rep=rep,
                way=way,
                part="czas",
                wall=time.time() - t0,
                made=len(texts),
            )
        t0 = time.time()
        with ThreadPoolExecutor(3) as pool:
            got = list(
                pool.map(
                    lambda q, sid=sid: w.claude(
                        q[0] + END, append_system=SYSTEM, resume=sid, fork=True, keep=True
                    ),
                    todo,
                )
            )
        for i, res in enumerate(got):
            log.add(
                f"{rep}/rozwidlenie/{i}",
                rep=rep,
                way="rozwidlenie",
                part="dziecko",
                good=ok(res["text"], todo[i][1]),
                expected=todo[i][1],
                **keep(res),
            )
        log.add(
            f"{rep}/rozwidlenie/czas",
            rep=rep,
            way="rozwidlenie",
            part="czas",
            wall=time.time() - t0,
            made=3,
        )
        log.add(f"{rep}/podsumowanie", rep=rep, count=COUNT)
        print(rep, w.budget(), flush=True)


def steps(reps: int) -> None:
    log = w.Log("03-kroki.jsonl")
    for rep in range(reps):
        for size, count in (("mały", 12), ("duży", COUNT)):
            for way in ("nowe", "rozwidlenie"):
                if f"{rep}/{size}/{way}/3" in log.rows:
                    continue
                # osobna kartoteka na każdą drogę, żeby jedna nie korzystała z cache drugiej
                doc, rows = world(f"K{rep}-{count}-{way}-{int(time.time())}", count)
                agreed, todo = tasks(rows)
                todo = [
                    *todo,
                    (
                        "Podsumuj w jednym zdaniu wyniki trzech poprzednich kroków, a jako wynik podaj sumę z kroku 2.",
                        todo[1][1],
                    ),
                ]
                done: list[str] = []
                sid = None
                for i, (q, exp) in enumerate(todo):
                    if way == "nowe" or i == 0:
                        past = "\n\n".join(f"### Krok {j}\n{t}" for j, t in enumerate(done, 1))
                        prompt = (
                            f"{doc}\n\n{agreed}\n\n"
                            + (f"Wyniki wcześniejszych kroków:\n{past}\n\n" if past else "")
                            + f"Krok {i + 1}: {q}{END}"
                        )
                        res = w.claude(prompt, append_system=SYSTEM, keep=True)
                    else:
                        res = w.claude(
                            f"Krok {i + 1}: {q}{END}",
                            append_system=SYSTEM,
                            resume=sid,
                            fork=True,
                            keep=True,
                        )
                    sid = res["session"]
                    done.append(res["text"])
                    log.add(
                        f"{rep}/{size}/{way}/{i}",
                        rep=rep,
                        size=size,
                        way=way,
                        step=i,
                        good=ok(res["text"], exp),
                        expected=exp,
                        **keep(res),
                    )
        print(rep, w.budget(), flush=True)


def mcp(reps: int) -> None:
    log = w.Log("03-mcp.jsonl")
    tools = [
        {
            "name": n,
            "description": d,
            "inputSchema": {
                "type": "object",
                "properties": {"id": {"type": "string"}},
                "required": ["id"],
            },
        }
        for n, d in (
            ("dostawca", "Dane dostawcy o podanym numerze."),
            ("faktura", "Dane faktury o podanym numerze."),
        )
    ]
    names = ["mcp__xbpm__dostawca", "mcp__xbpm__faktura"]
    for rep in range(reps):
        if f"{rep}/dozwolone" in log.rows:
            continue
        doc, _ = world(f"M{rep}-{int(time.time())}", COUNT)
        full, less = Server(tools, lambda *_: "brak"), Server(tools[:1], lambda *_: "brak")
        less_as_full = less.config("A", "xbpm")
        base = w.claude(
            f"{doc}\n\nPotwierdź jednym słowem.",
            append_system=SYSTEM,
            mcp=full.config("A", "xbpm"),
            allowed=names,
            keep=True,
        )
        log.add(f"{rep}/rodzic", rep=rep, change="rodzic", **keep(base))
        # od zmiany podejrzanej o psucie do zmian najłagodniejszych, żeby wcześniejsza próba nie pomagała następnej
        for change, conf, allowed in (
            ("mniej narzędzi", less_as_full, names[:1]),
            ("inna przepustka", full.config("B", "xbpm"), names),
            ("bez zmian", full.config("A", "xbpm"), names),
            ("dozwolone", full.config("A", "xbpm"), names[:1]),
        ):
            res = w.claude(
                f"Ilu dostawców ma region wschód? Próba {change}. Odpowiedz samą liczbą.",
                append_system=SYSTEM,
                mcp=conf,
                allowed=allowed,
                resume=base["session"],
                fork=True,
                keep=True,
            )
            log.add(
                f"{rep}/{change}",
                rep=rep,
                change=change,
                auth=sorted(set(full.seen_auth)),
                **keep(res),
            )
        full.close()
        less.close()
        print(rep, w.budget(), flush=True)


def cost(r: dict[str, Any]) -> float:
    return r["input"] + 2 * r["cache_write"] + 0.1 * r["cache_read"] + 5 * r["output"]


def line(name: str, groups: list[list[dict[str, Any]]], extra: str = "") -> None:
    def total(field: str) -> list[float]:
        return [sum(r[field] for r in g) for g in groups]

    print(
        f"{name:28} n={len(groups)} | zapis {w.spread(total('cache_write'))} | odczyt {statistics.mean(total('cache_read')):.0f} | "
        f"wyjście {w.spread(total('output'))} | koszt ważony {w.spread([sum(map(cost, g)) for g in groups])} {extra}"
    )


def results() -> None:
    rows = list(w.Log("03-podzadania.jsonl").rows.values())
    rows += (chain := list(w.Log("03-kroki.jsonl").rows.values()))
    for r in rows:
        if "expected" in r:
            r["good"] = ok(r["text"], r["expected"])
    rows = [r for r in rows if r not in chain]
    print("## Trzy podzadania (suma na powtórzenie, bez rodzica)")
    counts = {r["rep"]: r.get("count", 120) for r in rows if r["key"].endswith("podsumowanie")}
    for count in sorted(set(counts.values())):
        reps = sorted(k for k, v in counts.items() if v == count)
        for way in ("opis", "opis_wiedza", "rozwidlenie"):
            mine = [r for r in rows if r.get("way") == way and r["rep"] in reps]
            kids = [r for r in mine if r["part"] == "dziecko"]
            walls = [r["wall"] for r in mine if r["part"] == "czas"]
            line(
                f"{count} dostawców {way}",
                [[r for r in mine if r["rep"] == k and r["part"] != "czas"] for k in reps],
                f"| dobre {sum(r['good'] for r in kids)}/{3 * len(reps)} | czas {w.spread(walls)} s",
            )
    rows = chain
    print("## Cztery kroki tego samego agenta (suma na proces)")
    for size in ("mały", "duży"):
        for way in ("nowe", "rozwidlenie"):
            mine = [r for r in rows if r["size"] == size and r["way"] == way]
            reps = sorted({r["rep"] for r in mine})
            if reps:
                print(f"{size} {way}: zapis w kolejnych krokach", [r["cache_write"] for r in mine])
                line(
                    f"{size} {way}",
                    [[r for r in mine if r["rep"] == k] for k in reps],
                    f"| dobre {sum(r['good'] for r in mine)}/{len(mine)} | czas {w.spread([sum(r['seconds'] for r in mine if r['rep'] == k) for k in reps])} s",
                )
    rows = list(w.Log("03-mcp.jsonl").rows.values())
    print("## Zmiana konfiguracji MCP (na wywołanie)")
    for change in ("rodzic", "bez zmian", "inna przepustka", "dozwolone", "mniej narzędzi"):
        mine = [r for r in rows if r["change"] == change]
        if mine:
            print(
                f"{change:18} n={len(mine)} zapis {[r['cache_write'] for r in mine]} odczyt {[r['cache_read'] for r in mine]}"
            )


if __name__ == "__main__":
    action = sys.argv[1]
    if action == "wyniki":
        results()
    else:
        {"podzadania": subtasks, "kroki": steps, "mcp": mcp}[action](
            int(sys.argv[2]) if len(sys.argv) > 2 else 3
        )
