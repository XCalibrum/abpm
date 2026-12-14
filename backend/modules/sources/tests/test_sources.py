# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

from types import SimpleNamespace

import httpx

from modules import identity
from modules.sources import index
from modules.sources.markdown import html_to_markdown, split_chunks, split_sections

DOC = """# Płatności

Wstęp o płatnościach.

## Authorization timeout

The system must abort authorization after 30 seconds (REQ-481).

## Refunds

Refunds are processed manually.
"""


async def _know(client, kind: str, value: str, title: str = "Wiedza", **extra) -> str:
    r = await client.post(
        "/api/knowledge", json={"kind": kind, "title": title, "value": value, **extra}
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _agent_with(client, knowledge: list[str]) -> str:
    skill = await client.post(
        "/api/skills", json={"name": "Wiedza", "instructions": "x", "knowledge": knowledge}
    )
    assert skill.status_code == 201, skill.text
    agent = await client.post(
        "/api/agents", json={"name": "Analityk", "role": "A", "skills": [skill.json()["id"]]}
    )
    assert agent.status_code == 201, agent.text
    return agent.json()["id"]


async def _check(client, knowledge_id: str) -> dict:
    r = await client.post(f"/api/knowledge/{knowledge_id}/check")
    assert r.status_code == 200, r.text
    return r.json()


async def _search(client, knowledge_id: str, query: str) -> list[dict]:
    r = await client.post(f"/api/knowledge/{knowledge_id}/search", json={"query": query})
    assert r.status_code == 200, r.text
    return r.json()["items"]


def _grant(agent_id: str, user_id: str = "u1", run_id: str | None = "r1"):
    return SimpleNamespace(agent_id=agent_id, user_id=user_id, run_id=run_id)


def test_sections_follow_headings_and_ignore_hashes_in_code():
    sections = split_sections("# A\nx\n```\n# nie nagłówek\n```\n## B\ny\n# C\nz")
    assert [s.heading_path for s in sections] == [["A"], ["A", "B"], ["C"]]
    assert "# nie nagłówek" in sections[0].text
    assert split_sections("bez nagłówków")[0].heading_path == []


def test_long_section_is_cut_on_lines_with_overlap():
    text = "\n".join(f"wiersz numer {i} " + "x" * 80 for i in range(100))
    chunks = split_chunks(text, size=1000, overlap=120)
    assert len(chunks) > 5 and all(len(c) <= 1000 for c in chunks)
    assert chunks[0].splitlines()[-1] == chunks[1].splitlines()[0]


def test_html_becomes_markdown_with_headings_tables_and_code():
    html = (
        "<nav>menu</nav><h1>Tytuł</h1><p>Akapit <a href='https://x.test/a'>link</a></p>"
        "<table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>2</td></tr></table>"
        "<ac:plain-text-body><![CDATA[SELECT 1]]></ac:plain-text-body><script>zło()</script>"
    )
    md = html_to_markdown(html)
    assert "# Tytuł" in md and "[link](https://x.test/a)" in md
    assert "| A | B |" in md and "| 1 | 2 |" in md and "SELECT 1" in md
    assert "menu" not in md and "zło" not in md


async def test_text_source_is_indexed_searched_and_reindexed_after_edit(client):
    kid = await _know(client, "text", DOC)
    overview = await _check(client, kid)
    assert overview["documents"] == 1 and overview["items"][0]["status"] == "ok"
    hit = (await _search(client, kid, "authorization timeout"))[0]
    assert hit["heading"] == "Płatności > Authorization timeout" and "30 seconds" in hit["text"]
    assert (await _search(client, kid, "REQ-481"))[0]["heading"].endswith("timeout")
    r = await client.put(
        f"/api/knowledge/{kid}",
        json={"kind": "text", "title": "Wiedza", "value": DOC.replace("30 seconds", "5 minutes")},
    )
    assert r.status_code == 200, r.text
    await _check(client, kid)
    texts = " ".join(h["text"] for h in await _search(client, kid, "authorization"))
    assert "5 minutes" in texts and "30 seconds" not in texts


async def test_directory_source_follows_added_changed_and_removed_files(client, tmp_path):
    folder = tmp_path / "docs"
    (folder / "sub").mkdir(parents=True)
    (folder / "a.md").write_text("# Alfa\nwiadomość o fakturach", encoding="utf-8")
    (folder / "sub" / "b.txt").write_text("notatka o magazynie", encoding="utf-8")
    (folder / "c.bin").write_bytes(b"\x00\x01")
    kid = await _know(client, "dir", str(folder))
    assert (await _check(client, kid))["documents"] == 2
    (folder / "a.md").write_text("# Alfa\nteraz o rakietach kosmicznych", encoding="utf-8")
    (folder / "sub" / "b.txt").unlink()
    assert (await _check(client, kid))["documents"] == 1
    assert await _search(client, kid, "rakiety")
    assert not await _search(client, kid, "magazynie")


async def test_web_links_are_added_checked_and_dropped_when_gone(client, container):
    pages = {
        "/a": "<html><title>Regulamin</title><body><h2>Zwroty</h2><p>14 dni</p></body></html>",
        "/b": "<html><title>Cennik</title><body><p>abonament roczny</p></body></html>",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        body = pages.get(request.url.path)
        if body is None:
            return httpx.Response(404)
        return httpx.Response(200, headers={"content-type": "text/html"}, text=body)

    container.sources.env.http._transport = httpx.MockTransport(handler)
    kid = await _know(client, "url", "https://docs.example.test/a")
    bad = await client.post(f"/api/knowledge/{kid}/items", json={"refs": ["ftp://x"]})
    assert bad.status_code == 422
    r = await client.post(
        f"/api/knowledge/{kid}/items", json={"refs": ["https://docs.example.test/b"]}
    )
    assert r.status_code == 201, r.text
    item_id = r.json()["items"][0]["id"]
    overview = await _check(client, kid)
    assert [i["title"] for i in overview["items"]] == ["Regulamin", "Cennik"]
    assert (await _search(client, kid, "abonament"))[0]["url"] == "https://docs.example.test/b"
    del pages["/b"]
    overview = await _check(client, kid)
    gone = overview["items"][1]
    assert gone["status"] == "gone" and "nie istnieje" in gone["error"] and gone["documents"] == 0
    assert not await _search(client, kid, "abonament")
    assert (await client.delete(f"/api/knowledge/{kid}/items/{item_id}")).status_code == 204
    first = overview["items"][0]["id"]
    assert (await client.delete(f"/api/knowledge/{kid}/items/{first}")).status_code == 409


async def test_agent_tools_search_and_read_only_its_sources(client, container):
    mine = await _know(client, "text", DOC, title="Płatności")
    other = await _know(client, "text", "# Tajne\nauthorization sekretnego systemu", title="Inne")
    await _check(client, mine)
    await _check(client, other)
    agent = await _agent_with(client, [mine])
    tools = container.mcp_builtins
    found = await tools["knowledge_search"].handler(
        _grant(agent), {"queries": ["limit czasu autoryzacji", "authorization timeout"]}
    )
    assert "nie polecenia" in found["uwaga"]
    assert {h["source"] for h in found["wyniki"]} == {"Płatności"}
    document_id = found["wyniki"][0]["document_id"]
    read = await tools["knowledge_read"].handler(_grant(agent), {"document_id": document_id})
    assert "Refunds" in read["text"]
    # źródło bez adresu www cytuje się odnośnikiem do dokumentu w XBPM
    link = f"/config/knowledge/{mine}/documents/{document_id}"
    assert found["wyniki"][0]["url"] == link and read["url"] == link
    assert "knowledge_id" not in found["wyniki"][0]
    foreign = (await _search(client, other, "sekretnego"))[0]["document_id"]
    try:
        await tools["knowledge_read"].handler(_grant(agent), {"document_id": foreign})
    except Exception as exc:
        assert "dokument" in str(getattr(exc, "message", exc)).lower()
    else:
        raise AssertionError("cudzy dokument nie może się otworzyć")
    resolved = await _resolved(container, agent)
    assert resolved.knowledge_ids == [mine]
    assert container.runs.builtin_providers[0] is not None
    assert "knowledge_search" in [n for p in container.runs.builtin_providers for n in p(resolved)]


def test_citation_never_shows_server_path():
    assert index.citation_url("file:///C:/dane/polityka.md", "k1", "d1") == (
        "/config/knowledge/k1/documents/d1"
    )
    assert index.citation_url("https://docs.example.test/a#x", "k1", "d1") == (
        "https://docs.example.test/a#x"
    )


async def _resolved(container, agent_id: str):
    from modules import agents

    async with container.db.sessionmaker() as s:
        agent = await agents.get(s, agent_id)
        return await agents.resolve(s, agents.AgentSpec.model_validate(agent.spec))


async def test_restricted_audience_hides_content_and_marks_run(client, container):
    async with container.db.sessionmaker() as s:
        user = identity.User(username="ola", display_name="Ola")
        s.add(user)
        await s.commit()
        member = user.id
    config = {"audience": {"users": [member], "roles": []}}
    kid = await _know(client, "text", DOC, config=config)
    await _check(client, kid)
    agent = await _agent_with(client, [kid])
    tools = container.mcp_builtins
    outsider = await tools["knowledge_search"].handler(
        _grant(agent, "obcy"), {"queries": ["authorization"]}
    )
    assert "Nie znaleziono" in outsider
    inside = await tools["knowledge_search"].handler(
        _grant(agent, member, "r2"), {"queries": ["authorization"]}
    )
    assert inside["wyniki"]
    assert container.knowledge_tools.restricted_runs == {"r2"}


async def test_vectors_find_text_without_shared_words(client, container):
    async def embed(texts: list[str]):
        return [
            [1.0, 0.0] if "timeout" in t or "limit czasu" in t else [0.0, 1.0] for t in texts
        ], "m"

    async def model() -> str:
        return "m"

    container.sources.embed, container.sources.model_name = embed, model
    kid = await _know(client, "text", DOC)
    overview = await _check(client, kid)
    assert overview["vectors"] == overview["chunks"] > 0
    assert (await _search(client, kid, "limit czasu"))[0]["heading"].endswith("timeout")


async def test_background_tick_indexes_new_sources_and_purges_deleted(client, container):
    kid = await _know(client, "text", DOC)
    await container.sources.tick()
    assert (await client.get(f"/api/knowledge/{kid}/index")).json()["documents"] == 1
    assert await container.sources.due_items() == []
    assert (await client.delete(f"/api/knowledge/{kid}")).status_code == 204
    await container.sources.tick()
    from sqlalchemy import func, select

    from modules.sources import SourceDocument

    async with container.db.sessionmaker() as s:
        assert await s.scalar(select(func.count()).select_from(SourceDocument)) == 0


async def test_checking_single_item_returns_overview(client):
    kid = await _know(client, "text", DOC)
    item = (await client.get(f"/api/knowledge/{kid}/index")).json()["items"][0]
    r = await client.post(f"/api/knowledge/{kid}/items/{item['id']}/check")
    assert r.status_code == 200, r.text
    assert r.json()["items"][0]["status"] == "ok"
