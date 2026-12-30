# SPDX-License-Identifier: LicenseRef-ABPM
"""Wersjonowanie z liczby commitów i aktualizacja ze źródeł (archiwum zbudowane w teście, bez sieci)."""

from __future__ import annotations

import io
import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app import updates, version
from app.core.config import Settings
from app.core.errors import DomainError


def test_version_steps_every_ten_hundred_and_thousand_commits():
    assert version.version_for(0) == "0.0.1"
    assert version.version_for(9) == "0.0.1"
    assert version.version_for(10) == "0.0.2"
    assert version.version_for(90) == "0.1.0"
    assert version.version_for(100) == "0.1.1"
    assert version.version_for(990) == "1.0.0"
    assert version.version_for(1000) == "1.0.1"


def test_history_has_both_languages_and_current_is_latest():
    rows = version.entries()
    assert rows[0]["version"] == version.VERSION
    assert all(r["pl"].strip() and r["en"].strip() for r in rows)
    assert version.parse("0.0.10") > version.parse("0.0.9")


def _zip(version_commits: int, files: dict[str, str]) -> bytes:
    data = {
        "history": [
            {"commits": c, "date": "2027-01-01", "pl": "zmiana", "en": "change"}
            for c in (0, version_commits)
        ]
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("abpm-main/backend/app/versions.json", json.dumps(data))
        for name, content in files.items():
            z.writestr(f"abpm-main/{name}", content)
    return buf.getvalue()


async def test_check_reports_newer_versions(monkeypatch):
    remote = json.dumps(
        {
            "history": [
                {"commits": 0, "date": "d", "pl": "a", "en": "a"},
                {"commits": 5000, "date": "d", "pl": "b", "en": "b"},
            ]
        }
    )

    async def fake_get(url, headers, *, limit):
        assert url.startswith("https://raw.githubusercontent.com/XCalibrum/abpm/main/")
        return remote.encode()

    monkeypatch.setattr(updates, "_get", fake_get)
    info = await updates.check(Settings())
    assert info["available"] is True
    assert info["latest"] == "5.0.1"
    assert [c["version"] for c in info["changes"]] == ["5.0.1"]


async def test_bad_repository_name_is_rejected():
    with pytest.raises(DomainError) as exc:
        await updates.check(Settings(update_repo="x; rm -rf /"))
    assert exc.value.code == "update.bad_source"


async def test_apply_copies_files_but_keeps_instance_data(monkeypatch, tmp_path: Path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "dev.mjs").write_text("old")
    (tmp_path / "backend" / "app").mkdir(parents=True)
    (tmp_path / "backend" / "var").mkdir()
    (tmp_path / "backend" / "var" / "abpm.db").write_text("moje dane")
    (tmp_path / ".env").write_text("SEKRET=1")
    blob = _zip(
        5000,
        {
            "scripts/dev.mjs": "new",
            "backend/var/abpm.db": "nadpisane",
            ".env": "nadpisane",
            "backend/app/nowy.py": "x = 1\n",
            "../evil.txt": "x",
        },
    )

    async def fake_get(url, headers, *, limit):
        if "raw.githubusercontent.com" in url:
            return zipfile.ZipFile(io.BytesIO(blob)).read("abpm-main/backend/app/versions.json")
        return blob

    ran: list[list[str]] = []
    monkeypatch.setattr(updates, "ROOT", tmp_path)
    monkeypatch.setattr(updates, "_get", fake_get)
    monkeypatch.setattr(updates, "_run", lambda command, cwd, what: ran.append(command))
    with pytest.raises(DomainError) as exc:
        await updates.apply(Settings())
    assert exc.value.code == "update.failed"  # ścieżka z ".." w archiwum
    assert (tmp_path / "scripts" / "dev.mjs").read_text() == "old"

    blob = _zip(
        5000,
        {
            "scripts/dev.mjs": "new",
            "backend/var/abpm.db": "x",
            ".env": "x",
            "backend/app/nowy.py": "x = 1\n",
        },
    )
    result = await updates.apply(Settings())
    assert result["restart_required"] is True
    assert (tmp_path / "scripts" / "dev.mjs").read_text() == "new"
    assert (tmp_path / "backend" / "app" / "nowy.py").is_file()
    assert (tmp_path / "backend" / "var" / "abpm.db").read_text() == "moje dane"
    assert (tmp_path / ".env").read_text() == "SEKRET=1"
    assert any("alembic" in part for command in ran for part in command)


async def test_update_api_needs_settings_permission(client, monkeypatch):
    async def fake_check(settings):
        return {"current": "0.0.1", "latest": "0.0.1", "available": False, "changes": []}

    monkeypatch.setattr(updates, "check", fake_check)
    r = await client.get("/api/update")
    assert r.status_code == 200
    assert r.json()["available"] is False


def _installed(root: Path) -> None:
    (root / "installer").mkdir()
    (root / "installer" / "install.mjs").write_text("//")
    (root / "xbpm.env").write_text("XBPM_MODE=app")


async def test_archive_upload_starts_installer_update(client, monkeypatch, tmp_path: Path):
    _installed(tmp_path)
    started: list[Path] = []
    monkeypatch.setattr(updates, "ROOT", tmp_path)
    monkeypatch.setattr(updates, "start_installer_update", lambda file: started.append(file))
    monkeypatch.setattr(Settings, "data_dir", str(tmp_path / "data"), raising=False)
    blob = _zip(5000, {"installer/install.mjs": "//"})
    r = await client.post("/api/update/archive", files={"file": ("xbpm.zip", blob)})
    assert r.status_code == 202, r.text
    assert r.json()["restarting"] is True
    assert len(started) == 1 and started[0].read_bytes() == blob

    bad = await client.post("/api/update/archive", files={"file": ("x.zip", b"to nie zip")})
    assert bad.status_code == 422
    assert len(started) == 1


async def test_archive_upload_needs_installer_install(client, monkeypatch, tmp_path: Path):
    monkeypatch.setattr(updates, "ROOT", tmp_path)
    r = await client.post("/api/update/archive", files={"file": ("xbpm.zip", b"x")})
    assert r.status_code == 409


async def test_github_update_goes_through_installer_when_installed(monkeypatch, tmp_path: Path):
    _installed(tmp_path)
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "dev.mjs").write_text("old")
    (tmp_path / "backend" / "app").mkdir(parents=True)
    blob = _zip(5000, {"scripts/dev.mjs": "new"})

    async def fake_get(url, headers, *, limit):
        if "raw.githubusercontent.com" in url:
            return zipfile.ZipFile(io.BytesIO(blob)).read("abpm-main/backend/app/versions.json")
        return blob

    started: list[Path] = []
    monkeypatch.setattr(updates, "ROOT", tmp_path)
    monkeypatch.setattr(updates, "_get", fake_get)
    monkeypatch.setattr(updates, "start_installer_update", lambda file: started.append(file))
    settings = Settings(data_dir=str(tmp_path / "data"))
    result = await updates.apply(settings)
    assert result["restarting"] is True
    assert (
        tmp_path / "scripts" / "dev.mjs"
    ).read_text() == "old"  # podmienia instalator, nie ta ścieżka
    assert started and started[0].read_bytes() == blob


def test_status_reads_installer_file_and_drops_abandoned_run(tmp_path):
    settings = Settings(data_dir=str(tmp_path))
    file = tmp_path / "update-status.json"
    assert updates.status(settings) == {"state": "idle"}
    now = datetime.now(UTC).isoformat()
    file.write_text(json.dumps({"state": "running", "step": "node", "at": now}), encoding="utf-8")
    assert updates.status(settings) == {"state": "running", "step": "node"}
    old = "2020-01-01T00:00:00.000Z"
    file.write_text(json.dumps({"state": "running", "at": old}), encoding="utf-8")
    assert updates.status(settings) == {"state": "idle"}
    file.write_text(
        json.dumps({"state": "failed", "code": "node_old", "at": old}), encoding="utf-8"
    )
    assert updates.status(settings) == {"state": "failed", "code": "node_old"}
    file.write_text("{", encoding="utf-8")
    assert updates.status(settings) == {"state": "idle"}
