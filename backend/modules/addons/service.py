# SPDX-License-Identifier: LicenseRef-ABPM
"""Instalacja i ładowanie dodatków.

Dodatek to katalog ``<data_dir>/addons/<id>`` z ``addon.json``, pakietem w ``python/``, interfejsem w ``web/``
i bibliotekami w ``site/``. Ładuje się bez restartu, także na drugim węźle (przy pierwszym żądaniu).
Instalacja uruchamia kod dodatku na serwerze, dlatego robi to tylko administrator (``server.execute``).
"""

from __future__ import annotations

import asyncio
import importlib
import io
import json
import logging
import re
import shutil
import subprocess
import sys
import time
import uuid
import zipfile
from collections.abc import AsyncGenerator, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, FastAPI

from app.core.errors import DomainError, NotFound, install_error_handlers
from modules import sharing
from modules.addons.host import API_VERSION, Host
from modules.credentials import UsageRef

log = logging.getLogger("abpm.addons")

ID = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
MODULE = re.compile(r"^[a-z][a-z0-9_]{1,60}$")
MAX_ZIP_BYTES = 30 * 1024 * 1024
MAX_UNPACKED_BYTES = 100 * 1024 * 1024
MAX_FILES = 2000
#: jak długo pamiętamy numer najnowszego wydania, a jak długo to, że nie dało się go sprawdzić
LATEST_TTL = 6 * 3600
LATEST_RETRY = 600
TAG = re.compile(r"/releases/tag/v?(\d+(?:\.\d+)*)$")

#: dodatki wydawane przez Calibrum, instalowane jednym przyciskiem (plik z najnowszego wydania na GitHubie)
CATALOG: dict[str, dict[str, Any]] = {
    "mail": {
        "name": "Mail",
        "description": {
            "pl": "Skrzynki pocztowe: nowe wiadomości uruchamiają procesy z całym wątkiem rozmowy, "
            "a agenci czytają i wysyłają pocztę przez serwery MCP.",
            "en": "Mailboxes: new messages start processes with the whole conversation thread, "
            "and agents read and send mail through MCP servers.",
        },
        "url": "https://github.com/XCalibrum/xbpm-mailer/releases/latest/download/xbpm-mailer.zip",
        "homepage": "https://github.com/XCalibrum/xbpm-mailer",
    },
    "udm": {
        "name": "UDM",
        "description": {
            "pl": "Universal Device Manager: AI tworzy operacje dla urządzeń podłączonych do serwera XBPM "
            "i udostępnia je jako serwery MCP.",
            "en": "Universal Device Manager: AI creates operations for devices connected to the XBPM server "
            "and exposes them as MCP servers.",
        },
        "url": "https://github.com/XCalibrum/xbpm-udm/releases/latest/download/xbpm-udm.zip",
        "homepage": "https://github.com/XCalibrum/xbpm-udm",
    },
    "voice": {
        "name": "Voice",
        "description": {
            "pl": "Dyktowanie treści do pól. Mowa jest rozpoznawana na serwerze XBPM.",
            "en": "Dictate into fields. Speech is recognised on the XBPM server.",
        },
        "url": "https://github.com/XCalibrum/xbpm-voice/releases/latest/download/xbpm-voice.zip",
        "homepage": "https://github.com/XCalibrum/xbpm-voice",
    },
    "talker": {
        "name": "Talker",
        "description": {
            "pl": "Rozmowy głosowe z agentem na stronie z linku. Głos i rozpoznawanie mowy na serwerze XBPM.",
            "en": "Voice conversations with an agent on a page from a link. Speech stays on the XBPM server.",
        },
        "url": "https://github.com/XCalibrum/xbpm-talker/releases/latest/download/xbpm-talker.zip",
        "homepage": "https://github.com/XCalibrum/xbpm-talker",
    },
    "x-office": {
        "name": "X-Office",
        "description": {
            "pl": "Word i Excel dla agentów: czytanie, tworzenie i edycja plików DOC, DOCX, XLS i XLSX.",
            "en": "Word and Excel for agents: read, create and edit DOC, DOCX, XLS and XLSX files.",
        },
        "url": "https://github.com/XCalibrum/x-office/releases/latest/download/x-office.zip",
        "homepage": "https://github.com/XCalibrum/x-office",
    },
    "x-reader": {
        "name": "X-Reader",
        "description": {
            "pl": "PDF dla agentów: czytanie tekstu i tabel, łączenie, dzielenie, obracanie i wypełnianie formularzy.",
            "en": "PDF for agents: read text and tables, merge, split, rotate and fill in forms.",
        },
        "url": "https://github.com/XCalibrum/x-reader/releases/latest/download/x-reader.zip",
        "homepage": "https://github.com/XCalibrum/x-reader",
    },
    "x-render": {
        "name": "X-Render",
        "description": {
            "pl": "Grafiki i dokumenty z ikonami 3D dla agentów: ikony, sceny i strony z kartami jako PNG, JPG "
            "albo PDF. Renderuje Blender w osobnym procesie. Zdjęcia z opisu z własnego serwera obrazów.",
            "en": "Images and documents with 3D icons for agents: icons, scenes and card pages as PNG, JPG or PDF. "
            "Blender renders them in a separate process. Pictures from a description via your own image server.",
        },
        "url": "https://github.com/XCalibrum/x-render/releases/latest/download/x-render.zip",
        "homepage": "https://github.com/XCalibrum/x-render",
    },
    "analyst": {
        "name": "Analyst",
        "description": {
            "pl": "Bazy danych jako usługi i obiekty: PostgreSQL, MySQL, SQL Server, Oracle, SQLite, Snowflake, "
            "MongoDB, Redis i Elasticsearch.",
            "en": "Databases as services and objects: PostgreSQL, MySQL, SQL Server, Oracle, SQLite, Snowflake, "
            "MongoDB, Redis and Elasticsearch.",
        },
        "url": "https://github.com/XCalibrum/xbpm-analyst/releases/latest/download/analyst.zip",
        "homepage": "https://github.com/XCalibrum/xbpm-analyst",
    },
    "pilot": {
        "name": "Pilot",
        "description": {
            "pl": "Własne piloty z przycisków, które uruchamiają procesy, narzędzia MCP i agentów AI.",
            "en": "Your own remotes made of buttons that run processes, MCP tools and AI agents.",
        },
        "url": "https://github.com/XCalibrum/xbpm-pilot/releases/latest/download/xbpm-pilot.zip",
        "homepage": "https://github.com/XCalibrum/xbpm-pilot",
    },
    "tester": {
        "name": "Tester",
        "description": {
            "pl": "Testy wymagań: z wymagań powstają punkty, a ścieżka klikana na stronie albo w programie "
            "udowadnia, czy każdy działa.",
            "en": "Requirement tests: requirements become points, and a click path on a page or in a program "
            "proves whether each one works.",
        },
        "url": "https://github.com/XCalibrum/xbpm-tester/releases/latest/download/xbpm-tester.zip",
        "homepage": "https://github.com/XCalibrum/xbpm-tester",
    },
}


def _bad(message: str) -> DomainError:
    return DomainError("addons.invalid", message, status_code=422)


def _disabled(name: str) -> DomainError:
    return DomainError(
        "addons.disabled",
        f"Dodatek {name} jest wyłączony. Włączysz go w Ustawieniach, zakładka Dodatki.",
        status_code=409,
    )


def read_manifest(folder: Path) -> dict[str, Any]:
    try:
        data = json.loads((folder / "addon.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise _bad("Paczka nie ma poprawnego pliku addon.json.") from None
    if not isinstance(data, dict):
        raise _bad("Plik addon.json ma zły format.")
    if not ID.match(str(data.get("id", ""))) or not MODULE.match(str(data.get("module", ""))):
        raise _bad("W addon.json brakuje poprawnych pól id i module.")
    if data.get("api_version") != API_VERSION:
        raise _bad("Dodatek wymaga innej wersji XBPM. Zaktualizuj XBPM albo dodatek.")
    return data


def unpack(data: bytes, target: Path) -> None:
    """Rozpakowanie ZIP z ochroną przed ścieżkami poza katalog i zbyt dużą zawartością."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise _bad("To nie jest plik ZIP.") from None
    with archive:
        infos = archive.infolist()
        if len(infos) > MAX_FILES or sum(i.file_size for i in infos) > MAX_UNPACKED_BYTES:
            raise _bad("Paczka jest za duża.")
        root = target.resolve()
        for info in infos:
            if not (root / info.filename).resolve().is_relative_to(root):
                raise _bad("Paczka zawiera niedozwolone ścieżki.")
        archive.extractall(root)


def _pip_install(requirements: Path, target: Path) -> None:
    done = subprocess.run(  # noqa: S603 - plik wymagań pochodzi z paczki zainstalowanej przez administratora
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--upgrade",
            "--target",
            str(target),
            "-r",
            str(requirements),
        ],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=900,
    )
    if done.returncode:
        log.error("Instalacja bibliotek dodatku nieudana: %s", done.stderr[-4000:])
        raise DomainError(
            "addons.pip", "Nie udało się zainstalować bibliotek (szczegóły w logu serwera)."
        )


async def _download(url: str) -> bytes:
    data = bytearray()
    try:
        async with (
            httpx.AsyncClient(follow_redirects=True, timeout=60) as client,
            client.stream("GET", url) as response,
        ):
            response.raise_for_status()
            async for chunk in response.aiter_bytes():
                data += chunk
                if len(data) > MAX_ZIP_BYTES:
                    raise _bad("Paczka jest za duża.")
    except httpx.HTTPError:
        raise DomainError(
            "addons.download",
            "Nie udało się pobrać dodatku. Sprawdź dostęp do Internetu albo wgraj plik ZIP.",
            status_code=502,
        ) from None
    return bytes(data)


async def _latest(homepage: str) -> str | None:
    """Numer najnowszego wydania: GitHub przekierowuje ``releases/latest`` na adres ze znacznikiem, więc
    nie trzeba ani tokenu, ani pobierania paczki. ``None``, gdy nie da się sprawdzić."""
    try:
        async with httpx.AsyncClient(follow_redirects=False, timeout=5) as client:
            response = await client.head(f"{homepage}/releases/latest")
    except httpx.HTTPError:
        return None
    found = TAG.search(response.headers.get("location", ""))
    return found[1] if found else None


def _newer(latest: str, installed: str) -> bool:
    def key(version: str) -> list[int]:
        parts = [int(n) for n in re.findall(r"\d+", version)]
        while parts and not parts[-1]:  # 1.0 to to samo co 1.0.0
            parts.pop()
        return parts

    return key(latest) > key(installed)


@dataclass
class Loaded:
    manifest: dict[str, Any]
    router: APIRouter
    host: Host
    stamp: int


class Addons:
    def __init__(
        self,
        data_dir: Path,
        container: Callable[[], Any],
        *,
        pip: Callable[[Path, Path], None] = _pip_install,
        download: Callable[[str], Any] = _download,
        latest: Callable[[str], Any] = _latest,
    ) -> None:
        self.root = data_dir / "addons"
        self.data_root = data_dir / "addons-data"
        self._container = container
        self._pip = pip
        self._download = download
        self._latest = latest
        #: id dodatku -> (kiedy sprawdzone, numer najnowszego wydania albo None)
        self._releases: dict[str, tuple[float, str | None]] = {}
        self._loaded: dict[str, Loaded] = {}
        self._client_apps: dict[str, tuple[APIRouter, FastAPI]] = {}
        self._lock = asyncio.Lock()

    def folder(self, addon_id: str) -> Path:
        if not ID.match(addon_id):
            raise NotFound("dodatek", addon_id)
        return self.root / addon_id

    # -------------------------------------------------------- wyłączanie
    # Znacznik leży obok katalogu dodatku: przetrwa aktualizację i widzą go oba węzły.

    def _off_marker(self, addon_id: str) -> Path:
        return self.root / f".disabled-{self.folder(addon_id).name}"

    def enabled(self, addon_id: str) -> bool:
        return not self._off_marker(addon_id).exists()

    def _name(self, addon_id: str) -> str:
        try:
            return str(read_manifest(self.folder(addon_id)).get("name") or addon_id)
        except DomainError:
            return addon_id

    async def set_enabled(self, addon_id: str, enabled: bool) -> dict[str, Any]:
        """Wyłączenie zatrzymuje dodatek bez usuwania czegokolwiek. Włączenie, po którym dodatek
        się nie uruchamia, jest cofane."""
        folder = self.folder(addon_id)
        if not folder.is_dir():
            raise NotFound("dodatek", addon_id)
        async with self._lock:
            manifest = read_manifest(folder)
            marker = self._off_marker(addon_id)
            if not enabled:
                marker.touch()
                self._loaded.pop(addon_id, None)
                self._purge(str(manifest["module"]), folder)
                return manifest
            was_off = marker.exists()
            marker.unlink(missing_ok=True)
            try:
                self.load(addon_id)
            except DomainError:
                if was_off:
                    marker.touch()
                raise
        return manifest

    def blocked_server(self, server: Any) -> str | None:
        """Powód, dla którego serwera MCP nie wolno uruchomić: należy do wyłączonego dodatku, czyli
        któryś argument wskazuje plik w jego katalogu kodu albo danych."""
        if server.transport == "addon":
            addon_id = str(server.command or "")
            installed = bool(ID.match(addon_id)) and (self.root / addon_id / "addon.json").is_file()
            if installed and self.enabled(addon_id):
                return None
            return _disabled(self._name(addon_id) if installed else addon_id).message
        if server.transport != "stdio" or not self.root.is_dir():
            return None
        off = [m.name.removeprefix(".disabled-") for m in self.root.glob(".disabled-*")]
        for addon_id in off:
            homes = [(base / addon_id).resolve() for base in (self.root, self.data_root)]
            for arg in [server.command, *server.args]:
                path = Path(str(arg or ""))
                if path.is_absolute() and any(path.resolve().is_relative_to(h) for h in homes):
                    return _disabled(self._name(addon_id)).message
        return None

    def watch(self) -> Any:
        """Bariera na dane spoza firmy (A46) przebiegów tego węzła."""
        return self._container().services.watch

    def installed(self) -> list[dict[str, Any]]:
        out = []
        for folder in sorted(self.root.glob("*")) if self.root.is_dir() else []:
            if not ID.match(folder.name):
                continue
            try:
                out.append(read_manifest(folder))
            except DomainError:
                log.warning("Pomijam uszkodzony dodatek %s", folder.name)
        return out

    # -------------------------------------------------------- ładowanie

    def site(self, folder: Path) -> Path:
        """Biblioteki dodatku: ``<dodatek>/site``, a skompilowane (``site.txt``) w ``.sites/<id>/<nazwa>``."""
        marker = folder / "site.txt"
        if marker.is_file():
            return self.root / ".sites" / folder.name / Path(marker.read_text("utf-8").strip()).name
        return folder / "site"

    def _set_aside(self, addon_id: str, staging: Path) -> None:
        """Windows nie pozwala usunąć załadowanego modułu (``.pyd``), więc skompilowane biblioteki leżą poza
        katalogiem dodatku: aktualizacja i usunięcie nie muszą ich ruszać."""
        site = staging / "site"
        if not any(p.suffix in (".pyd", ".so", ".dylib") for p in site.rglob("*")):
            return
        name = uuid.uuid4().hex[:12]
        target = self.root / ".sites" / addon_id / name
        target.parent.mkdir(parents=True, exist_ok=True)
        site.rename(target)
        (staging / "site.txt").write_text(name, encoding="utf-8")

    def _drop_sites(self, addon_id: str, keep: Path | None = None) -> None:
        """Zajęte przez działający proces zostają do następnej aktualizacji albo usunięcia."""
        for old in (self.root / ".sites" / addon_id).glob("*"):
            if old != keep:
                shutil.rmtree(old, ignore_errors=True)

    def _purge(self, module: str, folder: Path) -> None:
        for name in [n for n in sys.modules if n == module or n.startswith(f"{module}.")]:
            del sys.modules[name]
        own = (str(folder / "python"), str(folder / "site"))
        aside = self.root / ".sites" / folder.name
        sys.path[:] = [x for x in sys.path if x not in own and Path(x).parent != aside]

    def load(self, addon_id: str, *, even_disabled: bool = False) -> Loaded:
        """``even_disabled``: tylko do sprzątania przy usuwaniu dodatku."""
        folder = self.folder(addon_id)
        marker = folder / "addon.json"
        if not marker.is_file():
            self._loaded.pop(addon_id, None)
            raise NotFound("dodatek", addon_id)
        if not even_disabled and not self.enabled(addon_id):
            # drugi węzeł dowiaduje się o wyłączeniu tutaj
            if self._loaded.pop(addon_id, None):
                self._purge(str(read_manifest(folder)["module"]), folder)
            raise _disabled(self._name(addon_id))
        stamp = marker.stat().st_mtime_ns
        current = self._loaded.get(addon_id)
        if current and current.stamp == stamp:
            return current
        manifest = read_manifest(folder)
        module = str(manifest["module"])
        self._purge(module, folder)
        # na końcu ścieżki: biblioteki XBPM mają pierwszeństwo
        sys.path += [str(folder / "python"), str(self.site(folder))]
        importlib.invalidate_caches()
        data = self.data_root / addon_id
        data.mkdir(parents=True, exist_ok=True)
        host = Host(addon_id, data, self._container)
        try:
            router = importlib.import_module(module).create(host)
        except Exception:
            log.exception("Nie udało się uruchomić dodatku %s", addon_id)
            raise DomainError(
                "addons.load", "Dodatek nie uruchomił się (szczegóły w logu serwera)."
            ) from None
        loaded = Loaded(manifest, router, host, stamp)
        self._loaded[addon_id] = loaded
        return loaded

    # -------------------------------------------------------- trasy dla aplikacji

    def client_app(self, addon_id: str) -> FastAPI | None:
        """Osobna aplikacja z samym ``router.client_api`` dodatku (``addons/client.py``). ``None``, gdy dodatku nie
        ma, jest wyłączony, nie uruchamia się albo nie ma tras dla aplikacji."""
        try:
            router = self.load(addon_id).router
        except DomainError:
            return None
        routes = getattr(router, "client_api", None)
        if routes is None:
            return None
        cached = self._client_apps.get(addon_id)
        if cached is None or cached[0] is not routes:
            sub = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
            install_error_handlers(sub)
            sub.include_router(routes)
            cached = self._client_apps[addon_id] = (routes, sub)
        return cached[1]

    # -------------------------------------------------------- zdarzenia dla usług wyzwalających

    def version(self, addon_id: str) -> str:
        """Znacznik zainstalowanej wersji (pusty, gdy dodatku nie ma)."""
        try:
            return str((self.folder(addon_id) / "addon.json").stat().st_mtime_ns)
        except (OSError, NotFound):
            return ""

    def trigger_stream(
        self, addon_id: str, source: dict[str, Any]
    ) -> AsyncGenerator[dict[str, Any] | None, None]:
        stream = getattr(self.load(addon_id).router, "trigger_stream", None)
        if stream is None:
            raise _bad("Dodatek nie obsługuje już zdarzeń.")
        return stream(source)  # type: ignore[no-any-return]

    # -------------------------------------------------------- narzędzia dla agentów

    def agent_tools(self) -> list[tuple[str, dict[str, Any]]]:
        """``router.agent_tools`` zainstalowanych dodatków (opis: ``modules/builder/addon_tools.py``)."""
        out = []
        for manifest in self.installed():
            try:
                router = self.load(str(manifest["id"])).router
            except DomainError:
                continue  # uszkodzony dodatek nie zatrzymuje przebiegów agentów
            if declared := getattr(router, "agent_tools", None):
                out.append((str(manifest["id"]), declared))
        return out

    # -------------------------------------------------------- poświadczenia

    async def guest_subject(self, s: Any, addon_id: str, item_id: str) -> dict[str, Any] | None:
        """``router.guest_subjects(s, id)`` dodatku: element z gośćmi (``owner_id``, ``name``, ``path``, ``external``)."""
        try:
            router = self.load(addon_id).router
        except DomainError:  # nie ma dodatku albo jest wyłączony
            return None
        find = getattr(router, "guest_subjects", None)
        found: dict[str, Any] | None = await find(s, item_id) if find else None
        return found

    async def field_owner(self, s: Any, addon_id: str, item_id: str) -> str | None:
        """``router.field_owners(s, id)`` dodatku: właściciel elementu z tekstami w innych językach."""
        try:
            router = self.load(addon_id).router
        except DomainError:  # nie ma dodatku albo jest wyłączony
            return None
        find = getattr(router, "field_owners", None)
        owner: str | None = await find(s, item_id) if find else None
        return owner

    # -------------------------------------------------------- klocki stron (moduł ``pages``)
    # ``router.page_blocks = {"<klocek>": {"label": {"pl", "en"}, "hint": {"pl", "en"}, "choices": fn, "allowed": fn,
    # "open": fn}}``. ``open(s, id)`` oddaje token publicznej strony dodatku, klocek rysuje jego ``web/public.js``.

    def _page_block(self, addon_id: str, block: str) -> dict[str, Any]:
        loaded = self.load(addon_id)
        found: dict[str, Any] | None = getattr(loaded.router, "page_blocks", {}).get(block)
        if found is None or loaded.manifest.get("public") is not True:
            raise NotFound("klocek dodatku", f"{addon_id}.{block}")
        return found

    def page_blocks(self) -> list[dict[str, Any]]:
        out = []
        for manifest in self.installed():
            try:
                loaded = self.load(str(manifest["id"]))
            except DomainError:
                continue
            if loaded.manifest.get("public") is not True:
                continue
            for name, block in getattr(loaded.router, "page_blocks", {}).items():
                out.append(
                    {
                        "addon_id": str(manifest["id"]),
                        "block": name,
                        "label": block["label"],
                        "hint": block.get("hint", {}),
                    }
                )
        return out

    async def page_block_choices(
        self,
        s: Any,
        actor: Any,
        addon_id: str,
        block: str,
        *,
        q: str,
        ids: list[str],
        limit: int,
        offset: int,
    ) -> dict[str, Any]:
        found: dict[str, Any] = await self._page_block(addon_id, block)["choices"](
            s, actor, q=q, ids=ids, limit=limit, offset=offset
        )
        return found

    async def page_block_allowed(
        self, s: Any, actor: Any, addon_id: str, block: str, item_id: str
    ) -> bool:
        return await self._page_block(addon_id, block)["allowed"](s, actor, item_id) is True

    async def page_block_open(self, s: Any, addon_id: str, block: str, item_id: str) -> str | None:
        token: str | None = await self._page_block(addon_id, block)["open"](s, item_id)
        return token

    # -------------------------------------------------------- łączniki usług (moduł ``services``)

    def connectors(self) -> dict[str, Any]:
        """``router.connectors()`` włączonych dodatków: systemy, z którymi można założyć usługę zewnętrzną
        (opis: ``modules/services/connectors.py``). Klucz to ``<dodatek>.<rodzaj>``."""
        out: dict[str, Any] = {}
        for manifest in self.installed():
            addon_id = str(manifest["id"])
            try:
                declared = getattr(self.load(addon_id).router, "connectors", None)
            except DomainError:
                continue
            if declared is not None:
                out.update({f"{addon_id}.{kind}": c for kind, c in declared().items()})
        return out

    def object_interface(self) -> Any | None:
        """``router.object_interface`` pierwszego włączonego dodatku, który go ma: operacje zwykłej usługi jako źródło
        obiektu zewnętrznego (opis: ``modules/services/interfaces.py``)."""
        for manifest in self.installed():
            try:
                found = getattr(self.load(str(manifest["id"])).router, "object_interface", None)
            except DomainError:
                continue
            if found is not None:
                return found
        return None

    def read_aloud(self) -> Any | None:
        """``router.read_aloud`` pierwszego włączonego dodatku, który go ma: odsłuch tekstów platformy (kroki
        „Prezentuj” przewodników). ``available(język) -> bool`` i ``say(tekst, język) -> WAV``."""
        for manifest in self.installed():
            try:
                found = getattr(self.load(str(manifest["id"])).router, "read_aloud", None)
            except DomainError:
                continue
            if found is not None:
                return found
        return None

    async def credential_usage(self, s: Any, credential_id: str) -> list[str]:
        """``router.credential_usage(s, id)`` włączonych dodatków: gdzie poświadczenie jest używane
        (blokuje usunięcie)."""
        out: list[str] = []
        for manifest in self.installed():
            try:
                router = self.load(str(manifest["id"])).router
            except DomainError:
                continue
            if check := getattr(router, "credential_usage", None):
                # użycie bez adresu (starszy dodatek) prowadzi do widoku dodatku albo do Ustawień
                home = (
                    f"/addons/{manifest['id']}" if manifest.get("menu") else "/settings?tab=addons"
                )
                out += [
                    u if hasattr(u, "to") else UsageRef(u, home)
                    for u in await check(s, credential_id)
                ]
        return out

    # -------------------------------------------------------- udostępnianie

    def share_kind(self, kind: str) -> sharing.External:
        """``x.<dodatek>.<nazwa>``: rodzaj z ``router.share_kinds`` dodatku, np.
        ``{"item": {"label": "element", "get": fn, "set_visibility": fn}}``. ``get(id)`` oddaje
        ``{"owner_id", "name", "visibility"}`` albo ``None``."""
        parts = kind.split(".")
        if len(parts) != 3 or f"{parts[0]}." != sharing.EXTERNAL_PREFIX:
            raise NotFound("rodzaj elementu", kind)
        try:
            router = self.load(parts[1]).router
        except DomainError:
            raise NotFound("rodzaj elementu", kind) from None
        entry = getattr(router, "share_kinds", {}).get(parts[2])
        if entry is None:
            raise NotFound("rodzaj elementu", kind)

        async def get(item_id: str) -> sharing.ExternalItem | None:
            found = await entry["get"](item_id)
            if found is None:
                return None
            return sharing.ExternalItem(
                item_id, found["owner_id"], found["name"], found["visibility"]
            )

        return sharing.External(
            str(entry["label"]), get, entry["set_visibility"], entry.get("find")
        )

    # -------------------------------------------------------- instalacja

    def _install_sync(self, data: bytes, expected: str | None) -> dict[str, Any]:
        staging = self.root / ".staging"
        shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir(parents=True)
        try:
            unpack(data, staging)
            manifest = read_manifest(staging)
            addon_id = str(manifest["id"])
            if expected and addon_id != expected:
                raise _bad("W paczce jest inny dodatek.")
            requirements = staging / "requirements.txt"
            if requirements.is_file():
                self._pip(requirements, staging / "site")
                self._set_aside(addon_id, staging)
            target = self.folder(addon_id)
            self._purge(str(manifest["module"]), target)
            old = self.root / f".old-{addon_id}"
            shutil.rmtree(old, ignore_errors=True)
            if target.exists():
                target.rename(old)
            staging.rename(target)
            shutil.rmtree(old, ignore_errors=True)
            self._drop_sites(addon_id, keep=self.site(target))
            self._loaded.pop(addon_id, None)
            return manifest
        finally:
            shutil.rmtree(staging, ignore_errors=True)

    async def install_zip(self, data: bytes, expected: str | None = None) -> dict[str, Any]:
        if len(data) > MAX_ZIP_BYTES:
            raise _bad("Paczka jest za duża.")
        async with self._lock:
            manifest = await asyncio.to_thread(self._install_sync, data, expected)
            if self.enabled(str(manifest["id"])):  # aktualizacja wyłączonego zostawia go wyłączonym
                self.load(str(manifest["id"]))  # od razu widać, czy dodatek się uruchamia
        return manifest

    async def install_from_catalog(self, addon_id: str) -> dict[str, Any]:
        entry = CATALOG.get(addon_id)
        if entry is None:
            raise NotFound("dodatek", addon_id)
        manifest = await self.install_zip(await self._download(str(entry["url"])), addon_id)
        self._releases.pop(addon_id, None)  # mogło wyjść wydanie nowsze niż zapamiętane
        return manifest

    async def _release(self, addon_id: str) -> str | None:
        cached = self._releases.get(addon_id)
        if cached and time.monotonic() - cached[0] < (LATEST_TTL if cached[1] else LATEST_RETRY):
            return cached[1]
        found: str | None = await self._latest(str(CATALOG[addon_id]["homepage"]))
        self._releases[addon_id] = (time.monotonic(), found)
        return found

    async def updates(self) -> dict[str, dict[str, Any]]:
        """Najnowsze wydania zainstalowanych dodatków z katalogu. Bez wpisu: nie udało się sprawdzić."""
        have = {str(m["id"]): str(m.get("version", "")) for m in self.installed()}
        ids = [i for i in have if i in CATALOG]
        found = await asyncio.gather(*(self._release(i) for i in ids))
        return {
            i: {"latest": v, "newer": _newer(v, have[i])}
            for i, v in zip(ids, found, strict=True)
            if v
        }

    async def remove(self, addon_id: str) -> None:
        folder = self.folder(addon_id)
        if not folder.is_dir():
            raise NotFound("dodatek", addon_id)
        async with self._lock:
            manifest = read_manifest(folder)
            self._loaded.pop(addon_id, None)
            self._purge(str(manifest["module"]), folder)
            await asyncio.to_thread(shutil.rmtree, folder)
            await asyncio.to_thread(self._drop_sites, addon_id)
            self._off_marker(addon_id).unlink(missing_ok=True)
