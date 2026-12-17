// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

const text = (key: string, label: string) => ({ key, label, type: "text", required: false, unique: false, filterable: false, options: [] });
const OBJECT = { id: "o1", key: "klient", name: "Klient", fields: [text("nazwa", "Nazwa"), text("email", "E-mail")] };
const MENU = {
  items: [
    { id: "a1", label: "Wyślij powitanie", description: "Agent pisze list powitalny.", icon: "mail" },
    { id: "a2", label: "Zamknij sprawę", description: "", icon: "archive" },
  ],
};
const INFO = {
  id: "p1",
  name: "Powitanie klienta",
  published: true,
  inputs: [
    { key: "klient", label: "Klient", type: "record", required: true, object_id: "o1", options: [] },
    { key: "firma", label: "Nazwa", type: "text", required: true, object_id: "", options: [] },
    { key: "kanal", label: "Kanał", type: "text", required: false, object_id: "", options: [] },
  ],
};

describe("Szybkie akcje", () => {
  it("widok rekordu: ikona rozwija menu akcji, wybór uruchamia proces i otwiera przebieg", async () => {
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects/o1": () => ({ json: OBJECT }),
      "GET /objects/o1/records/r1": () => ({ json: { data: { nazwa: "Acme" } } }),
      "GET /objects/o1/records/r1/quick-actions": () => ({ json: MENU }),
      "POST /objects/o1/records/r1/quick-actions/a1/run": () => ({ status: 201, json: { run_id: "run1" } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/objects/o1/data/r1" });

    const toggle = await screen.findByRole("button", { name: "Szybkie akcje" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await user.click(toggle);
    const menu = screen.getByRole("menu", { name: "Szybkie akcje" });
    const items = within(menu).getAllByRole("menuitem");
    expect(items.map((i) => i.textContent)).toEqual(["Wyślij powitanieAgent pisze list powitalny.", "Zamknij sprawę"]);
    expect(items[0]).toHaveFocus();
    await user.keyboard("{ArrowDown}");
    expect(items[1]).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();

    await user.click(toggle);
    await user.click(screen.getByRole("menuitem", { name: /Wyślij powitanie/ }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/objects/o1/records/r1/quick-actions/a1/run")).toBe(true));
    await waitFor(() => expect(calls.some((c) => c.path.startsWith("/process-runs/run1"))).toBe(true));
  });

  it("rekord bez akcji nie pokazuje menu", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects/o1": () => ({ json: OBJECT }),
      "GET /objects/o1/records/r1": () => ({ json: { data: { nazwa: "Acme" } } }),
      "GET /objects/o1/records/r1/quick-actions": () => ({ json: { items: [] } }),
    });
    renderApp(<App />, { route: "/config/objects/o1/data/r1" });
    await screen.findByRole("button", { name: "Uruchom proces" });
    expect(screen.queryByRole("button", { name: "Szybkie akcje" })).not.toBeInTheDocument();
  });

  it("nowa akcja: wybór procesu podpowiada dane z rekordu, stała i reguła widoczności idą do zapisu", async () => {
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects/o1": () => ({ json: OBJECT }),
      "GET /processes": () => ({ json: { items: [{ id: "p1", name: "Powitanie klienta" }], total: 1 } }),
      "GET /objects/o1/quick-actions/process/p1": () => ({ json: INFO }),
      "POST /objects/o1/quick-actions": () => ({ status: 201, json: {} }),
      "GET /objects/o1/quick-actions": () => ({ json: { items: [] } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/objects/o1/quick-actions/new" });

    await user.type(await screen.findByLabelText(/Etykieta/), "Wyślij powitanie");
    await user.type(screen.getByLabelText("Co robi akcja"), "Agent pisze list.");
    await user.click(screen.getByRole("radio", { name: "mail" }));
    await user.click(screen.getByRole("button", { name: "Wybierz: Proces" }));
    await user.click(await within(await screen.findByRole("dialog")).findByRole("radio", { name: /Powitanie klienta/ }));

    // parametr „Rekord” tego obiektu → „Ten rekord”, „Nazwa” → pole o tej samej etykiecie
    const klient = await screen.findByRole("group", { name: /Klient/ });
    await waitFor(() => expect(within(klient).getByRole("radio", { name: "Ten rekord" })).toHaveAttribute("aria-checked", "true"));
    const firma = screen.getByRole("group", { name: /^Nazwa/ });
    expect(within(firma).getByRole("radio", { name: "Pole rekordu" })).toHaveAttribute("aria-checked", "true");
    const kanal = screen.getByRole("group", { name: /Kanał/ });
    await user.click(within(kanal).getByRole("radio", { name: "Stała" }));
    await user.type(within(kanal).getByLabelText("Wartość"), "e-mail");

    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/objects/o1/quick-actions")).toBe(true));
    const body = calls.find((c) => c.method === "POST" && c.path === "/objects/o1/quick-actions")!.body as Record<string, unknown>;
    expect(body).toMatchObject({ label: "Wyślij powitanie", description: "Agent pisze list.", icon: "mail", process_id: "p1" });
    expect(body.params).toEqual(
      expect.arrayContaining([
        { key: "klient", source: "record" },
        { key: "firma", source: "field", field: "nazwa" },
        { key: "kanal", source: "value", value: "e-mail" },
      ]),
    );
  });
});
