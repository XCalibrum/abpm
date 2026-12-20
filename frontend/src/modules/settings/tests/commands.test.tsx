// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

const CMD = { id: "sf_org_list", name: "Lista organizacji", description: "Wypisuje organizacje.", executable: "sf", args: ["org", "list"], params: [], cwd: "", timeout_s: 60, max_output_kb: 64, env: {}, enabled: true };

function api(extra: Parameters<typeof mockApi>[0] = {}) {
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /health": () => ({ json: { status: "ok", version: "0.1.0", checks: { database: "ok" } } }),
    "GET /settings": () => ({ json: { items: [] } }),
    "GET /about": () => ({ json: { version: "0.1.0", licensor: "X", noncommercial: "PolyForm", commercial_price_eur_year: 120, portal_url: "" } }),
    "GET /local-commands?limit=200": () => ({ json: { can_manage: true, total: 1, items: [CMD] } }),
    ...extra,
  });
}

describe("Komendy lokalne w ustawieniach", () => {
  it("lista w zakładce System, a nowa komenda zapisuje się z listami argumentów i parametrów", async () => {
    localStorage.setItem("abpm.advanced", "1");
    const user = userEvent.setup();
    const mock = api({ "POST /local-commands": () => ({ status: 201, json: CMD }) });
    renderApp(<App />, { route: "/settings?tab=system" });
    const card = await screen.findByRole("region", { name: "Komendy lokalne" });
    expect(await within(card).findByText("Lista organizacji")).toBeInTheDocument();
    await user.click(within(card).getByRole("button", { name: /Nowa komenda/ }));
    await user.type(await screen.findByLabelText("Identyfikator"), "sf_org_list");
    await user.type(screen.getByLabelText("Nazwa"), "Lista organizacji");
    await user.type(screen.getByLabelText("Program"), "sf");
    await user.type(screen.getByLabelText("Argumenty (jeden w wierszu)"), "org{Enter}list");
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    const post = mock.find((c) => c.method === "POST" && c.path === "/local-commands");
    expect(post?.body).toMatchObject({ id: "sf_org_list", executable: "sf", args: ["org", "list"], params: [], enabled: true });
  });

  it("zwykły użytkownik nie widzi karty komend", async () => {
    localStorage.setItem("abpm.advanced", "1");
    api({ "GET /me": () => ({ json: { ...ADMIN, permissions: ["settings.manage"] } }) });
    renderApp(<App />, { route: "/settings?tab=system" });
    await screen.findByRole("region", { name: "System" });
    expect(screen.queryByRole("region", { name: "Komendy lokalne" })).not.toBeInTheDocument();
  });
});
