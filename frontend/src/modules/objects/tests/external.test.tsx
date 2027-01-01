// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { fromForm, toForm } from "../builder";
import type { ObjectField } from "../ObjectsPage";

const SYSTEM = { id: "analyst.baza", label: { pl: "Baza próbna", en: "Sample" }, language: "sql", example: "SELECT 1", keywords: [], fields: [], credentials: [], credential_required: false };
const env = (base_url: string | null) => ({ base_url, credential_id: null, enabled: !!base_url, options: {} });
const SERVICE = {
  id: "s1", name: "Hurtownia", base_url: "baza://db", format: "connector", source_url: null, credential_id: null, timeout_seconds: 30, operation_count: 0, enabled_count: 0,
  settings: { active_environment: "test", mock: false, mock_active: {}, connector: "analyst.baza", environments: { test: env("baza://db"), integration: env(null), preproduction: env(null), production: env(null) } },
  operations: [],
};
const SOURCE = { service_id: "s1", environment: "", source: "table", resource: "public.zamowienia", query: "", key: ["id"], allow_create: false, allow_update: false, allow_delete: false };
const PREVIEW = {
  columns: [{ name: "id", type: "integer", nullable: false }, { name: "MIASTO", type: "text", nullable: true }],
  key: ["id"],
  fields: [{ key: "id", label: "Id", column: "id", type: "number" }, { key: "miasto", label: "Miasto", column: "MIASTO", type: "text" }],
};
const field = (key: string, type: string, column: string) => ({ key, label: key, type, column, required: false, unique: false, filterable: false, options: [], section: "" });
const object = (external: object = SOURCE) => ({ id: "o1", key: "zamowienia", name: "Zamówienia", description: "", version: 1, published_version: 1, revision: "a", editable: true, fields: [field("id", "number", "id"), field("miasto", "text", "MIASTO")], sections: null, rules: [], layouts: [], external });
const base = (external?: object) => ({
  "GET /me": () => ({ json: ADMIN }),
  "GET /services/connectors": () => ({ json: { items: [SYSTEM] } }),
  "GET /services": () => ({ json: { items: [SERVICE], total: 1 } }),
  "GET /services/s1": () => ({ json: SERVICE }),
  "GET /services/s1/resources": () => ({ json: { items: [{ name: "public.zamowienia", kind: "table", description: "" }], total: 1 } }),
  "POST /objects/external/preview": () => ({ json: PREVIEW }),
  "GET /objects/o1": () => ({ json: object(external) }),
  "GET /objects/o1/views": () => ({ json: { items: [] } }),
  "GET /objects/o1/records": () => ({ json: { items: [{ id: "ext_1", data: { id: 7, miasto: "Łódź" } }], total: 1, refs: {} } }),
  "GET /objects/o1/records/ext_1": () => ({ json: { id: "ext_1", data: { id: 7, miasto: "Łódź" } } }),
});

describe("Obiekt zewnętrzny", () => {
  it("edytor nie gubi kolumny pola", () => {
    const fields = object().fields as unknown as ObjectField[];
    expect(fromForm(toForm(fields, null), String).fields.map((f) => f.column)).toEqual(["id", "MIASTO"]);
  });

  it("kreator: usługa, tabela, pola z kolumn i zapis", async () => {
    const calls = mockApi({ ...base(), "POST /objects": () => ({ status: 201, json: { id: "o1" } }) });
    renderApp(<App />, { route: "/config/objects/new-external" });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /Usługa/ }));
    await user.click(await screen.findByRole("radio", { name: /Hurtownia/ }));
    await user.click(await screen.findByRole("button", { name: /Wybierz.*Tabela/ }));
    await user.click(await screen.findByRole("radio", { name: /public\.zamowienia/ }));
    expect(await screen.findByRole("list", { name: "Klucz wiersza" })).toHaveTextContent("id");
    expect(screen.getByRole("textbox", { name: /Nazwa/ })).toHaveValue("zamowienia");
    await user.click(screen.getByRole("switch", { name: "Zmiana" }));
    await user.click(screen.getByRole("switch", { name: "Id" }));
    await user.click(screen.getByRole("button", { name: "Utwórz" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/objects")).toBe(true));
    const sent = calls.find((c) => c.method === "POST" && c.path === "/objects")!.body as { external: object; fields: { column: string }[] };
    expect(sent.external).toEqual({ ...SOURCE, allow_update: true });
    expect(sent.fields.map((f) => f.column)).toEqual(["MIASTO"]);
  });

  it("karta źródła zapisuje prawa od razu, a karty zwykłych rekordów znikają", async () => {
    const calls = mockApi({ ...base(), "PUT /objects/o1/external": (body: unknown) => ({ json: object(body as object) }) });
    renderApp(<App />, { route: "/config/objects/o1" });
    const card = await screen.findByRole("region", { name: "Źródło" });
    await userEvent.click(await within(card).findByRole("switch", { name: "Usuwanie" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ ...SOURCE, allow_delete: true }));
    await waitFor(() => expect(within(card).getByRole("switch", { name: "Usuwanie" })).toBeChecked());
    expect(screen.queryByRole("region", { name: "API" })).toBeNull();
    expect(screen.queryByText("Eksport definicji")).toBeNull();
  });

  it("wyzwalacz zmian: pole daty zapisuje się w źródle i pokazuje usługę", async () => {
    const dated = { ...object(), fields: [...object().fields, { ...field("zmiana", "date", "UPDATED"), label: "Zmiana", date_format: "datetime" }] };
    const calls = mockApi({
      ...base(),
      "GET /objects/o1": () => ({ json: dated }),
      "PUT /objects/o1/external": (body: unknown) => ({ json: { ...dated, external: body } }),
      "GET /trigger-services": () => ({ json: { items: [{ id: "t7", name: "Rekord: Zamówienia", object_id: "o1" }] } }),
    });
    renderApp(<App />, { route: "/config/objects/o1" });
    const user = userEvent.setup();
    const card = await screen.findByRole("region", { name: "Wyzwalacz zmian" });
    await user.click(within(card).getByRole("radio", { name: /Zmiana/ }));
    await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ ...SOURCE, changed_field: "zmiana" }));
    expect(await within(card).findByRole("link", { name: "Rekord: Zamówienia" })).toHaveAttribute("href", "/config/triggers/t7");
  });

  it("bez praw zapisu nie ma przycisków, a rekord jest do odczytu", async () => {
    mockApi(base());
    const list = renderApp(<App />, { route: "/config/objects/o1/data" });
    expect((await screen.findAllByText("Łódź")).length).toBeGreaterThan(0);
    expect(screen.queryByText("Nowy rekord")).toBeNull();
    list.unmount();
    renderApp(<App />, { route: "/config/objects/o1/data/ext_1" });
    expect(await screen.findByDisplayValue("Łódź")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Usuń rekord" })).toBeNull();
  });

  it("włączone usuwanie i dodawanie daje przyciski", async () => {
    mockApi(base({ ...SOURCE, allow_create: true, allow_delete: true }));
    const list = renderApp(<App />, { route: "/config/objects/o1/data" });
    expect(await screen.findByText("Nowy rekord")).toBeInTheDocument();
    list.unmount();
    renderApp(<App />, { route: "/config/objects/o1/data/ext_1" });
    expect(await screen.findByRole("button", { name: "Usuń rekord" })).toBeInTheDocument();
    expect(await screen.findByDisplayValue("Łódź")).toBeDisabled();
  });

  it("lista odróżnia obiekty zewnętrzne odznaką i filtrem", async () => {
    const user = userEvent.setup();
    const item = (id: string, name: string, external: object | null) => ({ id, key: id, name, description: "", version: 1, published_version: 1, field_count: 2, folder_id: null, external });
    mockApi({ ...base(), "GET /objects": () => ({ json: { items: [item("o1", "Zamówienia", SOURCE), item("o2", "Notatki", null)], total: 2 } }) });
    renderApp(<App />, { route: "/config/objects" });
    await screen.findByText("Notatki");
    expect(screen.getAllByText("Zewnętrzny")).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: /^Filtry/ }));
    await user.click(await screen.findByRole("button", { name: "Zewnętrzne" }));
    await waitFor(() => expect(screen.queryByText("Notatki")).not.toBeInTheDocument());
    expect(screen.getByText("Zamówienia")).toBeInTheDocument();
  });
});
