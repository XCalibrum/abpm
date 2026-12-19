// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

const ROW = { id: "l1", scope: "user", user_id: null, user_name: null, runtime: "claude-cli", period: "day", max_tokens: 100000, used: null };
const SYS = { id: "l2", scope: "system", user_id: null, user_name: null, runtime: null, period: "month", max_tokens: 2000, used: 1500 };

function api(extra: Parameters<typeof mockApi>[0] = {}) {
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /health": () => ({ json: { status: "ok", version: "0.1.0", checks: { database: "ok" } } }),
    "GET /settings": () => ({ json: { items: [] } }),
    ...extra,
  });
}

describe("Limity tokenów w ustawieniach", () => {
  it("administrator widzi limity ze zużyciem i dodaje domyślny limit", async () => {
    const user = userEvent.setup();
    const mock = api({
      "GET /limits": () => ({ json: { enabled: true, items: [ROW, SYS] } }),
      "PUT /limits": () => ({ json: { id: "l3" } }),
    });
    renderApp(<App />, { route: "/settings" });
    const card = await screen.findByRole("region", { name: "Limity tokenów" });
    const rows = await within(card).findAllByTestId("limit-row");
    expect(rows).toHaveLength(2);
    expect(within(rows[1]!).getByText(/1\s*500 z 2\s*000 tokenów/)).toBeInTheDocument();
    await user.type(within(card).getByLabelText("Limit tokenów"), "50000");
    await user.click(within(card).getByRole("button", { name: "Dodaj limit" }));
    const put = mock.find((c) => c.method === "PUT" && c.path === "/limits");
    expect(put?.body).toMatchObject({ scope: "user", user_id: null, runtime: null, period: "day", max_tokens: 50000 });
  });

  it("zwykły użytkownik widzi tylko własne zużycie", async () => {
    api({
      "GET /me": () => ({ json: { ...ADMIN, permissions: [], roles: [] } }),
      "GET /limits/me": () => ({ json: { enabled: true, items: [{ id: "l1", runtime: null, period: "day", max_tokens: 1000, used: 1000, inherited: true }] } }),
    });
    renderApp(<App />, { route: "/account/settings" });
    const card = await screen.findByRole("region", { name: "Twoje limity" });
    expect(await within(card).findByText(/Limit wyczerpany/)).toBeInTheDocument();
    expect(within(card).queryByRole("button", { name: "Dodaj limit" })).toBeNull();
  });
});
