# SPDX-License-Identifier: LicenseRef-ABPM
"""Definicja komendy lokalnej: co administrator zezwala uruchamiać agentom i z jakimi parametrami."""

from __future__ import annotations

import re
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core import safe_regex

ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
PLACEHOLDER = re.compile(r"\{([a-z][a-z0-9_]{0,31})\}")
PARAM_NAME = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
#: przedrostek wpisu w ``builtin_tools`` skilla i nazwa narzędzia MCP
SKILL_PREFIX = "cmd:"
TOOL_PREFIX = "cmd_"
MAX_VALUE = 2000


def tool_name(command_id: str) -> str:
    return TOOL_PREFIX + command_id


def skill_ref(command_id: str) -> str:
    return SKILL_PREFIX + command_id


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Param(_Strict):
    name: str = Field(min_length=1, max_length=32)
    description: str = Field(default="", max_length=300)
    #: wartość musi pasować w całości do wzorca (regex), pusty wzorzec = bezpieczny domyślny ``[\w@.,:/=+ -]*``
    pattern: str = Field(default="", max_length=200)
    #: dozwolone wartości (zastępują wzorzec)
    choices: list[str] = Field(default_factory=list, max_length=100)
    required: bool = True
    default: str = Field(default="", max_length=MAX_VALUE)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        if not PARAM_NAME.match(v):
            raise ValueError(
                "Nazwa parametru: małe litery, cyfry i podkreślenia, zaczyna się od litery."
            )
        return v

    @field_validator("pattern")
    @classmethod
    def _pattern(cls, v: str) -> str:
        if v and (issue := safe_regex.problem(v)):
            raise ValueError(issue)
        return v

    @model_validator(mode="after")
    def _default(self) -> Self:
        if self.default and self.check(self.default) is not None:
            raise ValueError("Wartość domyślna nie pasuje do wzorca parametru.")
        return self

    def check(self, value: str) -> str | None:
        """Czytelny powód odrzucenia wartości albo ``None``."""
        if len(value) > MAX_VALUE or "\x00" in value or "\n" in value or "\r" in value:
            return "Wartość jest za długa albo zawiera znaki sterujące."
        if self.choices:
            return None if value in self.choices else "Dozwolone: " + ", ".join(self.choices) + "."
        if value.startswith("-"):
            return "Wartość nie może zaczynać się od myślnika."
        if value.startswith("@"):  # wiele programów czyta wtedy argumenty albo dane z pliku (@plik)
            return "Wartość nie może zaczynać się od @."
        if self.pattern:
            if not safe_regex.is_safe(self.pattern):
                return (
                    "Wzorzec parametru może działać bardzo wolno. Popraw go w definicji polecenia."
                )
            return None if re.fullmatch(self.pattern, value) else "Wartość nie pasuje do wzorca."
        if ".." in re.split(r"[/\\]", value):
            return "Wartość nie może wychodzić do katalogu nadrzędnego (..)."
        return (
            None
            if re.fullmatch(r"[\w@.,:/=+ \\-]*", value)
            else "Wartość zawiera niedozwolone znaki."
        )


class CommandSpec(_Strict):
    id: str
    name: str = Field(min_length=1, max_length=80)
    #: opis dla modelu: kiedy użyć komendy i co zwraca
    description: str = Field(default="", max_length=600)
    #: program: nazwa z PATH albo pełna ścieżka (bez powłoki, argumenty zawsze osobno)
    executable: str = Field(min_length=1, max_length=400)
    #: szablon argumentów, ``{param}`` w elemencie jest zastępowane wartością parametru
    args: list[str] = Field(default_factory=list, max_length=40)
    params: list[Param] = Field(default_factory=list, max_length=20)
    cwd: str = Field(default="", max_length=400)
    timeout_s: int = Field(default=60, ge=1, le=600)
    max_output_kb: int = Field(default=64, ge=1, le=1024)
    #: jawne zmienne środowiska (bez sekretów: tu jest jawny tekst)
    env: dict[str, str] = Field(default_factory=dict, max_length=20)
    enabled: bool = True

    @field_validator("id")
    @classmethod
    def _id(cls, v: str) -> str:
        if not ID_PATTERN.match(v):
            raise ValueError(
                "Identyfikator: małe litery, cyfry i podkreślenia, zaczyna się od litery (do 40 znaków)."
            )
        return v

    @field_validator("executable")
    @classmethod
    def _exe(cls, v: str) -> str:
        if any(ord(ch) < 32 for ch in v):
            raise ValueError("Program zawiera znaki sterujące.")
        return v

    @field_validator("args")
    @classmethod
    def _args(cls, v: list[str]) -> list[str]:
        for a in v:
            if len(a) > MAX_VALUE or any(ord(ch) < 32 for ch in a):
                raise ValueError("Argument jest za długi albo zawiera znaki sterujące.")
        return v

    @field_validator("env")
    @classmethod
    def _env(cls, v: dict[str, str]) -> dict[str, str]:
        for key, val in v.items():
            if not ENV_NAME.match(key) or len(val) > 1000 or "\x00" in val:
                raise ValueError(f"Niepoprawna zmienna środowiska „{key}”.")
        return v

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        names = [p.name for p in self.params]
        if len(set(names)) != len(names):
            raise ValueError("Nazwa parametru powtórzona.")
        used = {m for a in self.args for m in PLACEHOLDER.findall(a)}
        if missing := sorted(used - set(names)):
            raise ValueError(f"Argumenty używają nieznanego parametru: {', '.join(missing)}.")
        return self

    def public(self) -> dict[str, object]:
        """Widok dla niebędących administratorami: bez programu, argumentów, katalogu i środowiska."""
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "enabled": self.enabled,
            "params": [p.model_dump() for p in self.params],
        }
