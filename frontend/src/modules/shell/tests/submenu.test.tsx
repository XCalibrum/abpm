// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

const UDM = { id: "udm", name: "UDM", version: "1.0.0", description: { pl: "Urządzenia" }, menu: { label: "UDM", after: "/config/mcp", permission: "server.execute" }, web: "/api/addons/udm/web/index.js?v=1.0.0" };

function api() {
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /health": () => ({ json: { status: "ok", version: "0.1.0", checks: { database: "ok" } } }),
    "GET /settings": () => ({ json: { items: [] } }),
    "GET /agents": () => ({ json: { items: [] } }),
    "GET /processes": () => ({ json: { items: [] } }),
    "GET /addons": () => ({ json: { installed: [UDM], available: [] } }),
    "GET /settings/claude-cli": () => ({ json: { installed: true, ready: true, version: "2.1.330", problem: null } }),
  });
}

describe("menu: pozycje podrzędne", () => {
  beforeEach(() => localStorage.clear());

  it("strzałka przy MCP zwija i rozwija dodatki, a przeglądarka to pamięta", async () => {
    api();
    const user = userEvent.setup();
    const { unmount } = renderApp(<App />);
    const nav = await screen.findByRole("navigation", { name: "Menu główne" });
    const toggle = await within(nav).findByRole("button", { name: "Pozycje pod MCP" });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(document.getElementById(toggle.getAttribute("aria-controls")!)).toHaveClass("invisible");
    unmount();

    renderApp(<App />);
    expect(await screen.findByRole("button", { name: "Pozycje pod MCP" })).toHaveAttribute("aria-expanded", "false");
  });

  it("wejście na ekran dodatku rozwija zwiniętą gałąź", async () => {
    localStorage.setItem("abpm.sidebar.folded", JSON.stringify(["/config/mcp"]));
    api();
    renderApp(<App />, { route: "/addons/udm" });
    expect(await screen.findByRole("button", { name: "Pozycje pod MCP" })).toHaveAttribute("aria-expanded", "true");
  });
});
