# SPDX-License-Identifier: LicenseRef-ABPM
"""Wzorce wyrażeń regularnych podawane przez użytkowników (pole formularza, parametr polecenia).

Silnik ``re`` przy niektórych wzorcach cofa się wykładniczo (ReDoS): ``^(\\w+\\s?)*$`` na 50 znakach potrafi
zatrzymać serwer na minuty, a wątku z dopasowaniem nie da się przerwać. Dlatego wzorzec sprawdzamy już przy zapisie:
powtórzenie bez górnej granicy nie może zawierać kolejnego powtórzenia ani alternatywy. To odrzuca typowe
niebezpieczne kształty, a zwykłe wzorce (kod pocztowy, NIP, adres e-mail, telefon) przechodzą.
"""

from __future__ import annotations

import importlib
import re
from typing import Any

# parser modułu ``re`` (wewnętrzny, ale stabilny od lat): drzewo wzorca bez dopasowywania czegokolwiek
_c: Any = importlib.import_module("re._constants")
_p: Any = importlib.import_module("re._parser")

MAX_PATTERN = 500
#: powtórzenie „wiele razy” (``*``, ``+``, ``{n,}`` i duże ``{n,m}``)
_MANY = 10
_REPEATS = {_c.MAX_REPEAT, _c.MIN_REPEAT, getattr(_c, "POSSESSIVE_REPEAT", None)} - {None}


def problem(pattern: str) -> str | None:
    """Czytelny powód odrzucenia wzorca albo ``None``."""
    if len(pattern) > MAX_PATTERN:
        return f"Wzorzec może mieć najwyżej {MAX_PATTERN} znaków."
    try:
        re.compile(pattern)
        tree = _p.parse(pattern)
    except (re.error, RecursionError, OverflowError) as exc:
        return f"Wzorzec jest nieprawidłowy: {exc}"
    if _nested(list(tree), inside=False):
        return (
            "Wzorzec może działać bardzo wolno (powtórzenie zawiera kolejne powtórzenie albo alternatywę). "
            "Uprość go, na przykład zamiast (\\w+\\s?)* napisz [\\w\\s]*."
        )
    return None


def is_safe(pattern: str) -> bool:
    return problem(pattern) is None


def _children(op: Any, av: Any) -> list[list[Any]]:
    """Podwzorce węzła drzewa ``re._parser`` (grupy, powtórzenia, alternatywy, warunki)."""
    if op in _REPEATS:
        return [list(av[2])]
    if op == _c.SUBPATTERN:
        return [list(av[-1])]
    if op == _c.BRANCH:
        return [list(b) for b in av[1]]
    if op in (_c.ASSERT, _c.ASSERT_NOT):
        return [list(av[1])]
    if op == _c.GROUPREF_EXISTS:
        return [list(b) for b in av[1:] if b is not None]
    if getattr(_c, "ATOMIC_GROUP", None) is not None and op == _c.ATOMIC_GROUP:
        return [list(av)]
    return []


def _nested(items: list[Any], *, inside: bool) -> bool:
    """``inside`` = jesteśmy już w powtórzeniu „wiele razy”. Wtedy kolejne takie powtórzenie albo alternatywa to
    ryzyko wykładniczego cofania."""
    for op, av in items:
        many = op in _REPEATS and (av[1] == _c.MAXREPEAT or av[1] >= _MANY)
        if inside and (many or op == _c.BRANCH):
            return True
        for child in _children(op, av):
            if _nested(child, inside=inside or many):
                return True
    return False
