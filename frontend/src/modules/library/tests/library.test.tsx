// SPDX-License-Identifier: LicenseRef-ABPM
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LibraryFilePage } from "../LibraryFilePage";
import { LibraryPage } from "../LibraryPage";
import { formatSize, listUrl, type LibraryFile } from "../model";

const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
const file = (id: string, name: string, extra: Partial<LibraryFile> = {}): LibraryFile => ({
  id,
  name,
  media_type: "text/markdown",
  size: 2048,
  source: "chat",
  run_id: "run-1234567",
  source_ref: "conv-1",
  agent_id: "a1",
  agent_name: "Autor",
  folder_id: null,
  visibility: "private",
  owner_id: "u1",
  mine: true,
  image: false,
  text: true,
  created_at: "2026-12-01T10:00:00Z",
  ...extra,
});
const FOLDERS = [
  { id: "f1", name: "Raporty", parent_id: null, scope: "library" },
  { id: "f2", name: "2026", parent_id: "f1", scope: "library" },
];

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function listFetch(items: LibraryFile[], folders = FOLDERS) {
  return vi.fn(async (url: string) => (url.includes("/folders") ? reply({ items: folders }) : reply({ items, total: items.length })));
}
const calls = (fetch: ReturnType<typeof vi.fn>) => (fetch.mock.calls as unknown as [string, RequestInit?][]).map(([u]) => u);

describe("adres zapytania", () => {
  it("składa filtry, daty i strony; filtr „do” obejmuje cały dzień", () => {
    const base = { q: " raport ", scope: "mine", source: "process", from: "2026-12-01", to: "2026-12-31", sort: "created", dir: "desc", folder: "root", page: 3, size: 25 } as const;
    const url = listUrl(base);
    expect(url).toContain("q=raport");
    expect(url).toContain("source=process");
    expect(url).toContain("date_from=2026-12-01T00%3A00%3A00Z");
    expect(url).toContain("date_to=2027-01-01T00%3A00%3A00Z");
    expect(url).toContain("sort=new");
    expect(url).toContain("folder_id=root");
    expect(url).toContain("offset=50");
    expect(listUrl({ ...base, sort: "name", dir: "desc" })).toContain("sort=name_desc");
    expect(listUrl({ ...base, sort: "created", dir: "asc", folder: "" })).not.toContain("folder_id");
  });

  it("rozmiar pliku jest czytelny", () => {
    expect([formatSize(500), formatSize(2048), formatSize(5 * 1024 * 1024)]).toEqual(["500 B", "2.0 kB", "5.0 MB"]);
  });
});

describe("lista Biblioteki", () => {
  it("pokazuje foldery i pliki, a szukanie i filtry idą do serwera", async () => {
    const fetch = listFetch([file("p1", "raport.md"), file("p2", "dane.csv", { source: "process", media_type: "text/csv" })]);
    vi.stubGlobal("fetch", fetch);
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/library"]}>
        <LibraryPage />
      </MemoryRouter>,
    );
    expect(await screen.findByText("raport.md")).toBeInTheDocument();
    expect(screen.getByText("dane.csv")).toBeInTheDocument();
    expect(screen.getByText("Raporty")).toBeInTheDocument();
    expect(screen.queryByText("2026")).toBeNull(); // podfolder jest w środku folderu
    expect(calls(fetch).some((u) => u.includes("folder_id=root"))).toBe(true);

    await user.type(screen.getByRole("searchbox", { name: "Szukaj plików i agentów" }), "dane");
    await waitFor(() => expect(calls(fetch).some((u) => u.includes("q=dane") && !u.includes("folder_id"))).toBe(true));

    await user.click(screen.getByRole("button", { name: /Filtry/ }));
    await user.click(screen.getByRole("button", { name: "Proces" }));
    await waitFor(() => expect(calls(fetch).some((u) => u.includes("source=process"))).toBe(true));
    await user.type(screen.getByLabelText("Utworzono do"), "2026-12-31");
    await waitFor(() => expect(calls(fetch).some((u) => u.includes("date_to=2027-01-01"))).toBe(true));
  });

  it("w folderze prosi o jego pliki i pokazuje podfoldery", async () => {
    const fetch = listFetch([file("p1", "wynik.md", { folder_id: "f1" })]);
    vi.stubGlobal("fetch", fetch);
    render(
      <MemoryRouter initialEntries={["/library?folder=f1"]}>
        <LibraryPage />
      </MemoryRouter>,
    );
    expect(await screen.findByText("wynik.md")).toBeInTheDocument();
    expect(screen.getByText("2026")).toBeInTheDocument();
    expect(calls(fetch).some((u) => u.includes("folder_id=f1"))).toBe(true);
  });

  it("bez plików i folderów pokazuje pusty stan", async () => {
    vi.stubGlobal("fetch", listFetch([], []));
    render(
      <MemoryRouter initialEntries={["/library"]}>
        <LibraryPage />
      </MemoryRouter>,
    );
    expect(await screen.findByText("Pliki, które przygotują agenci, pojawią się tutaj.")).toBeInTheDocument();
  });

  it.each(["cards", "table"])("plik przeciągnięty na folder trafia do niego (%s), także na drugiej stronie", async (view) => {
    if (view === "table") document.cookie = `abpm_list_views=${encodeURIComponent(JSON.stringify({ "/library": "table" }))}; path=/`;
    const fetch = listFetch([file("p1", "raport.md")]);
    vi.stubGlobal("fetch", fetch);
    render(
      <MemoryRouter initialEntries={["/library?page=2"]}>
        <LibraryPage />
      </MemoryRouter>,
    );
    const data = new Map<string, string>();
    const dataTransfer = { setData: (k: string, v: string) => data.set(k, v), getData: (k: string) => data.get(k) ?? "", effectAllowed: "" };
    const row = (text: string) => screen.getByText(text).closest(view === "table" ? "tr" : "li")!;
    await screen.findByText("raport.md");
    fireEvent.dragStart(row("raport.md"), { dataTransfer });
    fireEvent.drop(row("Raporty"), { dataTransfer });
    await waitFor(() => {
      const patch = (fetch.mock.calls as unknown as [string, RequestInit?][]).find(([, i]) => i?.method === "PATCH");
      expect(patch?.[0]).toBe("/api/library/files/p1");
      expect(JSON.parse(String(patch?.[1]?.body))).toEqual({ folder_id: "f1" });
    });
    expect(!!screen.queryByRole("table")).toBe(view === "table");
    document.cookie = "abpm_list_views=; path=/; max-age=0";
  });

  it("usuwa plik po potwierdzeniu", async () => {
    const fetch = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.includes("/folders")) return reply({ items: [] });
      if (init?.method === "DELETE") return new Response(null, { status: 204 });
      return reply({ items: [file("p1", "raport.md")], total: 1 });
    });
    vi.stubGlobal("fetch", fetch);
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/library"]}>
        <LibraryPage />
      </MemoryRouter>,
    );
    await user.click(await screen.findByRole("button", { name: "Usuń: raport.md" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Usuń" }));
    await waitFor(() => expect((fetch.mock.calls as unknown as [string, RequestInit?][]).some(([u, i]) => u === "/api/library/files/p1" && i?.method === "DELETE")).toBe(true));
  });
});

describe("plik Biblioteki", () => {
  function open(f: LibraryFile, extra: (url: string, init?: RequestInit) => Response | undefined = () => undefined) {
    const fetch = vi.fn(async (url: string, init?: RequestInit) => {
      const hit = extra(url, init);
      if (hit) return hit;
      if (url.includes("/folders")) return reply({ items: FOLDERS });
      if (url.endsWith("/text")) return reply({ text: "# Raport\nTreść", truncated: false });
      return reply(f);
    });
    vi.stubGlobal("fetch", fetch);
    render(
      <MemoryRouter initialEntries={[`/library/${f.id}`]}>
        <Routes>
          <Route path="/library/:fileId" element={<LibraryFilePage />} />
          <Route path="/library" element={<p>lista</p>} />
        </Routes>
      </MemoryRouter>,
    );
    return fetch;
  }

  it("pokazuje początek tekstu, dane i link do pobrania", async () => {
    open(file("p1", "raport.md"));
    expect(await screen.findByText(/Treść/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Pobierz/ })).toHaveAttribute("href", "/api/library/files/p1/download");
    expect(screen.getByText("2.0 kB")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "run-1234" })).toHaveAttribute("href", "/runs/run-1234567");
  });

  it("obraz ma podgląd przez <img>, a inny typ podpowiedź o pobraniu", async () => {
    open(file("p2", "wykres.svg", { image: true, text: false, media_type: "image/svg+xml" }));
    expect(await screen.findByRole("img", { name: "wykres.svg" })).toHaveAttribute("src", "/api/library/files/p2/preview");
    cleanup();
    open(file("p3", "dane.bin", { text: false, media_type: "application/octet-stream" }));
    expect(await screen.findByText("Ten typ pliku nie ma podglądu. Pobierz go, żeby go otworzyć.")).toBeInTheDocument();
  });

  it("cudzy plik można tylko oglądać i pobierać", async () => {
    open(file("p9", "cudzy.md", { mine: false, owner_id: "u2" }));
    expect(await screen.findByText(/udostępniony Ci przez inną osobę/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Usuń: cudzy.md" })).toBeNull();
  });
});
