# SPDX-License-Identifier: LicenseRef-ABPM
"""Etykiety pochodzenia danych w przebiegu procesu (``ProcessRun.state["taint"]``). Sama obserwacja.

Stan to ``{klucz: etykieta}``. Klucz to id kroku (jego wynik i dane, opcjonalnie ``fields`` z etykietą każdego pola) albo:
``_input`` (tekst wejścia, który czytają agenci), ``_params`` (parametry i dane zdarzenia, źródła ``input:``) i ``_error``
(komunikat obsłużonego błędu). Etykieta kroku w jednym przebiegu tylko się pogarsza, więc pętla, poprawka i wznowienie
nie gubią obcego pochodzenia. Funkcje nie sięgają do bazy.

Etykiety nie obejmują przepływu sterowania: gałąź wybrana na podstawie obcej wartości nie dostaje etykiety.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from typing import Any

from app.core.taint import CLEAN, OWN_DATA, Mark, foreign, join
from modules.processes import ASK_PREFIX, Step

log = logging.getLogger(__name__)

KEY = "taint"
INPUT, PARAMS, ERROR = "_input", "_params", "_error"
#: źródła startu spoza firmy, gdy wołający nie podał dokładniejszego pochodzenia (``source["origin"]``)
_FOREIGN_STARTS = frozenset({"event", "web_form", "app"})
#: poprawka człowieka czyści etykietę tylko w krótkiej wartości. W długim tekście mogła zmienić jedno słowo
MAX_RETYPED = 200
_SLOT = re.compile(r"\{([^{}]+)\}")

Fields = dict[str, Mark]


def of_source(source: dict[str, Any] | None) -> Mark:
    """Etykieta danych startowych według źródła startu."""
    given = source or {}
    if (origin := Mark.from_dict(given.get("origin"))) is not None:
        return origin
    kind = str(given.get("kind") or "manual")
    if kind in _FOREIGN_STARTS:
        return foreign(kind, str(given.get("label") or ""))
    return OWN_DATA if kind == "record_trigger" else CLEAN


def begin(source: dict[str, Any] | None, extra: Mark | None = None) -> dict[str, Any]:
    """Stan etykiet nowego przebiegu. ``extra``: rekordy i pliki, których treść trafia do tekstu wejścia."""
    params = of_source(source)
    return {PARAMS: params.to_dict(), INPUT: join(params, extra).to_dict()}


def of_input(state: dict[str, Any]) -> Mark:
    """Pochodzenie danych, z którymi przebieg wystartował (do ponowienia)."""
    return join(_get(state, PARAMS), _get(state, INPUT))


def widen_input(state: dict[str, Any], extra: Mark) -> dict[str, Any]:
    """Kopia stanu z pochodzeniem dopisanym do tekstu wejścia (dołączone rekordy, pliki, dane procesu nadrzędnego)."""
    return {**state, KEY: {**_all(state), INPUT: join(_get(state, INPUT), extra).to_dict()}}


def of_files(items: list[dict[str, Any]]) -> Mark:
    """Plik dołączony do przebiegu: XBPM nie wie, kto go napisał, więc treść jest obca."""
    return join(*(foreign("file", str(x.get("name") or "")) for x in items))


def _all(st: dict[str, Any]) -> dict[str, Any]:
    found = st.get(KEY)
    return found if isinstance(found, dict) else {}


def _get(st: dict[str, Any], key: str) -> Mark:
    """Zapisana etykieta. Krok bez etykiety (przebieg sprzed tej funkcji) dziedziczy ją po wejściu."""
    if (mark := Mark.from_dict(_all(st).get(key))) is not None:
        return mark
    return of_source(st.get("source")) if key in (INPUT, PARAMS) else _get(st, INPUT)


def _field(st: dict[str, Any], step_id: str, key: str) -> Mark:
    raw = _all(st).get(step_id)
    fields = raw.get("fields") if isinstance(raw, dict) else None
    found = Mark.from_dict(fields.get(key)) if isinstance(fields, dict) else None
    return found if found is not None else _get(st, step_id)


def context(st: dict[str, Any]) -> Mark:
    """Wszystko, co dostaje agent kroku: wejście i wyniki kroków. Zatwierdzenie człowieka tu nie przechodzi, bo agent
    może z zatwierdzonego tekstu zrobić coś, czego człowiek nie widział."""
    steps = [_get(st, str(r["step"])) for r in st.get("results") or []]
    return join(_get(st, INPUT), *steps).unconfirmed()


def of_expr(expr: str, st: dict[str, Any], row: Mark | None = None) -> Mark:
    """Etykieta źródła wartości kroku (te same przedrostki co ``Engine._resolve``)."""
    if expr.startswith(ASK_PREFIX):  # wartość buduje AI z danych przebiegu
        return context(st)
    kind, _, rest = expr.partition(":")
    if kind == "input":
        # poprawka po błędzie pochodzi od człowieka
        return CLEAN if rest in (st.get("fixes") or {}) else _get(st, PARAMS)
    if kind == "tpl":
        return join(*(of_expr(x, st, row) for x in _SLOT.findall(rest)))
    if kind == "system":
        return _get(st, ERROR) if rest == "error_message" and _all(st).get(ERROR) else CLEAN
    if kind == "row":
        return row or CLEAN
    if kind == "step":
        return _get(st, rest.partition(".")[0])
    if kind in ("data", "tool"):
        # akceptacja wyniku pokazuje tekst, a nie blok danych ani odpowiedzi narzędzi, więc ich nie zatwierdza
        return _get(st, rest.partition(".")[0]).unconfirmed()
    if kind == "field":
        step_id, _, key = rest.partition(".")
        return _field(st, step_id, key)
    return CLEAN  # stała z definicji procesu


def form_fields(step: Step, st: dict[str, Any]) -> Fields:
    """Pochodzenie wartości, którymi silnik wypełnia formularz kroku (``Engine._populate``)."""
    out: Fields = {}
    for f in step.form.all_fields():
        if f.source == "system":
            mark = of_expr(f"system:{f.part}", st)
        elif f.source == "const":
            mark = CLEAN
        elif f.ai:
            mark = context(st)
        elif f.source == "input":
            mark = _get(st, PARAMS)
        elif f.source == "step":
            mark = _field(st, f.step, f.field) if f.part == "field" else _get(st, f.step)
        else:
            mark = CLEAN
        out[f.key] = mark
    return out


def _retyped(value: Any, before: Any) -> bool:
    """Czy człowiek wpisał wartość sam: inna niż podpowiedź i na tyle krótka, że nie jest poprawką w obcym tekście."""
    if before in (None, "", [], {}):
        return True
    if isinstance(value, list | dict) or isinstance(before, list | dict):
        return False
    text = str(value).strip()
    return text != str(before).strip() and len(text) <= MAX_RETYPED and "\n" not in text


def answered(
    step: Step, st: dict[str, Any], values: dict[str, Any], prefill: dict[str, Any] | None
) -> Fields:
    """Pola formularza po odpowiedzi człowieka. Wpisane przez niego są zaufane, przyjęte z podpowiedzi zachowują
    pochodzenie z adnotacją, że człowiek je widział."""
    offered = form_fields(step, st)
    known = prefill or {}
    return {
        k: CLEAN if _retyped(v, known.get(k)) else offered.get(k, CLEAN).seen_by_human()
        for k, v in values.items()
    }


def saved_fields(step: Step, st: dict[str, Any]) -> Fields:
    """Pola rekordu z kroku zapisu do obiektu."""
    row = of_expr(step.record_rows, st) if step.record_rows else None
    return {key: of_expr(expr, st, row) for key, expr in step.record_map.items()}


def call_args(step: Step, st: dict[str, Any]) -> Fields:
    """Argumenty kroku „Wywołaj usługę” (klucze jak w ``call_params``, np. ``body.to``)."""
    return {key: of_expr(expr, st) for key, expr in step.call_params.items() if expr.strip()}


def subprocess_params(step: Step, st: dict[str, Any]) -> Mark:
    """Parametry podprocesu: źródła z ``param_map``, dane zdarzenia rodzica, a przy budowaniu przez AI cały kontekst."""
    marks = [of_expr(expr, st) for expr in step.param_map.values() if expr.strip()]
    if step.param_prompt.strip():
        marks.append(context(st))
    if st.get("event") is not None:
        marks.append(_get(st, PARAMS))
    return join(*marks)


def outcome(state: dict[str, Any] | None) -> Mark:
    """Etykieta wyniku zakończonego podprocesu, czyli jego ostatniego kroku z wynikiem."""
    st = state or {}
    last = next((r for r in reversed(st.get("results") or []) if r["step"] != ERROR), None)
    return _get(st, str(last["step"])) if last else CLEAN


def _derived(step: Step, st: dict[str, Any]) -> tuple[Mark, Fields]:
    """Etykieta kroku, który wynika wprost z definicji i wcześniejszych danych."""
    if step.kind == "script":
        return join(*(of_expr(e, st) for e in step.script_inputs.values())), {}
    if step.kind == "object_save":
        fields = saved_fields(step, st)
        return join(*fields.values()), fields
    if step.kind == "publish":
        fields = form_fields(step, st)
        return join(*fields.values()), fields
    if step.kind == "loop":
        source = step.loop_items if step.loop_mode == "list" else step.loop_count_from
        return of_expr(source, st) if source else CLEAN, {}
    if step.kind == "loop_end":
        checked = [step.loop_check.source, step.loop_check.value_from] if step.loop_check else []
        return join(_get(st, step.loop_of), *(of_expr(e, st) for e in checked if e)), {}
    return context(st), {}


def _guarded(what: str, step: Step, fn: Callable[[], None]) -> None:
    """Etykiety to obserwacja: ich błąd zostaje w logu i nigdy nie zatrzymuje przebiegu."""
    try:
        fn()
    except Exception:
        log.warning("Etykieta pochodzenia (%s) kroku %s pominięta", what, step.id, exc_info=True)


def _store(st: dict[str, Any], key: str, mark: Mark, fields: Fields | None = None) -> None:
    marks = st.setdefault(KEY, {})
    before = marks.get(key)
    entry = join(Mark.from_dict(before), mark).to_dict()
    if fields:
        old = (before.get("fields") if isinstance(before, dict) else None) or {}
        entry["fields"] = {
            **old,
            **{k: join(Mark.from_dict(old.get(k)), m).to_dict() for k, m in fields.items()},
        }
    marks[key] = entry


def note(
    st: dict[str, Any], step: Step, mark: Mark | None = None, fields: Fields | None = None
) -> None:
    """Zapisuje etykietę wyniku kroku. Bez ``mark`` liczy ją z definicji kroku i ze stanu przebiegu."""

    def write() -> None:
        if mark is not None or fields is not None:
            _store(st, step.id, join(mark, *(fields or {}).values()), fields)
        else:
            _store(st, step.id, *_derived(step, st))
        if step.kind == "loop_end":  # dane pętli mają wyniki sprawdzeń z wnętrza pętli
            _store(st, step.loop_of, _get(st, step.id))

    _guarded("wynik", step, write)


def note_error(st: dict[str, Any], step: Step) -> None:
    """Komunikat obsłużonego błędu może cytować dane, na których krok pracował."""
    _guarded("błąd", step, lambda: _store(st, ERROR, context(st)))


def confirm(st: dict[str, Any], step: Step) -> None:
    """Człowiek zaakceptował wynik kroku: etykieta zostaje, przybywa adnotacja."""

    def write() -> None:
        entry = _all(st).get(step.id)
        if isinstance(entry, dict) and (mark := Mark.from_dict(entry)) is not None:
            entry.pop("confirmed", None)
            entry.update(mark.seen_by_human().to_dict())

    _guarded("akceptacja", step, write)


def summary(st: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Etykiety przebiegu do podglądu: wejście i kroki, bez etykiet pojedynczych pól."""
    found = {k: Mark.from_dict(v) for k, v in _all(st).items()}
    return {k: m.to_dict() for k, m in found.items() if m is not None}
