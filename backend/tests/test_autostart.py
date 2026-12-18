# SPDX-License-Identifier: LicenseRef-ABPM
"""Autostart po restarcie komputera: tylko instalacja z kreatora, stan z systemu, zmiana wymaga server.execute."""

from __future__ import annotations

from pathlib import Path

from app import autostart, updates


def _installed(root: Path) -> None:
    (root / "installer").mkdir()
    (root / "installer" / "install.mjs").write_text("//")
    (root / "xbpm.env").write_text("XBPM_MODE=app")


async def test_status_unsupported_without_installer(client, monkeypatch, tmp_path: Path):
    monkeypatch.setattr(updates, "ROOT", tmp_path)
    r = await client.get("/api/autostart")
    assert r.status_code == 200
    assert r.json() == {"supported": False, "enabled": False, "kind": None, "note": None}
    assert (await client.put("/api/autostart", json={"enabled": True})).status_code == 409


async def test_status_and_change_use_installer_script(client, monkeypatch, tmp_path: Path):
    _installed(tmp_path)
    monkeypatch.setattr(updates, "ROOT", tmp_path)
    calls: list[str] = []

    def fake_run(action: str):
        calls.append(action)
        on = action == "on"
        return {"enabled": on, "kind": "task" if on else None, "note": None}

    monkeypatch.setattr(autostart, "_run", fake_run)
    r = await client.get("/api/autostart")
    assert r.json()["supported"] is True and calls == ["status"]
    r = await client.put("/api/autostart", json={"enabled": True})
    assert r.status_code == 200, r.text
    assert r.json() == {"supported": True, "enabled": True, "kind": "task", "note": None}
    r = await client.put("/api/autostart", json={"enabled": False})
    assert r.json()["enabled"] is False and calls == ["status", "on", "off"]
