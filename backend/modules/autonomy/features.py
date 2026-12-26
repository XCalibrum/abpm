# SPDX-License-Identifier: LicenseRef-ABPM
"""Co wolno wiedzieć o sprawie w chwili utworzenia zadania i jak nazwać decyzję człowieka.

Cechą jest tylko wartość, z której da się zbudować czytelny przedział: liczba, kwota, tak albo nie, wybór z listy. Tekstów,
dat, osób, grup, rekordów i plików nie ma. Wartości poufne przychodzą z rekordów zamaskowane, więc nie są ani liczbą, ani
opcją i odpadają same. Osoby, która odpowiada, moduł w ogóle nie czyta.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping
from typing import Any

from app.core.redaction import is_secret_key
from modules import human
from modules.autonomy.model import Feature
from modules.forms import Form, FormField, slugify

#: decyzje mierzone w etapie 1 (podgląd tylko z możliwością odrzucenia, bo inaczej nie ma wyboru)
KINDS = ("approval", "review")

#: numery, które wyglądają jak liczby, ale niczego nie mierzą albo wskazują człowieka
_IDENTIFIER = re.compile(
    r"(^|_)(pesel|nip|regon|krs|iban|konto|konta|rachunek|rachunku|account|telefon|telefonu|phone|tel|"
    r"numer|number|nr|no|id|kod|code|dowod|dowodu|paszport|passport|ssn|bsn|vat_id)(_|$)"
)


def measured(task: human.HumanTask) -> bool:
    return (
        task.kind in KINDS
        and task.world_id is None
        and (task.kind == "approval" or task.allow_reject)
    )


def _allowed(f: FormField) -> bool:
    names = (f.key, f.label)
    return not any(is_secret_key(n) or _IDENTIFIER.search(slugify(n)) for n in names)


def _feature(prefix: str, f: FormField, value: Any) -> Feature | None:
    key = f"{prefix}.{f.key}"
    if f.type == "table":
        return Feature(f"{key}.rows", f.label, len(value)) if isinstance(value, list) else None
    if f.type in ("number", "amount"):
        if isinstance(value, bool) or not isinstance(value, int | float | str):
            return None
        try:
            number = float(value)
        except ValueError:
            return None
        return Feature(key, f.label, number) if math.isfinite(number) else None
    if f.type == "boolean":
        return Feature(key, f.label, value) if isinstance(value, bool) else None
    if f.type in ("choice", "status") and isinstance(value, str):
        text = next((o.label for o in f.options if o.key == value), None)
        return Feature(key, f.label, value, text) if text is not None else None
    return None


def of_form(prefix: str, form: Form, values: Mapping[str, Any] | None) -> Iterable[Feature]:
    for f in form.input_fields():
        if _allowed(f) and (found := _feature(prefix, f, (values or {}).get(f.key))) is not None:
            yield found


def of_task(
    task: human.HumanTask,
    form: Form,
    inputs: Form,
    params: Mapping[str, Any] | None,
    *,
    attempt: int,
    foreign: bool,
) -> dict[str, Feature]:
    """Cechy sprawy. Z zadania czyta wyłącznie to, co zapisał silnik przy jego tworzeniu."""
    found = [
        Feature("sys.attempt", "", attempt),
        Feature("sys.final", "", bool(task.final)),
        Feature("sys.foreign", "", foreign),
        *of_form("start", inputs, params),
        *of_form("form", form, task.prefill),
    ]
    return {f.key: f for f in found}


def outcome(task: human.HumanTask) -> str | None:
    """Co zrobił człowiek. Przyjęcie po własnych zmianach to osobna decyzja, bo bez człowieka wynik byłby inny."""
    decision = (task.response or {}).get("decision")
    if decision == "reject":
        return "reject"
    if decision != "approve":
        return None
    if task.kind == "approval":
        return "approve"
    same = task.response.get("values") == human.untouched_values(task)
    return "approve" if same else "changed"
