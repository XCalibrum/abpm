# SPDX-License-Identifier: LicenseRef-ABPM
"""Reguły strony publicznej: co z komponentu wolno pokazać gościowi i które wartości od gościa są wiarygodne.

Zasada: gość widzi i robi tylko to, co świadomie udostępniono. Puste listy pól nie znaczą „wszystkie”, pola poufne nie
wychodzą wcale, a identyfikator od gościa działa tylko wtedy, gdy strona sama ten rekord pokazuje.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import filter_expr, listing
from app.core.errors import DomainError, NotFound
from app.core.filter_expr import Condition, FilterGroup
from modules import objects
from modules.pages import data
from modules.pages.spec import (
    END_PARAM,
    GUEST_PARAMS,
    PARAM_PREFIX,
    RECORD_PARAM,
    SITE_TYPES,
    SLOT_PARAMS,
    START_PARAM,
    Component,
)

#: bez danych z obiektów: tekst autora strony, więc nie wymaga osobnej zgody
STATIC = frozenset({"markdown", "image", "clock", "section", "button"}) | SITE_TYPES
#: układ bez treści z danych: pokazywany bez zgody. Wszystko inne gość widzi dopiero po zatwierdzeniu
FREE = frozenset({"section", "clock"})
#: komponenty, których kliknięcie w rekord przekazuje jego identyfikator dalej
LISTING = frozenset({"table", "gallery", "kanban", "timeline", "record"})
_MAX_DEPTH = 6
_MOMENT = re.compile(r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2})?$")
#: ustawienia wyglądu: ich zmiana nie zmienia tego, co gość widzi z danych, więc nie wymaga ponownej zgody
_COSMETIC = (
    "title size column layout_columns text greeting success_text submit_label palette legend show_values grid x_title "
    "y_title target target_label number_format prefix suffix chart stack css style_inherit clock_style timezone "
    "hour12 seconds show_date height crop width image_id scale orientation show_now autoplay calendar_view "
    "eyebrow accent note points background spacing align content_width hide_title"
).split()

BLOCKED_CHAT = (
    "Czat z agentem nie działa na stronie publicznej: anonimowa osoba sterowałaby agentem, jego narzędziami i "
    "kosztami."
)
BLOCKED_ADDON = "Element dodatku nie jest wybrany. Wskaż go w edytorze strony."
BLOCKED_PROCESS = (
    "Przycisk uruchamiający proces nie działa na stronie publicznej. Do uruchamiania procesu przez gości służy "
    "formularz publiczny w Wyzwalaczach."
)


@dataclass
class Exposure:
    """Co gość dostanie z jednego komponentu. ``component`` = przycięta kopia albo ``None``, gdy zablokowany."""

    component: Component | None = None
    blocked: str = ""
    #: etykiety pól, które gość zobaczy (formularz: które może wypełnić)
    sees: list[str] = field(default_factory=list)
    #: działania wymagające osobnego włączenia: create, edit, move, detail
    actions: list[str] = field(default_factory=list)
    #: etykiety pól ze strony, których gość nie dostanie
    dropped: list[str] = field(default_factory=list)
    object_name: str = ""
    #: pola „Odwołanie” pokazywane przez element i pole nazywające rekord obiektu docelowego
    refs: dict[str, str] = field(default_factory=dict)

    @property
    def fingerprint(self) -> str:
        return "" if self.component is None else fingerprint(self.component, self.refs)


def fingerprint(c: Component, refs: dict[str, str] | None = None) -> str:
    """Skrót tego, co ze strony wynika dla danych. Zgoda dotyczy dokładnie tej postaci komponentu, a przy odwołaniach
    także tego, którym polem obiektu docelowego nazywa się jego rekordy (po przestawieniu pól byłoby inne)."""
    raw = {k: v for k, v in c.model_dump().items() if k not in _COSMETIC}
    raw["sections"] = [f["key"] for sec in raw.get("sections") or [] for f in sec["fields"]]
    #: w pozycjach klocków liczy się tylko to, dokąd prowadzą i jakie zdjęcie pokazują (teksty jak gdzie indziej)
    raw["items"] = [[i["link"], i["image_id"]] for i in raw.get("items") or []]
    if refs:
        raw["refs"] = refs
    return hashlib.sha256(json.dumps(raw, sort_keys=True, default=str).encode()).hexdigest()[:24]


class _Object:
    def __init__(self, obj: Any, targets: dict[str, Any]) -> None:
        self.obj = obj
        self.fields: dict[str, dict[str, Any]] = {
            f["key"]: f for f in obj.fields if not f.get("hidden")
        }
        self.targets = targets

    def label(self, key: str) -> str:
        return str(self.fields.get(key, {}).get("label") or key)

    def readable(self, key: str) -> bool:
        """Pole, którego wartość wolno pokazać gościowi: nie poufne, nie plik, a przy odwołaniu także nazwa
        wskazanego rekordu nie może być poufna."""
        f = self.fields.get(key)
        if f is None or f.get("confidential") or f["type"] == "file":
            return False
        if f["type"] != "reference":
            return True
        target = self.targets.get(f.get("ref_object") or "")
        if target is None:
            return False
        name = objects.records.title_key(target)
        return name is None or name not in objects.records.confidential_keys(target)


async def _load(s: AsyncSession, object_id: str | None) -> _Object | None:
    try:
        obj = await objects.get_live(s, object_id or "")
    except (NotFound, DomainError):
        return None
    targets: dict[str, Any] = {}
    for f in obj.fields:
        ref = f.get("ref_object") if f.get("type") == "reference" else None
        if ref and ref not in targets:
            try:
                targets[ref] = await objects.get_live(s, ref)
            except (NotFound, DomainError):
                targets[ref] = None
    return _Object(obj, targets)


def _param_conditions(tree: FilterGroup) -> list[tuple[Condition, bool]]:
    """Warunki z ``param:`` i informacja, czy stoją w grupie LUB (wtedy gość mógłby poszerzyć wynik)."""
    out: list[tuple[Condition, bool]] = []

    def walk(group: FilterGroup, alternative: bool) -> None:
        alternative = alternative or (group.op != "and" and len(group.items) > 1)
        for item in group.items:
            if isinstance(item, FilterGroup):
                walk(item, alternative)
            elif isinstance(item.value, str) and item.value.startswith(PARAM_PREFIX):
                out.append((item, alternative))

    walk(tree, False)
    return out


def _param_name(c: Condition) -> str:
    return str(c.value)[len(PARAM_PREFIX) :]


def _filter_problem(c: Component, o: _Object, filter_params: set[str]) -> str:
    for cond, alternative in _param_conditions(c.filters):
        name = _param_name(cond)
        if name not in (RECORD_PARAM, *GUEST_PARAMS) and name not in filter_params:
            return f"Filtr korzysta z parametru „{name}”, którego gość nie może podać."
        if cond.op != "eq" or alternative:
            return "Na stronie publicznej filtr z parametrem musi być warunkiem „równe”, poza grupą LUB."
        f = o.fields.get(cond.field)
        if f is None or f.get("confidential"):
            return "Filtr z parametrem nie może dotyczyć pola poufnego ani usuniętego."
    return ""


async def filter_params(s: AsyncSession, components: list[Component]) -> set[str]:
    """Parametry filtrów strony, które same da się udostępnić."""
    out = set()
    for c in components:
        if c.type == "filter" and (await expose(s, components, c)).component is not None:
            out.add(c.param)
    return out


async def expose(s: AsyncSession, components: list[Component], c: Component) -> Exposure:
    """Przycięta postać komponentu dla gościa albo powód, dla którego go nie dostanie."""
    if c.type == "chat":
        return Exposure(blocked=BLOCKED_CHAT)
    if c.type == "button" and c.action == "process":
        return Exposure(blocked=BLOCKED_PROCESS)
    if c.type == "style":
        return Exposure()
    if c.type in STATIC:
        return Exposure(component=c)
    if c.type == "addon":  # co wolno gościowi w samym elemencie, pilnuje dodatek
        return Exposure(component=c) if c.item_id else Exposure(blocked=BLOCKED_ADDON)
    o = await _load(s, c.object_id)
    if o is None:
        return Exposure(blocked="Obiekt tego elementu nie istnieje.")
    name = str(o.obj.name)
    params = set() if c.type == "filter" else await filter_params(s, components)
    if problem := _filter_problem(c, o, params):
        return Exposure(blocked=problem, object_name=name)
    e = _BUILDERS[c.type](c, o, params)
    e.object_name = name
    if e.component is not None:
        e.refs = _ref_titles(e.component, o)
    return e


def _ref_titles(c: Component, o: _Object) -> dict[str, str]:
    used = {c.title_field, c.group_by, c.color_field, *c.columns, *c.detail_columns}
    used |= {b.key for b in c.box} | {p.field for p in c.prefill}
    used |= {f.key for sec in c.sections for f in sec.fields}
    out = {}
    for key in used & set(o.fields):
        f = o.fields[key]
        target = o.targets.get(f.get("ref_object") or "") if f["type"] == "reference" else None
        if target is not None:
            out[key] = objects.records.title_key(target) or ""
    return out


def _split(o: _Object, keys: list[str]) -> tuple[list[str], list[str]]:
    keys = list(dict.fromkeys(k for k in keys if k))
    return [k for k in keys if o.readable(k)], [o.label(k) for k in keys if not o.readable(k)]


def _labels(o: _Object, keys: list[str]) -> list[str]:
    return [o.label(k) for k in dict.fromkeys(keys)]


NO_FIELDS = "Element nie ma wybranych pól. Wybierz w edytorze pola, które gość ma widzieć."


def _done(
    c: Component,
    o: _Object,
    update: dict[str, Any],
    sees: list[str],
    dropped: list[str],
    actions: list[str] | None = None,
) -> Exposure:
    return Exposure(
        component=c.model_copy(update=update),
        sees=_labels(o, sees),
        dropped=dropped,
        actions=actions or [],
    )


def _table(c: Component, o: _Object, _: set[str]) -> Exposure:
    keys, dropped = _split(o, c.columns)
    if not keys:
        return Exposure(blocked=NO_FIELDS, dropped=dropped)
    sort = c.sort if c.sort in [*keys, "created_at", "updated_at"] else ""
    return _done(c, o, {"columns": keys, "sort": sort}, keys, dropped)


def _measure(c: Component, o: _Object, _: set[str]) -> Exposure:
    needed = [c.field if c.metric != "count" else ""]
    if c.type == "chart":
        needed += [c.group_by, c.series_by]
    keys, dropped = _split(o, needed)
    if dropped:
        return Exposure(blocked="Element liczy z pola, którego gość nie może zobaczyć.")
    update: dict[str, Any] = {"field": c.field if c.metric != "count" else ""}
    return _done(c, o, update, keys, [])


def _filter(c: Component, o: _Object, _: set[str]) -> Exposure:
    if _param_conditions(c.filters):
        return Exposure(blocked="Filtr strony z warunkiem z parametru nie działa publicznie.")
    keys, dropped = _split(o, [c.field, *c.columns])
    if dropped:
        return Exposure(blocked="Filtr pokazuje wartości pola, którego gość nie może zobaczyć.")
    return _done(c, o, {"columns": [k for k in keys if k != c.field]}, keys, [])


def _record(c: Component, o: _Object, _: set[str]) -> Exposure:
    if c.param != RECORD_PARAM:
        return Exposure(
            blocked="Rekord wyszukiwany po wartości filtra nie działa publicznie. Ustaw „rekord z linku”."
        )
    keys, dropped = _split(o, c.columns)
    if not keys:
        return Exposure(blocked=NO_FIELDS, dropped=dropped)
    if c.related:
        dropped = [*dropped, "powiązane rekordy"]
    return _done(c, o, {"columns": keys, "layout": "", "related": []}, keys, dropped)


def _cards(c: Component, o: _Object, _: set[str]) -> Exposure:
    keys, dropped = _split(o, c.columns)
    title = c.title_field if c.title_field and o.readable(c.title_field) else ""
    title = title or (keys[0] if keys else "")
    if not title:
        return Exposure(blocked=NO_FIELDS, dropped=dropped)
    sort = c.sort if c.sort in [title, *keys, "created_at", "updated_at"] else ""
    update: dict[str, Any] = {"columns": keys, "title_field": title, "sort": sort}
    sees = [title, *keys]
    if c.type == "kanban":
        if not o.readable(c.group_by):
            return Exposure(blocked="Gość nie może zobaczyć pola z kolumnami tablicy.")
        sees.append(c.group_by)
        return _done(c, o, update, sees, dropped, ["move"] if c.movable else [])
    media = o.fields.get(c.media_field)
    if media is None or media["type"] != "file" or media.get("confidential"):
        update["media_field"] = ""
    else:
        sees.append(c.media_field)
    if c.gallery_view == "rows" and c.group_by:
        if not o.readable(c.group_by):
            return Exposure(blocked="Gość nie może zobaczyć pola z kategoriami galerii.")
        sees.append(c.group_by)
    else:
        update["group_by"] = ""
    return _done(c, o, update, sees, dropped)


def _calendar(c: Component, o: _Object, _: set[str]) -> Exposure:
    needed = [c.start_field, c.end_field]
    keys, dropped = _split(o, needed)
    if dropped:
        return Exposure(blocked="Gość nie może zobaczyć pola z datą kalendarza.")
    # zajęty termin nigdy nie mówi, kto go zajął
    update: dict[str, Any] = {"box": [], "columns": [], "title_field": ""}
    return _done(c, o, update, keys, [])


def _timeline(c: Component, o: _Object, _: set[str]) -> Exposure:
    box = [b for b in c.box if o.readable(b.key)]
    dates, bad = _split(o, [c.start_field, c.end_field])
    if bad or not box:
        return Exposure(blocked=NO_FIELDS)
    color = c.color_field if o.readable(c.color_field) else ""
    detail, dropped = _split(o, c.detail_columns)
    update: dict[str, Any] = {
        "box": box,
        "color_field": color,
        "detail_columns": detail,
        "layout": "",
    }
    sees = [*dates, *(b.key for b in box), *([color] if color else []), *detail]
    dropped += [o.label(b.key) for b in c.box if not o.readable(b.key)]
    return _done(c, o, update, sees, dropped, ["detail"] if detail else [])


def _form(c: Component, o: _Object, params: set[str]) -> Exposure:
    creating = c.form_mode == "create"
    if not creating and c.param != RECORD_PARAM:
        return Exposure(
            blocked="Publicznie można zmieniać tylko rekord z linku, nie wybierany z listy ani z filtra."
        )
    listed = [f.key for sec in c.sections for f in sec.fields] if c.sections else c.columns
    if not listed:
        return Exposure(blocked=NO_FIELDS)
    rule = o.obj.booking or {}
    prefill = [p for p in c.prefill if o.readable(p.field)]
    allowed_params = {RECORD_PARAM, *SLOT_PARAMS, *GUEST_PARAMS, *params}
    if any(p.param not in allowed_params for p in prefill):
        return Exposure(
            blocked="Formularz bierze wartość z parametru, którego gość nie może podać."
        )
    filled = {p.field: p.param for p in prefill}
    #: terminu, zasobu i statusu rezerwacji gość nie ustawia ręcznie
    guarded = {rule.get(k) for k in ("free_field", "resource_field")} - {None, ""}
    if not creating:
        guarded |= {rule.get(k) for k in ("start_field", "end_field")} - {None, ""}
    keys, dropped = [], []
    for k in dict.fromkeys(listed):
        kind = o.fields.get(k, {}).get("type")
        if not o.readable(k) or (k in guarded and k not in filled):
            dropped.append(o.label(k))
        elif kind == "reference" and k not in filled:
            # wybór rekordu pokazałby gościowi listę cudzych rekordów
            dropped.append(o.label(k))
        else:
            keys.append(k)
    if creating:
        for key, f in o.fields.items():
            if f.get("required") and key not in keys and key not in filled:
                return Exposure(
                    blocked=f"Wymagane pole „{f['label']}” nie może być wypełnione przez gościa "
                    "(nie ma go w formularzu, jest poufne, plikiem albo odwołaniem).",
                    dropped=dropped,
                )
        if problem := _slot_problem(rule, set(keys), filled):
            return Exposure(blocked=problem, dropped=dropped)
    if not keys:
        return Exposure(blocked=NO_FIELDS, dropped=dropped)
    kept = set(keys)
    sections = [
        sec.model_copy(update={"fields": [f for f in sec.fields if f.key in kept]})
        for sec in c.sections
    ]
    update: dict[str, Any] = {
        "columns": [] if c.sections else keys,
        "sections": sections,
        "layout": "",
        "prefill": prefill if creating else [],
    }
    sees = [*keys, *(filled if creating else [])]
    return _done(c, o, update, sees, dropped, ["create" if creating else "edit"])


def _slot_problem(rule: dict[str, Any], keys: set[str], filled: dict[str, str]) -> str:
    """Rezerwacja przez gościa: termin tylko z kalendarza i tylko tam, gdzie serwer pilnuje nakładania."""
    start, end = rule.get("start_field"), rule.get("end_field")
    by_slot = any(p in SLOT_PARAMS for p in filled.values())
    if not rule:
        if by_slot:
            return "Obiekt nie pilnuje terminów, więc goście mogliby zająć ten sam dwa razy. Włącz rezerwacje w ustawieniach kalendarza."
        return ""
    if filled.get(str(start)) != START_PARAM or (end and filled.get(str(end)) != END_PARAM):
        return "Rezerwacja przez gościa musi brać początek i koniec terminu z kalendarza."
    return ""


_BUILDERS = {
    "table": _table,
    "kpi": _measure,
    "chart": _measure,
    "filter": _filter,
    "record": _record,
    "gallery": _cards,
    "kanban": _cards,
    "calendar": _calendar,
    "timeline": _timeline,
    "form": _form,
}


# ------------------------------------------------------------------------------------------------ wartości od gościa


@dataclass
class Shown:
    """Strona w postaci udostępnionej gościowi: tylko zatwierdzone komponenty i przy nich włączone działania."""

    page_id: str
    components: list[Component]
    actions: dict[str, set[str]]

    def find(self, component_id: str, *kinds: str) -> Component:
        c = next((x for x in self.components if x.id == component_id), None)
        if c is None or (kinds and c.type not in kinds):
            raise NotFound("komponent", component_id)
        return c


class Visit:
    """Jedno żądanie gościa: udostępnione strony i pamięć podręczna sprawdzeń."""

    def __init__(
        self, s: AsyncSession, pages: dict[str, Shown], guest: dict[str, str] | None = None
    ) -> None:
        #: parametry gościa z jego sesji, nigdy z przeglądarki
        self.guest = guest or {}
        self.s = s
        self.pages = pages
        self._options: dict[tuple[str, str], list[str]] = {}
        self._reach: dict[tuple[str, str], bool] = {}

    async def options(self, page_id: str, name: str) -> list[str]:
        key = (page_id, name)
        if key not in self._options:
            found: list[str] = []
            for c in self.pages[page_id].components:
                if c.type == "filter" and c.param == name:
                    try:
                        found = (await data.filter_options(self.s, c, c.filters))["options"]
                    except (NotFound, DomainError):
                        found = []
            self._options[key] = found
        return self._options[key]

    async def params(self, page_id: str, raw: dict[str, str]) -> dict[str, str]:
        """Parametry, którym można ufać: wartość filtra z jego listy, rekord pokazywany przez stronę, data w poprawnym
        zapisie. Reszta znika, a komponent bez wartości niczego nie pokazuje."""
        out: dict[str, str] = {}
        for c in self.pages[page_id].components:
            if c.type == "filter" and raw.get(c.param):
                allowed = await self.options(page_id, c.param)
                if chosen := [v for v in listing.picked(raw[c.param]) if v in allowed]:
                    out[c.param] = listing.VALUE_SEP.join(chosen)
        record_id = raw.get(RECORD_PARAM, "")
        if record_id and len(record_id) <= 36 and await self.reachable(page_id, record_id):
            out[RECORD_PARAM] = record_id
        for name in SLOT_PARAMS:
            if _MOMENT.match(raw.get(name, "")):
                out[name] = raw[name]
        for name in GUEST_PARAMS:
            out.pop(name, None)
            if self.guest.get(name):
                out[name] = self.guest[name]
        return out

    async def reachable(self, page_id: str, record_id: str, depth: int = 0) -> bool:
        """Czy gość mógł dojść na tę stronę z tym rekordem, klikając w udostępnione elementy."""
        key = (page_id, record_id)
        if key in self._reach:
            return self._reach[key]
        if depth > _MAX_DEPTH:
            return False
        self._reach[key] = False  # pętla między stronami niczego nie dowodzi
        found = False
        for source in self.pages.values():
            for c in source.components:
                if c.open_page_id != page_id:
                    continue
                if c.type in LISTING:
                    found = await self._listed(source.page_id, c, record_id, depth)
                elif c.type != "button" or c.pass_params:
                    found = await self.reachable(source.page_id, record_id, depth + 1)
                if found:
                    break
            if found:
                break
        self._reach[key] = found
        return found

    async def _listed(self, page_id: str, c: Component, record_id: str, depth: int) -> bool:
        try:
            obj = await objects.get_live(self.s, c.object_id or "")
            rec = await objects.records.get_record(self.s, obj, record_id)
        except (NotFound, DomainError):
            return False

        # rekord gościa zawęża zawsze: bez niego warunek nie przepuszcza niczego
        if any(
            _param_name(cond) in GUEST_PARAMS and not self.guest.get(_param_name(cond))
            for cond, _ in _param_conditions(c.filters)
        ):
            return False

        def fixed(cond: Condition) -> Condition | None:
            value = cond.value
            if isinstance(value, str) and value.startswith(PARAM_PREFIX):
                own = self.guest.get(value[len(PARAM_PREFIX) :])
                return Condition(field=cond.field, op=cond.op, value=own) if own else None
            return cond

        if not objects.records.matches(filter_expr.map_conditions(c.filters, fixed), rec.data):
            return False
        # filtr strony bez wyboru pokazuje wszystkie rekordy, więc nie zawęża tego, do czego gość mógł dojść.
        # Parametr z linku zawęża zawsze: wskazany rekord sam musi być osiągalny
        for cond, _ in _param_conditions(c.filters):
            if _param_name(cond) == RECORD_PARAM:
                value = str(rec.data.get(cond.field) or "")
                if not value or not await self.reachable(page_id, value, depth + 1):
                    return False
        return c.type != "record" or await self.reachable(page_id, record_id, depth + 1)


def bound(c: Component, params: dict[str, str]) -> bool:
    """Komponent zależny od rekordu z linku bez tego rekordu nie pokazuje nic (w aplikacji filtr bez wartości jest
    pomijany i pokazuje wszystko). Filtr strony bez wyboru znaczy „wszystkie”."""
    needed = {
        name
        for cond, _ in _param_conditions(c.filters)
        if (name := _param_name(cond)) in (RECORD_PARAM, *GUEST_PARAMS)
    }
    if c.param == RECORD_PARAM:
        needed.add(RECORD_PARAM)
    return all(params.get(name) for name in needed)
