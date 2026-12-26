# SPDX-License-Identifier: LicenseRef-ABPM
"""Liczby, daty i identyfikatory wyjęte z tekstu, razem z pozycją i wszystkimi sensownymi odczytami.

Ten sam kod czyta wynik agenta i źródła (odpowiedzi narzędzi), więc oba zapisy sprowadzają się do tych samych
wartości: ``1 240,50 zł`` i ``1240.5`` to jedna liczba, ``24.12.2026`` i ``2026-12-24T10:00:00Z`` to jeden dzień.
Każdy przebieg wzorca zastępuje znalezisko znakami ``\\0``, dzięki czemu pozycje w tekście się nie przesuwają.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo

AtomKind = Literal["number", "date", "id"]
#: liczebniki do tej wartości, bez waluty i jednostki, są zbyt pospolite, żeby trafienie albo brak coś znaczyły
SMALL_MAX = 12
#: dłuższy ciąg cyfr to nie liczba, tylko śmieci (ogranicza koszt liczenia)
MAX_NUMBER_CHARS = 40
_WARSAW = ZoneInfo("Europe/Warsaw")

_GAP = " \u00a0\u202f\u2009'"
_BLOCK = re.compile(r"```abpm-[a-z]+[ \t]*\r?\n.*?(?:```|\Z)", re.DOTALL)
_LINK = re.compile(
    r"https?://[^\s<>)\]\"']+|(?<![\w.+-])[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,8}"
)
_LIST = re.compile(r"^[ \t>]*(?:#{1,6}[ \t]+)?(?:\*\*)?\d{1,3}[.)](?=[ \t])", re.MULTILINE)
_ACCOUNT = re.compile(
    r"(?<!\w)(?:[A-Z]{2}\d{2}(?: \d{4}){3,7}(?: \d{1,4})?|\d{2}(?: \d{4}){6})(?!\w)"
)
_YMD = re.compile(
    r"(?<![\w/])(\d{4})([-/.])(\d{1,2})\2(\d{1,2})"
    r"(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.\d{1,9})?)?\s?(Z|[+-]\d{2}:?\d{2})?)?(?![\w/])"
)
_DMY = re.compile(r"(?<![\w/])(?<!\d\.)(\d{1,2})([./-])(\d{1,2})\2(\d{4})(?:\s?r\b)?(?![\w/])")
_MONTHS = (
    r"stycz(?:eń|nia|niu)|january",
    r"lut(?:y|ego|ym)|february",
    r"mar(?:zec|ca|cu)|march",
    r"kwie(?:cień|tnia|tniu)|april",
    r"maj(?:a|u)?|may",
    r"czerw(?:iec|ca|cu)|june",
    r"lip(?:iec|ca|cu)|july",
    r"sierp(?:ień|nia|niu)|august",
    r"wrze(?:sień|śnia|śniu)|september",
    r"październik(?:a|u)?|october",
    r"listopad(?:a|zie)?|november",
    r"grud(?:zień|nia|niu)|december",
)
_MONTH = "|".join(f"(?P<m{i}>{names})" for i, names in enumerate(_MONTHS, start=1))
_WORDY = re.compile(
    rf"(?<![\w.,/-])(?:(?P<day>\d{{1,2}})\.?[ \u00a0]+)?(?:{_MONTH})"
    r"(?:[ \u00a0]+(?P<day2>\d{1,2})(?:st|nd|rd|th)?,)?(?:[ \u00a0]+(?P<year>\d{4}))?(?!\w)",
    re.IGNORECASE,
)
_TIME = re.compile(r"(?<![\w:])\d{1,2}:\d{2}(?::\d{2})?(?!\w|:\d)")
_TOKEN = re.compile(r"(?<![^\W_])[^\W_]+(?:[-/_#][^\W_]+)*")
_NUMBER = re.compile(
    rf"(?<!\w)(?<!\d[.,])(?:"
    rf"\d{{1,3}}(?:[{_GAP}]\d{{3}})+(?:[.,]\d+)?"
    r"|\d{1,3}(?:\.\d{3})+,\d+|\d{1,3}(?:,\d{3})+\.\d+"
    r"|\d{1,3}(?:\.\d{3}){2,}|\d{1,3}(?:,\d{3}){2,}"
    r"|\d+[.,]\d+|\d+)(?!\d)(?![.,]\d)"
)
_PERCENT = re.compile(r"[ \u00a0]?(?:%|procent\w*|proc\.)", re.IGNORECASE)
_SCALES = (
    (re.compile(r"[ \u00a0]?(?:tys\.?|tysi[ąęc]\w*)(?!\w)", re.IGNORECASE), Decimal(1000)),
    (re.compile(r"[ \u00a0]?(?:mln|milion\w*)(?!\w)", re.IGNORECASE), Decimal(10**6)),
    (re.compile(r"[ \u00a0]?(?:mld|miliard\w*)(?!\w)", re.IGNORECASE), Decimal(10**9)),
)
_CURRENCY = r"zł|złot\w+|PLN|EUR|USD|GBP|CHF|CZK|€|\$|£"
_MONEY_AFTER = re.compile(rf"[ \u00a0]?(?:{_CURRENCY})(?!\w)", re.IGNORECASE)
_MONEY_BEFORE = re.compile(rf"(?:{_CURRENCY})[ \u00a0]?$", re.IGNORECASE)
_MONEY_GLUED = re.compile(r"(PLN|EUR|USD|GBP|CHF|CZK)(\d+)")
_WITH_UNIT = re.compile(r"(\d+)(-?)([^\W\d_]+)")
_UNITS = frozenset(
    {"MB", "GB", "TB", "KB", "kWh", "MWh", "kW", "MW", "GHz", "MHz", "Hz", "V", "A", "W"}
)


@dataclass(frozen=True)
class Reading:
    """Jeden odczyt liczby: wartość bezwzględna i najmniejsza jednostka zapisu (``1,2 tys.`` ma 100)."""

    value: Decimal
    quantum: Decimal


@dataclass(frozen=True)
class Atom:
    kind: AtomKind
    text: str
    start: int
    end: int
    readings: tuple[Reading, ...] = ()
    #: dzień ``2026-12-24``, dzień bez roku ``12-24`` albo miesiąc ``2026-12``
    dates: tuple[str, ...] = ()
    #: identyfikator bez wielkości liter i separatorów (``FV/12/2026`` → ``fv122026``)
    compact: str = ""
    small: bool = False


def compact(text: str) -> str:
    return "".join(ch for ch in text.casefold() if ch.isalnum())


def _day(year: int, month: int, day: int) -> str | None:
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def number_readings(token: str) -> tuple[Reading, ...]:
    """Odczyty zapisu liczby. ``1.240`` bywa tysiącem dwustu czterdziestoma albo ułamkiem, więc daje oba."""
    grouped = any(ch in token for ch in _GAP)
    raw = "".join(ch for ch in token if ch not in _GAP)
    seps = [ch for ch in raw if ch in ".,"]
    if not seps:
        return (Reading(Decimal(raw), Decimal(1)),)
    whole = "".join(ch for ch in raw if ch.isdigit())
    if len(seps) > 1 and len(set(seps)) == 1:
        return (Reading(Decimal(whole), Decimal(1)),)
    head, tail = raw[: raw.rfind(seps[-1])], raw[raw.rfind(seps[-1]) + 1 :]
    head = "".join(ch for ch in head if ch.isdigit())
    fraction = Reading(Decimal(f"{head}.{tail}"), Decimal(1).scaleb(-len(tail)))
    if len(seps) == 1 and not grouped and len(tail) == 3 and len(head) <= 3 and head != "0":
        return (fraction, Reading(Decimal(whole), Decimal(1)))
    return (fraction,)


def _nul(m: re.Match[str]) -> str:
    return "\0" * (m.end() - m.start())


class _Extractor:
    def __init__(self) -> None:
        self.atoms: list[Atom] = []

    def _add(self, kind: AtomKind, m: re.Match[str], **fields: object) -> str:
        self.atoms.append(Atom(kind, m.group(), m.start(), m.end(), **fields))  # type: ignore[arg-type]
        return _nul(m)

    def account(self, m: re.Match[str]) -> str:
        return self._add("id", m, compact=compact(m.group()))

    def ymd(self, m: re.Match[str]) -> str:
        year, month, day = int(m[1]), int(m[3]), int(m[4])
        found = _day(year, month, day)
        if found is None:
            return m.group()
        dates = [found]
        if m[5] and m[8]:  # chwila z przesunięciem: w Polsce może to być już następny dzień
            shift = m[8].replace(":", "")
            offset = timedelta(0)
            if shift != "Z":
                offset = timedelta(hours=int(shift[1:3]), minutes=int(shift[3:5]))
                offset = -offset if shift[0] == "-" else offset
            try:
                zone = timezone(offset) if offset else UTC
                moment = datetime(year, month, day, int(m[5]), int(m[6]), tzinfo=zone)
                local = moment.astimezone(_WARSAW).date().isoformat()
            except (ValueError, OverflowError):
                local = found
            if local != found:
                dates.append(local)
        return self._add("date", m, dates=tuple(dates))

    def dmy(self, m: re.Match[str]) -> str:
        first, second, year = int(m[1]), int(m[3]), int(m[4])
        options = [_day(year, second, first)]
        if m[2] == "/":
            options.append(_day(year, first, second))  # zapis amerykański
        dates = tuple(dict.fromkeys(d for d in options if d))
        return self._add("date", m, dates=dates) if dates else m.group()

    def wordy(self, m: re.Match[str]) -> str:
        month = next(i for i in range(1, 13) if m[f"m{i}"])
        day, year = m["day"] or m["day2"], m["year"]
        if day and year:
            found = _day(int(year), month, int(day))
        elif day:
            found = f"{month:02d}-{int(day):02d}" if _day(2024, month, int(day)) else None
        elif year:
            found = f"{int(year):04d}-{month:02d}"
        else:
            found = None
        return self._add("date", m, dates=(found,)) if found else m.group()

    def token(self, m: re.Match[str]) -> str:
        """Identyfikator albo tekst zostawiony następnemu przebiegowi (liczby)."""
        t = m.group()
        digits = sum(ch.isdigit() for ch in t)
        if digits == 0:
            return t
        letters = any(ch.isalpha() for ch in t)
        separated = any(ch in "-/_#" for ch in t)
        if not letters and not separated:
            before = m.string[max(0, m.start() - 2) : m.start()]
            part = len(before) == 2 and before[0].isdigit() and before[1] in ".," + _GAP
            if t[0] == "0" and len(t) >= 3 and not part:
                return self._add("id", m, compact=t)
            return t
        glued = _MONEY_GLUED.fullmatch(t)
        if glued:
            return " " * len(glued[1]) + glued[2]
        unit = _WITH_UNIT.fullmatch(t)
        if unit and (unit[3].islower() or unit[3] in _UNITS) and (unit[2] or len(unit[3]) <= 4):
            return unit[1] + "\0" * (len(t) - len(unit[1]))
        if not letters:
            parts = re.split(r"[-/_#]", t)
            plain = len(parts) == 2 and all(p == "0" or p[0] != "0" for p in parts)
            if plain and "-" in t and len(t) <= 13 and int(parts[0]) < int(parts[1]):
                return t.replace("-", "\0")  # zakres 10-20
            if plain and "/" in t and (digits < 4 or parts[1] in ("10", "100")):
                return t.replace("/", "\0")  # ułamek albo ocena 85/100
            if "/" in t and len(parts) == 2 and len(parts[1]) == 4 and 1 <= int(parts[0]) <= 12:
                period = f"{parts[1]}-{int(parts[0]):02d}"
                return self._add("id", m, compact=compact(t), dates=(period,))
            if re.fullmatch(r"\d{4}[-/](?:0[1-9]|1[0-2])", t):
                return self._add("id", m, compact=compact(t), dates=(f"{t[:4]}-{t[5:]}",))
            return self._add("id", m, compact=compact(t))
        if digits >= 3 or (digits == 2 and separated):
            return self._add("id", m, compact=compact(t))
        return _nul(m)  # A4, B2B, Q3: nazwa, nie dana

    def number(self, m: re.Match[str]) -> str:
        t = m.group()
        if len(t) > MAX_NUMBER_CHARS:
            return _nul(m)
        readings = number_readings(t)
        text, end = m.string, m.end()
        plain = True
        if _PERCENT.match(text, end):
            cent = Decimal("0.01")
            readings += tuple(Reading(r.value * cent, r.quantum * cent) for r in readings)
            plain = False
        for pattern, scale in _SCALES:
            if pattern.match(text, end):
                readings = tuple(Reading(r.value * scale, r.quantum * scale) for r in readings)
                plain = False
        money = _MONEY_AFTER.match(text, end) or _MONEY_BEFORE.search(
            text[max(0, m.start() - 8) : m.start()]
        )
        small = plain and not money and t.isdigit() and int(t) <= SMALL_MAX
        dates: tuple[str, ...] = ()
        day_month = re.fullmatch(r"(\d{1,2})\.(\d{2})", t)
        if day_month and _day(2024, int(day_month[2]), int(day_month[1])):
            dates = (f"{day_month[2]}-{int(day_month[1]):02d}",)  # „do 24.12”
        return self._add("number", m, readings=readings, small=small, dates=dates)


def extract(text: str) -> list[Atom]:
    """Atomy tekstu w kolejności występowania. Bloki ``abpm-*``, adresy, godziny i numery list są pomijane."""
    ex = _Extractor()
    for skipped in (_BLOCK, _LINK, _LIST):
        text = skipped.sub(_nul, text)
    text = _ACCOUNT.sub(ex.account, text)
    text = _YMD.sub(ex.ymd, text)
    text = _DMY.sub(ex.dmy, text)
    text = _WORDY.sub(ex.wordy, text)
    text = _TIME.sub(_nul, text)
    text = _TOKEN.sub(ex.token, text)
    _NUMBER.sub(ex.number, text)
    return sorted(ex.atoms, key=lambda a: a.start)
