# SPDX-License-Identifier: LicenseRef-ABPM
"""Pomiar 02 (siatkówka): czy mapa rekordów pomaga modelowi znaleźć odstępstwa lepiej niż tabela.

    python -X utf8 siatkowka.py obrazy              # same mapy PNG do obejrzenia
    python -X utf8 siatkowka.py pomiar haiku|qwen [liczba zbiorów]
    python -X utf8 siatkowka.py wyniki

Potrzebny Pillow w Pythonie, którym uruchamiasz skrypt (nie w ``.venv`` produktu).
"""

from __future__ import annotations

import io
import json
import math
import random
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import wspolne as w
from atrapa_mcp import Server
from PIL import Image, ImageDraw, ImageFont

Row = dict[str, Any]
COLS = ["kategoria", "region", "ilosc", "cena", "wartosc", "status", "dni", "ocena"]
NUMERIC = ["ilosc", "cena", "wartosc", "dni", "ocena"]
CATS = ["biuro", "chemia", "elektro", "meble"]
REGIONS = ["centrum", "polnoc", "poludnie", "wschod", "zachod"]
STATES = ["nowe", "oplacone", "wyslane"]
PRICE = {"biuro": 25, "chemia": 60, "elektro": 400, "meble": 900}
KINDS = ["cena", "brak", "duplikat", "iloczyn", "status", "dni"]
PAGE = 100
# (liczba wierszy, ziarno, liczba ukrytych anomalii)
SETS = [
    (n, s, k)
    for n, many in ((200, 6), (1000, 12))
    for s, k in ((1, many), (2, many), (3, many), (4, many), (5, 0), (6, 0))
]
VARIANTS = ["tabela", "strony", "streszczenie", "mapa", "mapa_sonda", "lista_sonda"]


def dataset(n: int, seed: int, hidden: int) -> tuple[list[Row], list[tuple[str, set[str]]]]:
    r = random.Random(f"{n}-{seed}")  # noqa: S311
    rows: list[Row] = []
    for i in range(n):
        cat = r.choice(CATS)
        qty = max(1, round(r.lognormvariate(1.8, 0.6)))
        price = round(PRICE[cat] * r.lognormvariate(0, 0.3), 2)
        state = r.choice(STATES)
        rows.append(
            {
                "id": f"Z{i + 1:04d}",
                "kategoria": cat,
                "region": r.choice(REGIONS),
                "ilosc": qty,
                "cena": price,
                "wartosc": round(qty * price, 2),
                "status": state,
                "dni": None if state == "nowe" else max(1, round(r.gauss(30, 6))),
                "ocena": r.choice([3, 4, 4, 5, 5, 5, 2]),
            }
        )
    truth: list[tuple[str, set[str]]] = []
    spots = r.sample(range(n), hidden * 2)
    for k in range(hidden):
        kind, row, other = KINDS[k % len(KINDS)], rows[spots[2 * k]], rows[spots[2 * k + 1]]
        ids = {row["id"]}
        if kind == "cena":
            row["cena"] = round(row["cena"] * r.choice([8, 0.1]), 2)
            row["wartosc"] = round(row["cena"] * row["ilosc"], 2)
        elif kind == "brak":
            row["cena"] = None
        elif kind == "duplikat":
            row.update({c: other[c] for c in COLS})
            ids.add(other["id"])
        elif kind == "iloczyn":
            row["wartosc"] = round(row["wartosc"] * r.uniform(1.3, 1.8), 2)
        elif kind == "status":
            row["status"], row["dni"] = "oplacone", None
        else:
            row["status"], row["dni"] = "wyslane", r.randint(85, 140)
        truth.append((kind, ids))
    return rows, truth


def deviations(rows: list[Row]) -> dict[str, list[str]]:
    """Lista odstępstw bez AI i bez wiedzy o znaczeniu kolumn: rozrzut w grupie, rzadkie braki, powtórzenia."""
    found: dict[str, list[str]] = {}
    for c in NUMERIC:
        for cat in CATS:
            group = [x for x in rows if x["kategoria"] == cat and x[c] is not None and x[c] > 0]
            logs = [math.log(x[c]) for x in group]
            mid = statistics.median(logs)
            mad = statistics.median(abs(v - mid) for v in logs) * 1.4826 or 0.3
            for x, v in zip(group, logs, strict=True):
                if abs(v - mid) / mad > 4.5:
                    found.setdefault(x["id"], []).append(
                        f"{c}: {(v - mid) / mad:+.1f} odchylenia od grupy"
                    )
    for c in NUMERIC:
        for key in ("status", "kategoria"):
            for val in {x[key] for x in rows}:
                group = [x for x in rows if x[key] == val]
                empty = [x for x in group if x[c] is None]
                if empty and len(empty) / len(group) < 0.05:
                    for x in empty:
                        note = f"{c}: brak, rzadki w grupie {val}"
                        if not any(e.startswith(f"{c}: brak") for e in found.get(x["id"], [])):
                            found.setdefault(x["id"], []).append(note)
    same: dict[str, list[str]] = {}
    for x in rows:
        same.setdefault(json.dumps([x[c] for c in COLS]), []).append(x["id"])
    for ids in same.values():
        if len(ids) > 1:
            for i in ids:
                found.setdefault(i, []).append(
                    "powtórzony wiersz: " + ", ".join(j for j in ids if j != i)
                )
    return found


def csv(rows: list[Row], key: str = "id") -> str:
    lines = [";".join([key, *COLS])]
    lines += [
        ";".join("" if v is None else str(v) for v in [x[key], *(x[c] for c in COLS)]) for x in rows
    ]
    return "\n".join(lines)


def ordered(rows: list[Row]) -> list[Row]:
    """Podobne obok siebie. Numer ``r`` to miejsce na mapie i adres dla sondy."""
    out = sorted(
        rows, key=lambda x: (x["kategoria"], x["status"], x["region"], x["cena"] or 0, x["id"])
    )
    return [{**x, "r": i} for i, x in enumerate(out, 1)]


PALETTE = [(31, 119, 180), (255, 127, 14), (44, 160, 44), (148, 103, 189), (140, 86, 75)]


def draw(rows: list[Row]) -> bytes:
    found = deviations(rows)
    per, cw, ch = (50, 34, 20) if len(rows) <= 200 else (100, 14, 13)
    blocks = math.ceil(len(rows) / per)
    left, gap, top = 32, 9, 24
    bw = left + cw * len(COLS) + gap
    img = Image.new("RGB", (blocks * bw + 6, top + per * ch + 10), "white")
    d = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=11)
    span = {c: sorted(x[c] for x in rows if x[c] is not None) for c in NUMERIC}
    for i, x in enumerate(rows):
        bx, y = (i // per) * bw, top + (i % per) * ch
        if i % per == 0:
            for j in range(len(COLS)):
                d.text((bx + left + j * cw + 2, 6), f"c{j + 1}"[:2], fill="black", font=font)
        if x["r"] % 5 == 0 or i % per == 0:
            d.text((bx + 2, y), f"r{x['r']}", fill="black", font=font)
        for j, c in enumerate(COLS):
            box = (bx + left + j * cw, y, bx + left + (j + 1) * cw - 2, y + ch - 2)
            v = x[c]
            if v is None:
                d.rectangle(box, fill="white", outline=(150, 150, 150))
                d.line((box[0], box[1], box[2], box[3]), fill="black")
                d.line((box[0], box[3], box[2], box[1]), fill="black")
            elif c in NUMERIC:
                lo, hi = span[c][len(span[c]) // 50], span[c][-1 - len(span[c]) // 50]
                t = min(1.0, max(0.0, (v - lo) / ((hi - lo) or 1)))
                g = int(235 - 200 * t)
                d.rectangle(box, fill=(g, g, g))
            else:
                names = {"kategoria": CATS, "region": REGIONS, "status": STATES}[c]
                d.rectangle(box, fill=PALETTE[names.index(v)])
            if any(e.startswith(f"{c}:") for e in found.get(x["id"], [])):
                d.rectangle(box, outline=(230, 0, 0), width=2)
        if any(e.startswith("powt") for e in found.get(x["id"], [])):
            d.rectangle(
                (bx + left - 3, y - 1, bx + left + len(COLS) * cw, y + ch - 1),
                outline=(230, 0, 0),
                width=2,
            )
    out = io.BytesIO()
    img.save(out, "PNG", optimize=True)
    return out.getvalue()


KEY = (
    "Mapa rekordów. Wiersz siatki to rekord (numer r na lewym brzegu bloku, co piąty podpisany, bloki czytaj od lewej), "
    "kolumny c1 kategoria, c2 region, c3 ilosc, c4 cena, c5 wartosc, c6 status, c7 dni, c8 ocena. Kolor to kategoria słowna, "
    "szarość to liczba (ciemniej znaczy więcej). Przekreślone pole to brak wartości. Czerwony obrys pola to odstępstwo od "
    "grupy, czerwony obrys całego wiersza to powtórzony rekord. Rekordy ułożono według podobieństwa."
)
COLORS = ["niebieski", "pomarańczowy", "zielony", "fioletowy", "brązowy"]


def legend(rows: list[Row]) -> str:
    """Klucz do mapy: nazwy kolorów i typowe zakresy liczb w kategoriach."""
    parts = [
        f"{n}: " + ", ".join(f"{c} {v}" for c, v in zip(COLORS, vals, strict=False))
        for n, vals in (("c1", CATS), ("c2", REGIONS), ("c6", STATES))
    ]
    return "Kolory. " + ". ".join(parts) + ".\n" + ranges(rows)


def ranges(rows: list[Row]) -> str:
    out = []
    for cat in CATS:
        q = statistics.quantiles(
            [x["cena"] for x in rows if x["kategoria"] == cat and x["cena"] is not None], n=20
        )
        out.append(f"{cat} {q[0]:.0f} do {q[-1]:.0f}")
    q = statistics.quantiles([x["dni"] for x in rows if x["dni"] is not None], n=20)
    return f"Typowy zakres ceny (90 procent rekordów): {', '.join(out)}. Typowa liczba dni: {q[0]:.0f} do {q[-1]:.0f}."


TASK = """W zbiorze {n} zamówień znajdź rekordy nieprawidłowe. Możliwe błędy: cena lub liczba dni rażąco odległa od
podobnych rekordów, brak wartości tam, gdzie powinna być, powtórzony rekord (inny numer, te same dane), wartość niezgodna
z iloczynem ilości i ceny, zamówienie opłacone lub wysłane bez liczby dni. Pusta liczba dni przy statusie nowe jest
prawidłowa. Zwykły rozrzut cen i ilości nie jest błędem. Zbiór może nie zawierać żadnych błędów, wtedy zwróć pustą listę."""
ANSWER_ID = 'Na końcu podaj wynik jako JSON {"bledne": ["Z0001", ...]} z numerami rekordów.'
ANSWER_R = 'Na końcu podaj wynik jako JSON {"bledne": [12, ...]} z numerami r rekordów.'
TOOL_PAGE = {
    "name": "strona",
    "description": f"Strona tabeli zamówień, {PAGE} wierszy, numer strony od 1.",
    "inputSchema": {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]},
}
TOOL_PROBE = {
    "name": "sonda",
    "description": "Dokładne wartości rekordów o podanych numerach r (najwyżej 30 naraz).",
    "inputSchema": {
        "type": "object",
        "properties": {"r": {"type": "array", "items": {"type": "integer"}}},
        "required": ["r"],
    },
}


def summary(rows: list[Row]) -> str:
    out = []
    for c in COLS:
        vals = [x[c] for x in rows if x[c] is not None]
        if c in NUMERIC:
            q = statistics.quantiles(vals, n=20)
            low, high = (
                min(rows, key=lambda x: x[c] if x[c] is not None else 1e9),
                max(rows, key=lambda x: x[c] or 0),
            )
            out.append(
                f"{c}: braki {len(rows) - len(vals)}, średnia {statistics.mean(vals):.2f}, mediana {statistics.median(vals)}, "
                f"5% {q[0]:.2f}, 95% {q[-1]:.2f}, min {low[c]} ({low['id']}), max {high[c]} ({high['id']})"
            )
        else:
            out.append(f"{c}: " + ", ".join(f"{v} {vals.count(v)}" for v in sorted(set(vals))))
    return "\n".join(out)


def build(variant: str, rows: list[Row]) -> tuple[str, list[bytes], dict[str, Any] | None, Any]:
    """Polecenie, obrazy, narzędzie i jego obsługa."""
    n, order = len(rows), ordered(rows)
    task = TASK.format(n=n)

    def probe(_: str, args: dict[str, Any]) -> str:
        want = {int(v) for v in list(args.get("r") or [])[:30]}
        return csv([x for x in order if x["r"] in want], "r")

    def page(_: str, args: dict[str, Any]) -> str:
        k = int(args.get("n") or 1)
        return (
            csv(rows[(k - 1) * PAGE : k * PAGE])
            if 1 <= k <= math.ceil(n / PAGE)
            else "Nie ma takiej strony."
        )

    if variant == "tabela":
        return f"{task}\n\n{csv(rows)}\n\n{ANSWER_ID}", [], None, None
    if variant == "strony":
        text = f"Tabela ma {math.ceil(n / PAGE)} stron, czytaj ją narzędziem strona. Przejrzyj wszystkie strony."
        return f"{task}\n\n{text}\n\n{ANSWER_ID}", [], TOOL_PAGE, page
    if variant == "streszczenie":
        return (
            f"{task}\n\nMasz tylko streszczenie zbioru:\n{summary(rows)}\n\n{ANSWER_ID}",
            [],
            None,
            None,
        )
    if variant == "mapa":
        return f"{task}\n\n{KEY}\n{legend(rows)}\n\n{ANSWER_R}", [draw(order)], None, None
    hint = "Najpierw wybierz podejrzane miejsca, potem sprawdź je narzędziem sonda i zgłoś te, które są błędami. Przy powtórzeniu wystarczy jeden numer z pary."
    if variant == "mapa_sonda":
        return (
            f"{task}\n\n{KEY}\n{legend(rows)}\n{hint}\n\n{ANSWER_R}",
            [draw(order)],
            TOOL_PROBE,
            probe,
        )
    found = deviations(rows)
    listed = (
        "\n".join(
            f"r{x['r']}: {', '.join(e for e in found[x['id']] if 'powt' not in e) or 'powtórzony wiersz'}"
            for x in order
            if x["id"] in found
        )
        or "brak odstępstw"
    )
    return (
        f"{task}\n\nLista odstępstw wyliczona przez program:\n{listed}\n{ranges(rows)}\n{hint}\n\n{ANSWER_R}",
        [],
        TOOL_PROBE,
        probe,
    )


def score(ids: set[str], truth: list[tuple[str, set[str]]]) -> dict[str, Any]:
    hits = [k for k, s in truth if s & ids]
    false = ids - set().union(*(s for _, s in truth)) if truth else ids
    return {"hit": len(hits), "of": len(truth), "false": len(false), "kinds": hits}


def measure(model: str, limit: int | None) -> None:
    log = w.Log(f"02-{model}.jsonl")
    jobs = []
    for n, seed, hidden in SETS[:limit]:
        jobs += [(n, seed, hidden, v) for v in VARIANTS if f"{n}-{seed}/{v}" not in log.rows]

    def one(job: tuple[int, int, int, str]) -> None:
        n, seed, hidden, v = job
        rows, truth = dataset(n, seed, hidden)
        prompt, images, tool, handler = build(v, rows)
        system = "Jesteś kontrolerem jakości danych. Odpowiadasz krótko."
        if model == "haiku":
            srv = Server([tool], handler) if tool else None
            try:
                res = w.claude(
                    prompt,
                    system=system,
                    images=images,
                    mcp=srv.config() if srv else None,
                    allowed=[f"mcp__dane__{tool['name']}"] if tool else None,
                )
            finally:
                if srv:
                    srv.close()
        else:
            tools = (
                [
                    {
                        "type": "function",
                        "function": {
                            "name": tool["name"],
                            "description": tool["description"],
                            "parameters": tool["inputSchema"],
                        },
                    }
                ]
                if tool
                else None
            )
            res = w.qwen(prompt, system=system, images=images, tools=tools, handler=handler)
        tail = res["text"][max(0, res["text"].rfind('"bledne"') - 20) :]
        ans = w.find_json(tail)
        raw = ans.get("bledne") if isinstance(ans, dict) else None
        place = {x["r"]: x["id"] for x in ordered(rows)}
        ids = set()
        for a in raw or []:
            s = str(a).strip().upper()
            ids.add(
                s
                if s.startswith("Z")
                else place.get(int(s.lstrip("R") or 0), s)
                if s.lstrip("R").isdigit()
                else s
            )
        log.add(
            f"{n}-{seed}/{v}",
            n=n,
            seed=seed,
            variant=v,
            parsed=raw is not None,
            ids=sorted(ids),
            **score(ids, truth),
            tokens_in=w.total_in(res),
            text=res["text"][-1500:],
            **{
                k: res[k]
                for k in (
                    "input",
                    "cache_write",
                    "cache_read",
                    "output",
                    "thinking",
                    "turns",
                    "seconds",
                    "tools",
                )
            },
        )

    with ThreadPoolExecutor(w.PARALLEL if model == "haiku" else 1) as pool:
        list(pool.map(one, jobs))
    print(len(log.rows), w.budget())


def weighted(r: dict[str, Any]) -> float:
    """Koszt w przeliczeniu na zwykły token wejścia: zapis cache na godzinę 2, odczyt 0.1, wyjście 5."""
    return r["input"] + 2 * r["cache_write"] + 0.1 * r["cache_read"] + 5 * r["output"]


def results() -> None:
    for n in (200, 1000):
        rs = []
        for size, seed, hidden in SETS:
            if size == n:
                rows, truth = dataset(size, seed, hidden)
                rs.append(score(set(deviations(rows)), truth))
        table(f"{n} kod bez AI", rs)
        for model in ("haiku", "qwen"):
            log = w.Log(f"02-{model}.jsonl").rows
            for v in VARIANTS:
                got = [r for r in log.values() if r["n"] == n and r["variant"] == v]
                if got:
                    table(f"{n} {model} {v}", got)


def table(name: str, rs: list[dict[str, Any]]) -> None:
    dirty, clean = [r for r in rs if r["of"]], [r for r in rs if not r["of"]]
    recall = [r["hit"] / r["of"] for r in dirty]
    kinds: dict[str, int] = {}
    for r in dirty:
        for k in r["kinds"]:
            kinds[k] = kinds.get(k, 0) + 1
    line = (
        f"{name:26} zbiorów {len(dirty)}+{len(clean)} | znalezione {sum(r['hit'] for r in dirty)}/{sum(r['of'] for r in dirty)}, "
        f"udział {w.spread(recall)} | fałszywe z anomaliami {[r['false'] for r in dirty]}, bez anomalii {[r['false'] for r in clean]} | {kinds}"
    )
    if "tokens_in" in rs[0]:
        line += (
            f" | wejście {statistics.mean(r['tokens_in'] for r in rs):.0f}, wyjście {statistics.mean(r['output'] for r in rs):.0f}, "
            f"koszt ważony {statistics.mean(weighted(r) for r in rs):.0f} | {statistics.mean(r['seconds'] for r in rs):.1f} s, "
            f"obroty {statistics.mean(r['turns'] for r in rs):.1f}, bez odpowiedzi {sum(not r['parsed'] for r in rs)}"
        )
    print(line)


if __name__ == "__main__":
    action = sys.argv[1]
    if action == "obrazy":
        for n, seed, hidden in (SETS[0], SETS[6]):
            (w.OUT / f"02-mapa-{n}-{seed}.png").write_bytes(
                draw(ordered(dataset(n, seed, hidden)[0]))
            )
    elif action == "pomiar":
        measure(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else None)
    else:
        results()
