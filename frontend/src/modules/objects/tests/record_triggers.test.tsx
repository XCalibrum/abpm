// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

const text = (key: string, label: string) => ({ key, label, type: "text", required: false, unique: false, filterable: false, options: [] });
const OBJECT = { id: "o1", key: "klient", name: "Klient", fields: [text("nazwa", "Nazwa"), text("status", "Status")] };
const INFO = {
  id: "p1",
  name: "Powitanie klienta",
  published: true,
  inputs: [
    { key: "klient", label: "Klient", type: "record", required: true, object_id: "o1", options: [] },
    { key: "firma", label: "Nazwa", type: "text", required: true, object_id: "", options: [] },
  ],
};
const TRIGGER = {
  id: "t1",
  label: "Powitanie nowego",
  description: "",
  enabled: true,
  event: "update",
  process_id: "p1",
  process_name: "Powitanie klienta",
  params: [{ key: "klient", source: "record" }],
  condition: { op: "and", items: [] },
  fields: ["status"],
  problems: [],
  last_run: null,
};
const RUN = { id: "x1", record_id: "r1", event: "update", status: "started", run_id: "run1", error: "", depth: 1, created_at: "2026-12-20T10:00:00Z" };
const LOOP = { ...RUN, id: "x2", status: "loop", run_id: null, error: "Proces nie wystartował (ochrona przed pętlą).", depth: 4 };

describe("Wyzwalacze rekordów", () => {
  it("nowy wyzwalacz: zdarzenie, pola zmiany i proces z rekordem idą do zapisu", async () => {
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects/o1": () => ({ json: OBJECT }),
      "GET /processes": () => ({ json: { items: [{ id: "p1", name: "Powitanie klienta" }], total: 1 } }),
      "GET /objects/o1/quick-actions/process/p1": () => ({ json: INFO }),
      "POST /objects/o1/record-triggers": () => ({ status: 201, json: {} }),
      "GET /objects/o1/record-triggers": () => ({ json: { items: [] } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/objects/o1/record-triggers/new" });

    await user.type(await screen.findByLabelText(/^Nazwa/), "Powitanie nowego");
    await user.click(screen.getByRole("radio", { name: "Po zmianie" }));
    await user.click(screen.getByRole("button", { name: "Status" }));
    await user.click(screen.getByRole("button", { name: "Wybierz: Proces" }));
    await user.click(await within(await screen.findByRole("dialog")).findByRole("radio", { name: /Powitanie klienta/ }));
    const klient = await screen.findByRole("group", { name: /Klient/ });
    await waitFor(() => expect(within(klient).getByRole("radio", { name: "Ten rekord" })).toHaveAttribute("aria-checked", "true"));

    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/objects/o1/record-triggers")).toBe(true));
    const body = calls.find((c) => c.method === "POST" && c.path === "/objects/o1/record-triggers")!.body as Record<string, unknown>;
    expect(body).toMatchObject({ label: "Powitanie nowego", enabled: true, event: "update", process_id: "p1", fields: ["status"] });
    expect(body.params).toEqual(expect.arrayContaining([{ key: "klient", source: "record" }, { key: "firma", source: "field", field: "nazwa" }]));
  });

  it("edycja pokazuje ostatnie uruchomienia z odnośnikiem do przebiegu i powodem zatrzymania pętli", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects/o1": () => ({ json: OBJECT }),
      "GET /objects/o1/quick-actions/process/p1": () => ({ json: INFO }),
      "GET /objects/o1/record-triggers": () => ({ json: { items: [TRIGGER] } }),
      "GET /objects/o1/record-triggers/t1/runs": () => ({ json: { items: [LOOP, RUN], total: 2 } }),
    });
    renderApp(<App />, { route: "/config/objects/o1/record-triggers/t1" });
    expect(await screen.findByRole("link", { name: "Przebieg" })).toHaveAttribute("href", "/runs/run1");
    expect(screen.getByText("zatrzymano pętlę")).toBeInTheDocument();
    expect(screen.getByText(/ochrona przed pętlą/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Status" })).toHaveAttribute("aria-pressed", "true");
  });
});
