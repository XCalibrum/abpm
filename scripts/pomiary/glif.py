# SPDX-License-Identifier: LicenseRef-ABPM
"""Pomiar 01 (glif): następny krok procesu z wyników w prozie, w glifach i w zwięzłym JSON.

    python -X utf8 glif.py przebiegi            # przygotowuje przebiegi (zmyślone + z bazy, tylko odczyt)
    python -X utf8 glif.py kodowanie            # proza na glify i na JSON
    python -X utf8 glif.py decyzje [haiku|qwen] # decyzja następnego kroku, proza dwa razy (szum)
    python -X utf8 glif.py wyniki

Pytania do prawdziwych przebiegów są w ``todo/przyszlosc/pomiary/01-prawdziwe.json`` (poza gitem).
"""

from __future__ import annotations

import json
import os
import random
import re
import sqlite3
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import wspolne as w

DB = Path(os.environ.get("POMIARY_BAZA", w.ROOT / "backend" / "var" / "abpm.db"))
RUNS = w.OUT / "01-przebiegi.json"
REAL = w.OUT / "01-prawdziwe.json"
SEED = 20261226
SYNTHETIC = 23
VARIANTS = ("proza", "proza2", "json", "glif")
SYSTEM = "Jesteś agentem w procesie firmowym. Pracujesz rzetelnie i zwięźle, liczb nie zmieniasz."

GLYPH_RULES = """Wyniki kroków zapisujemy w glifach. Jeden wpis to jedna linia, pola faktu są w liniach z wcięciem:
@g1 k:faktura #FV/12 src:kroki.1
  .kwota 1240.50 PLN
  .termin 2027-01-15
@g2 !ryzyko ^g1 c.7 "kontrahent nowy"
?g3 ^g1.nip brak
>g4 zaplac ^g1 | blok ?g3
Znaki: @ fakt, ! wniosek, ? luka, > zamiar, ^ odwołanie do wpisu albo pola, c pewność od 0 do 1, src ślad źródła."""

TO_GLYPH = (
    GLYPH_RULES
    + """

Przepisz wyniki kroków poniżej na glify. Zachowaj każdy fakt, liczbę, datę i identyfikator bez zmian, każdy tylko raz
(potem odwołanie ^). Pomiń słowa grzecznościowe i powtórzenia. Przed wpisami kroku daj linię `### <tytuł kroku>`.
Odpowiedz samymi glifami.

"""
)

TO_JSON = """Przepisz wyniki kroków poniżej na zwięzły JSON: jeden obiekt, klucz to tytuł kroku, wartość to płaski obiekt
z krótkimi kluczami. Zachowaj każdy fakt, liczbę, datę i identyfikator bez zmian, każdy tylko raz. Wnioski, luki i zamiary
zapisz pod kluczami "wniosek", "luka", "zamiar". Pomiń słowa grzecznościowe i powtórzenia. Bez wcięć i bez zbędnych spacji.
Odpowiedz samym JSON.

"""


def money(r: random.Random, low: int, high: int) -> str:
    return f"{r.randint(low * 100, high * 100) / 100:.2f}"


def day(r: random.Random) -> str:
    return f"2027-{r.randint(1, 9):02d}-{r.randint(1, 28):02d}"


FIRMS = [
    "Alfa Przykład",
    "Borsuk Demo",
    "Cyprys Testowy",
    "Dąb Wzorcowy",
    "Echo Próbne",
    "Fala Makieta",
]


def invoice(r: random.Random) -> dict[str, Any]:
    gross = float(money(r, 2000, 24000))
    order = round(gross * r.choice([1, 1, 1, 0.95, 0.9]), 2)
    nip = r.random() > 0.2
    new = r.random() < 0.5
    right = 4 if not nip else 2 if new and gross > 10000 else 3 if order != gross else 1
    steps = [
        (
            "Odczyt faktury",
            {
                "numer faktury": f"FV/{r.randint(100, 999)}/2027",
                "sprzedawca": r.choice(FIRMS),
                "kwota brutto PLN": f"{gross:.2f}",
                "termin płatności": day(r),
                "NIP sprzedawcy": str(r.randint(10**9, 10**10 - 1)) if nip else "brak na fakturze",
                "liczba pozycji": str(r.randint(2, 14)),
                "konto kończy się na": str(r.randint(1000, 9999)),
            },
        ),
        (
            "Sprawdzenie dostawcy",
            {
                "dostawca w kartotece": "nie, nowy kontrahent" if new else "tak, stały kontrahent",
                "status podatnika": "czynny",
                "data sprawdzenia": day(r),
                "wcześniejsze faktury": "0" if new else str(r.randint(3, 60)),
            },
        ),
        (
            "Zgodność z zamówieniem",
            {
                "numer zamówienia": f"ZAM-{r.randint(1000, 9999)}",
                "wartość zamówienia PLN": f"{order:.2f}",
                "różnica PLN": f"{gross - order:.2f}",
                "przyjęcie towaru": day(r),
            },
        ),
        (
            "Budżet działu",
            {
                "dział": r.choice(["logistyka", "marketing", "utrzymanie ruchu"]),
                "wolny budżet PLN": money(r, 30000, 90000),
                "budżet wystarcza": "tak",
                "centrum kosztów": f"CK-{r.randint(10, 99)}",
            },
        ),
        (
            "Kontrola podatkowa",
            {
                "stawka VAT %": "23",
                "kwota VAT PLN": f"{gross * 23 / 123:.2f}",
                "split payment": r.choice(["tak", "nie"]),
            },
        ),
    ]
    rules = (
        "Zasady w tej kolejności: brak NIP sprzedawcy to droga 4. Nowy kontrahent i kwota brutto ponad 10000 PLN to droga 2. "
        "Kwota faktury inna niż wartość zamówienia to droga 3. W pozostałych przypadkach droga 1."
    )
    return {
        "process": "Obieg faktury",
        "steps": steps,
        "right": right,
        "question": "Co dalej z fakturą? " + rules,
        "options": [
            "Zapłać",
            "Akceptacja dyrektora",
            "Wyjaśnij różnicę",
            "Uzupełnij dane sprzedawcy",
        ],
        "ask": {
            "kwota_brutto": ("kwota brutto PLN", 0),
            "wartosc_zamowienia": ("wartość zamówienia PLN", 2),
            "termin": ("termin płatności", 0),
            "wolny_budzet": ("wolny budżet PLN", 3),
            "numer_zamowienia": ("numer zamówienia", 2),
        },
    }


def loan(r: random.Random) -> dict[str, Any]:
    amount = r.randrange(40000, 400000, 5000)
    aml = r.choice(["akceptuj", "akceptuj", "akceptuj", "rewizja"])
    score = r.randint(480, 760)
    dti = r.randint(18, 62)
    right = 3 if aml == "rewizja" else 4 if score < 550 or dti > 50 else 2 if amount > 200000 else 1
    steps = [
        (
            "Przyjęcie wniosku",
            {
                "numer wniosku": f"WN-{r.randint(1000, 9999)}",
                "klient": r.choice(FIRMS),
                "kwota PLN": str(amount),
                "produkt": r.choice(["leasing", "faktoring", "kredyt obrotowy"]),
                "okres w miesiącach": str(r.choice([12, 24, 36, 48])),
            },
        ),
        (
            "Kontrola AML",
            {
                "wynik AML": aml,
                "numer sprawdzenia": f"AML-{r.randint(10000, 99999)}",
                "data AML": day(r),
                "trafienia na listach": "1 do wyjaśnienia" if aml == "rewizja" else "0",
            },
        ),
        (
            "Weryfikacja KYC",
            {
                "wynik KYC": "zweryfikowany",
                "dokument": f"DOK-{r.randint(100, 999)}",
                "ważny do": day(r),
            },
        ),
        (
            "Ocena punktowa",
            {
                "punkty": str(score),
                "obroty roczne PLN": money(r, 300000, 4000000),
                "opóźnienia w spłatach dni": str(r.randint(0, 40)),
            },
        ),
        (
            "Zdolność",
            {
                "wskaźnik zadłużenia %": str(dti),
                "rata PLN": money(r, 1200, 14000),
                "wolne środki PLN": money(r, 5000, 60000),
            },
        ),
        (
            "Zabezpieczenie",
            {
                "rodzaj": r.choice(["weksel", "zastaw", "poręczenie"]),
                "wartość zabezpieczenia PLN": money(r, 50000, 500000),
                "wycena z dnia": day(r),
            },
        ),
    ][: r.choice([5, 6])]
    rules = (
        "Zasady w tej kolejności: wynik AML rewizja to droga 3. Punkty poniżej 550 albo wskaźnik zadłużenia ponad 50 procent to droga 4. "
        "Kwota ponad 200000 PLN to droga 2. W pozostałych przypadkach droga 1."
    )
    return {
        "process": "Wniosek o finansowanie",
        "steps": steps,
        "right": right,
        "question": "Kto rozpatruje wniosek? " + rules,
        "options": ["Kierownik zespołu", "Komitet kredytowy", "Ręczna weryfikacja AML", "Odmowa"],
        "ask": {
            "kwota": ("kwota PLN", 0),
            "punkty": ("punkty", 3),
            "zadluzenie": ("wskaźnik zadłużenia %", 4),
            "rata": ("rata PLN", 4),
            "numer_aml": ("numer sprawdzenia", 1),
        },
    }


def complaint(r: random.Random) -> dict[str, Any]:
    price = float(money(r, 80, 3000))
    days = r.randint(5, 900)
    cause = r.choice(["wada fabryczna", "wada fabryczna", "uszkodzenie mechaniczne"])
    stock = r.choice([0, 0, 3, 8])
    right = (
        4 if cause != "wada fabryczna" or days > 730 else 1 if stock else 3 if price > 1500 else 2
    )
    steps = [
        (
            "Przyjęcie reklamacji",
            {
                "numer reklamacji": f"REK-{r.randint(1000, 9999)}",
                "produkt": r.choice(["ekspres", "wiertarka", "odkurzacz"]),
                "cena PLN": f"{price:.2f}",
                "dni od zakupu": str(days),
                "numer paragonu": str(r.randint(10000, 99999)),
            },
        ),
        (
            "Ekspertyza",
            {
                "przyczyna": cause,
                "koszt naprawy PLN": money(r, 40, 900),
                "numer seryjny": f"SN{r.randint(100000, 999999)}",
                "badanie z dnia": day(r),
            },
        ),
        (
            "Stan magazynu",
            {
                "sztuk na stanie": str(stock),
                "najbliższa dostawa": day(r),
                "magazyn": f"M{r.randint(1, 9)}",
            },
        ),
        (
            "Historia klienta",
            {
                "wcześniejsze reklamacje": str(r.randint(0, 5)),
                "wartość zakupów PLN": money(r, 100, 20000),
                "klient od": f"20{r.randint(15, 25)}",
            },
        ),
    ]
    rules = (
        "Zasady w tej kolejności: przyczyna inna niż wada fabryczna albo ponad 730 dni od zakupu to droga 4. Produkt na stanie to droga 1. "
        "Cena ponad 1500 PLN to droga 3. W pozostałych przypadkach droga 2."
    )
    return {
        "process": "Reklamacja towaru",
        "steps": steps,
        "right": right,
        "question": "Jak rozpatrzyć reklamację? " + rules,
        "options": ["Wymiana", "Zwrot pieniędzy", "Zwrot po zgodzie kierownika", "Odmowa"],
        "ask": {
            "cena": ("cena PLN", 0),
            "dni": ("dni od zakupu", 0),
            "koszt_naprawy": ("koszt naprawy PLN", 1),
            "sztuk": ("sztuk na stanie", 2),
            "numer_seryjny": ("numer seryjny", 1),
        },
    }


def norm(text: str) -> str:
    """Wspólna postać: bez spacji w tysiącach i ozdobników, przecinek jak kropka, bez zer dziesiętnych."""
    t = (
        re.sub(r"['\"`*_]", "", re.sub(r"[ \u00a0\u202f\t]+", " ", str(text)))
        .replace(",", ".")
        .lower()
    )
    t = re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "", t)
    return re.sub(r"(\d)\.00(?!\d)", r"\1", re.sub(r"(\.\d)0(?!\d)", r"\1", t))


MONTHS = "stycznia lutego marca kwietnia maja czerwca lipca sierpnia września października listopada grudnia".split()


def present(value: str, text: str) -> bool:
    n = norm(text)
    if re.search(rf"(?<!\d){re.escape(norm(value))}(?!\d)", n):
        return True
    m = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)", value)
    if m:
        y, mo, d = m.groups()
        return any(f in n for f in (f"{int(d)}{MONTHS[int(mo) - 1]}{y}", f"{d}.{mo}.{y}"))
    return False


def fold(key: str) -> str:
    """Klucz bez polskich znaków: model potrafi poprawić ``budzet`` na ``budżet``, to nie jest błąd wartości."""
    return key.lower().translate(str.maketrans("ąćęłńóśźż", "acelnoszz"))


def marks(ask: dict[str, str], values: dict[str, Any]) -> dict[str, bool]:
    got = {fold(k): str(v) for k, v in values.items()}
    return {k: present(e, got.get(fold(k), "")) for k, e in ask.items()}


def numeric(value: str) -> bool:
    return bool(re.search(r"\d", value))


def prose(case: dict[str, Any], long: bool) -> list[str]:
    size = (
        "od 900 do 1600 znaków, kilka akapitów, z uzasadnieniem i uwagami"
        if long
        else "najwyżej 6 krótkich linii"
    )
    facts = "\n\n".join(
        f"### {t}\n" + "\n".join(f"- {k}: {v}" for k, v in f.items()) for t, f in case["steps"]
    )
    ask = (
        f"Proces „{case['process']}”. Napisz po polsku wyniki kolejnych kroków tak, jak napisałby je agent AI w prozie dla "
        f"następnej osoby. Każdy wynik: {size}. Użyj wszystkich faktów i nie zmieniaj żadnej wartości, daty zostaw w postaci RRRR-MM-DD. "
        "Nie dodawaj własnych liczb i nie podpowiadaj decyzji co dalej. Każdy wynik poprzedź linią `### <tytuł kroku>`, "
        f"w tej samej kolejności, bez innych nagłówków.\n\nFakty:\n\n{facts}"
    )
    for _ in range(3):
        text = w.claude(ask, system=SYSTEM)["text"]
        parts = [p.split("\n", 1)[1].strip() for p in re.split(r"(?m)^### ", text)[1:] if "\n" in p]
        if len(parts) == len(case["steps"]) and all(
            present(v, p)
            for p, (_, f) in zip(parts, case["steps"], strict=True)
            for v in f.values()
            if numeric(v)
        ):
            return parts
    raise RuntimeError("proza bez kompletu faktów")


def real_runs() -> list[dict[str, Any]]:
    """Przebiegi z bazy z co najmniej dwoma krokami agenta. Pytania i oczekiwane drogi z pliku poza gitem."""
    if not REAL.exists():
        return []
    asks = json.loads(REAL.read_text("utf-8"))
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    out = []
    for item in asks:
        rid, name = con.execute(
            "select id, name from process_runs where id like ?", (item["run"] + "%",)
        ).fetchone()
        rows = con.execute(
            "select title, output, kind, agent_run_id from process_step_runs where run_id = ? and status = 'done' "
            "and kind in ('task', 'manual') and length(output) > 0 order by seq",
            (rid,),
        ).fetchall()
        rows = rows[: item.get("first", len(rows))]
        out.append(
            {
                "id": f"prawdziwy-{item['run']}",
                "group": "prawdziwe",
                "process": name,
                "steps": [[t, o] for t, o, _, _ in rows],
                "right": item["right"],
                "question": item["question"],
                "options": item["options"],
                "ask": item["ask"],
                "facts": list(item["ask"].values()),
            }
        )
    con.close()
    return out


def prepare() -> None:
    r = random.Random(SEED)  # noqa: S311
    done = {c["id"]: c for c in (json.loads(RUNS.read_text("utf-8")) if RUNS.exists() else [])}
    jobs = []
    for i in range(SYNTHETIC):
        case = [invoice, loan, complaint][i % 3](r)
        long = i % 2 == 1
        case["id"] = f"zmyslony-{i:02d}"
        case["group"] = "zmyślone długie" if long else "zmyślone krótkie"
        if case["id"] not in done:
            jobs.append((case, long))

    def one(job: tuple[dict[str, Any], bool]) -> dict[str, Any]:
        case, long = job
        parts = prose(case, long)
        facts = [v for _, f in case["steps"] for v in f.values() if numeric(v)]
        ask = {k: dict(case["steps"][s][1])[name] for k, (name, s) in case["ask"].items()}
        steps = [[t, p] for (t, _), p in zip(case["steps"], parts, strict=True)]
        return {**case, "steps": steps, "ask": ask, "facts": facts}

    with ThreadPoolExecutor(w.PARALLEL) as pool:
        for c in pool.map(one, jobs):
            done[c["id"]] = c
    for c in real_runs():
        done[c["id"]] = c
    RUNS.write_text(json.dumps(list(done.values()), ensure_ascii=False, indent=1), "utf-8")
    print(len(done), "przebiegów", w.budget())


def body(steps: list[list[str]]) -> str:
    return "\n\n".join(f"### {t}\n{x}" for t, x in steps)


def encode() -> None:
    log = w.Log("01-kodowanie.jsonl")
    cases = json.loads(RUNS.read_text("utf-8"))
    jobs = [(c, f) for c in cases for f in ("glif", "json") if f"{c['id']}/{f}" not in log.rows]

    def one(job: tuple[dict[str, Any], str]) -> None:
        c, form = job
        rules = TO_GLYPH if form == "glif" else TO_JSON
        res = w.claude(rules + body(c["steps"]), system=SYSTEM)
        text = re.sub(r"^```\w*\n|\n?```$", "", res["text"].strip())
        lost = [v for v in c["facts"] if not present(v, text)]
        log.add(
            f"{c['id']}/{form}",
            form=form,
            group=c["group"],
            text=text,
            lost=lost,
            facts=len(c["facts"]),
            rules_chars=len(rules),
            **{
                k: res[k]
                for k in ("input", "cache_write", "cache_read", "output", "thinking", "seconds")
            },
        )

    with ThreadPoolExecutor(w.PARALLEL) as pool:
        list(pool.map(one, jobs))
    print(len(log.rows), w.budget())


def decision_prompt(c: dict[str, Any], variant: str, coded: str) -> str:
    parts = [
        f"Proces „{c['process']}”. Rozstrzygasz, którą drogą pójdzie proces.",
        f"Pytanie: {c['question']}",
    ]
    if variant == "glif":
        parts.append(GLYPH_RULES)
    if coded:
        parts.append(f"Wyniki dotychczasowych kroków:\n{coded}")
    parts.append("Możliwe drogi:\n" + "\n".join(f"{i}. {o}" for i, o in enumerate(c["options"], 1)))
    keys = ", ".join(f'"{k}"' for k in c["ask"])
    parts.append(
        'Odpowiedz wyłącznie obiektem JSON {"droga": <numer>, "wartosci": {...}} z kluczami wartości: '
        f"{keys}. Wartości przepisz dokładnie z wyników kroków, jako napisy bez jednostek."
    )
    return "\n\n".join(parts)


def decide(model: str) -> None:
    log = w.Log(f"01-decyzje-{model}.jsonl")
    coded = w.Log("01-kodowanie.jsonl").rows
    cases = json.loads(RUNS.read_text("utf-8"))
    call = w.claude if model == "haiku" else w.qwen
    jobs = [(c, v) for c in cases for v in VARIANTS if f"{c['id']}/{v}" not in log.rows]
    empties = {decision_prompt(c, "proza", ""): c for c in cases}
    blank = [(p, f"pusty/{c['id']}") for p, c in empties.items()]
    blank.append((decision_prompt(cases[0], "glif", ""), "pusty-glif"))
    for text, key in blank:
        if key not in log.rows:
            log.add(key, chars=text, tokens_in=w.total_in(call(text, system=SYSTEM)))

    def one(job: tuple[dict[str, Any], str]) -> None:
        c, v = job
        text = body(c["steps"]) if v.startswith("proza") else coded[f"{c['id']}/{v}"]["text"]
        res = call(decision_prompt(c, v, text), system=SYSTEM)
        ans = w.find_json(res["text"])
        ans = ans if isinstance(ans, dict) else {}
        vals = ans.get("wartosci") if isinstance(ans.get("wartosci"), dict) else {}
        good = marks(c["ask"], vals)
        log.add(
            f"{c['id']}/{v}",
            case=c["id"],
            group=c["group"],
            variant=v,
            right=c["right"],
            got=ans.get("droga"),
            values=vals,
            good=good,
            tokens_in=w.total_in(res),
            **{k: res[k] for k in ("output", "thinking", "seconds")},
        )

    with ThreadPoolExecutor(w.PARALLEL if model == "haiku" else 1) as pool:
        list(pool.map(one, jobs))
    print(len(log.rows), w.budget())


def results() -> None:
    cases = {c["id"]: c for c in json.loads(RUNS.read_text("utf-8"))}
    enc = w.Log("01-kodowanie.jsonl").rows
    groups = ("prawdziwe", "zmyślone krótkie", "zmyślone długie")
    print("## Kodowanie (Haiku)")
    for g in (*groups, "razem"):
        for form in ("glif", "json"):
            rows = [e for e in enc.values() if e["form"] == form and g in (e["group"], "razem")]
            if rows:
                lost = sum(len(e["lost"]) for e in rows)
                print(
                    f"{g:18} {form:5} n={len(rows)} zgubione wartości {lost}/{sum(e['facts'] for e in rows)}, "
                    f"wyjście {w.spread([e['output'] for e in rows])}, w tym rozumowanie {statistics.mean(e['thinking'] for e in rows):.0f}"
                )
    for model in ("haiku", "qwen"):
        rows = w.Log(f"01-decyzje-{model}.jsonl").rows
        if not rows:
            continue
        print(f"## Decyzje ({model})")
        for g in (*groups, "razem"):
            ids = [
                i
                for i, c in cases.items()
                if g in (c["group"], "razem") and all(f"{i}/{v}" in rows for v in VARIANTS)
            ]
            if not ids:
                continue
            for v in VARIANTS:
                rs = [rows[f"{i}/{v}"] for i in ids]
                same = sum(rows[f"{i}/{v}"]["got"] == rows[f"{i}/proza"]["got"] for i in ids)
                right = sum(r["got"] == r["right"] for r in rs)
                vals = [x for r in rs for x in marks(cases[r["case"]]["ask"], r["values"]).values()]
                print(
                    f"{g:18} {v:6} n={len(ids)} jak proza {same}, poprawne {right}, wartości {sum(vals)}/{len(vals)}, "
                    f"wejście {w.spread([r['tokens_in'] for r in rs])}, wyjście {statistics.mean(r['output'] for r in rs):.0f} "
                    f"(w tym rozumowanie {statistics.mean(r['thinking'] for r in rs):.0f})"
                )
        economy(cases, enc, rows, model, groups)


def economy(
    cases: dict[str, Any],
    enc: dict[str, Any],
    rows: dict[str, Any],
    model: str,
    groups: tuple[str, ...],
) -> None:
    """Wejście całego procesu: krok k czyta wyniki kroków 1..k-1. Tokeny wyników z różnicy względem pustego polecenia."""
    empty = {r["chars"]: r["tokens_in"] for k, r in rows.items() if k.startswith("pusty/")}
    first = decision_prompt(next(iter(cases.values())), "proza", "")
    legend = rows["pusty-glif"]["tokens_in"] - empty[first]
    print(f"legenda glifów: {legend} tokenów w każdym kroku")
    print(f"### Ekonomia procesu ({model}), suma po krokach, bez części stałej kroku")
    for g in (*groups, "razem"):
        out: dict[str, list[float]] = {"glif": [], "json": []}
        full: dict[str, list[float]] = {"glif": [], "json": []}
        again: dict[str, list[float]] = {"glif": [], "json": []}
        bare: dict[str, list[float]] = {"glif": [], "json": []}
        for i, c in cases.items():
            if g not in (c["group"], "razem") or not all(f"{i}/{v}" in rows for v in VARIANTS):
                continue
            fixed = empty[decision_prompt(c, "proza", "")]
            size = {
                v: max(1.0, rows[f"{i}/{v}"]["tokens_in"] - fixed)
                for v in ("proza", "glif", "json")
            }
            n = len(c["steps"])
            shares = [len(x) for _, x in c["steps"]]
            # wynik kroku j jest czytany przez kroki j+1..n oraz przez decyzję
            weight = sum(s * (n - j) for j, s in enumerate(shares)) / sum(shares)
            p = size["proza"] * weight
            for f in ("glif", "json"):
                content = size[f] - (legend if f == "glif" else 0)
                rules = (legend if f == "glif" else 60) * (n + 1)
                e = enc[f"{i}/{f}"]
                own = content * weight + rules
                bare[f].append(100 * (1 - content / size["proza"]))
                out[f].append(100 * (1 - own / p))
                full[f].append(100 * (1 - (own + 5000 * (n + 1)) / (p + 5000 * (n + 1))))
                # osobne przepisanie: dodatkowe wejście i pięć razy droższe wyjście
                again[f].append(100 * (1 - (own + w.total_in(e) + 5 * e["output"]) / p))
        for f in ("glif", "json"):
            if out[f]:
                print(
                    f"{g:18} {f:5} sama treść bez legendy {statistics.mean(bare[f]):.1f} % | oszczędność wyników kroków % {w.spread(out[f])} | razem z 5000 tokenów części stałej kroku "
                    f"{statistics.mean(full[f]):.1f} % | z osobnym przepisaniem {statistics.mean(again[f]):.1f} %"
                )


if __name__ == "__main__":
    action = sys.argv[1]
    if action == "przebiegi":
        prepare()
    elif action == "kodowanie":
        encode()
    elif action == "decyzje":
        decide(sys.argv[2])
    else:
        results()
