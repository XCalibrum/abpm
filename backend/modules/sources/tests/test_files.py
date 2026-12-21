# SPDX-License-Identifier: LicenseRef-ABPM
"""Źródło wiedzy z plików: PDF, DOCX, DOC, obrazy, wersje, limity i dostęp agenta."""

from __future__ import annotations

import io
import struct
import zipfile
from types import SimpleNamespace

from modules import mcp_gateway
from modules.sources import extract

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def make_pdf(text: str) -> bytes:
    """Najmniejszy poprawny PDF z jedną stroną tekstu."""
    stream = f"BT /F1 12 Tf 72 712 Td ({text}) Tj ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{number} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return out.getvalue()


def make_docx(heading: str, paragraph: str, cells: list[list[str]]) -> bytes:
    rows = "".join(
        "<w:tr>"
        + "".join(f"<w:tc><w:p><w:r><w:t>{c}</w:t></w:r></w:p></w:tc>" for c in r)
        + "</w:tr>"
        for r in cells
    )
    xml = (
        f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="{W}"><w:body>'
        f'<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>{heading}</w:t></w:r></w:p>'
        f"<w:p><w:r><w:t>{paragraph}</w:t></w:r></w:p>"
        f"<w:tbl>{rows}</w:tbl>"
        "</w:body></w:document>"
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", xml)
    return out.getvalue()


def make_png(width: int = 3, height: int = 2) -> bytes:
    return (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
        + struct.pack(">II", width, height)
        + b"\x08\x02\x00\x00\x00\x00\x00\x00\x00"
        + b"\x00" * 32
    )


def _grant(agent_id: str, user_id: str = "u1", run_id: str | None = "r1"):
    return SimpleNamespace(agent_id=agent_id, user_id=user_id, run_id=run_id)


async def _files_source(client, **config) -> str:
    body = {"kind": "files", "title": "Dokumenty"}
    if config:
        body["config"] = config
    r = await client.post("/api/knowledge", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _upload(client, kid: str, *items: tuple[str, bytes, str]) -> dict:
    r = await client.post(
        f"/api/knowledge/{kid}/files",
        files=[("files", (name, data, ctype)) for name, data, ctype in items],
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _search(client, kid: str, query: str) -> list[dict]:
    r = await client.post(f"/api/knowledge/{kid}/search", json={"query": query})
    assert r.status_code == 200, r.text
    return r.json()["items"]


def test_type_is_decided_by_content_not_name():
    assert extract.sniff(make_pdf("x"), "raport.txt") == "pdf"
    assert extract.sniff(make_png(), "zdjecie.pdf") == "png"
    assert extract.sniff(make_docx("a", "b", []), "plik.bin") == "docx"
    assert extract.sniff(b"MZ\x90\x00\x03\x00\x00\x00", "program.pdf") is None
    assert extract.sniff(b"zwykly tekst", "notatka.md") == "text"
    assert extract.sniff(b"zwykly tekst", "notatka.exe") is None
    assert extract.sniff(b"PK\x03\x04zepsute", "a.docx") is None


def test_pdf_and_docx_text_with_pages_headings_and_tables():
    pdf = extract.extract("pdf", make_pdf("Faktura numer 77"))
    assert pdf.pages == 1 and "## Strona 1" in pdf.text and "Faktura numer 77" in pdf.text
    docx = extract.extract(
        "docx", make_docx("Regulamin", "Zwroty do 14 dni.", [["Pozycja", "Cena"], ["Kawa", "12"]])
    )
    assert docx.text.startswith("# Regulamin")
    assert "Zwroty do 14 dni." in docx.text
    assert "| Pozycja | Cena |" in docx.text and "| Kawa | 12 |" in docx.text


def test_broken_files_give_readable_messages():
    try:
        extract.extract("pdf", b"%PDF-1.4 zepsuty")
    except extract.ExtractError as exc:
        assert "PDF" in exc.message
    else:
        raise AssertionError("zepsuty PDF musi zgłosić błąd")
    old = extract.extract("doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 600)
    assert old.text == "" and "DOCX" in old.warning
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", "<a/>" + " " * (extract.MAX_UNZIPPED + 10))
    try:
        extract.extract("docx", bomb.getvalue())
    except extract.ExtractError as exc:
        assert "zbyt duży" in exc.message
    else:
        raise AssertionError("za duży DOCX po rozpakowaniu musi zostać odrzucony")


async def test_upload_many_files_indexes_text_and_rejects_unknown(client):
    kid = await _files_source(client)
    result = await _upload(
        client,
        kid,
        ("umowa.pdf", make_pdf("Termin platnosci wynosi 30 dni"), "application/pdf"),
        ("cennik.docx", make_docx("Cennik", "Ceny netto.", [["Usluga", "Kwota"]]), "x/y"),
        ("logo.png", make_png(), "image/png"),
        ("wirus.pdf", b"MZ\x90\x00program", "application/pdf"),
    )
    assert sorted(f["name"] for f in result["items"]) == ["cennik.docx", "logo.png", "umowa.pdf"]
    assert [e["name"] for e in result["errors"]] == ["wirus.pdf"]
    assert "nie rozpoznano" in result["errors"][0]["message"]
    logo = next(f for f in result["items"] if f["name"] == "logo.png")
    assert (logo["width"], logo["height"], logo["group"]) == (3, 2, "image")
    assert (await _search(client, kid, "platnosci"))[0]["title"] == "umowa.pdf"
    assert (await _search(client, kid, "Usluga"))[0]["title"] == "cennik.docx"
    listed = (await client.get(f"/api/knowledge/{kid}/files", params={"q": "UMO"})).json()
    assert [f["name"] for f in listed["items"]] == ["umowa.pdf"] and listed["total"] == 1
    assert listed["limits"]["max_file_mb"] == 20


async def test_preview_download_replace_restore_and_delete(client):
    kid = await _files_source(client)
    pdf = (await _upload(client, kid, ("a.pdf", make_pdf("Stara tresc"), "application/pdf")))[
        "items"
    ][0]
    base = f"/api/knowledge/{kid}/files/{pdf['id']}"
    shown = await client.get(f"{base}/content")
    assert shown.status_code == 200 and shown.headers["content-type"] == "application/pdf"
    assert shown.headers["content-disposition"].startswith("inline")
    assert shown.headers["x-content-type-options"] == "nosniff"
    assert shown.headers["content-security-policy"] == "frame-ancestors 'self'"
    assert shown.headers["x-frame-options"] == "SAMEORIGIN"
    saved = await client.get(f"{base}/content", params={"download": 1})
    assert saved.headers["content-disposition"].startswith("attachment")

    r = await client.put(
        f"{base}/content",
        files={"file": ("a.pdf", make_pdf("Nowa wersja"), "application/pdf")},
    )
    assert r.status_code == 200, r.text and r.json()["version"] == 2
    assert await _search(client, kid, "Nowa") and not await _search(client, kid, "Stara")
    detail = (await client.get(base)).json()
    assert "Nowa wersja" in detail["text"]
    assert [v["number"] for v in detail["versions"]] == [2, 1]
    first = detail["versions"][1]
    old = await client.get(f"{base}/content", params={"version": first["id"]})
    assert old.content.startswith(b"%PDF") and b"Stara" in old.content

    r = await client.post(f"{base}/versions/{first['id']}/restore")
    assert r.status_code == 200 and r.json()["version"] == 3
    assert await _search(client, kid, "Stara")

    assert (await client.delete(base)).status_code == 204
    assert (await client.get(base)).status_code == 404
    assert not await _search(client, kid, "Stara")


async def test_limits_from_source_settings(client):
    kid = await _files_source(client, max_file_mb=1, file_types=["pdf"])
    result = await _upload(
        client,
        kid,
        ("foto.png", make_png(), "image/png"),
        ("duzy.pdf", make_pdf("x") + b"0" * (1024 * 1024 + 10), "application/pdf"),
    )
    assert result["items"] == []
    messages = {e["name"]: e["message"] for e in result["errors"]}
    assert "wyłączony" in messages["foto.png"] and "1 MB" in messages["duzy.pdf"]
    other = await client.post("/api/knowledge", json={"kind": "text", "title": "T", "value": "v"})
    r = await client.post(
        f"/api/knowledge/{other.json()['id']}/files",
        files=[("files", ("a.pdf", make_pdf("x"), "application/pdf"))],
    )
    assert r.status_code == 201 and "Pliki" in r.json()["errors"][0]["message"]
    bad = await client.post("/api/knowledge", json={"kind": "dir", "title": "T"})
    assert bad.status_code == 422


async def test_agent_reads_file_text_and_sees_image_with_description(client, container):
    kid = await _files_source(client)
    result = await _upload(
        client,
        kid,
        ("schemat.png", make_png(), "image/png"),
        ("umowa.pdf", make_pdf("Kara umowna 5 procent"), "application/pdf"),
    )
    image = next(f for f in result["items"] if f["name"] == "schemat.png")
    r = await client.patch(
        f"/api/knowledge/{kid}/files/{image['id']}",
        json={"description": "Schemat sieci w biurze w Krakowie"},
    )
    assert r.status_code == 200, r.text
    skill = await client.post(
        "/api/skills", json={"name": "Pliki", "instructions": "x", "knowledge": [kid]}
    )
    agent = await client.post(
        "/api/agents", json={"name": "Asystent", "role": "A", "skills": [skill.json()["id"]]}
    )
    agent_id = agent.json()["id"]
    tools = container.mcp_builtins
    found = await tools["knowledge_search"].handler(_grant(agent_id), {"queries": ["Krakowie"]})
    hit = found["wyniki"][0]
    assert hit["source"] == "Dokumenty"
    read = await tools["knowledge_read"].handler(
        _grant(agent_id), {"document_id": hit["document_id"]}
    )
    assert isinstance(read, mcp_gateway.RichResult)
    assert "Schemat sieci" in read.value["text"]
    assert read.images and read.images[0][0] == "image/png"
    contract = await tools["knowledge_search"].handler(_grant(agent_id), {"queries": ["umowna"]})
    text = await tools["knowledge_read"].handler(
        _grant(agent_id), {"document_id": contract["wyniki"][0]["document_id"]}
    )
    assert "Kara umowna" in text["text"]


async def test_directory_source_reads_office_documents(client, tmp_path):
    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / "procedura.docx").write_bytes(make_docx("Procedura", "Kopie zapasowe co noc.", []))
    (folder / "udaje.pdf").write_bytes(b"to nie jest pdf")
    r = await client.post(
        "/api/knowledge", json={"kind": "dir", "title": "Katalog", "value": str(folder)}
    )
    kid = r.json()["id"]
    overview = (await client.post(f"/api/knowledge/{kid}/check")).json()
    assert overview["documents"] == 1
    assert (await _search(client, kid, "zapasowe"))[0]["title"] == "procedura.docx"
    assert "nie pasuje" in (overview["items"][0]["error"] or "")
