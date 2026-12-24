// SPDX-License-Identifier: LicenseRef-ABPM
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";
import { KFILES_EN, KFILES_PL } from "@/shared/i18n.kfiles";
import { DEFAULT_CONFIG } from "../sourcesApi";

const SOURCE = {
  id: "k1",
  kind: "files",
  title: "Umowy",
  value: "",
  credential_id: null,
  config: { ...DEFAULT_CONFIG },
  used_by: [],
  used_by_agents: [],
  used_by_skills: [],
  updated_at: "2026-12-21T10:00:00",
};

const PDF = {
  id: "f1",
  name: "umowa.pdf",
  kind: "pdf",
  group: "pdf",
  content_type: "application/pdf",
  size: 2048,
  version: 2,
  description: "",
  warning: "",
  has_text: true,
  pages: 3,
  width: 0,
  height: 0,
  inline: true,
  created_at: "2026-12-21T10:00:00",
  updated_at: "2026-12-21T10:00:00",
};

const PHOTO = { ...PDF, id: "f2", name: "schemat.png", kind: "png", group: "image", content_type: "image/png", version: 1, pages: 0, width: 800, height: 600, description: "Sieć w biurze" };

const OVERVIEW = { supported: true, accepts_links: false, items: [], documents: 2, chunks: 2, vectors: 0, embedding_error: null };
const LIMITS = { max_file_mb: 20, file_types: ["pdf", "docx", "doc", "image", "text"] };

const api = (routes: Record<string, Handler> = {}) =>
  mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /role-options": () => ({ json: { items: [], total: 0 } }),
    "GET /folders": () => ({ json: { items: [] } }),
    "GET /mcp/servers": () => ({ json: { items: [] } }),
    "GET /knowledge/k1": () => ({ json: SOURCE }),
    "GET /knowledge/k1/index": () => ({ json: OVERVIEW }),
    "GET /knowledge/k1/documents": () => ({ json: { items: [], total: 0 } }),
    "GET /knowledge/k1/files": () => ({ json: { items: [PDF, PHOTO], total: 2, limits: LIMITS } }),
    ...routes,
  });

describe("wiedza z plików", () => {
  it("PL i EN mają te same klucze", () => {
    expect(Object.keys(KFILES_EN).sort()).toEqual(Object.keys(KFILES_PL).sort());
  });

  it("nowe źródło plików bez pola wartości, z limitami, po zapisie otwiera źródło", async () => {
    const calls = api({ "POST /knowledge": () => ({ status: 201, json: { id: "k1" } }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/new" });
    await user.click(await screen.findByRole("radio", { name: "Pliki" }));
    expect(screen.queryByLabelText(/Ścieżka katalogu/)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/Sprawdzaj zmiany/)).not.toBeInTheDocument();
    await user.type(screen.getByLabelText(/Nazwa źródła/), "Umowy");
    await user.click(screen.getByRole("button", { name: /Rozwiń: Limity plików/ }));
    const size = screen.getByLabelText("Największy plik (MB)");
    await user.clear(size);
    await user.type(size, "5");
    await user.click(screen.getByRole("switch", { name: "DOC (Word 97-2003)" }));
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/knowledge")).toBe(true));
    const body = calls.find((c) => c.method === "POST" && c.path === "/knowledge")!.body as { kind: string; value: string; config: { max_file_mb: number; file_types: string[] } };
    expect(body.kind).toBe("files");
    expect(body.config.max_file_mb).toBe(5);
    expect(body.config.file_types).toEqual(["pdf", "docx", "image", "text"]);
    expect(await screen.findByRole("list", { name: "Pliki" })).toBeInTheDocument();
  });

  it("wgrywa wiele plików upuszczeniem i pokazuje odrzucone", async () => {
    const calls = api({
      "POST /knowledge/k1/files": () => ({ status: 201, json: { items: [PDF], errors: [{ name: "wirus.exe", message: "wirus.exe: nie rozpoznano rodzaju pliku." }] } }),
    });
    renderApp(<App />, { route: "/config/knowledge/k1" });
    const list = await screen.findByRole("list", { name: "Pliki" });
    expect(within(list).getByRole("link", { name: "umowa.pdf" })).toHaveAttribute("href", "/config/knowledge/k1/files/f1");
    expect(within(list).getByText(/PDF · 2 KB · stron: 3 · Wersja 2/)).toBeInTheDocument();
    expect(within(list).getByText("Sieć w biurze")).toBeInTheDocument();
    expect(within(list).getByRole("link", { name: "Pobierz: umowa.pdf" })).toHaveAttribute("href", "/api/knowledge/k1/files/f1/content?download=1");
    expect(screen.getByText(/Do 20 MB na plik/)).toBeInTheDocument();
    const files = [new File(["%PDF-1.4"], "umowa.pdf", { type: "application/pdf" }), new File(["MZ"], "wirus.exe")];
    fireEvent.drop(screen.getByRole("group", { name: "Przeciągnij pliki tutaj" }), { dataTransfer: { files } });
    expect(await screen.findByText("wirus.exe: nie rozpoznano rodzaju pliku.")).toBeInTheDocument();
    const sent = calls.find((c) => c.method === "POST" && c.path === "/knowledge/k1/files")!.body as FormData;
    expect(sent.getAll("files")).toHaveLength(2);
  });

  it("usuwa plik po potwierdzeniu", async () => {
    const calls = api({ "DELETE /knowledge/k1/files/f2": () => ({ status: 204 }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/k1" });
    await user.click(await screen.findByRole("button", { name: "Usuń: schemat.png" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Usuń" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.path === "/knowledge/k1/files/f2")).toBe(true));
  });

  it("podwidok pliku: podgląd PDF, opis, wersje, przywrócenie i podmiana", async () => {
    const detail = {
      ...PDF,
      knowledge_title: "Umowy",
      text: "## Strona 1\nTermin 30 dni",
      text_truncated: false,
      versions: [
        { id: "v2", number: 2, name: "umowa.pdf", size: 2048, current: true, created_at: "2026-12-21T10:00:00" },
        { id: "v1", number: 1, name: "umowa-stara.pdf", size: 1024, current: false, created_at: "2026-12-20T10:00:00" },
      ],
    };
    const calls = api({
      "GET /knowledge/k1/files/f1": () => ({ json: detail }),
      "PATCH /knowledge/k1/files/f1": () => ({ json: PDF }),
      "POST /knowledge/k1/files/f1/versions/v1/restore": () => ({ json: PDF }),
      "PUT /knowledge/k1/files/f1/content": () => ({ json: PDF }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/k1/files/f1" });
    const frame = await screen.findByTitle("Podgląd: umowa.pdf");
    expect(frame).toHaveAttribute("src", "/api/knowledge/k1/files/f1/content?version=v2");
    expect(screen.getByRole("link", { name: "Umowy" })).toHaveAttribute("href", "/config/knowledge/k1");
    const description = screen.getByRole("textbox", { name: "Opis" });
    await user.type(description, "Umowa ramowa");
    await user.tab();
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ description: "Umowa ramowa" }));
    const versions = screen.getByRole("list", { name: "Wersje" });
    expect(within(versions).getByRole("link", { name: "Pobierz wersję 1" })).toHaveAttribute("href", "/api/knowledge/k1/files/f1/content?version=v1&download=1");
    await user.click(within(versions).getByRole("button", { name: "Przywróć" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/knowledge/k1/files/f1/versions/v1/restore")).toBe(true));
    await user.upload(screen.getByLabelText("Podmień plik"), new File(["%PDF-1.4"], "nowa.pdf", { type: "application/pdf" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT" && c.path === "/knowledge/k1/files/f1/content")).toBe(true));
  });

  it("zdjęcie w podwidoku jako obraz, DOCX jako wyciągnięty tekst", async () => {
    api({
      "GET /knowledge/k1/files/f2": () => ({ json: { ...PHOTO, knowledge_title: "Umowy", text: "", text_truncated: false, versions: [{ id: "p1", number: 1, name: "schemat.png", size: 2048, current: true, created_at: "2026-12-21T10:00:00" }] } }),
      "GET /knowledge/k1/files/f3": () => ({
        json: { ...PDF, id: "f3", name: "cennik.docx", kind: "docx", group: "docx", content_type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document", inline: false, knowledge_title: "Umowy", text: "# Cennik\n| Kawa | 12 |", text_truncated: false, versions: [] },
      }),
    });
    const { unmount } = renderApp(<App />, { route: "/config/knowledge/k1/files/f2" });
    expect(await screen.findByRole("img", { name: "Sieć w biurze" })).toHaveAttribute("src", "/api/knowledge/k1/files/f2/content?version=p1");
    unmount();
    renderApp(<App />, { route: "/config/knowledge/k1/files/f3" });
    expect(await screen.findByText(/\| Kawa \| 12 \|/)).toBeInTheDocument();
    expect(screen.queryByTitle(/Podgląd/)).not.toBeInTheDocument();
  });
});
