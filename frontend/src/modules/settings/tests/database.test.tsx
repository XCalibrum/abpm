// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

const STATE = { current: { kind: "sqlite", database: "C:\\xbpm\\var\\abpm.db" }, chosen: false, switched_at: null, previous: null, move: null, version: "SQLite 3.50.4", bytes: 33763328 };
const MOVE = { state: "running", stage: "copy", mode: "move", rows: 10, total: 40, waiting_runs: 0, orphans: {}, error: null };
const me = { ...ADMIN, roles: ["administrator"] };

describe("Baza danych aplikacji", () => {
  it("karta pokazuje obecną bazę tylko administratorowi", async () => {
    mockApi({ "GET /me": () => ({ json: me }), "GET /settings": () => ({ json: { items: [] } }), "GET /database": () => ({ json: STATE }) });
    const first = renderApp(<App />, { route: "/settings?tab=system" });
    expect(await screen.findByText("SQLite 3.50.4")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Zmień bazę" })).toBeInTheDocument();
    first.unmount();
    const calls = mockApi({ "GET /me": () => ({ json: { ...ADMIN, roles: ["executor"] } }), "GET /settings": () => ({ json: { items: [] } }) });
    renderApp(<App />, { route: "/settings?tab=system&database=change" });
    await screen.findByRole("tab", { name: "System" });
    expect(screen.queryByText("Baza danych aplikacji")).not.toBeInTheDocument();
    expect(calls.some((c) => c.path.startsWith("/database"))).toBe(false);
  });

  it("sprawdza bazę, wymaga nazwy przy zastępowaniu danych i pokazuje postęp do końca", async () => {
    let polls = 0;
    const calls = mockApi({
      "GET /me": () => ({ json: me }),
      "GET /settings": () => ({ json: { items: [] } }),
      "GET /database": () => ({ json: STATE }),
      "POST /database/check": () => ({ json: { target: { kind: "sqlite", database: "C:\\xbpm\\var\\nowa.db" }, state: "xbpm", version: "SQLite 3.50.4", contents: { users: 3, processes: 5, records: 70 }, problems: [], data_problems: [] } }),
      "POST /database/move": () => ({ status: 202, json: MOVE }),
      "GET /database/move": () => ({ json: ++polls > 1 ? { ...MOVE, state: "done", stage: "switch", rows: 40 } : MOVE }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/settings?tab=system&database=change" });
    await user.click(await screen.findByRole("radio", { name: "SQLite (plik)" }));
    const file = screen.getByLabelText("Nazwa pliku");
    await user.clear(file);
    await user.type(file, "nowa.db");
    await user.click(screen.getByRole("button", { name: "Sprawdź bazę" }));
    expect(await screen.findByText(/użytkownicy 3, procesy 5, rekordy 70/)).toBeInTheDocument();
    const go = screen.getByRole("button", { name: "Przenieś i przełącz" });
    expect(go).toBeDisabled();
    await user.type(screen.getByLabelText(/Wpisz jej nazwę: nowa.db/), "nowa.db");
    await user.click(go);
    expect(await screen.findByText(/Kopiuję dane: 10 z 40/)).toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST" && c.path === "/database/move")?.body).toEqual({ kind: "sqlite", database: "nowa.db", mode: "move", confirm: "nowa.db" });
    await waitFor(() => expect(screen.getByText(/Przeniesiono wiersze: 40/)).toBeInTheDocument(), { timeout: 5000 });
  });
});
