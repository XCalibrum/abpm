# SPDX-License-Identifier: LicenseRef-ABPM
"""Dyktowanie: instalacja w tle, rozpoznawanie, błędy. Bez pobierania prawdziwego modelu."""

from __future__ import annotations

import io
import wave
from pathlib import Path

from modules.voice import Voice


def _recognize(frames: bytes) -> str:
    return f" {len(frames) // 2} próbek "


def _fake(client, tmp_path: Path, *, fail: bool = False) -> Voice:
    def load(_site: Path, model_dir: Path):  # type: ignore[no-untyped-def]
        if fail:
            raise RuntimeError("brak sieci")
        model_dir.mkdir(parents=True, exist_ok=True)
        return _recognize

    app = client._transport.app
    app.state.voice = Voice(tmp_path, install=lambda site: None, load=load)
    return app.state.voice


def _wav(seconds: float = 0.1, rate: int = 16_000) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(rate * seconds))
    return out.getvalue()


async def test_install_then_transcribe_then_remove(client, tmp_path):
    voice = _fake(client, tmp_path)
    assert (await client.get("/api/voice/status")).json()["installed"] is False
    r = await client.post("/api/voice/transcribe", content=_wav())
    assert r.status_code == 409, r.text

    assert (await client.post("/api/voice/install")).status_code == 202
    await voice.wait()
    assert (await client.get("/api/voice/status")).json()["installed"] is True

    r = await client.post("/api/voice/transcribe", content=_wav())
    assert r.json() == {"text": "1600 próbek"}

    assert (await client.delete("/api/voice/install")).json()["installed"] is False
    assert not (tmp_path / "voice" / "model").exists()


async def test_wrong_format_and_too_long_recording(client, tmp_path):
    voice = _fake(client, tmp_path)
    await client.post("/api/voice/install")
    await voice.wait()
    assert (await client.post("/api/voice/transcribe", content=b"abc")).status_code == 422
    assert (await client.post("/api/voice/transcribe", content=_wav(rate=8000))).status_code == 422
    assert (await client.post("/api/voice/transcribe", content=_wav(seconds=121))).status_code in (
        413,
        422,
    )


async def test_failed_install_reports_error(client, tmp_path):
    voice = _fake(client, tmp_path, fail=True)
    await client.post("/api/voice/install")
    await voice.wait()
    status = (await client.get("/api/voice/status")).json()
    assert status["installed"] is False and status["error"]
