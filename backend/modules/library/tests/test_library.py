# SPDX-License-Identifier: LicenseRef-ABPM
"""Biblioteka plików agentów: kopia po przebiegu, prywatność, limity, czyszczenie, narzędzia agenta."""

from __future__ import annotations

import shutil
import sys
from datetime import timedelta
from pathlib import Path

import pytest

from app.core.db import utcnow
from modules import identity, library, settings
from modules.identity import sessions
from modules.library import service
from modules.mcp_gateway import Grant
from modules.runtime import AgentRun, ClaudeCliRuntime

FAKE = Path(__file__).parents[2] / "runtime" / "tests" / "fake_claude.py"
PASSWORD = "Atrapa-Testowa#7x9-test"


@pytest.fixture
def fake_cli(container):
    container.runs.runtime = ClaudeCliRuntime([sys.executable, str(FAKE)])
    return container.runs


async def _run_with_file(client, runs, agent_id: str | None = None) -> str:
    if agent_id is None:
        agent_id = (await client.post("/api/agents", json={"name": "Autor"})).json()["id"]
    r = await client.post("/api/runs", json={"agent_id": agent_id, "prompt": "FILE: raport"})
    await runs.wait(r.json()["id"])
    return r.json()["id"]


async def _set(client, key: str, value) -> None:
    r = await client.put(f"/api/settings/{key}", json={"value": value})
    assert r.status_code == 200, r.text


async def _files(client, **params) -> dict:
    r = await client.get("/api/library/files", params=params)
    assert r.status_code == 200, r.text
    return r.json()


async def test_file_made_by_agent_lands_in_library_and_survives_its_workdir(
    client, container, fake_cli
):
    run_id = await _run_with_file(client, fake_cli)
    items = (await _files(client))["items"]
    assert [(i["name"], i["source"], i["agent_name"]) for i in items] == [
        ("raport.md", "agent", "Autor")
    ]
    assert items[0]["run_id"] == run_id and items[0]["mine"] is True
    # katalog roboczy znika (czyszczenie rozmów i przebiegów), kopia w bibliotece zostaje
    async with container.db.sessionmaker() as s:
        run = await s.get(AgentRun, run_id)
    shutil.rmtree(container.runs.runs_dir / run.workdir)
    r = await client.get(f"/api/library/files/{items[0]['id']}/download")
    assert r.status_code == 200 and r.text.startswith("# Raport")
    assert r.headers["content-disposition"].startswith("attachment")


async def test_same_file_is_not_added_twice_and_oversized_is_skipped(client, container, fake_cli):
    run_id = await _run_with_file(client, fake_cli)
    data_dir, runs_dir = Path(container.settings.data_dir), container.runs.runs_dir
    async with container.db.sessionmaker() as s:
        assert await library.ingest_run(s, data_dir, runs_dir, run_id) == 0
        big = data_dir / "duzy.bin"
        big.write_bytes(b"x" * (2 * 1024 * 1024))
        await _set(client, settings.LIBRARY_MAX_FILE_MB, 1)
        assert (
            await library.add_file(s, data_dir, big, owner_id="x", name="d", source="agent") is None
        )
    assert not list((data_dir / "library").glob("*.tmp")) and (await _files(client))["total"] == 1
    assert len([p for p in (data_dir / "library").iterdir() if p.name != ".backfilled"]) == 1


async def test_backfill_restores_old_artifacts_once(client, container, fake_cli):
    await _run_with_file(client, fake_cli)
    data_dir, runs_dir = Path(container.settings.data_dir), container.runs.runs_dir
    item = (await _files(client))["items"][0]
    assert (await client.delete(f"/api/library/files/{item['id']}")).status_code == 204
    assert (await _files(client))["total"] == 0
    # start aplikacji już dociągnął stare pliki i zostawił znacznik; do próby go zdejmujemy
    assert (data_dir / "library" / ".backfilled").is_file()
    (data_dir / "library" / ".backfilled").unlink()
    maker = container.db.sessionmaker
    assert await library.backfill(maker, data_dir, runs_dir) == 1
    assert (
        await library.backfill(maker, data_dir, runs_dir) == 0
    )  # znacznik: bez ponownego dodawania
    assert (await _files(client))["total"] == 1
    await client.delete(f"/api/library/files/{(await _files(client))['items'][0]['id']}")
    assert await library.backfill(maker, data_dir, runs_dir) == 0  # usunięte zostaje usunięte


async def test_retention_removes_old_files_with_their_copies(client, container, fake_cli):
    await _run_with_file(client, fake_cli)
    data_dir = Path(container.settings.data_dir)
    item = (await _files(client))["items"][0]
    agent_id = item["agent_id"]
    stored = service.stored_path(data_dir, item["id"])
    assert stored.is_file()
    maker = container.db.sessionmaker
    assert await library.purge_old(maker, data_dir, utcnow() + timedelta(days=400)) == 1
    assert not stored.exists() and (await _files(client))["total"] == 0
    await _set(client, settings.LIBRARY_RETENTION_DAYS, 0)  # 0 dni = bez limitu
    await _run_with_file(client, fake_cli, agent_id)
    assert await library.purge_old(maker, data_dir, utcnow() + timedelta(days=4000)) == 0


async def test_list_filters_search_sort_and_pages(client, container, fake_cli):
    await _run_with_file(client, fake_cli)
    assert (await _files(client, q="rapo"))["total"] == 1
    assert (await _files(client, q="autor"))["total"] == 1  # szukanie także po nazwie agenta
    assert (await _files(client, q="nie ma"))["total"] == 0
    assert (await _files(client, source="process"))["total"] == 0
    assert (await _files(client, source="agent"))["total"] == 1
    assert (await _files(client, date_from="2999-01-01T00:00:00Z"))["total"] == 0
    assert (await _files(client, date_to="2999-01-01T00:00:00Z"))["total"] == 1
    page = await _files(client, limit=1, offset=1, sort="name")
    assert page["total"] == 1 and page["items"] == []


async def test_text_preview_image_preview_and_unsafe_ids(client, container, fake_cli):
    await _run_with_file(client, fake_cli)
    item = (await _files(client))["items"][0]
    text = (await client.get(f"/api/library/files/{item['id']}/text")).json()
    assert text["text"].startswith("# Raport") and text["truncated"] is False
    assert (await client.get(f"/api/library/files/{item['id']}/preview")).status_code == 404
    assert (await client.get("/api/library/files/..%2F..%2Fsecret.key/download")).status_code == 404
    with pytest.raises(Exception):  # noqa: B017
        service.stored_path(Path(container.settings.data_dir), "../x")


@pytest.fixture
async def people(client, container):
    async with container.db.sessionmaker() as s:
        ids = {}
        for name, roles in (("ola", ["executor"]), ("jan", ["executor"]), ("ewa", ["auditor"])):
            user = await identity.service.create_user(s, name, name, roles)
            await sessions.set_password(s, user, PASSWORD)
            ids[name] = user.id
        await s.commit()
    container.settings.auth_enabled = True
    out = {}
    for name in ids:
        r = await client.post(
            "/api/auth/login", json={"username": name, "password": PASSWORD, "bearer": True}
        )
        out[name] = {"Authorization": f"Bearer {r.json()['token']}"}
    client.cookies.clear()
    return out, ids


async def _own_file(container, owner_id: str, name="notatka.md", text="# Cudze\n") -> str:
    data_dir = Path(container.settings.data_dir)
    src = data_dir / "zrodlo.md"
    src.write_text(text, encoding="utf-8")
    async with container.db.sessionmaker() as s:
        row = await library.add_file(s, data_dir, src, owner_id=owner_id, name=name, source="chat")
        await s.commit()
        assert row is not None
        return row.id


async def test_library_is_personal_shared_by_the_owner_and_changed_only_by_them(
    client, container, people
):
    headers, ids = people
    ola, jan, ewa = headers["ola"], headers["jan"], headers["ewa"]
    file_id = await _own_file(container, ids["ola"])
    url = f"/api/library/files/{file_id}"
    assert (await client.get(url, headers=jan)).status_code == 404
    assert (await client.get(f"{url}/download", headers=jan)).status_code == 404
    assert (await client.get("/api/library/files", headers=jan)).json()["total"] == 0
    assert (await client.delete(url, headers=jan)).status_code == 404
    # bez uprawnienia library.view (rola audytora) nie ma nawet listy
    assert (await client.get("/api/library/files", headers=ewa)).status_code == 403
    # udostępnienie wskazanej osobie: widzi i pobiera, ale nie zmienia
    shared = await client.put(
        f"/api/sharing/library_file/{file_id}/users", json={"user_ids": [ids["jan"]]}, headers=ola
    )
    assert shared.status_code == 200, shared.text
    assert (await client.get(f"{url}/download", headers=jan)).status_code == 200
    assert (await client.get("/api/library/files", headers=jan)).json()["total"] == 0  # „moje”
    seen = (await client.get("/api/library/files?scope=shared", headers=jan)).json()
    assert seen["total"] == 1 and seen["items"][0]["mine"] is False
    assert (await client.delete(url, headers=jan)).status_code == 403
    assert (await client.patch(url, json={"visibility": "public"}, headers=jan)).status_code == 403
    assert (await client.delete(url, headers=ola)).status_code == 204
    assert not service.stored_path(Path(container.settings.data_dir), file_id).exists()


async def test_administrator_does_not_browse_other_peoples_private_files(client, container, people):
    _, ids = people
    file_id = await _own_file(container, ids["ola"])
    client.cookies.clear()
    admin = await client.post(
        "/api/auth/login", json={"username": "admin", "password": PASSWORD, "bearer": True}
    )
    if admin.status_code != 200:  # konto administratora z innym hasłem w tym środowisku
        async with container.db.sessionmaker() as s:
            boss = await identity.service.create_user(s, "szef", "szef", ["administrator"])
            await sessions.set_password(s, boss, PASSWORD)
            await s.commit()
        admin = await client.post(
            "/api/auth/login", json={"username": "szef", "password": PASSWORD, "bearer": True}
        )
    head = {"Authorization": f"Bearer {admin.json()['token']}"}
    assert (await client.get(f"/api/library/files/{file_id}", headers=head)).status_code == 404
    assert (await client.get("/api/library/files?scope=all", headers=head)).json()["total"] == 0


async def test_folders_move_and_public_visibility(client, container, people):
    headers, ids = people
    ola, jan = headers["ola"], headers["jan"]
    file_id = await _own_file(container, ids["ola"])
    folder = await client.post(
        "/api/folders", json={"name": "Raporty", "scope": "library"}, headers=ola
    )
    assert folder.status_code == 201, folder.text
    other = await client.post(
        "/api/folders", json={"name": "Moje", "scope": "library"}, headers=jan
    )
    moved = await client.patch(
        f"/api/library/files/{file_id}", json={"folder_id": folder.json()["id"]}, headers=ola
    )
    assert moved.status_code == 200 and moved.json()["folder_id"] == folder.json()["id"]
    # cudzy folder jako cel przeniesienia wygląda jak nieistniejący
    bad = await client.patch(
        f"/api/library/files/{file_id}", json={"folder_id": other.json()["id"]}, headers=ola
    )
    assert bad.status_code == 404
    listed = await client.get(f"/api/library/files?folder_id={folder.json()['id']}", headers=ola)
    assert listed.json()["total"] == 1
    root = await client.get("/api/library/files?folder_id=root", headers=ola)
    assert root.json()["total"] == 0
    # kafelek folderu pokazuje liczbę plików w środku, cudzy folder ich nie widzi
    assert root.json()["folder_counts"] == {folder.json()["id"]: 1}
    assert (await client.get("/api/library/files", headers=jan)).json()["folder_counts"] == {}
    public = await client.patch(
        f"/api/library/files/{file_id}", json={"visibility": "public"}, headers=ola
    )
    assert public.status_code == 200
    assert (await client.get(f"/api/library/files/{file_id}", headers=jan)).status_code == 200
    # usunięcie folderu nie kasuje plików: wracają do katalogu głównego
    assert (
        await client.delete(f"/api/folders/{folder.json()['id']}", headers=ola)
    ).status_code == 204
    again = (await client.get(f"/api/library/files/{file_id}", headers=ola)).json()
    assert again["folder_id"] is None


# --- narzędzia agenta --------------------------------------------------------------------------


async def _tool_setup(client, container, people, group_on=True):
    """Agent z grupą „Biblioteka”, przebieg należący do Oli (katalog roboczy z plikiem), zgoda w imieniu Oli."""
    _, ids = people
    container.settings.auth_enabled = False  # tworzenie agenta jako domyślny administrator
    agent = (await client.post("/api/agents", json={"name": "Archiwista", "role": "Pisarz"})).json()
    skill = await client.post(
        "/api/skills", json={"name": "Biblioteka", "builtin_tools": ["library"] if group_on else []}
    )
    spec = {**agent["spec"], "skills": [skill.json()["id"]]}
    assert (await client.put(f"/api/agents/{agent['id']}", json=spec)).status_code == 200
    container.settings.auth_enabled = True
    runs_dir = container.runs.runs_dir
    work = runs_dir / "w-tool"
    (work / "wyniki").mkdir(parents=True)
    (work / "wyniki" / "dane.csv").write_text("a;b\n1;2\n", encoding="utf-8")
    (work / ".ukryty").write_text("tajne", encoding="utf-8")
    (work / "attachments").mkdir()
    (work / "attachments" / "wejscie.txt").write_text("od użytkownika", encoding="utf-8")
    (runs_dir / "obcy.txt").write_text("poza katalogiem", encoding="utf-8")
    async with container.db.sessionmaker() as s:
        run = AgentRun(
            agent_id=agent["id"],
            agent_version=1,
            prompt="x",
            workdir="w-tool",
            session_id="s1",
            owner_id=ids["ola"],
            kind="chat",
            conversation_id="conv-1",
        )
        s.add(run)
        await s.commit()
        run_id = run.id

    def grant(user: str = "ola") -> Grant:
        return Grant("g1", run_id, agent["id"], ids[user], frozenset(), frozenset())

    tools = library.builtins(container.db.sessionmaker, Path(container.settings.data_dir), runs_dir)
    return tools, grant, ids


async def test_agent_saves_searches_and_reads_files_in_folder_path(client, container, people):
    tools, grant, _ = await _tool_setup(client, container, people)
    saved = await tools["library_save"].handler(
        grant(),
        {
            "name": "podsumowanie.md",
            "content": "# Wnioski\nWszystko gra",
            "folder": "Raporty/2026/Grudzień",
        },
    )
    assert "Raporty/2026/Grudzień/podsumowanie.md" in saved, saved
    from_file = await tools["library_save"].handler(
        grant(), {"source_path": "wyniki/dane.csv", "folder": "Raporty/2026/Grudzień"}
    )
    assert "dane.csv" in from_file, from_file
    # drugi zapis do tej samej ścieżki nie dubluje folderów
    await tools["library_save"].handler(
        grant(), {"name": "b.txt", "content": "b", "folder": "Raporty/2026"}
    )
    async with container.db.sessionmaker() as s:
        names = sorted(
            (await s.execute(__import__("sqlalchemy").text("select name from folders"))).scalars()
        )
    assert names == ["2026", "Grudzień", "Raporty"]
    found = await tools["library_search"].handler(grant(), {"query": "wnioski"})
    assert found == "Nie znaleziono plików w Bibliotece."
    found = await tools["library_search"].handler(grant(), {"query": "podsum"})
    assert "Raporty/2026/Grudzień/podsumowanie.md" in found
    in_folder = await tools["library_search"].handler(grant(), {"folder": "Raporty/2026/Grudzień"})
    assert "dane.csv" in in_folder and "b.txt" not in in_folder
    assert "Nie ma folderu" in await tools["library_search"].handler(grant(), {"folder": "Nie/ma"})
    file_id = found.split("id ")[1].split(" ")[0]
    assert "Wszystko gra" in await tools["library_read"].handler(grant(), {"id": file_id})
    # plik zapisany przez agenta jest zwykłym plikiem biblioteki osoby (źródło „tool”)
    listed = (await client.get("/api/library/files?source=tool", headers=people[0]["ola"])).json()
    assert listed["total"] == 3 and {i["agent_name"] for i in listed["items"]} == {"Archiwista"}
    # inna osoba nie widzi, nie czyta cudzego pliku przez agenta
    assert "Nie znaleziono" in await tools["library_search"].handler(
        grant("jan"), {"query": "podsum"}
    )
    assert "Nie ma takiego pliku" in await tools["library_read"].handler(
        grant("jan"), {"id": file_id}
    )


async def test_agent_tool_refuses_unsafe_or_unauthorised_use(client, container, people):
    tools, grant, ids = await _tool_setup(client, container, people)
    save = tools["library_save"].handler
    for path in (
        "../obcy.txt",
        "../../obcy.txt",
        ".ukryty",
        "attachments/wejscie.txt",
        "/etc/passwd",
        "nie-ma.txt",
    ):
        assert "Nie ma takiego pliku" in await save(grant(), {"source_path": path}), path
    assert "dokładnie jedno" in await save(grant(), {"name": "x"})
    assert "dokładnie jedno" in await save(
        grant(), {"name": "x", "content": "a", "source_path": "wyniki/dane.csv"}
    )
    assert "Podaj nazwę" in await save(grant(), {"content": "a"})
    assert "poza katalogiem" not in str(
        await save(grant(), {"name": "../../zly.txt", "content": "a"})
    )
    names = [
        i["name"]
        for i in (await client.get("/api/library/files", headers=people[0]["ola"])).json()["items"]
    ]
    assert names == ["zly.txt"]  # nazwa jest oczyszczona ze ścieżki
    # bez konta i bez uprawnienia
    anonymous = Grant("g", grant().run_id, grant().agent_id, None, frozenset(), frozenset())
    assert "w imieniu zalogowanej osoby" in await save(anonymous, {"name": "a", "content": "b"})
    assert (
        "nie ma uprawnienia" in await save(grant("ewa"), {"name": "a", "content": "b"})
        if "ewa" in ids
        else True
    )
    # limit rozmiaru z Ustawień
    container.settings.auth_enabled = False
    await _set(client, settings.LIBRARY_MAX_FILE_MB, 1)
    container.settings.auth_enabled = True
    (container.runs.runs_dir / "w-tool" / "duzy.bin").write_bytes(b"x" * (2 * 1024 * 1024))
    assert "limit 1 MB" in await save(grant(), {"source_path": "duzy.bin"})


async def test_agent_without_the_library_group_gets_no_tools_and_no_access(
    client, container, people
):
    tools, grant, _ = await _tool_setup(client, container, people, group_on=False)
    assert "nie ma włączonej Biblioteki" in await tools["library_save"].handler(
        grant(), {"name": "a", "content": "b"}
    )
    async with container.db.sessionmaker() as s:
        from modules import agents

        agent = await agents.get(s, grant().agent_id)
        spec = await agents.resolve(s, agents.AgentSpec.model_validate(agent.spec))
    assert library.tools_for(spec) == []


async def test_agent_cannot_save_a_file_reached_through_a_symlink_out_of_the_workdir(
    client, container, people
):
    tools, grant, _ = await _tool_setup(client, container, people)
    link = container.runs.runs_dir / "w-tool" / "skrot.txt"
    try:
        link.symlink_to(container.runs.runs_dir / "obcy.txt")
    except OSError:
        pytest.skip("system nie pozwala tworzyć dowiązań symbolicznych")
    assert "Nie ma takiego pliku" in await tools["library_save"].handler(
        grant(), {"source_path": "skrot.txt"}
    )


async def test_name_sorting_both_ways(client, container, fake_cli):
    await _run_with_file(client, fake_cli)
    data_dir = Path(container.settings.data_dir)
    src = data_dir / "a.txt"
    src.write_text("a", encoding="utf-8")
    owner = (await _files(client))["items"][0]["owner_id"]
    async with container.db.sessionmaker() as s:
        await library.add_file(s, data_dir, src, owner_id=owner, name="aaa.txt", source="agent")
        await s.commit()
    asc = [i["name"] for i in (await _files(client, sort="name"))["items"]]
    desc = [i["name"] for i in (await _files(client, sort="name_desc"))["items"]]
    assert asc == ["aaa.txt", "raport.md"] and desc == asc[::-1]
