// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { RELATIONS_EN, RELATIONS_PL } from "@/shared/i18n.relations";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";
import { DEFAULT_CONFIG } from "../sourcesApi";

const SOURCE = {
  id: "k1",
  kind: "text",
  title: "Płatności",
  value: "treść",
  credential_id: null,
  config: { ...DEFAULT_CONFIG },
  used_by: [],
  used_by_agents: [],
  used_by_skills: [],
  updated_at: "2026-12-28T10:00:00",
};

const RELATION = {
  id: "r1",
  knowledge_id: "k1",
  knowledge_title: "Płatności",
  document_id: "d1",
  document_title: "Limit autoryzacji",
  document_missing: false,
  kind: "merge_request",
  value: "https://git.example.test/demo/-/merge_requests/7",
  title: "Zmiana limitu",
  note: "",
  origin: "agent",
  author: "Ola",
  agent: "Analityk",
  limited_to: "Ola",
  created_at: "2026-12-28T10:00:00",
  updated_at: "2026-12-28T10:00:00",
  can_change: true,
  can_release: true,
};

const OVERVIEW = { supported: true, accepts_links: false, items: [], documents: 1, chunks: 1, vectors: 0, embedding_error: null };

const api = (routes: Record<string, Handler> = {}) =>
  mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /role-options": () => ({ json: { items: [], total: 0 } }),
    "GET /folders": () => ({ json: { items: [] } }),
    "GET /mcp/servers": () => ({ json: { items: [] } }),
    "GET /knowledge": () => ({ json: { items: [] } }),
    "GET /knowledge/k1": () => ({ json: SOURCE }),
    "GET /knowledge/k1/index": () => ({ json: OVERVIEW }),
    "GET /knowledge/k1/documents": () => ({ json: { items: [], total: 0 } }),
    "GET /knowledge/k1/relations": () => ({ json: { items: [RELATION], total: 1 } }),
    "GET /knowledge/k1/relations/r1": () => ({ json: RELATION }),
    "GET /knowledge-relations": () => ({ json: { items: [RELATION], total: 1 } }),
    ...routes,
  });

describe("powiązania wiedzy", () => {
  it("PL i EN mają te same klucze", () => {
    expect(Object.keys(RELATIONS_EN).sort()).toEqual(Object.keys(RELATIONS_PL).sort());
  });

  it("sekcja przy źródle pokazuje wpis z pochodzeniem i usuwa go po potwierdzeniu", async () => {
    const calls = api({ "DELETE /knowledge/k1/relations/r1": () => ({ status: 204 }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/k1" });
    const card = await screen.findByRole("region", { name: "Powiązania" });
    const row = await within(card).findByRole("listitem", { name: "Zmiana limitu" });
    expect(within(row).getByText("Merge request")).toBeInTheDocument();
    expect(within(row).getByText(/agent Analityk/)).toBeInTheDocument();
    expect(within(row).getByText("widzi tylko: Ola")).toBeInTheDocument();
    expect(within(row).getByRole("link", { name: "Limit autoryzacji" })).toBeInTheDocument();
    await user.click(within(row).getByRole("button", { name: "Usuń: Zmiana limitu" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Usuń" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.path === "/knowledge/k1/relations/r1")).toBe(true));
  });

  it("cudzy prywatny wpis agenta w tle można tylko usunąć", async () => {
    const hidden = { ...RELATION, origin: "system", value: "", title: "", agent: "", author: "", limited_to: "Jan", hidden: true, can_release: false };
    const calls = api({
      "GET /knowledge/k1/relations": () => ({ json: { items: [hidden], total: 1 } }),
      "DELETE /knowledge/k1/relations/r1": () => ({ status: 204 }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/k1" });
    const card = await screen.findByRole("region", { name: "Powiązania" });
    const name = "Prywatny wpis agenta w tle z cudzej pracy";
    const row = await within(card).findByRole("listitem", { name });
    expect(within(row).queryByRole("link", { name: `Edytuj: ${name}` })).not.toBeInTheDocument();
    expect(within(row).queryByText(/Jan/)).not.toBeInTheDocument();
    await user.click(within(row).getByRole("button", { name: `Usuń: ${name}` }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Usuń" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE")).toBe(true));
  });

  it("nowe powiązanie zapisuje wartość i wraca do źródła", async () => {
    const calls = api({ "POST /knowledge/k1/relations": () => ({ status: 201, json: RELATION }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/k1/relations/new" });
    await user.type(await screen.findByLabelText(/Numer, adres albo nazwa/), "DEMO-12");
    await user.type(screen.getByLabelText("Krótki opis"), "Historyjka");
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/knowledge/k1/relations")).toBe(true));
    const body = calls.find((c) => c.method === "POST")!.body;
    expect(body).toMatchObject({ kind: "issue", value: "DEMO-12", title: "Historyjka", document_id: null });
  });

  it("edycja wpisu agenta pozwala udostępnić go wszystkim i zachowuje dokument", async () => {
    const calls = api({ "PUT /knowledge/k1/relations/r1": () => ({ json: RELATION }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/k1/relations/r1" });
    await user.click(await screen.findByRole("switch", { name: "Udostępnij wszystkim z dostępem" }));
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect(calls.find((c) => c.method === "PUT")!.body).toMatchObject({ document_id: "d1", release: true, kind: "merge_request" });
  });

  it("wyszukiwanie we wszystkich źródłach pyta o wpisaną wartość i pokazuje źródło", async () => {
    const calls = api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/relations" });
    const row = await screen.findByRole("listitem", { name: "Zmiana limitu" });
    expect(within(row).getByRole("link", { name: "Płatności" })).toBeInTheDocument();
    await user.type(screen.getByLabelText("Szukaj po numerze, adresie albo opisie"), "DEMO");
    await waitFor(() => expect(calls.some((c) => c.path.startsWith("/knowledge-relations?") && c.path.includes("q=DEMO"))).toBe(true));
  });

  it("element XBPM wybiera się w oknie, a na liście prowadzi do niego odnośnik", async () => {
    const element = { ...RELATION, id: "r2", kind: "process_run", value: "run-1", title: "", element: { title: "Rozliczenie marca", url: "/runs/run-1" }, limited_to: null };
    const blank = { ...RELATION, id: "r3", kind: "conversation", value: "", title: "", element: null, hidden: true };
    const calls = api({
      "GET /knowledge/k1/relations": () => ({ json: { items: [element, blank], total: 2 } }),
      "GET /knowledge-elements": () => ({ json: { items: [{ id: "run-1", title: "Rozliczenie marca", detail: "2026-12-28T10:00:00" }], total: 1 } }),
      "POST /knowledge/k1/relations": () => ({ json: element }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/knowledge/k1/relations/new" });
    await user.click(await screen.findByRole("button", { name: /Rodzaj/ }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("radio", { name: "Przebieg procesu" }));
    await user.click(await screen.findByRole("button", { name: "Wybierz: Przebieg procesu" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("radio", { name: /Rozliczenie marca/ }));
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({ kind: "process_run", value: "run-1" }));
    expect(await screen.findByRole("link", { name: "Rozliczenie marca" })).toHaveAttribute("href", "/runs/run-1");
    expect(screen.getByRole("listitem", { name: "Element usunięty albo bez dostępu" })).toBeInTheDocument();
  });
});
