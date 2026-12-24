# SPDX-License-Identifier: LicenseRef-ABPM
"""XBPM Voice: dyktowanie po polsku (i w 24 innych językach) modelem uruchomionym na serwerze XBPM.

Model: NVIDIA Parakeet TDT 0.6B v3 (CC BY 4.0, eksport ONNX int8, biblioteka ``onnx-asr``, MIT). Dodatek instaluje
administrator: biblioteki trafiają do ``<data_dir>/voice/site`` (nie do środowiska aplikacji), model do
``<data_dir>/voice/model``. Nagranie nie opuszcza serwera i nigdzie nie jest zapisywane.
"""

from __future__ import annotations

import asyncio
import importlib
import io
import logging
import shutil
import subprocess
import sys
import wave
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.core.errors import DomainError

log = logging.getLogger("abpm.voice")

MODEL = "nemo-parakeet-tdt-0.6b-v3"
MODEL_LABEL = "NVIDIA Parakeet TDT 0.6B v3 (CC BY 4.0)"
PACKAGE = "onnx-asr[cpu,hub]==0.13.0"
DOWNLOAD_MB = 800
SAMPLE_RATE = 16_000
MAX_SECONDS = 120
MAX_BYTES = 44 + MAX_SECONDS * SAMPLE_RATE * 2 + 4096


Recognizer = Callable[[bytes], str]


def _pip_install(target: Path) -> None:
    done = subprocess.run(  # noqa: S603 - stałe argumenty, żadnych danych od użytkownika
        [sys.executable, "-m", "pip", "install", "--upgrade", "--target", str(target), PACKAGE],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=1800,
    )
    if done.returncode:
        log.error("Instalacja bibliotek dyktowania nieudana: %s", done.stderr[-4000:])
        raise DomainError(
            "voice.pip",
            "Nie udało się zainstalować bibliotek (szczegóły w logu serwera).",
        )


def _load(site: Path, model_dir: Path) -> Recognizer:
    """Rozpoznawanie próbek PCM16 modelem z ``model_dir``; katalog, którego jeszcze nie ma, jest pobierany."""
    if str(site) not in sys.path:
        sys.path.append(str(site))  # na końcu: biblioteki aplikacji mają pierwszeństwo
        importlib.invalidate_caches()
    onnx_asr = importlib.import_module("onnx_asr")
    model = onnx_asr.load_model(MODEL, model_dir, quantization="int8")
    numpy = importlib.import_module("numpy")

    def recognize(frames: bytes) -> str:
        samples = numpy.frombuffer(frames, dtype="<i2").astype("float32") / 32768.0
        return str(model.recognize(samples, sample_rate=SAMPLE_RATE))

    return recognize


def read_wav(data: bytes) -> Any:
    """Próbki z WAV 16 kHz mono PCM16 (tak nagrywa przeglądarka)."""
    try:
        with wave.open(io.BytesIO(data)) as w:
            if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (SAMPLE_RATE, 1, 2):
                raise wave.Error("format")
            frames = w.readframes(w.getnframes())
    except (wave.Error, EOFError):
        raise DomainError(
            "voice.format", "Nagranie ma zły format (WAV 16 kHz mono).", status_code=422
        ) from None
    if len(frames) > MAX_SECONDS * SAMPLE_RATE * 2:
        raise DomainError(
            "voice.too_long", f"Nagranie może mieć najwyżej {MAX_SECONDS} s.", status_code=422
        )
    return frames


class Voice:
    def __init__(
        self,
        data_dir: Path,
        *,
        install: Callable[[Path], None] = _pip_install,
        load: Callable[[Path, Path], Recognizer] = _load,
    ) -> None:
        self.root = data_dir / "voice"
        self.site = self.root / "site"
        self.model_dir = self.root / "model"
        self._install = install
        self._load = load
        self._model: Recognizer | None = None
        self._lock = asyncio.Lock()
        self._job: asyncio.Task[None] | None = None
        self.error = ""

    @property
    def installed(self) -> bool:
        return (self.root / "installed").is_file()

    def status(self) -> dict[str, Any]:
        return {
            "installed": self.installed,
            "installing": self._job is not None and not self._job.done(),
            "error": self.error,
            "model": MODEL_LABEL,
            "download_mb": DOWNLOAD_MB,
            "max_seconds": MAX_SECONDS,
        }

    def install(self) -> None:
        """Instalacja w tle: postęp pokazuje ``status``."""
        if self.installed or (self._job is not None and not self._job.done()):
            return
        self.error = ""
        self._job = asyncio.create_task(self._run_install())

    async def wait(self) -> None:
        if self._job is not None:
            await self._job

    def _install_sync(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self._install(self.site)
        staging = self.root / "model.part"
        shutil.rmtree(staging, ignore_errors=True)
        self._load(self.site, staging)  # pobiera model i sprawdza, że się ładuje
        shutil.rmtree(self.model_dir, ignore_errors=True)
        staging.rename(self.model_dir)
        (self.root / "installed").write_text(MODEL, encoding="utf-8")

    async def _run_install(self) -> None:
        try:
            await asyncio.to_thread(self._install_sync)
        except DomainError as exc:
            self.error = exc.message
        except Exception:
            log.exception("Instalacja dyktowania nieudana")
            self.error = "Instalacja nie powiodła się (szczegóły w logu serwera)."

    async def remove(self) -> None:
        if self._job is not None and not self._job.done():
            raise DomainError("voice.busy", "Instalacja jeszcze trwa.", status_code=409)
        async with self._lock:
            self._model = None
            (self.root / "installed").unlink(missing_ok=True)
            # biblioteki zostają: załadowanych plików nie da się usunąć z działającego procesu (Windows)
            await asyncio.to_thread(shutil.rmtree, self.model_dir, True)

    def _recognize(self, frames: bytes) -> str:
        if self._model is None:
            self._model = self._load(self.site, self.model_dir)
        return self._model(frames).strip()

    async def transcribe(self, data: bytes) -> str:
        if not self.installed:
            raise DomainError(
                "voice.missing", "Dyktowanie nie jest zainstalowane.", status_code=409
            )
        frames = read_wav(data)
        if not frames:
            return ""
        async with self._lock:  # jeden model w pamięci, nagrania po kolei
            return await asyncio.to_thread(self._recognize, frames)
