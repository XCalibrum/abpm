# SPDX-License-Identifier: LicenseRef-ABPM
"""Punkt kontrolny: polecenie dla agenta, odczyt jego raportu i poprawki danych (bez bazy)."""

from __future__ import annotations

import json
import re
from typing import Any

from app.core.redaction import redact_text
from modules.engine import protocol
from modules.engine.structured import dig
from modules.forms import Form, FormField, summarize, validate_values
from modules.processes import ProcessSpec, Step

#: najwięcej poprawek i uwag z jednego raportu
MAX_CORRECTIONS = 100
MAX_REMARKS = 50
#: budżet znaków na treść kroków w poleceniu, reszta przez ``step_read``
PROMPT_BUDGET = 80_000
MIN_PART = 600
#: ile znaków wartości pokazuje zadanie człowieka i historia
SHOWN = 2000
#: pole poprawki, które oznacza cały tekst wyniku kroku
TEXT_FIELD = "wynik"
DATA_PREFIX = "data."
INPUT_STEP = "input"
#: rodzaje pól formularza, których agent nie poprawia (wiersze, rekordy i pliki)
FIXED_TYPES = frozenset({"table", "object", "record", "file", "image", "info", "spacer"})

_BLOCK = re.compile(r"```(?:abpm-check|json)?[ \t]*\r?\n(.*?)```", re.DOTALL)
_MISSING = object()


def shown(value: Any) -> str:
    """Wartość dla człowieka: tak/nie, listy po przecinku, struktury jako JSON, sekrety zamaskowane."""
    if value is None or value == "":
        return ""
    if isinstance(value, bool):
        return "tak" if value else "nie"
    if isinstance(value, str):
        text = value
    elif isinstance(value, int | float):
        text = str(value)
    else:
        text = json.dumps(value, ensure_ascii=False)
    text = redact_text(text)
    return text if len(text) <= SHOWN else text[:SHOWN] + "…"


def parse(text: str) -> dict[str, Any] | None:
    """Raport agenta: blok ``abpm-check`` (albo goły obiekt JSON). ``None``: nie da się odczytać."""
    candidates = [m.group(1) for m in reversed(list(_BLOCK.finditer(text or "")))]
    start = (text or "").find("{")
    if start >= 0:
        candidates.append(text[start : text.rfind("}") + 1])
    for raw in candidates:
        try:
            found = json.loads(raw)
        except ValueError:
            continue
        if isinstance(found, dict) and isinstance(found.get("ok"), bool):
            return found
    return None


def _form_field(step: Step | None, key: str) -> FormField | None:
    if step is None:
        return None
    return next((f for f in step.form.input_fields() if f.key == key), None)


def input_values(state: dict[str, Any]) -> dict[str, Any]:
    return {**(state.get("params") or {}), **(state.get("fixes") or {})}


def _current(spec: ProcessSpec, st: dict[str, Any], step_id: str, field: str) -> tuple[Any, str]:
    """(obecna wartość albo ``_MISSING``, etykieta pola)."""
    if step_id == INPUT_STEP:
        values = input_values(st)
        label = next((f.label for f in spec.inputs.all_fields() if f.key == field), field)
        return values.get(field, _MISSING), label or field
    if field == TEXT_FIELD:
        text = next((r["text"] for r in st.get("results") or [] if r["step"] == step_id), _MISSING)
        return text, "Wynik"
    if field.startswith(DATA_PREFIX):
        path = field[len(DATA_PREFIX) :]
        data = (st.get("data") or {}).get(step_id)
        value = dig(data, path) if isinstance(data, dict) and path else None
        return (_MISSING if value is None else value), path
    values = (st.get("values") or {}).get(step_id) or {}
    found = _form_field(spec.step(step_id), field)
    if found is not None and found.type in FIXED_TYPES:
        return _MISSING, found.label or field
    if field not in values and found is None:
        return _MISSING, field
    return values.get(field), (found.label if found else field) or field


def _coerce(spec: ProcessSpec, st: dict[str, Any], step_id: str, field: str, value: Any) -> Any:
    """Nowa wartość w typie starej albo ``_MISSING``, gdy nie pasuje."""
    old, _ = _current(spec, st, step_id, field)
    if step_id != INPUT_STEP and field != TEXT_FIELD and not field.startswith(DATA_PREFIX):
        step = spec.step(step_id)
        if step is not None and _form_field(step, field) is not None:
            merged = {**((st.get("values") or {}).get(step_id) or {}), field: value}
            clean, issues = validate_values(step.form, merged)
            if any(i.path == f"values.{field}" for i in issues):
                return _MISSING
            return clean.get(field)
    if field == TEXT_FIELD:
        return value if isinstance(value, str) and value.strip() else _MISSING
    if isinstance(old, bool):
        if isinstance(value, str) and value.lower() in ("tak", "nie", "true", "false"):
            return value.lower() in ("tak", "true")
        return value if isinstance(value, bool) else _MISSING
    if isinstance(old, int | float):
        if isinstance(value, bool):
            return _MISSING
        if isinstance(value, int | float):
            return value
        try:
            number = float(str(value).replace(" ", "").replace(",", "."))
        except ValueError:
            return _MISSING
        return int(number) if isinstance(old, int) and number.is_integer() else number
    if isinstance(old, str):
        return value if isinstance(value, str) else str(value)
    return value if type(value) is type(old) or old is None else _MISSING


def corrections(
    spec: ProcessSpec, st: dict[str, Any], report: dict[str, Any], allowed: set[str]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Poprawki z raportu sprawdzone na danych przebiegu i uwagi (także o poprawkach nie do zastosowania).
    „Było” bierze silnik z przebiegu, nie z odpowiedzi agenta. ``allowed``: kroki nad linią."""
    remarks = [shown(x) for x in report.get("remarks") or [] if str(x).strip()][:MAX_REMARKS]
    found: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    raw = report.get("corrections")
    for item in (raw if isinstance(raw, list) else [])[: MAX_CORRECTIONS * 2]:
        if not isinstance(item, dict):
            continue
        step_id, field = str(item.get("step") or ""), str(item.get("field") or "")
        reason = shown(item.get("reason"))
        step = spec.step(step_id)
        title = "Dane wejściowe" if step_id == INPUT_STEP else (step.title if step else step_id)
        old: Any = _MISSING
        label = field
        if (step_id == INPUT_STEP or step_id in allowed) and field:
            old, label = _current(spec, st, step_id, field)
        new = _MISSING
        if old is not _MISSING and "value" in item:
            new = _coerce(spec, st, step_id, field, item["value"])
        if new is _MISSING:
            remarks.append(
                f"{title}, {label or '?'}: proponowanej wartości „{shown(item.get('value'))}” nie da się "
                f"zastosować. {reason}".strip()
            )
            continue
        if new == old or (step_id, field) in seen or len(found) >= MAX_CORRECTIONS:
            continue
        seen.add((step_id, field))
        found.append(
            {
                "id": str(len(found) + 1),
                "step": step_id,
                "step_title": title,
                "field": field,
                "label": label,
                "before": shown(old),
                "after": shown(new),
                "value": new,
                "reason": reason,
            }
        )
    return found, remarks[:MAX_REMARKS]


def _set_path(data: Any, path: str, value: Any) -> None:
    *head, last = path.split(".")
    for part in head:
        data = data[int(part)] if isinstance(data, list) else data[part]
    if isinstance(data, list):
        data[int(last)] = value
    else:
        data[last] = value


def apply(spec: ProcessSpec, st: dict[str, Any], item: dict[str, Any], title: str) -> bool:
    """Wpisuje poprawkę do stanu jednego przebiegu (gdy ma te dane). ``title``: nazwa punktu kontrolnego."""
    step_id, field, value = item["step"], item["field"], item["value"]
    if _current(spec, st, step_id, field)[0] is _MISSING:
        return False
    if step_id == INPUT_STEP:
        st.setdefault("fixes", {})[field] = value
        if field in (st.get("params") or {}):
            st["params"][field] = value
        return True
    result = next((r for r in st.get("results") or [] if r["step"] == step_id), None)
    note = f"Poprawione w punkcie „{title}”, {item['label']}: było {item['before']}, jest {item['after']}."
    if field == TEXT_FIELD:
        assert result is not None
        result["text"] = value
        return True
    if field.startswith(DATA_PREFIX):
        _set_path(st["data"][step_id], field[len(DATA_PREFIX) :], value)
        if result is not None:
            result["text"] = f"{result['text']}\n\n{note}".strip()
        return True
    step = spec.step(step_id)
    values = st.setdefault("values", {}).setdefault(step_id, {})
    old_summary = summarize(step.form, values) if step else ""
    values[field] = value
    if result is not None:
        if step and old_summary and result["text"].startswith(old_summary):
            result["text"] = summarize(step.form, values) + result["text"][len(old_summary) :]
        else:
            result["text"] = f"{result['text']}\n\n{note}".strip()
    return True


def _form_lines(form: Form, values: dict[str, Any]) -> list[str]:
    lines = []
    for f in form.input_fields():
        if f.key in values:
            fixed = " (nie do poprawy)" if f.type in FIXED_TYPES else ""
            lines.append(f"- {f.key} ({f.label}){fixed}: {shown(values[f.key])}")
    return lines


def prompt(
    spec: ProcessSpec,
    *,
    process: str,
    title: str,
    instructions: str,
    input_text: str,
    state: dict[str, Any],
    steps: list[str],
    path: list[str],
    reader: protocol.Excerpts | None,
) -> str:
    """``steps``: kroki nad linią w kolejności wykonania, ``path``: przebyta droga wiersz po wierszu."""
    limit = max(MIN_PART, min(protocol.RESULT_LIMIT, PROMPT_BUDGET // max(1, len(steps))))

    def cut(part: str, name: str, text: str) -> str:
        if reader is None:
            return text if len(text) <= limit else text[:limit] + "\n…(skrócone)"
        return reader.clip(part, name, text, limit=limit)

    parts = [
        f"Proces „{process}”, punkt kontrolny „{title}”. Sprawdź dotychczasowe przejście procesu: liczby, dane i "
        "wybraną drogę. Niczego nie zmieniaj i niczego nie wykonuj, tylko oceń.",
        f"Co sprawdzić:\n{instructions.strip() or 'Czy dane i wyniki są spójne i poprawne.'}",
    ]
    if input_text.strip():
        parts.append(
            f"Dane wejściowe procesu:\n{cut('dane', 'Dane wejściowe procesu', input_text)}"
        )
    values = input_values(state)
    if values:
        lines = "\n".join(f"- {k}: {shown(v)}" for k, v in values.items())
        parts.append(
            f'Parametry wejściowe (w poprawkach step="{INPUT_STEP}"):\n'
            f"{cut('parametry', 'Parametry wejściowe', lines)}"
        )
    if path:
        parts.append("Przebyta droga:\n" + cut("droga", "Przebyta droga", "\n".join(path)))
    results = {r["step"]: r["text"] for r in state.get("results") or []}
    blocks = []
    for step_id in steps:
        step = spec.step(step_id)
        if step is None:
            continue
        body = []
        if results.get(step_id):
            body.append(
                f'Wynik (field="{TEXT_FIELD}"):\n{cut(f"wynik:{step_id}", step.title, results[step_id])}'
            )
        lines_ = _form_lines(step.form, (state.get("values") or {}).get(step_id) or {})
        if lines_:
            body.append(
                "Pola formularza:\n" + cut(f"pola:{step_id}", step.title, "\n".join(lines_))
            )
        data = (state.get("data") or {}).get(step_id)
        if data:
            text = json.dumps(data, ensure_ascii=False, indent=1)
            body.append(
                f'Dane (field="{DATA_PREFIX}<ścieżka>"):\n{cut(f"dane:{step_id}", step.title, text)}'
            )
        if body:
            blocks.append(f'### {step.title} (step="{step_id}")\n' + "\n".join(body))
    if blocks:
        parts.append("Kroki przed punktem:\n\n" + "\n\n".join(blocks))
    if reader is not None and reader.parts:
        parts.append(protocol.READ_RULE)
    parts.append(
        "Odpowiedz wyłącznie blokiem kodu ```abpm-check z obiektem JSON:\n"
        '{"ok": true albo false, "summary": "jedno lub dwa zdania", "remarks": ["uwaga bez poprawki"], '
        '"corrections": [{"step": "id kroku", "field": "klucz pola, data.ścieżka albo wynik", '
        '"value": nowa wartość, "reason": "dlaczego"}]}\n'
        "Poprawkę dawaj tylko wtedy, gdy znasz właściwą wartość z danych. Czego nie da się sprawdzić, "
        "opisz w uwagach. Gdy wszystko się zgadza: ok=true i puste listy."
    )
    return "\n\n".join(parts)


def body(
    title: str, summary: str, remarks: list[str], found: list[dict[str, Any]], effects: list[str]
) -> str:
    """Treść zadania człowieka (Markdown). Czytają ją też aplikacje, które nie znają listy poprawek."""
    parts = [summary.strip() or f"Punkt kontrolny „{title}” zgłasza zastrzeżenia."]
    if remarks:
        parts.append("**Uwagi**\n\n" + "\n".join(f"- {r}" for r in remarks))
    if found:
        blocks = [
            f"**{c['step_title']}, {c['label']}**\n\n- było: {c['before'] or '(puste)'}\n"
            f"- będzie: {c['after'] or '(puste)'}"
            + (f"\n- dlaczego: {c['reason']}" if c["reason"] else "")
            for c in found
        ]
        parts.append("**Proponowane poprawki**\n\n" + "\n\n".join(blocks))
    if effects:
        parts.append("**Tego poprawka nie powtórzy**\n\n" + "\n".join(f"- {e}" for e in effects))
    parts.append(
        "Zatwierdzenie przyjmuje poprawki i idzie dalej. Odrzucenie zatrzymuje cały proces."
    )
    return "\n\n".join(parts)
