// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

const CLIENT = { id: "c1", name: "ERP", client_id: "xbpm_api_abc", objects: [{ id: "o1", key: "faktury", name: "Faktury", api_enabled: true }], created_at: "2026-12-28T10:00:00Z", last_used_at: null };

function api(extra: Parameters<typeof mockApi>[0] = {}) {
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /health": () => ({ json: { status: "ok", version: "0.1.0", checks: { database: "ok" } } }),
    "GET /settings": () => ({ json: { items: [] } }),
    "GET /about": () => ({ json: { version: "0.1.0", licensor: "X", noncommercial: "PolyForm", commercial_price_eur_year: 120, portal_url: "" } }),
    "GET /local-commands?limit=200": () => ({ json: { can_manage: true, total: 0, items: [] } }),
    "GET /ext/api-clients": () => ({ json: { items: [CLIENT] } }),
    "GET /ext/api-clients/c2": () => ({ json: { ...CLIENT, id: "c2", name: "Hurtownia", objects: [] } }),
    ...extra,
  });
}

describe("Klienci API danych w ustawieniach", () => {
  it("lista z obiektami, a nowy klient pokazuje sekret po zapisie", async () => {
    localStorage.setItem("abpm.advanced", "1");
    const user = userEvent.setup();
    const mock = api({ "POST /ext/api-clients": () => ({ status: 201, json: { ...CLIENT, id: "c2", name: "Hurtownia", objects: [], client_secret: "tajny-sekret" } }) });
    renderApp(<App />, { route: "/settings?tab=system" });
    const card = await screen.findByRole("region", { name: "API danych" });
    expect(await within(card).findByText("Faktury")).toBeInTheDocument();
    await user.click(within(card).getByRole("button", { name: /Nowy klient API/ }));
    await user.type(await screen.findByLabelText(/^Nazwa/), "Hurtownia");
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    expect(await screen.findByText("tajny-sekret")).toBeInTheDocument();
    expect(mock.find((c) => c.method === "POST" && c.path === "/ext/api-clients")?.body).toEqual({ name: "Hurtownia", object_ids: [] });
  });
});
