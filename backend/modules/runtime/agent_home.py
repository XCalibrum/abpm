# SPDX-License-Identifier: LicenseRef-ABPM
"""Stały katalog agenta: wiedza i skrypty do ponownego użycia, wspólne dla wszystkich jego uruchomień.

Leży w ``<data_dir>/agents/<id agenta>/`` poza katalogami przebiegów, więc przeżywa kolejne uruchomienia.
Agent dostaje go jako dodatkowy katalog CLI (``--add-dir``, w OpenHands: katalog odczytu, a z narzędziem zapisu także zapisu) i opis w prompcie systemowym. Katalog powstaje
tylko dla agentów z narzędziami plikowymi lub poleceniami, a poza nim agent nadal pracuje w katalogu przebiegu.
"""

from __future__ import annotations

from pathlib import Path

KNOWLEDGE_DIR = "wiedza"
SCRIPTS_DIR = "skrypty"
INDEX_FILE = "INDEKS.md"
FILE_TOOLS = frozenset({"Read", "Write", "Edit", "Bash"})
WRITE_TOOLS = frozenset({"Write", "Edit", "Bash"})
#: narzędzia plikowe z zapisem (straż ścieżek OpenHands dopuszcza wtedy zapis w katalogu agenta)
WRITE_FILE_TOOLS = frozenset({"Write", "Edit"})

_INDEX_TEMPLATE = (
    "# Katalog agenta\n\n"
    "Wpisuj tu krótko, co jest w `wiedza/` i `skrypty/` (jedna linia na plik: nazwa, do czego służy).\n"
)


def home_path(data_dir: Path, agent_id: str) -> Path:
    return data_dir / "agents" / agent_id


def applies(builtin: list[str]) -> bool:
    """Katalog dostają agenci, którzy mogą cokolwiek czytać z plików albo uruchamiać polecenia."""
    return bool(FILE_TOOLS & set(builtin))


def ensure(data_dir: Path, agent_id: str) -> Path:
    home = home_path(data_dir, agent_id).resolve()
    (home / KNOWLEDGE_DIR).mkdir(parents=True, exist_ok=True)
    (home / SCRIPTS_DIR).mkdir(parents=True, exist_ok=True)
    index = home / INDEX_FILE
    if not index.exists():
        index.write_text(_INDEX_TEMPLATE, encoding="utf-8")
    return home


def prompt_hint(home: Path, builtin: list[str]) -> str:
    text = (
        f"\n\n# Twój katalog\nMasz stały katalog `{home}`, który zostaje między uruchomieniami. "
        f"Zacznij od odczytania `{INDEX_FILE}`, a potem tego, co pasuje do zadania z `{KNOWLEDGE_DIR}/` "
        f"(zebrana wiedza) i `{SCRIPTS_DIR}/` (gotowe skrypty)."
    )
    if WRITE_TOOLS & set(builtin):
        text += (
            f" Ważne ustalenia zapisuj w `{KNOWLEDGE_DIR}/` jako krótkie pliki markdown. "
            f"Skrypt, który może się znów przydać, zapisz w `{SCRIPTS_DIR}/` z komentarzem na górze, "
            f"co robi i jak go uruchomić. Każdą zmianę dopisz do `{INDEX_FILE}`. "
            "Nie zapisuj tam haseł, tokenów ani danych osobowych. Pliki zadania (wyniki dla człowieka) "
            "zapisuj w katalogu roboczym przebiegu, nie tutaj."
        )
    return text
