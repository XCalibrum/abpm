// SPDX-License-Identifier: LicenseRef-ABPM
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { resetAddons } from "../api";
import { setAddonImporter } from "../sdk";

const UDM = { id: "udm", name: "UDM", version: "1.0.0", description: { pl: "Urządzenia" }, menu: { label: "UDM", after: "/config/mcp", permission: "server.execute" }, web: "/api/addons/udm/web/index.js?v=1.0.0" };

describe("dodatki", () => {
  beforeEach(() => {
    resetAddons();
    setAddonImporter(async () => ({ Page: () => <p>Ekran dodatku</p> }));
  });

  it("pokazuje dodatek w menu pod MCP i otwiera jego ekran", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /addons": () => ({ json: { installed: [UDM], available: [] } }),
    });
    renderApp(<App />, { route: "/addons/udm" });
    expect(await screen.findByText("Ekran dodatku")).toBeInTheDocument();
    const menu = screen.getByRole("navigation", { name: "Menu główne" });
    const links = within(menu).getAllByRole("link").map((a) => a.getAttribute("href"));
    expect(links[links.indexOf("/config/mcp") + 1]).toBe("/addons/udm");
  });

  it("gdy nie ma czego proponować, aktualizacja z pliku stoi w sekcji dodatku", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /addons": () => ({ json: { installed: [UDM], available: [] } }),
      "GET /settings": () => ({ json: { items: [] } }),
    });
    renderApp(<App />, { route: "/settings?tab=addons" });
    const card = await screen.findByRole("region", { name: "UDM" });
    expect(within(card).getByRole("button", { name: "Aktualizuj z pliku" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Zainstaluj z pliku ZIP" })).toBeNull();
  });

  it("pokazuje, że jest nowsza wersja, a przy najnowszej chowa aktualizację", async () => {
    const VOICE = { ...UDM, id: "voice", name: "Voice", menu: null, web: "" };
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /addons": () => ({ json: { installed: [UDM, VOICE], available: [] } }),
      "GET /addons/updates": () => ({ json: { items: { udm: { latest: "1.1.0", newer: true }, voice: { latest: "1.0.0", newer: false } } } }),
      "GET /settings": () => ({ json: { items: [] } }),
    });
    renderApp(<App />, { route: "/settings?tab=addons" });
    const udm = await screen.findByRole("region", { name: "UDM" });
    expect(await within(udm).findByRole("button", { name: "Aktualizuj do 1.1.0" })).toBeInTheDocument();
    expect(within(udm).getByText("Dostępna wersja 1.1.0")).toBeInTheDocument();
    const voice = screen.getByRole("region", { name: "Voice" });
    expect(within(voice).getByText(/najnowsza/)).toBeInTheDocument();
    expect(within(voice).queryByRole("button", { name: /^Aktualizuj( do .*)?$/ })).toBeNull();
  });

  it("podczas aktualizacji pokazuje loader z opisem", async () => {
    let finish = () => {};
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /addons": () => ({ json: { installed: [UDM], available: [] } }),
      "GET /settings": () => ({ json: { items: [] } }),
      "POST /addons/udm/install": () => new Promise((resolve) => (finish = () => resolve({ json: {} }))),
    });
    renderApp(<App />, { route: "/settings?tab=addons" });
    const update = await screen.findByRole("button", { name: "Aktualizuj" });
    fireEvent.click(update);
    expect(await screen.findByText("Aktualizuję dodatek UDM. To może potrwać kilka minut.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Aktualizuj z pliku" })).toBeDisabled();
    finish();
    await waitFor(() => expect(screen.queryByTestId("progress-status")).toBeNull());
  });

  it("w Ustawieniach proponuje instalację dostępnego dodatku", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /addons": () => ({ json: { installed: [], available: [{ id: "udm", name: "UDM", description: { pl: "Urządzenia" }, homepage: "https://example.invalid" }] } }),
      "GET /settings": () => ({ json: { items: [] } }),
    });
    renderApp(<App />, { route: "/settings?tab=addons" });
    expect(await screen.findByRole("button", { name: "Zainstaluj UDM" })).toBeInTheDocument();
  });
});
