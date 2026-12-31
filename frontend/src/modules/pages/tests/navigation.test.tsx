// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, saveForm } from "@/test/utils";
import { pagePath, problem, webUrl, newComponent } from "../pagesApi";

const BASE = { title: "", size: "full", column: 0, layout_columns: 2, object_id: null, filters: [], columns: [], sort: "", desc: false, limit: 20, metric: "count", field: "", group_by: "", by_month: false, chart: "bar", param: "", key_field: "", related: [], text: "" };
const page = (id: string, name: string, components: unknown[]) => ({ id, name, description: "", version: 1, can_edit: true, components });

const HOME = page("p1", "Przychodnia", [
  { ...BASE, id: "tab", type: "table", title: "Lekarze", object_id: "o1", open_page_id: "p2" },
  { ...BASE, id: "idz", type: "button", action: "page", open_page_id: "p2", pass_params: true },
  { ...BASE, id: "ukryty", type: "button", title: "Tajne", action: "page", open_page_id: "p9" },
  { ...BASE, id: "www", type: "button", title: "Nasza strona", action: "url", url: "https://example.com", new_tab: true },
  { ...BASE, id: "start", type: "button", title: "Przypomnij", action: "process", process_id: "pr1" },
]);
const NAV = { crumbs: [], menu: [{ id: "p1", name: "Przychodnia", current: true }, { id: "p2", name: "Lekarz", current: false }], targets: { p2: "Lekarz" } };
const BASE_ROUTES = {
  "GET /me": () => ({ json: ADMIN }),
  "GET /pages/p1": () => ({ json: HOME }),
  "GET /pages/p1/nav": () => ({ json: NAV }),
  "GET /pages/p1/components/tab/data": () => ({ json: { columns: [{ key: "nazwa", label: "Nazwa", type: "text" }], rows: [{ id: "r1", nazwa: "Nowak" }], total: 1 } }),
  "GET /pages/p2": () => ({ json: page("p2", "Lekarz", [{ ...BASE, id: "karta", type: "record", object_id: "o1", param: "_record" }]) }),
  "GET /pages/p2/nav": () => ({ json: { crumbs: [{ id: "p1", name: "Przychodnia" }], menu: [], targets: {} } }),
  "GET /pages/p2/components/karta/data": () => ({ json: { empty: false, id: "r1", fields: [{ key: "nazwa", label: "Nazwa", type: "text", value: "Nowak" }], sections: [], related: [] } }),
};

describe("Strony: nawigacja i przyciski", () => {
  it("adres przycisku to tylko http i https, a parametry strony trafiają do adresu", () => {
    expect(webUrl("https://example.com/x")).toBe(true);
    for (const bad of ["javascript:alert(1)", "//example.com", "example.com", "https://a b.com", "data:text/html,x", "https:\\\\example.com"]) expect(webUrl(bad)).toBe(false);
    expect(pagePath("p2", {})).toBe("/pages/p2");
    expect(decodeURIComponent(pagePath("p2", { _record: "r1", pusty: "" }))).toBe('/pages/p2?params={"_record":"r1"}');
    expect(problem(newComponent("button", []))).toBe("page");
    expect(problem({ ...newComponent("button", []), action: "url", url: "javascript:1" })).toBe("url");
  });

  it("wiersz tabeli otwiera podstronę z rekordem i ścieżką powrotu, menu pokazuje podstrony", async () => {
    const user = userEvent.setup();
    const calls = mockApi(BASE_ROUTES);
    renderApp(<App />, { route: "/pages/p1" });
    const menu = await screen.findByRole("navigation", { name: "Menu strony" });
    expect(within(menu).getByRole("link", { name: "Przychodnia" })).toHaveAttribute("aria-current", "page");
    expect(within(menu).getByRole("link", { name: "Lekarz" })).toHaveAttribute("href", "/pages/p2");
    // strona, której oglądający nie widzi, nie ma przycisku
    expect(screen.queryByText("Tajne")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Nasza strona/ })).toHaveAttribute("rel", "noopener noreferrer");
    const table = await screen.findByRole("table", { name: "Lekarze" });
    await user.click(within(table).getByRole("cell", { name: /Nowak/ }));
    expect(await screen.findByRole("heading", { name: "Lekarz" })).toBeInTheDocument();
    await waitFor(() => expect(calls.some((c) => c.path.startsWith("/pages/p2/components/karta/data") && decodeURIComponent(c.path).includes('"_record":"r1"'))).toBe(true));
    const crumbs = screen.getByRole("navigation", { name: /Ścieżka|Okruszki|Breadcrumb/i });
    expect(within(crumbs).getByRole("link", { name: "Przychodnia" })).toHaveAttribute("href", "/pages/p1");
  });

  it("proces bez pól rusza po potwierdzeniu", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      ...BASE_ROUTES,
      "GET /pages/p1/components/start/process": () => ({ json: { process_id: "pr1", name: "Przypomnienie", description: "", form: null } }),
      "POST /pages/p1/components/start/process": () => ({ status: 201, json: { run_id: "run1", can_open: true } }),
    });
    renderApp(<App />, { route: "/pages/p1" });
    await user.click(await screen.findByRole("button", { name: "Przypomnij" }));
    const dialog = await screen.findByRole("dialog", { name: "Uruchomić proces?" });
    expect(calls.some((c) => c.method === "POST" && c.path.endsWith("/process"))).toBe(false);
    await user.click(within(dialog).getByRole("button", { name: "Uruchom" }));
    expect(await screen.findByText(/Uruchomiono proces „Przypomnienie”/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Zobacz przebieg" })).toHaveAttribute("href", "/runs/run1");
  });

  it("proces z polami ma podwidok z formularzem startu", async () => {
    const user = userEvent.setup();
    const form = { sections: [{ title: "", columns: 1, fields: [{ key: "uwagi", label: "Uwagi", type: "text", required: false, options: [] }] }] };
    const calls = mockApi({
      ...BASE_ROUTES,
      "GET /pages/p1/components/start/process": () => ({ json: { process_id: "pr1", name: "Przypomnienie", description: "", form } }),
      "POST /pages/p1/components/start/process": () => ({ status: 201, json: { run_id: "run1", can_open: false } }),
    });
    renderApp(<App />, { route: "/pages/p1" });
    await user.click(await screen.findByRole("button", { name: "Przypomnij" }));
    await user.type(await screen.findByLabelText("Uwagi"), "pilne");
    await user.click(screen.getByRole("button", { name: "Uruchom" }));
    expect(await screen.findByText(/Uruchomiono proces/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Zobacz przebieg" })).not.toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ values: { uwagi: "pilne" } });
  });

  it("builder: przycisk wybiera stronę w oknie z szukaniem, a strona dostaje nadrzędną", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects": () => ({ json: { items: [], total: 0 } }),
      "GET /pages": () => ({ json: { items: [{ id: "p2", name: "Lekarz", description: "" }], total: 1 } }),
      "POST /pages": () => ({ status: 201, json: page("p3", "Nowa", []) }),
    });
    renderApp(<App />, { route: "/config/pages/new" });
    await user.type(await screen.findByLabelText(/^Nazwa \*/), "Nowa");
    const choose = async (scope: HTMLElement, label: string) => {
      await user.click(await within(scope).findByRole("button", { name: `Wybierz: ${label}` }));
      await user.click(await within(await screen.findByRole("dialog", { name: label })).findByRole("radio", { name: /Lekarz/ }));
    };
    await user.dblClick(screen.getByRole("button", { name: "Dodaj: Przycisk" }));
    await choose((await screen.findByRole("button", { name: "Gotowe" })).ownerDocument.body, "Strona");
    await user.click(screen.getByRole("button", { name: "Gotowe" }));
    // podstron nie ustawia się w edytorze
    expect(screen.queryByRole("button", { name: "Wybierz: Strona nadrzędna" })).toBeNull();
    for (const section of ["Podstawowe informacje", "Układ strony"]) expect(screen.getByRole("region", { name: section })).toBeInTheDocument();
    await saveForm(user);
    await waitFor(() => {
      const body = calls.find((c) => c.method === "POST" && c.path === "/pages")?.body;
      expect(body).toMatchObject({ parent_id: null, in_menu: true, components: [{ type: "button", action: "page", open_page_id: "p2", pass_params: true }] });
    });
  });

  it("builder: przycisk procesu pyta, skąd wziąć dane, etykietami pól", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects": () => ({ json: { items: [], total: 0 } }),
      "GET /pages": () => ({ json: { items: [], total: 0 } }),
      "GET /processes": () => ({ json: { items: [{ id: "pr1", name: "Oferta" }], total: 1 } }),
      "GET /processes/pr1": () => ({ json: { id: "pr1", name: "Oferta", spec: { inputs: { sections: [{ fields: [{ key: "klient", label: "Klient", type: "record" }] }] } } } }),
      "POST /pages": () => ({ status: 201, json: page("p3", "Nowa", []) }),
    });
    renderApp(<App />, { route: "/config/pages/new" });
    await user.type(await screen.findByLabelText(/^Nazwa \*/), "Nowa");
    await user.dblClick(screen.getByRole("button", { name: "Dodaj: Przycisk" }));
    const dialog = (await screen.findByRole("button", { name: "Gotowe" })).ownerDocument.body;
    await user.click(within(dialog).getByRole("radio", { name: "Uruchamia proces" }));
    await user.click(await within(dialog).findByRole("button", { name: "Wybierz: Proces" }));
    await user.click(await within(await screen.findByRole("dialog", { name: "Proces" })).findByRole("radio", { name: /Oferta/ }));
    await user.click(await within(dialog).findByRole("button", { name: "Wybierz: Klient" }));
    await user.click(await within(await screen.findByRole("dialog", { name: "Klient" })).findByRole("radio", { name: "Rekord z linku" }));
    await user.click(screen.getByRole("button", { name: "Gotowe" }));
    await saveForm(user);
    await waitFor(() => {
      const body = calls.find((c) => c.method === "POST" && c.path === "/pages")?.body;
      expect(body).toMatchObject({ components: [{ type: "button", action: "process", process_id: "pr1", process_inputs: [{ key: "klient", param: "_record" }] }] });
    });
  });
});
