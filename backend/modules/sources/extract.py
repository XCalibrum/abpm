# SPDX-License-Identifier: LicenseRef-ABPM
"""Rozpoznanie pliku po zawartości i wyciągnięcie z niego tekstu do indeksu (PDF, DOCX, DOC, obrazy, tekst).

Typ decyduje się po bajtach, nie po nazwie ani po typie podanym przez przeglądarkę. Parsery działają na danych
niezaufanych: limity rozmiaru rozpakowania, XML bez encji (``defusedxml``), każdy błąd kończy się czytelnym
komunikatem zamiast wyjątku.
"""

from __future__ import annotations

import io
import struct
import zipfile
from dataclasses import dataclass, field
from typing import Any

from modules import files

#: grupy typów, które można włączyć w źródle (``KnowledgeConfig.file_types``)
GROUPS = ("pdf", "docx", "doc", "image", "text")
#: rodzaj pliku → grupa
GROUP_OF = {
    "pdf": "pdf",
    "docx": "docx",
    "doc": "doc",
    "png": "image",
    "jpeg": "image",
    "webp": "image",
    "gif": "image",
    "bmp": "image",
    "text": "text",
}
CONTENT_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "doc": "application/msword",
    "png": "image/png",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "gif": "image/gif",
    "bmp": "image/bmp",
    "text": "text/plain",
}
TEXT_SUFFIXES = (
    ".txt",
    ".md",
    ".markdown",
    ".csv",
    ".json",
    ".yaml",
    ".yml",
    ".rst",
    ".adoc",
    ".log",
    ".xml",
    ".html",
    ".htm",
)
#: tekst jednego pliku w indeksie
MAX_TEXT = 2_000_000
#: rozpakowany dokument DOCX (ochrona przed „bombą zip”)
MAX_UNZIPPED = 60 * 1024 * 1024
MAX_PDF_PAGES = 2000
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class ExtractError(Exception):
    """Pliku nie da się przyjąć albo odczytać. ``message`` jest dla człowieka."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass
class Extracted:
    text: str = ""
    #: liczba stron (PDF)
    pages: int = 0
    width: int = 0
    height: int = 0
    #: tekstu nie udało się wyciągnąć, ale plik zostaje (np. skan PDF, stary DOC)
    warning: str = ""
    meta: dict[str, Any] = field(default_factory=dict)


def sniff(data: bytes, name: str = "") -> str | None:
    """Rodzaj pliku po zawartości: pdf, docx, doc, png, jpeg, webp, gif, bmp, text albo ``None``."""
    if data.startswith(b"%PDF-"):
        return "pdf"
    image = files.icons.sniff_image(data)
    if image:
        return image.removeprefix("image/")
    if data.startswith(b"BM") and len(data) > 26:
        return "bmp"
    if data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return "doc"
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if "word/document.xml" in archive.namelist():
                    return "docx"
        except (zipfile.BadZipFile, OSError):
            return None
        return None
    if data and not files.is_binary("", data) and name.lower().endswith(TEXT_SUFFIXES):
        return "text"
    return None


def extract(kind: str, data: bytes) -> Extracted:
    """Tekst pliku. Zgłasza ``ExtractError`` tylko wtedy, gdy plik jest uszkodzony albo niebezpieczny."""
    if kind == "pdf":
        return _pdf(data)
    if kind == "docx":
        return _docx(data)
    if kind == "doc":
        return _doc(data)
    if kind == "text":
        return Extracted(text=data.decode("utf-8", "replace").replace("\x00", "")[:MAX_TEXT])
    if GROUP_OF.get(kind) == "image":
        width, height = files.images.dimensions(CONTENT_TYPES[kind], data)
        if kind == "bmp":
            try:
                width, height = struct.unpack("<ii", data[18:26])
                height = abs(height)
            except struct.error:
                width, height = 0, 0
        return Extracted(width=max(0, width), height=max(0, height))
    raise ExtractError("Ten rodzaj pliku nie jest obsługiwany.")


def _pdf(data: bytes) -> Extracted:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise ExtractError(
                "PDF jest zabezpieczony hasłem. Zapisz go bez hasła i wgraj ponownie."
            )
        pages = reader.pages
        count = len(pages)
        parts: list[str] = []
        size = 0
        for number in range(min(count, MAX_PDF_PAGES)):
            try:
                text = (pages[number].extract_text() or "").replace("\x00", "").strip()
            except Exception:  # pragma: no cover - uszkodzona strona nie psuje reszty
                text = ""
            if text:
                parts.append(f"## Strona {number + 1}\n{text}")
                size += len(text)
            if size > MAX_TEXT:
                break
    except ExtractError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, OSError) as exc:
        raise ExtractError("Plik PDF jest uszkodzony i nie da się go odczytać.") from exc
    except Exception as exc:
        raise ExtractError("Nie udało się odczytać pliku PDF.") from exc
    text = "\n\n".join(parts)[:MAX_TEXT]
    warning = (
        ""
        if text.strip()
        else "PDF nie zawiera warstwy tekstowej (np. skan). W wyszukiwaniu jest tylko nazwa i opis."
    )
    return Extracted(text=text, pages=count, warning=warning)


def _docx(data: bytes) -> Extracted:
    from defusedxml import ElementTree
    from defusedxml.common import DefusedXmlException

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            info = archive.getinfo("word/document.xml")
            if sum(i.file_size for i in archive.infolist()) > MAX_UNZIPPED:
                raise ExtractError("Dokument DOCX po rozpakowaniu jest zbyt duży.")
            xml = archive.read(info)
        root = ElementTree.fromstring(xml)
    except ExtractError:
        raise
    except (zipfile.BadZipFile, KeyError, OSError, DefusedXmlException) as exc:
        raise ExtractError("Plik DOCX jest uszkodzony i nie da się go odczytać.") from exc
    except Exception as exc:
        raise ExtractError("Nie udało się odczytać pliku DOCX.") from exc
    body = root.find(f"{_W}body")
    lines: list[str] = []
    for element in list(body) if body is not None else []:
        if element.tag == f"{_W}p":
            line = _paragraph(element)
            if line:
                lines.append(line)
        elif element.tag == f"{_W}tbl":
            lines.extend(_table(element))
            lines.append("")
    text = "\n\n".join(x for x in "\n".join(lines).split("\n\n") if x.strip())
    return Extracted(text=text[:MAX_TEXT])


def _runs_text(element: Any) -> str:
    out: list[str] = []
    for node in element.iter():
        if node.tag == f"{_W}t" and node.text:
            out.append(node.text)
        elif node.tag == f"{_W}tab":
            out.append("\t")
        elif node.tag in (f"{_W}br", f"{_W}cr"):
            out.append("\n")
    return "".join(out)


def _paragraph(p: Any) -> str:
    text = _runs_text(p).strip()
    if not text:
        return ""
    style = p.find(f"{_W}pPr/{_W}pStyle")
    name = (style.get(f"{_W}val") or "").lower() if style is not None else ""
    level = next((int(c) for c in name if c.isdigit()), 0)
    if name.startswith(("heading", "nagwek", "naglowek", "nagłówek")) and 1 <= level <= 6:
        return f"{'#' * level} {' '.join(text.split())}"
    if name == "title":
        return f"# {' '.join(text.split())}"
    return text


def _table(table: Any) -> list[str]:
    rows: list[list[str]] = []
    for tr in table.findall(f"{_W}tr"):
        cells = [
            " ".join(_runs_text(tc).split()).replace("|", "\\|") for tc in tr.findall(f"{_W}tc")
        ]
        if any(cells):
            rows.append(cells)
    if not rows:
        return []
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    out = [f"| {' | '.join(rows[0])} |", f"|{'---|' * width}"]
    out.extend(f"| {' | '.join(r)} |" for r in rows[1:])
    return out


def _doc(data: bytes) -> Extracted:
    """Stary format Word (97-2003): tekst z tabeli fragmentów (piece table) w strumieniu WordDocument."""
    try:
        text = _doc_text(data)
    except Exception:
        text = None
    if text is None:
        return Extracted(
            warning=(
                "Nie udało się wyciągnąć tekstu z pliku DOC. Zapisz go jako DOCX albo PDF i podmień plik."
            )
        )
    return Extracted(text=text[:MAX_TEXT])


def _doc_text(data: bytes) -> str | None:
    import olefile

    if not olefile.isOleFile(data):
        return None
    with olefile.OleFileIO(data) as ole:
        if not ole.exists("WordDocument"):
            return None
        word = ole.openstream("WordDocument").read()
        flags = struct.unpack_from("<H", word, 0x0A)[0]
        if flags & 0x0100:  # fEncrypted
            return None
        table_name = "1Table" if flags & 0x0200 else "0Table"
        if not ole.exists(table_name):
            return None
        table = ole.openstream(table_name).read()
    fc_clx, lcb_clx = struct.unpack_from("<II", word, 0x01A2)
    clx = table[fc_clx : fc_clx + lcb_clx]
    position = 0
    while position < len(clx) and clx[position] == 0x01:  # Prc: ustawienia formatu, pomijamy
        position += 3 + struct.unpack_from("<H", clx, position + 1)[0]
    if position >= len(clx) or clx[position] != 0x02:
        return None
    size = struct.unpack_from("<I", clx, position + 1)[0]
    plc = clx[position + 5 : position + 5 + size]
    count = (len(plc) - 4) // 12
    cps = struct.unpack_from(f"<{count + 1}I", plc, 0)
    out: list[str] = []
    total = 0
    for i in range(count):
        fc = struct.unpack_from("<I", plc, (count + 1) * 4 + i * 8 + 2)[0]
        length = cps[i + 1] - cps[i]
        if length <= 0:
            continue
        if fc & 0x40000000:
            start = (fc & ~0x40000000) // 2
            piece = word[start : start + length].decode("cp1252", "replace")
        else:
            piece = word[fc : fc + 2 * length].decode("utf-16-le", "replace")
        out.append(piece)
        total += len(piece)
        if total > MAX_TEXT:
            break
    raw = "".join(out)
    # znaki sterujące Worda: koniec akapitu, komórki tabeli, pola
    cleaned = (
        raw.replace("\r", "\n")
        .replace("\x07", "\t")
        .replace("\x0b", "\n")
        .replace("\x0c", "\n")
        .replace("\x13", "")
        .replace("\x14", "")
        .replace("\x15", "")
    )
    cleaned = "".join(c for c in cleaned if c in "\n\t" or c >= " ")
    lines = [line.rstrip() for line in cleaned.split("\n")]
    return "\n".join(lines).strip()
