// SPDX-License-Identifier: LicenseRef-ABPM
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

const ITEM = { slug: "moj-pakiet", kind: "mcp", name: "Paczka MCP", description: "Opis paczki", category: "dev", version: "1.0.0", min_version: null, featured: true, supported: true };
const OLD = { ...ITEM, slug: "nowa", name: "Nowa paczka", min_version: "99.0.0", supported: false };
const AGENT = { ...ITEM, slug: "agent-x", kind: "agent", name: "Agent X" };
const PAGE = { items: [ITEM, OLD, AGENT], total: 3, letters: { A: 1, N: 1, P: 1 }, online: true, fetched_at: "2026-12-21T10:00:00+00:00", error: null, stale: false };

describe("Paczki z portalu", () => {
  it("pokazuje paczki, blokuje niewspierane i pobiera paczkę MCP", async () => {
    let installed = false;
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /mcp/portal?limit=24&offset=0": () => ({ json: PAGE }),
      "POST /mcp/portal/moj-pakiet/install": () => ((installed = true), { status: 201, json: {} }),
      "GET /mcp/packages/moj-pakiet": () => ({ status: 404, json: { error: { code: "not_found", message: "x" } } }),
      "GET /credentials?limit=100": () => ({ json: { items: [], total: 0 } }),
    });
    renderApp(<App />, { route: "/config/mcp/portal" });
    expect(await screen.findByText("Paczka MCP")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Pobierz: Nowa paczka" })).toBeDisabled();
    expect(screen.getByText("Tę paczkę instaluje się we Współdzieleniu.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Pobierz: Paczka MCP" }));
    await vi_waitFor(() => installed);
    expect(installed).toBe(true);
  });

  it("we Współdzieleniu wybór paczki każdego rodzaju przechodzi do podglądu importu", async () => {
    const pack = { format: "abpm.package/1", name: "Agent X", items: [] };
    let inspected: unknown = null;
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /mcp/portal?limit=24&offset=0": () => ({ json: PAGE }),
      "GET /mcp/portal/agent-x/pack": () => ({ json: pack }),
      "POST /transfer/packages/inspect": (b) => ((inspected = b), { json: { name: "Agent X", description: "", items: [{ kind: "agent", name: "Agent X", status: "new", allowed: true, comments: 0 }], missing: [] } }),
    });
    renderApp(<App />, { route: "/config/sharing/portal" });
    await userEvent.click(await screen.findByRole("button", { name: "Wybierz: Agent X" }));
    expect(await screen.findByRole("button", { name: "Importuj" })).toBeInTheDocument();
    expect(inspected).toEqual(pack);
  });

  it("przy wyłączonym internecie podpowiada Ustawienia", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /mcp/portal?limit=24&offset=0": () => ({ json: { ...PAGE, items: [], total: 0, online: false, fetched_at: null, error: "wyłączone" } }),
    });
    renderApp(<App />, { route: "/config/mcp/portal" });
    expect(await screen.findByText(/Pobieranie katalogu z internetu jest wyłączone/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Odśwież katalog" })).toBeDisabled();
  });
});

async function vi_waitFor(check: () => boolean) {
  for (let i = 0; i < 50 && !check(); i++) await new Promise((r) => setTimeout(r, 20));
}
