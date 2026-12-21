# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from modules.chat import safe_name
from modules.runtime import ClaudeCliRuntime
from modules.settings.registry import CLAUDE_CLI_PATH

FAKE = Path(__file__).parents[2] / "runtime" / "tests" / "fake_claude.py"


@pytest.fixture
def fake_cli(container):
    container.runs.runtime = ClaudeCliRuntime([sys.executable, str(FAKE)])
    return container.runs


async def _agent(client, files: bool = False) -> str:
    suffix = "z plikami" if files else "bez plików"
    r = await client.post("/api/agents", json={"name": f"Rozmówca {suffix}"})
    agent = r.json()["id"]
    if files:
        skill = await client.post(
            "/api/skills", json={"name": "Czytelnik", "builtin_tools": ["files_read"]}
        )
        spec = {**r.json()["spec"], "skills": [skill.json()["id"]]}
        assert (await client.put(f"/api/agents/{agent}", json=spec)).status_code == 200
    return agent


async def _conversation(client, files: bool = False) -> dict:
    agent = await _agent(client, files)
    r = await client.post(f"/api/agents/{agent}/conversations", json={})
    assert r.status_code == 201, r.text
    return r.json()


async def _send(client, runs, conv_id, text, attachment_ids=()):
    r = await client.post(
        f"/api/conversations/{conv_id}/messages",
        json={"text": text, "attachment_ids": list(attachment_ids)},
    )
    assert r.status_code == 201, r.text
    await runs.wait(r.json()["id"])
    return r.json()


def _call(container, conv_id) -> dict:
    path = Path(container.settings.data_dir) / "runs" / conv_id / ".fake_call.json"
    return json.loads(path.read_text(encoding="utf-8"))


async def test_conversation_keeps_one_cli_session_and_workdir(client, container, fake_cli):
    conv = await _conversation(client)
    assert conv["title"] == "Nowa rozmowa" and conv["messages"] == []
    await _send(client, fake_cli, conv["id"], "Cześć, sprawdź UUID\nszczegóły")
    first = _call(container, conv["id"])["argv"]
    session = first[first.index("--session-id") + 1]
    await _send(client, fake_cli, conv["id"], "A teraz podsumuj")
    second = _call(container, conv["id"])["argv"]
    assert second[second.index("--resume") + 1] == session and "--session-id" not in second
    detail = (await client.get(f"/api/conversations/{conv['id']}")).json()
    assert detail["title"] == "Cześć, sprawdź UUID"
    assert [m["prompt"] for m in detail["messages"]] == [
        "Cześć, sprawdź UUID\nszczegóły",
        "A teraz podsumuj",
    ]
    assert all(m["status"] == "succeeded" and m["result_text"] for m in detail["messages"])
    agent_id = conv["agent_id"]
    listing = (await client.get(f"/api/agents/{agent_id}/conversations")).json()["items"]
    assert [c["id"] for c in listing] == [conv["id"]]


async def test_no_resume_when_cli_never_started_the_session(client, container, tmp_path):
    container.runs.runtime = None
    await client.put(
        f"/api/settings/{CLAUDE_CLI_PATH}", json={"value": str(tmp_path / "claude.exe")}
    )
    conv = await _conversation(client)
    failed = await _send(client, container.runs, conv["id"], "Pierwsza")
    assert (await client.get(f"/api/runs/{failed['id']}")).json()["status"] == "failed"
    container.runs.runtime = ClaudeCliRuntime([sys.executable, str(FAKE)])
    await _send(client, container.runs, conv["id"], "Druga")
    argv = _call(container, conv["id"])["argv"]
    assert "--session-id" in argv and "--resume" not in argv


async def test_busy_conversation_refuses_second_message(client, fake_cli):
    conv = await _conversation(client)
    r = await client.post(f"/api/conversations/{conv['id']}/messages", json={"text": "SLEEP"})
    run_id = r.json()["id"]
    r2 = await client.post(f"/api/conversations/{conv['id']}/messages", json={"text": "Jeszcze"})
    assert r2.status_code == 409 and "jeszcze odpowiada" in r2.json()["error"]["message"]
    await client.post(f"/api/runs/{run_id}/cancel")
    await fake_cli.wait(run_id)
    assert (
        await client.post(f"/api/conversations/{conv['id']}/messages", json={"text": ""})
    ).status_code == 422


async def test_attachments_are_stored_safely_and_sent_with_read_tool(client, container, fake_cli):
    conv = await _conversation(client, files=True)
    up = await client.post(
        f"/api/conversations/{conv['id']}/attachments",
        files={"file": ("../../wymagania.txt", b"Wymaganie: logowanie", "text/plain")},
    )
    assert up.status_code == 201, up.text
    att = up.json()
    assert att["name"] == "wymagania.txt" and att["run_id"] is None
    dup = (
        await client.post(
            f"/api/conversations/{conv['id']}/attachments",
            files={"file": ("wymagania.txt", b"x", "text/plain")},
        )
    ).json()
    assert dup["name"] == "wymagania (2).txt"
    assert (
        await client.delete(f"/api/conversations/{conv['id']}/attachments/{dup['id']}")
    ).status_code == 204
    stored = (
        Path(container.settings.data_dir) / "runs" / conv["id"] / "attachments" / "wymagania.txt"
    )
    assert stored.read_text(encoding="utf-8") == "Wymaganie: logowanie"

    msg = await _send(client, fake_cli, conv["id"], "Przeanalizuj", [att["id"]])
    call = _call(container, conv["id"])
    assert "attachments/wymagania.txt" in call["prompt"]
    assert "Read" in call["argv"][call["argv"].index("--tools") + 1].split(",")
    detail = (await client.get(f"/api/conversations/{conv['id']}")).json()
    assert (
        detail["messages"][0]["attachments"][0]["name"] == "wymagania.txt"
        and detail["pending_attachments"] == []
    )
    assert msg["conversation_id"] == conv["id"]
    r = await client.delete(f"/api/conversations/{conv['id']}/attachments/{att['id']}")
    assert r.status_code == 409


async def test_attachment_limit_and_delete_conversation_removes_files(
    client, container, fake_cli, monkeypatch
):
    from modules.chat import service

    monkeypatch.setattr(service, "MAX_ATTACHMENT_BYTES", 10)
    conv = await _conversation(client, files=True)
    r = await client.post(
        f"/api/conversations/{conv['id']}/attachments",
        files={"file": ("duzy.bin", b"x" * 11, "application/octet-stream")},
    )
    assert r.status_code == 413
    await _send(client, fake_cli, conv["id"], "Cześć")
    workdir = Path(container.settings.data_dir) / "runs" / conv["id"]
    assert workdir.is_dir()
    assert (await client.delete(f"/api/conversations/{conv['id']}")).status_code == 204
    assert not workdir.exists()
    assert (await client.get(f"/api/conversations/{conv['id']}")).status_code == 404


def test_safe_name_strips_paths_and_control_characters():
    assert safe_name("C:\\tmp\\..\\raport.pdf") == "raport.pdf"
    assert safe_name("../../etc/passwd") == "passwd"
    assert safe_name("zła\x00nazwa?.txt") == "zła_nazwa_.txt"
    assert safe_name("...") == "plik"


async def test_agent_without_file_skill_cannot_get_attachments(client, fake_cli):
    conv = await _conversation(client)
    r = await client.post(
        f"/api/conversations/{conv['id']}/attachments",
        files={"file": ("a.txt", b"x", "text/plain")},
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "chat.no_file_access"
    assert (await client.get(f"/api/conversations/{conv['id']}")).json()["can_read_files"] is False
    with_files = await _conversation(client, files=True)
    assert (await client.get(f"/api/conversations/{with_files['id']}")).json()[
        "can_read_files"
    ] is True


async def test_rename_favorite_and_paged_list_keep_order(client):
    agent = await _agent(client)
    ids = []
    for title in ("Pierwsza", "Druga", "Trzecia"):
        r = await client.post(f"/api/agents/{agent}/conversations", json={"title": title})
        ids.append(r.json()["id"])
    r = await client.patch(
        f"/api/conversations/{ids[0]}", json={"title": "  Raport   kwartalny ", "favorite": True}
    )
    assert (
        r.status_code == 200
        and r.json()["title"] == "Raport kwartalny"
        and r.json()["favorite"] is True
    )
    assert (
        await client.patch(f"/api/conversations/{ids[0]}", json={"title": "  "})
    ).status_code == 422
    page = (await client.get(f"/api/agents/{agent}/conversations?limit=2")).json()
    assert page["total"] == 3 and len(page["items"]) == 2
    # zmiana tytułu i gwiazdki nie przesuwa rozmowy na początek listy
    assert [c["id"] for c in page["items"]] == [ids[2], ids[1]]
    fav = (await client.get(f"/api/agents/{agent}/conversations?favorite=true")).json()
    assert [c["title"] for c in fav["items"]] == ["Raport kwartalny"]
    found = (await client.get(f"/api/agents/{agent}/conversations?q=druga")).json()
    assert found["total"] == 1


async def test_tags_set_filter_and_suggest(client, container):
    from modules.chat import Conversation
    from modules.chat.service import set_tags

    agent = await _agent(client)
    ids = []
    for title in ("Oferta", "Umowa", "Luźna"):
        r = await client.post(f"/api/agents/{agent}/conversations", json={"title": title})
        ids.append(r.json()["id"])
    r = await client.patch(
        f"/api/conversations/{ids[0]}", json={"tags": [" Klient  A ", "pilne", "PILNE", "#faktury"]}
    )
    assert r.status_code == 200 and r.json()["tags"] == ["faktury", "Klient A", "pilne"]
    # istniejąca pisownia tagu wygrywa, tytuł i gwiazdka zostają
    r = await client.patch(f"/api/conversations/{ids[1]}", json={"tags": ["Pilne"]})
    assert r.json()["tags"] == ["pilne"] and r.json()["title"] == "Umowa"
    page = (await client.get(f"/api/agents/{agent}/conversations?limit=10")).json()
    # zmiana tagów nie przesuwa rozmowy na początek listy
    assert [c["id"] for c in page["items"]] == [ids[2], ids[1], ids[0]]
    assert page["items"][0]["tags"] == []
    found = (await client.get(f"/api/agents/{agent}/conversations?tag=PILNE")).json()
    assert found["total"] == 2
    await client.patch(f"/api/conversations/{ids[2]}", json={"tags": ["Łódź"]})
    found = (await client.get(f"/api/agents/{agent}/conversations?tag=łÓDŹ")).json()
    assert [c["title"] for c in found["items"]] == ["Luźna"]
    await client.patch(f"/api/conversations/{ids[2]}", json={"tags": []})
    found = (
        await client.get(f"/api/agents/{agent}/conversations?tag=faktury&tag=brak&favorite=false")
    ).json()
    assert [c["title"] for c in found["items"]] == ["Oferta"]
    assert (await client.get(f"/api/conversations/{ids[0]}")).json()["tags"][0] == "faktury"

    # tag innej osoby nie podpowiada się i nie pasuje do filtra
    from modules import identity

    async with container.db.sessionmaker() as s:
        other = identity.User(username="inny-tagi", display_name="Inny")
        s.add(other)
        await s.flush()
        foreign = Conversation(agent_id=agent, title="Cudza", owner_id=other.id)
        s.add(foreign)
        await s.flush()
        await set_tags(s, foreign, ["tajny", "pilne"])
        await s.commit()
    tags = (await client.get(f"/api/conversation-tags?agent_id={agent}")).json()["items"]
    assert tags == [
        {"tag": "pilne", "count": 2},
        {"tag": "faktury", "count": 1},
        {"tag": "Klient A", "count": 1},
    ]
    assert (await client.get("/api/conversation-tags?agent_id=inny")).json()["items"] == []
    assert (await client.get(f"/api/agents/{agent}/conversations?tag=tajny")).json()["total"] == 0

    # usunięcie tagu i błędy
    r = await client.patch(f"/api/conversations/{ids[1]}", json={"tags": []})
    assert r.json()["tags"] == []
    too_long = await client.patch(f"/api/conversations/{ids[0]}", json={"tags": ["x" * 41]})
    assert too_long.status_code == 422
    too_many = await client.patch(
        f"/api/conversations/{ids[0]}", json={"tags": [f"t{i}" for i in range(21)]}
    )
    assert too_many.status_code == 422
    # usunięcie rozmowy zabiera jej tagi
    assert (await client.delete(f"/api/conversations/{ids[0]}")).status_code == 204
    tags = (await client.get(f"/api/conversation-tags?agent_id={agent}")).json()["items"]
    assert tags == []


async def test_purge_removes_old_conversations_except_favorites(client, container):
    from datetime import timedelta

    from app.core.db import utcnow
    from modules.chat import Conversation, purge_old

    agent = await _agent(client)
    made = {}
    for name in ("stara", "ulubiona", "nowa"):
        made[name] = (
            await client.post(f"/api/agents/{agent}/conversations", json={"title": name})
        ).json()["id"]
    await client.patch(f"/api/conversations/{made['ulubiona']}", json={"favorite": True})
    async with container.db.sessionmaker() as s:
        for name in ("stara", "ulubiona"):
            conv = await s.get(Conversation, made[name])
            conv.updated_at = utcnow() - timedelta(days=45)
        await s.commit()
    assert await purge_old(container.db.sessionmaker, container.runs) == 1
    left = {
        c["title"] for c in (await client.get(f"/api/agents/{agent}/conversations")).json()["items"]
    }
    assert left == {"ulubiona", "nowa"}


async def test_conversation_reports_model_and_context(client, fake_cli):
    conv = await _conversation(client)
    await _send(client, fake_cli, conv["id"], "Cześć")
    detail = (await client.get(f"/api/conversations/{conv['id']}")).json()
    assert detail["context"] is not None and detail["context"]["runtime"] == "claude-cli"
    assert detail["context"]["window"] == 200_000
