# SPDX-License-Identifier: LicenseRef-ABPM
"""Wyrażenia cron (5 pól) bez zależności: obliczanie następnego uruchomienia.

Obsługa: ``*``, liczby, zakresy ``a-b``, listy ``a,b``, kroki ``*/n`` i ``a-b/n``. Dzień tygodnia 0–7 (0 i 7 = niedziela).
Gdy ograniczone są jednocześnie dzień miesiąca i dzień tygodnia, wystarcza spełnienie jednego (jak w klasycznym cronie).
Czas liczony w strefie ``tz`` (np. Europe/Warsaw); wynik w UTC.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

RANGES = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))


class CronError(ValueError):
    pass


def _field(text: str, lo: int, hi: int) -> set[int]:
    out: set[int] = set()
    for part in text.split(","):
        step = 1
        if "/" in part:
            part, raw = part.split("/", 1)
            if not raw.isdigit() or int(raw) < 1:
                raise CronError(f"Zły krok: {raw}")
            step = int(raw)
        if part == "*":
            start, end = lo, hi
        elif "-" in part:
            a, b = part.split("-", 1)
            if not (a.isdigit() and b.isdigit()):
                raise CronError(f"Zły zakres: {part}")
            start, end = int(a), int(b)
        elif part.isdigit():
            start = int(part)
            end = hi if step > 1 else start
        else:
            raise CronError(f"Zła wartość: {part}")
        if start < lo or end > hi or start > end:
            raise CronError(f"Wartość poza zakresem {lo}–{hi}: {part}")
        out.update(range(start, end + 1, step))
    return out


def parse(expr: str) -> tuple[set[int], set[int], set[int], set[int], set[int], bool, bool]:
    parts = expr.split()
    if len(parts) != 5:
        raise CronError(
            "Harmonogram ma mieć pięć pól: minuta godzina dzień miesiąc dzień-tygodnia."
        )
    sets = [_field(p, lo, hi) for p, (lo, hi) in zip(parts, RANGES, strict=True)]
    dow = {d % 7 for d in sets[4]}
    return sets[0], sets[1], sets[2], sets[3], dow, parts[2] != "*", parts[4] != "*"


def next_run(expr: str, after: datetime, tz: str = "UTC") -> datetime:
    """Najbliższy moment ściśle po ``after`` (UTC) zgodny z wyrażeniem; w strefie ``tz``."""
    minutes, hours, doms, months, dows, dom_limited, dow_limited = parse(expr)
    zone = ZoneInfo(tz)
    local = after.astimezone(zone).replace(second=0, microsecond=0) + timedelta(minutes=1)
    day = local.date()
    first = True
    for _ in range(366 * 5):
        weekday = (day.weekday() + 1) % 7  # cron: niedziela = 0
        dom_ok, dow_ok = day.day in doms, weekday in dows
        day_ok = (dom_ok or dow_ok) if (dom_limited and dow_limited) else (dom_ok and dow_ok)
        if day.month in months and day_ok:
            for h in sorted(hours):
                for m in sorted(minutes):
                    cand = datetime(day.year, day.month, day.day, h, m, tzinfo=zone)
                    if first and cand < local:
                        continue
                    return cand.astimezone(UTC)
        day += timedelta(days=1)
        first = False
    raise CronError("Harmonogram nigdy się nie wykona.")
