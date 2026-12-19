// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

const SNAPSHOT = {
  languages: [
    { code: "pl", name: "Polski", builtin: true, slot: 1 },
    { code: "en", name: "English", builtin: true, slot: 2 },
  ],
  overrides: {},
};

describe("Języki i teksty w ustawieniach", () => {
  it("zmiana tekstu zapisuje nadpisanie dla wybranego języka", async () => {
    const user = userEvent.setup();
    const mock = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /health": () => ({ json: { status: "ok", version: "0.1.0", checks: { database: "ok" } } }),
      "GET /settings": () => ({ json: { items: [] } }),
      "GET /about": () => ({ json: { version: "0.1.0", licensor: "X", noncommercial: "PolyForm", commercial_price_eur_year: 120, portal_url: "" } }),
      "GET /translations": () => ({ json: SNAPSHOT }),
      "PUT /translations/pl/common.cancel": () => ({ status: 204, json: null }),
    });
    renderApp(<App />, { route: "/settings?tab=system" });
    const card = await screen.findByRole("region", { name: "Języki i teksty" });
    await user.type(within(card).getByLabelText("Szukaj tekstu lub klucza"), "common.cancel{Enter}");
    const field = await within(card).findByLabelText("common.cancel");
    await user.clear(field);
    await user.type(field, "Odpuść");
    await user.tab();
    const put = mock.find((c) => c.method === "PUT" && c.path === "/translations/pl/common.cancel");
    expect(put?.body).toEqual({ value: "Odpuść" });
  });
});
