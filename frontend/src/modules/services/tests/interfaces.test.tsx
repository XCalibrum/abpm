// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { fillFrom, type ObjectMethod } from "../interfaces";

const method = (key: string, label: string, reads: boolean, extra: Partial<ObjectMethod> = {}): ObjectMethod => ({
  key, label: { pl: label, en: label }, hint: { pl: "", en: "" }, required: true, reads, skippable: true, paged: false, filters: false, ...extra,
});
const METHODS = [
  method("list", "Lista rekordów", true, { skippable: false, paged: true }),
  method("search", "Wyszukiwanie po polach", true, { paged: true, filters: true }),
  method("create", "Dodanie rekordu", false),
  method("get", "Odczyt jednego rekordu", true),
  method("update", "Zmiana rekordu", false),
  method("delete", "Usunięcie rekordu", false),
];
const param = (name: string, location = "query") => ({ name, label: name, location, required: location === "path", description: "", schema: {} });
const op = (name: string, verb: string, path: string, params: unknown[] = []) => ({
  name, title: name, description: "", method: verb, path, protocol: "rest", read_only: verb === "GET", enabled: true, input_schema: {}, params, body_schema: {}, body_required: false,
  response_schema: null, response_example: null, error_schema: null, error_example: null, query: null, broker: null,
});
const env = (base_url: string | null) => ({ base_url, credential_id: null, enabled: !!base_url });
const SERVICE = {
  id: "s1", name: "CRM", base_url: "https://crm", format: "manual", source_url: null, credential_id: null, timeout_seconds: 30, operation_count: 5, enabled_count: 5, interfaces: [],
  settings: { active_environment: "test", mock: false, mock_active: {}, environments: { test: env("https://crm"), integration: env(null), preproduction: env(null), production: env(null) } },
  operations: [op("klienci", "GET", "/klienci", [param("page"), param("limit"), param("miasto")]), op("klient", "GET", "/klienci/{id}", [param("id", "path")]), op("dodaj", "POST", "/klienci"), op("zmien", "PATCH", "/klienci/{id}", [param("id", "path")])],
};
const PAGES = { paging: "page", page_arg: "page", size_arg: "limit" };
const SEARCH = { operation: "klienci", ...PAGES, filters: [{ field: "miasto", op: "eq", arg: "miasto" }] };
const SEEN = {
  items: [{ name: "Klienci", methods: { list: { operation: "klienci", ...PAGES }, search: SEARCH, get: { operation: "klient" }, create: { operation: "dodaj" }, update: { operation: "zmien" } } }],
  guesses: { klienci: { ...PAGES, filters: SEARCH.filters }, klient: { paging: "", page_arg: "", size_arg: "", filters: [] } },
};
const base = {
  "GET /me": () => ({ json: ADMIN }),
  "GET /credentials": () => ({ json: { items: [], total: 0 } }),
  "GET /services/connectors": () => ({ json: { items: [] } }),
  "GET /services/object-interface": () => ({ json: { methods: METHODS } }),
  "GET /services/s1": () => ({ json: SERVICE }),
  "GET /services/s1/interfaces/suggestions": () => ({ json: SEEN }),
  "POST /services/s1/interfaces/try": () => ({ json: { columns: [{ name: "id", type: "integer" }, { name: "miasto", type: "text" }], key: ["id"] } }),
};

describe("Interfejs obiektu zewnętrznego", () => {
  it("wybór listy podpowiada resztę, a brak operacji trzeba potwierdzić", async () => {
    const user = userEvent.setup();
    const saved: unknown[] = [];
    mockApi({
      ...base,
      "POST /services/s1/interfaces": (body: unknown) => {
        saved.push(body);
        return { status: 201, json: { ...SERVICE, interfaces: [{ id: "klienci", ready: true, problems: {}, ...(body as object) }] } };
      },
    });
    renderApp(<App />, { route: "/config/services/s1" });
    await user.click(await screen.findByRole("button", { name: "Interfejs obiektu zewnętrznego" }));
    const dialog = await screen.findByRole("dialog", { name: "Interfejs obiektu zewnętrznego" });
    expect(await within(dialog).findByText("Nieprzypisane metody: 6 z 6")).toBeInTheDocument();
    const list = within(dialog).getByRole("region", { name: "Lista rekordów" });
    await user.click(within(list).getByRole("button", { name: "Wybierz: Operacja usługi" }));
    // do listy pasują tylko operacje odczytu
    expect(screen.queryByRole("radio", { name: /dodaj/ })).not.toBeInTheDocument();
    await user.click(await screen.findByRole("radio", { name: /^klienci/ }));
    expect(await within(dialog).findByText("Nieprzypisane metody: 1 z 6")).toBeInTheDocument();
    expect(within(list).getByRole("radio", { name: "Numer strony" })).toBeChecked();
    const removal = within(dialog).getByRole("region", { name: "Usunięcie rekordu" });
    await user.click(within(removal).getByRole("switch", { name: "Ten system nie ma takiej operacji" }));
    expect(within(dialog).getByText("Wszystkie metody mają przypisanie.")).toBeInTheDocument();
    await waitFor(() => expect(within(dialog).getByRole("button", { name: "Wybierz: Pole z identyfikatorem" })).toHaveTextContent("id"));
    await user.click(within(dialog).getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(saved[0]).toEqual({ name: "Klienci", key: "id", methods: { ...SEEN.items[0]!.methods, delete: { unsupported: true } } });
    expect(screen.getByText("Gotowy")).toBeInTheDocument();
  });

  it("niekompletny zapis zostawia okno i pokazuje braki", async () => {
    const user = userEvent.setup();
    const broken = { id: "klienci", name: "Klienci", key: "", methods: {}, ready: false, problems: { list: "Przypisz operację.", key: "Wskaż pole." } };
    mockApi({ ...base, "GET /services/s1": () => ({ json: { ...SERVICE, interfaces: [broken] } }), "PUT /services/s1/interfaces/klienci": () => ({ json: { ...SERVICE, interfaces: [broken] } }) });
    renderApp(<App />, { route: "/config/services/s1" });
    expect(await screen.findByText("Do uzupełnienia: Lista rekordów, Pole z identyfikatorem")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Edytuj interfejs: Klienci" }));
    await user.click(await screen.findByRole("button", { name: "Zapisz" }));
    expect(await screen.findByText(/interfejs nie jest jeszcze kompletny/)).toBeInTheDocument();
    expect(screen.getByText("Przypisz operację.")).toBeInTheDocument();
  });

  it("bez dodatku nie ma przycisku", async () => {
    mockApi({ ...base, "GET /services/object-interface": () => ({ json: { methods: [] } }) });
    renderApp(<App />, { route: "/config/services/s1" });
    await screen.findByText("klienci");
    expect(screen.queryByRole("button", { name: "Interfejs obiektu zewnętrznego" })).not.toBeInTheDocument();
  });

  it("propozycja nie zmienia wybranych metod", () => {
    const out = fillFrom({ create: { unsupported: true }, get: { operation: "inna" } }, "klienci", SEEN as never);
    expect(out).toEqual({ create: { unsupported: true }, get: { operation: "inna" }, search: SEARCH, update: { operation: "zmien" } });
  });
});
