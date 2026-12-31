// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler, saveForm } from "@/test/utils";
import { SOURCES_EN, SOURCES_PL } from "@/shared/i18n.sources";
import { DEFAULT_CONFIG } from "../sourcesApi";

const SOURCE = {
  id: "w1",
  kind: "url",
  title: "Dokumentacja",
  value: "https://acme.atlassian.net/wiki",
  credential_id: null,
  config: { ...DEFAULT_CONFIG },
  used_by: [],
  used_by_agents: [],
  used_by_skills: [],
  updated_at: "2026-12-07T10:00:00",
};

const ITEM = {
  id: "i1",
  ref: "https://acme.atlassian.net/wiki/spaces/PAY/pages/100",
  include_children: true,
  implicit: false,
  title: "Płatności",
  status: "ok",
  error: "",
  documents: 2,
  remote_updated_at: "2026-12-01T08:00:00",
  remote_author: "Ala",
  checked_at: "2026-12-07T09:00:00",
};

const OVERVIEW = { supported: true, accepts_links: true, hierarchical: true, items: [ITEM], documents: 2, chunks: 5, vectors: 0, embedding_error: null };


const api = (routes: Record<string, Handler> = {}) =>
  mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /credentials": () => ({ json: { items: [], total: 0 } }),
    "GET /role-options": () => ({ json: { items: [{ id: "auditor", name: "", builtin: true }], total: 1 } }),
    "GET /knowledge-options/users": () => ({ json: { items: [{ id: "u2", name: "Ala" }], total: 1 } }),
    "GET /folders": () => ({ json: { items: [] } }),
    "GET /knowledge/w1": () => ({ json: SOURCE }),
    "GET /knowledge/w1/index": () => ({ json: OVERVIEW }),
    "GET /knowledge/w1/documents": () => ({ json: { items: [{ id: "d1", title: "Timeout", url: "", updated_at: null, categories: {} }], total: 1 } }),
    ...routes,
  });

describe("wiedza z linków", () => {
  it("PL i EN mają te same klucze", () => {
    expect(Object.keys(SOURCES_EN).sort()).toEqual(Object.keys(SOURCES_PL).sort());
  });

  it("nowy adres z kategoriami i odbiorcami", async () => {
    const calls = api({ "POST /knowledge": () => ({ status: 201, json: { id: "w1" } }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/new" });
    await user.click(await screen.findByRole("radio", { name: "Adres" }));
    expect(screen.queryByText(/Confluence/)).not.toBeInTheDocument();
    await user.type(screen.getByLabelText(/Nazwa źródła/), "Dokumentacja");
    await user.type(screen.getByLabelText(/Adres strony/), "https://acme.atlassian.net/wiki");
    await user.click(screen.getByRole("button", { name: /Rozwiń: Kto widzi treść/ }));
    // role też wybiera się w oknie: pierwszy przycisk to role, drugi użytkownicy
    await user.click((await screen.findAllByRole("button", { name: "Dodaj…" }))[0]!);
    await user.click(await within(await screen.findByRole("dialog")).findByRole("switch", { name: "Audytor" }));
    await user.keyboard("{Escape}");
    // użytkownicy tylko z okna wyboru, także gdy jest ich kilku
    expect(screen.queryByRole("switch", { name: "Ala" })).not.toBeInTheDocument();
    await user.click((await screen.findAllByRole("button", { name: "Dodaj…" }))[1]!);
    const picker = await screen.findByRole("dialog");
    await user.click(await within(picker).findByRole("switch", { name: "Ala" }));
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "Rozwiń: Kategorie" }));
    await user.type(screen.getByLabelText("Nazwa kategorii"), "Finanse{Enter}");
    await user.type(screen.getByLabelText("Nazwa kategorii"), "Umowy");
    await user.type(screen.getByLabelText(/Opis dla AI/), "kontrakty");
    await user.click(screen.getByRole("button", { name: "Dodaj kategorię" }));
    expect(screen.queryByText("Kategorie zaawansowane")).not.toBeInTheDocument();
    await saveForm(user);
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/knowledge")).toBe(true));
    const body = calls.find((c) => c.method === "POST")!.body as { kind: string; config: typeof DEFAULT_CONFIG };
    expect(body.kind).toBe("url");
    expect(body.config.audience).toEqual({ users: ["u2"], roles: ["auditor"], groups: [] });
    expect(body.config.categories.map((d) => d.key)).toEqual(["category"]);
    expect(body.config.categories[0]).toMatchObject({ multi: true, values: [{ value: "Finanse" }, { value: "Umowy", description: "kontrakty" }] });
    // Enter w polu kategorii nie zapisuje formularza
    expect(calls.filter((c) => c.method === "POST")).toHaveLength(1);
  });

  it("dostęp przez MCP: wybór serwera i narzędzi", async () => {
    const calls = api({
      "GET /mcp/servers": () => ({ json: { items: [{ id: "m1", name: "Atlas", tools: [{ name: "get_page", read_only: true }, { name: "delete_page" }] }], total: 1 } }),
      "PUT /knowledge/w1": () => ({ json: SOURCE }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/w1" });
    await user.click(await screen.findByRole("radio", { name: "Serwer MCP" }));
    await user.click(await screen.findByRole("button", { name: "Wybierz: Serwer MCP" }));
    await user.click(await screen.findByRole("radio", { name: "Atlas" }));
    await user.click(screen.getByRole("switch", { name: "get_page" }));
    await saveForm(user);
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    const body = calls.find((c) => c.method === "PUT")!.body as { config: typeof DEFAULT_CONFIG };
    expect(body.config.mcp_server_id).toBe("m1");
    expect(body.config.mcp_tools).toEqual(["get_page"]);
  });

  it("dostęp przez usługę zewnętrzną: wybór usługi i jej operacji", async () => {
    const calls = api({
      "GET /mcp/servers": () => ({ json: { items: [], total: 0 } }),
      "GET /mcp/tools/services": () => ({ json: { items: [{ id: "s1", name: "Wiki", folder_id: null, tool_count: 1 }], total: 1 } }),
      "GET /mcp/tools": () => ({ json: { items: [{ operation: "get_page", title: "Strona", read_only: true }, { operation: "get_page", title: "Strona", read_only: true, environment: "test" }] } }),
      "PUT /knowledge/w1": () => ({ json: SOURCE }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/w1" });
    await user.click(await screen.findByRole("radio", { name: "Usługa zewnętrzna" }));
    await user.click(await screen.findByRole("button", { name: "Wybierz: Usługa zewnętrzna" }));
    await user.click(await screen.findByRole("radio", { name: "Wiki" }));
    await user.click(await screen.findByRole("switch", { name: "get_page" }));
    await saveForm(user);
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    const body = calls.find((c) => c.method === "PUT")!.body as { config: typeof DEFAULT_CONFIG };
    expect(body.config.mcp_server_id).toBe("s1");
    expect(body.config.mcp_tools).toEqual(["get_page"]);
  });

  it("zapis bez zmiany ustawień nie wysyła konfiguracji", async () => {
    const calls = api({ "PUT /knowledge/w1": () => ({ json: SOURCE }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/w1" });
    await screen.findByRole("region", { name: "Linki i synchronizacja" });
    await user.type(screen.getByDisplayValue(SOURCE.title), " 2");
    await saveForm(user);
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect(calls.find((c) => c.method === "PUT")!.body).not.toHaveProperty("config");
  });

  it("linki: stan, dodanie ze sprawdzeniem i usunięcie", async () => {
    const calls = api({
      "POST /knowledge/w1/items": () => ({ status: 201, json: { items: [{ ...ITEM, id: "i2" }] } }),
      "POST /knowledge/w1/items/i2/check": () => ({ json: OVERVIEW }),
      "DELETE /knowledge/w1/items/i1": () => ({ status: 204 }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/w1" });
    const links = await screen.findByRole("region", { name: "Linki i synchronizacja" });
    const row = within(links).getByRole("listitem", { name: "Płatności" });
    expect(row).toHaveTextContent("Aktualne");
    expect(row).toHaveTextContent("Dokumenty: 2");
    expect(row).toHaveTextContent("Ala");
    await user.type(within(links).getByRole("textbox", { name: /Nowe linki/ }), "https://a.test/1{enter}https://a.test/2");
    await user.click(within(links).getByRole("switch", { name: "Z podstronami" }));
    await user.click(within(links).getByRole("button", { name: "Dodaj linki" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/knowledge/w1/items/i2/check")).toBe(true));
    expect(calls.find((c) => c.path === "/knowledge/w1/items")!.body).toEqual({ refs: ["https://a.test/1", "https://a.test/2"], include_children: true });
    await user.click(within(links).getByRole("button", { name: "Usuń z listy: Płatności" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Usuń" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.path === "/knowledge/w1/items/i1")).toBe(true));
  });

  it("źródło przez MCP: bez wklejania linków, wskazówki dla agenta, bez pustych sekcji", async () => {
    const source = { ...SOURCE, config: { ...DEFAULT_CONFIG, mcp_server_id: "m1", recipe: { fetch: {} } } };
    const calls = api({
      "GET /knowledge/w1": () => ({ json: source }),
      "GET /knowledge/w1/index": () => ({ json: { ...OVERVIEW, browsable: true, items: [], documents: 0, chunks: 0 } }),
      "GET /knowledge/w1/browse?ref=": () => ({ json: { items: [] } }),
      "GET /mcp/servers": () => ({ json: { items: [{ id: "m1", name: "Atlas", tools: [{ name: "get_page", read_only: true }] }], total: 1 } }),
      "PUT /knowledge/w1": () => ({ json: source }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/w1" });
    const sync = await screen.findByRole("region", { name: "Synchronizacja" });
    expect(sync).toHaveTextContent("Jeszcze nie pobierano");
    expect(screen.queryByRole("textbox", { name: /Nowe linki/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Dokumenty" })).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Próbne wyszukiwanie" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Rozwiń: Wybór ze źródła" }));
    // nic do wylistowania: zostaje wskazanie elementów wprost
    expect(await screen.findByRole("textbox", { name: /Adresy albo identyfikatory/ })).toBeInTheDocument();
    await user.type(screen.getByRole("textbox", { name: "Wskazówki dla agenta" }), "get_page");
    await saveForm(user);
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    const body = calls.filter((c) => c.method === "PUT").pop()!.body as { config: typeof DEFAULT_CONFIG };
    expect(body.config.agent_hint).toBe("get_page");
    expect(body.config.recipe).toBeNull();
  });

  it("wybór ze źródła: rozwinięcie przestrzeni i dodanie zaznaczonej strony", async () => {
    const node = (ref: string, title: string, extra: Record<string, unknown>) => ({ ref, title, kind: "page", selectable: true, expandable: true, added: false, ...extra });
    const calls = api({
      "GET /knowledge/w1/index": () => ({ json: { ...OVERVIEW, browsable: true } }),
      "GET /knowledge/w1/browse?ref=": () => ({ json: { items: [node("space:1", "Płatności (PAY)", { kind: "space", selectable: false })] } }),
      "GET /knowledge/w1/browse?ref=space%3A1": () => ({ json: { items: [node("https://c.test/p?pageId=1", "Zwroty", {}), node("https://c.test/p?pageId=2", "Limity", { added: true })] } }),
      "POST /knowledge/w1/items": () => ({ status: 201, json: { items: [{ ...ITEM, id: "i2" }] } }),
      "POST /knowledge/w1/items/i2/check": () => ({ json: { ...OVERVIEW, browsable: true } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/w1" });
    await user.click(await screen.findByRole("button", { name: "Rozwiń: Wybór ze źródła" }));
    const tree = screen.getByRole("region", { name: "Wybór ze źródła" });
    await user.click(await within(tree).findByRole("button", { name: "Rozwiń: Płatności (PAY)" }));
    expect(within(tree).queryByRole("switch", { name: "Wybierz: Płatności (PAY)" })).not.toBeInTheDocument();
    expect(await within(tree).findByRole("switch", { name: "Wybierz: Limity" })).toBeDisabled();
    await user.click(within(tree).getByRole("switch", { name: "Wybierz: Zwroty" }));
    // zwinięty rodzic mówi, że niżej coś jest wybrane
    await user.click(within(tree).getByRole("button", { name: "Zwiń: Płatności (PAY)" }));
    expect(within(tree).getByRole("listitem", { name: "Płatności (PAY)" })).toHaveTextContent("wybrane niżej: 2");
    await user.click(within(tree).getByRole("button", { name: "Dodaj zaznaczone: 1" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/knowledge/w1/items/i2/check")).toBe(true));
    expect(calls.find((c) => c.method === "POST" && c.path === "/knowledge/w1/items")!.body).toEqual({ refs: ["https://c.test/p?pageId=1"], include_children: true, trails: { "https://c.test/p?pageId=1": ["space:1"] } });
  });

  it("katalog: cały bez wyboru, po wyborze oznaczone foldery nadrzędne także bez rozwijania", async () => {
    const dir = { ...SOURCE, kind: "dir", value: "C:\\docs", config: DEFAULT_CONFIG };
    const overview = (items: unknown[]) => ({ ...OVERVIEW, accepts_links: false, hierarchical: false, browsable: true, items });
    const folder = { ref: "a", title: "a", kind: "folder", selectable: true, expandable: true, added: false };
    const routes = (items: unknown[]) => ({
      "GET /knowledge/w1": () => ({ json: dir }),
      "GET /knowledge/w1/index": () => ({ json: overview(items) }),
      "GET /knowledge/w1/browse?ref=": () => ({ json: { items: [folder] } }),
    });
    api(routes([{ ...ITEM, ref: "C:\\docs", title: "", implicit: true }]));
    const user = userEvent.setup();
    const first = renderApp(<App />, { route: "/config/knowledge/w1" });
    const card = await screen.findByRole("region", { name: "Wybór ze źródła" });
    expect(card).toHaveTextContent("Cały katalog");
    await user.click(within(card).getByRole("button", { name: "Rozwiń: Wybór ze źródła" }));
    expect(card).toHaveTextContent("Teraz indeksowany jest cały katalog");
    first.unmount();

    api(routes([{ ...ITEM, ref: "a/b/c.md", implicit: false }]));
    renderApp(<App />, { route: "/config/knowledge/w1" });
    const again = await screen.findByRole("region", { name: "Wybór ze źródła" });
    expect(again).toHaveTextContent("Wybrane: 1");
    await user.click(within(again).getByRole("button", { name: "Rozwiń: Wybór ze źródła" }));
    expect(await within(again).findByRole("listitem", { name: "a" })).toHaveTextContent("wybrane niżej: 1");
  });

  it("odświeżanie ręczne: informacja i zaznaczone pozycje zbiorczo", async () => {
    const two = { ...OVERVIEW, automatic: false, items: [ITEM, { ...ITEM, id: "i2", title: "Zwroty" }] };
    const calls = api({
      "GET /knowledge/w1/index": () => ({ json: two }),
      "POST /knowledge/w1/items/i2/check": () => ({ json: two }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/w1" });
    const links = await screen.findByRole("region", { name: "Linki i synchronizacja" });
    expect(links).toHaveTextContent("odświeżasz je ręcznie");
    await user.click(within(links).getByRole("checkbox", { name: "Zaznacz: Zwroty" }));
    await user.click(within(links).getByRole("button", { name: "Odśwież zaznaczone: 1" }));
    await waitFor(() => expect(calls.filter((c) => c.method === "POST").map((c) => c.path)).toEqual(["/knowledge/w1/items/i2/check"]));
  });

  it("zapisane źródło: rodzaju nie da się zmienić, dokumenty mają ścieżkę i filtr kategorii", async () => {
    const doc = { id: "d1", title: "Timeout", url: "", location: "C:\\docs\\timeout.md", updated_at: null, categories: { category: ["Finanse", "Umowy"] } };
    const calls = api({
      "GET /knowledge/w1/documents": () => ({ json: { items: [doc], total: 1, categories: [{ key: "category", label: "Kategorie", value: "Finanse", count: 1 }] } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/w1" });
    const documents = await screen.findByRole("region", { name: "Dokumenty" });
    expect(await within(documents).findByText("C:\\docs\\timeout.md")).toBeInTheDocument();
    expect(screen.queryByRole("radio", { name: "Tekst" })).not.toBeInTheDocument();
    expect(screen.getByText("Adres")).toBeInTheDocument();
    await user.click(within(documents).getByRole("button", { name: "Finanse (1)" }));
    await waitFor(() => expect(calls.some((c) => c.path.includes("category=category%3AFinanse") || JSON.stringify(c).includes("category%3AFinanse"))).toBe(true));
    await user.click(within(documents).getByRole("button", { name: "Zwiń: Dokumenty" }));
    expect(within(documents).getByRole("button", { name: "Rozwiń: Dokumenty" })).toBeInTheDocument();
    document.cookie = "abpm_cards=; max-age=0; path=/";
  });

  it("dokument: sekcje i poprawka kategorii", async () => {
    const calls = api({
      "GET /knowledge/w1": () => ({ json: { ...SOURCE, config: { ...DEFAULT_CONFIG, categories: [{ key: "system", label: "System", level: "section", values: [] }] } } }),
      "GET /knowledge/w1/documents/d1": () => ({
        json: { id: "d1", title: "Timeout", url: "javascript:alert(1)", updated_at: null, categories: {}, sections: [{ id: "s1", ordinal: 0, heading_path: ["Limit"], text: "30 sekund", categories: {}, manual: false }] },
      }),
      "PUT /knowledge/w1/documents/d1/categories": () => ({ json: {} }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/w1/documents/d1" });
    const section = await screen.findByRole("region", { name: "Limit" });
    expect(section).toHaveTextContent("30 sekund");
    expect(screen.queryByRole("link", { name: /Otwórz oryginał/ })).not.toBeInTheDocument();
    await user.type(await within(section).findByLabelText("System"), "Bramka");
    await saveForm(user);
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ section_id: "s1", categories: { system: "Bramka" } }));
  });
});
