# SPDX-License-Identifier: LicenseRef-ABPM
"""Konfiguracja aplikacji (zmienne środowiskowe z prefiksem ABPM_)."""

from __future__ import annotations

import json
import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

MIN_KEY_LENGTH = 32
KEY_FILE = "secret.key"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ABPM_", env_file=".env", extra="ignore")

    env: Literal["dev", "test", "prod"] = "dev"
    # tryb dwuwęzłowy (nadzorca `npm run dev`): węzeł „standby” nie wznawia przebiegów i nie uruchamia zegara,
    # „auto” (klaster, ADR-005): lidera pracy w tle wybierają węzły przez dzierżawę w bazie, bez nadzorcy.
    # dopóki nadzorca go nie przejmie (``/api/internal/promote``, nagłówek X-Node-Token)
    node_role: Literal["primary", "standby", "auto"] = "primary"
    node_token: SecretStr | None = None
    # strefa czasowa harmonogramów cron procesów (np. „0 8 * * 1-5” = 8:00 czasu lokalnego)
    schedule_timezone: str = "Europe/Warsaw"
    database_url: str = "sqlite+aiosqlite:///./var/abpm.db"
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5180"]
    # katalog danych lokalnych (baza SQLite, plik klucza, katalogi robocze uruchomień agentów)
    data_dir: str = "./var"
    # katalogi przebiegów (``runs/``) nieużywane od tylu dni są usuwane, razem z plikami wyników (0 = bez usuwania)
    run_retention_days: int = 0
    public_api_docs: bool = False
    # katalog zbudowanego UI (instalacja bez Dockera i nginx): API serwuje wtedy też aplikację w przeglądarce
    web_dir: str = ""
    # flaga Secure ciasteczka sesji i HSTS; brak = włączone w ``prod``. ``false`` tylko dla sieci wewnętrznej po HTTP
    cookie_secure: bool | None = None
    # logowanie: wyłączone = stub (jeden użytkownik „admin”, ADR-001 D9); włączone = sesje i hasła.
    # W trybie ``prod`` logowanie jest zawsze włączone (stub dałby każdemu prawa administratora).
    auth_enabled: bool = False
    # hasło konta ``admin`` przy pierwszym uruchomieniu z logowaniem (brak = losowe w pliku, ``app.first_admin``)
    admin_password: SecretStr | None = None
    session_hours: int = 12
    # sesja bez żadnego żądania przez tyle minut wygasa (0 = tylko ``session_hours``)
    session_idle_minutes: int = 120
    login_max_failures: int = 5
    login_lock_minutes: int = 15
    # publiczny adres mostu (aplikacja ``bridge``), np. https://hooks.firma.pl: pokazywany przy usługach
    # wyzwalających dostępnych z zewnątrz
    bridge_public_url: str = ""
    # adres API widziany z serwera XBPM — pod nim Claude CLI łączy się z serwerem MCP XBPM
    internal_api_url: str = "http://127.0.0.1:8000"
    # klucz szyfrowania sekretów (AES-GCM); brak = plik ``<data_dir>/secret.key`` tworzony
    # automatycznie przy pierwszym użyciu (w Dockerze leży na wolumenie danych)
    secret_key: SecretStr | None = None
    # plik klucza poza katalogiem danych (kopia ``var/`` z bazą nie zawiera wtedy klucza), pusty = ``<data_dir>/secret.key``
    secret_key_file: str = ""
    # poprzednie klucze (tylko odczyt) na czas rotacji: ABPM_SECRET_KEY_PREVIOUS="klucz1,klucz2"
    secret_key_previous: Annotated[list[SecretStr], NoDecode] = []
    # aktualizacja z GitHuba (przycisk w Ustawieniach): repozytorium, gałąź i token (tylko dla repozytorium prywatnego)
    update_repo: str = "XCalibrum/abpm"
    update_branch: str = "main"
    update_token: SecretStr | None = None
    # połączenia wychodzące do usług (SSRF): sieć prywatna dozwolona (systemy firmowe),
    # loopback i metadane chmury zablokowane
    outbound_allow_private: bool = True
    outbound_allow_loopback: bool = False
    outbound_deny_cidrs: Annotated[list[str], NoDecode] = []
    outbound_allow_hosts: Annotated[list[str], NoDecode] = []
    # katalogi serwera, które można podać jako źródło wiedzy „katalog” (puste = tylko administrator, zawsze bez
    # katalogu danych); po przecinku albo jako lista JSON
    knowledge_dirs: Annotated[list[str], NoDecode] = []

    @field_validator(
        "cors_origins",
        "outbound_deny_cidrs",
        "outbound_allow_hosts",
        "knowledge_dirs",
        mode="before",
    )
    @classmethod
    def _split_list(cls, v: object) -> object:
        if isinstance(v, str):
            text = v.strip()
            if text.startswith("["):
                return json.loads(text)
            return [o.strip() for o in text.split(",") if o.strip()]
        return v

    @field_validator("bridge_public_url")
    @classmethod
    def _bridge_url(cls, v: str) -> str:
        v = v.strip().rstrip("/")
        if v and not v.startswith(("http://", "https://")):
            raise ValueError("ABPM_BRIDGE_PUBLIC_URL musi zaczynać się od http:// albo https://")
        return v

    @model_validator(mode="after")
    def _prod_requires_login(self) -> Self:
        if self.env == "prod" and not self.auth_enabled:
            if "auth_enabled" in self.model_fields_set:
                raise ValueError(
                    "ABPM_AUTH_ENABLED=false jest niedozwolone przy ABPM_ENV=prod: bez logowania każdy "
                    "ma prawa administratora."
                )
            self.auth_enabled = True
        return self

    @field_validator("secret_key")
    @classmethod
    def _key_long_enough(cls, v: SecretStr | None) -> SecretStr | None:
        if v is not None and len(v.get_secret_value()) < MIN_KEY_LENGTH:
            raise ValueError(f"ABPM_SECRET_KEY musi mieć co najmniej {MIN_KEY_LENGTH} znaki")
        return v

    @field_validator("secret_key_previous", mode="before")
    @classmethod
    def _split_previous(cls, v: object) -> object:
        if isinstance(v, str):
            return [k.strip() for k in v.split(",") if k.strip()]
        return v

    @property
    def secure_cookies(self) -> bool:
        return self.env == "prod" if self.cookie_secure is None else self.cookie_secure

    def previous_secret_keys(self) -> list[str]:
        return [k.get_secret_value() for k in self.secret_key_previous]

    def resolved_secret_key(self) -> str:
        """Klucz z konfiguracji albo z pliku klucza (tworzonego przy pierwszym użyciu)."""
        if self.secret_key is not None:
            return self.secret_key.get_secret_value()
        path = (
            Path(self.secret_key_file) if self.secret_key_file else Path(self.data_dir) / KEY_FILE
        )
        if path.is_file():
            key = path.read_text(encoding="utf-8").strip()
            if len(key) >= MIN_KEY_LENGTH:
                return key
            raise RuntimeError(f"Plik klucza {path} jest uszkodzony (za krótki klucz).")
        path.parent.mkdir(parents=True, exist_ok=True)
        key = secrets.token_urlsafe(48)
        # tylko właściciel może czytać (na Windows uprawnienia dziedziczy katalog użytkownika)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(key)
        return key


@lru_cache
def get_settings() -> Settings:
    return Settings()
