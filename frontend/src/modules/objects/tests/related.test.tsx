// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

const text = (key: string, label: string) => ({ key, label, type: "text", required: false, unique: false, filterable: false, options: [] });
const PARENT = { id: "o1", key: "klient", name: "Klient", fields: [text("nazwa", "Nazwa")] };
const CHILD_FIELDS = [text("numer", "Numer"), { ...text("klient", "Klient"), type: "reference", ref_object: "o1" }];
const LIST = { id: "l1", name: "Zamówienia", child_object_id: "o2", child_name: "Zamówienie", field: "klient", run_action: true, broken: false, fields: CHILD_FIELDS, columns: [{ field: "numer", link: true }, { field: "klient", link: true }] };
const RECORDS = {
  items: [
    { id: "z1", data: { numer: "Z/1", klient: "r1" }, updated_at: "" },
    { id: "z2", data: { numer: "Z/2", klient: "r1" }, updated_at: "" },
  ],
  total: 2,
  refs: { klient: { r1: "Acme" } },
};
const PROCESSES = {
  items: [
    { id: "p1", name: "Analiza", description: "", input_key: "zamowienie", direct: true },
    { id: "p2", name: "Z powodem", description: "", input_key: "zamowienie", direct: false },
  ],
};

describe("Listy powiązane", () => {
  it("rekord pokazuje rekordy podrzędne z hiperłączami, a zaznaczone uruchamiają proces razem", async () => {
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects/o1": () => ({ json: PARENT }),
      "GET /objects/o1/records/r1": () => ({ json: { data: { nazwa: "Acme" } } }),
      "GET /objects/o1/related-lists": () => ({ json: { items: [LIST] } }),
      "GET /objects/o2/records": () => ({ json: RECORDS }),
      "GET /processes/accepting-record/o2": () => ({ json: PROCESSES }),
      "POST /process-runs/bulk": () => ({ status: 201, json: { started: [{ record_id: "z1", run_id: "a" }], failed: [{ record_id: "z2", message: "Brak danych." }] } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/objects/o1/data/r1" });

    const table = await screen.findByRole("table", { name: "Zamówienia" });
    expect(within(table).getByRole("link", { name: "Z/1" })).toHaveAttribute("href", "/config/objects/o2/data/z1");
    expect(within(table).getAllByRole("link", { name: "Acme" })[0]).toHaveAttribute("href", "/config/objects/o1/data/r1");
    const query = new URLSearchParams(calls.find((c) => c.path.startsWith("/objects/o2/records"))!.path.split("?")[1]);
    expect(JSON.parse(query.get("filters")!)).toEqual({ op: "and", items: [{ field: "klient", op: "eq", value: "r1" }] });

    await user.click(within(table).getByRole("checkbox", { name: "Zaznacz wszystkie na stronie" }));
    const bar = screen.getByRole("group", { name: "Zaznaczone rekordy" });
    expect(bar).toHaveTextContent("Zaznaczono: 2");
    await user.click(within(bar).getByRole("button", { name: "Uruchom proces" }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByRole("button", { name: /Z powodem/ })).toBeDisabled();
    await user.click(within(dialog).getByRole("button", { name: /Analiza/ }));
    await waitFor(() => expect(within(dialog).getByRole("status")).toHaveTextContent("Uruchomione przebiegi: 1"));
    expect(dialog).toHaveTextContent("Z/2: Brak danych.");
    expect(calls.find((c) => c.path === "/process-runs/bulk")?.body).toEqual({ process_id: "p1", object_id: "o2", record_ids: ["z1", "z2"] });
  });

  it("nowa lista: wybór obiektu podrzędnego ustawia kolumny i hiperłącze", async () => {
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects/o1": () => ({ json: PARENT }),
      "GET /objects/o1/related-candidates": () => ({ json: { items: [{ object_id: "o2", object_name: "Zamówienie", field: "klient", field_label: "Klient", fields: CHILD_FIELDS }] } }),
      "POST /objects/o1/related-lists": () => ({ status: 201, json: LIST }),
      "GET /objects/o1/related-lists": () => ({ json: { items: [] } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/objects/o1/related/new" });
    await user.click(await screen.findByRole("button", { name: "Wybierz: Obiekt podrzędny" }));
    await user.click(await screen.findByRole("radio", { name: "Zamówienie (pole Klient)" }));
    expect(screen.getByLabelText(/^Nazwa listy/)).toHaveValue("Zamówienie");
    expect(screen.getByRole("switch", { name: "Hiperłącze: Numer" })).toBeChecked();
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "POST")?.body).toEqual({ name: "Zamówienie", child_object_id: "o2", field: "klient", columns: [{ field: "numer", link: true }], run_action: true }),
    );
  });

  it("kreator obiektu: „Lista powiązana” z palety Dane dodaje listę w oknie, a bloczek pozwala ją usunąć", async () => {
    let lists: unknown[] = [];
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects/o1": () => ({ json: PARENT }),
      "GET /objects/o1/related-candidates": () => ({ json: { items: [{ object_id: "o2", object_name: "Zamówienie", field: "klient", field_label: "Klient", fields: CHILD_FIELDS }] } }),
      "GET /objects/o1/related-lists": () => ({ json: { items: lists } }),
      "POST /objects/o1/related-lists": () => {
        lists = [LIST];
        return { status: 201, json: LIST };
      },
      "DELETE /objects/o1/related-lists/l1": () => {
        lists = [];
        return { status: 204 };
      },
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/objects/o1" });
    const palette = await screen.findByRole("region", { name: "Dane" });
    await user.click(within(palette).getByRole("button", { name: "Dodaj pole: Lista powiązana" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(await within(dialog).findByRole("button", { name: "Wybierz: Obiekt podrzędny" }));
    await user.click(await screen.findByRole("radio", { name: "Zamówienie (pole Klient)" }));
    await user.click(within(dialog).getByRole("button", { name: "Zapisz" }));

    const block = await screen.findByRole("region", { name: "Listy powiązane" });
    expect(block).toHaveTextContent("Zamówienia");
    // okno nie zapisuje samego obiektu
    expect(calls.some((c) => c.method === "PUT")).toBe(false);
    await user.click(within(block).getByRole("button", { name: "Usuń listę: Zamówienia" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Usuń" }));
    await waitFor(() => expect(screen.queryByRole("region", { name: "Listy powiązane" })).not.toBeInTheDocument());
    expect(calls.some((c) => c.method === "DELETE")).toBe(true);
  });

  it("lista wszystkich rekordów: kolumna „Odwołanie” prowadzi do wskazanego rekordu", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects/o2": () => ({ json: { id: "o2", name: "Zamówienie", fields: CHILD_FIELDS } }),
      "GET /objects/o2/views": () => ({ json: { items: [] } }),
      "GET /objects/o2/records": () => ({ json: RECORDS }),
    });
    renderApp(<App />, { route: "/config/objects/o2/data" });
    const table = await screen.findByRole("table", { name: "Zamówienie" });
    expect(within(table).getByRole("link", { name: "Z/1" })).toHaveAttribute("href", "/config/objects/o2/data/z1");
    expect(within(table).getAllByRole("link", { name: "Acme" })[0]).toHaveAttribute("href", "/config/objects/o1/data/r1");
  });
});
