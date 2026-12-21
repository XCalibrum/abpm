// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";

const MONO = { kind: "monogram", text: "GH", color: "#224466" };
const ITEM = { slug: "github", name: "GitHub", provider: "GitHub", description: "Repozytoria", version: "1.0.0", group: "dev", group_label: "Programowanie", icon: MONO, transport: "stdio", credential_kind: "bearer", credential_label: "Token", readiness: "ready", tools_count: null, installed: [] };
const OTHER = { ...ITEM, slug: "gmail", name: "Gmail", provider: "Google", readiness: "catalog", transport: null, credential_kind: "oauth2", credential_label: "OAuth 2.0" };
const LIST = { items: [ITEM, OTHER], total: 2, letters: { G: 2 }, providers: ["GitHub", "Google"], groups: {}, credential_kinds: { bearer: "Token", oauth2: "OAuth 2.0" } };
const DETAIL = {
  ...ITEM,
  min_version: null,
  source: {},
  config: { kind: "stdio", command: "npx", args: ["-y", "@x/github"], url: null, env: [{ name: "GITHUB_TOKEN", label: "Token GitHub", required: true }] },
  guide: { summary: "Dostęp do GitHuba.", steps: ["Utwórz token."], credential_fields: [], provider_setup: null, verification: [], common_errors: [] },
};

function api(extra: Record<string, Handler> = {}) {
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /mcp/packages?limit=24&offset=0": () => ({ json: LIST }),
    "GET /credentials?limit=100": () => ({ json: { items: [], total: 0 } }),
    "GET /mcp/agent-packages": () => ({ json: { items: [] } }),
    "GET /mcp/packages/github": () => ({ json: DETAIL }),
    ...extra,
  });
}

describe("Katalog paczek MCP", () => {
  it("paczka agenta: przycisk włączony po instalacji serwerów, tworzy agenta i otwiera go", async () => {
    let called = false;
    const pack = { slug: "agent-probny", name: "Agent próbny", description: "Opis", servers: [{ slug: "github", name: "GitHub", readiness: "ready", installed: true }], installable: true, ready_to_install: true };
    api({
      "GET /mcp/agent-packages": () => ({ json: { items: [pack, { ...pack, slug: "agent-google", name: "Agent Google", installable: false, ready_to_install: false }] } }),
      "POST /agents/packages/agent-probny/install": () => ((called = true), { status: 201, json: { agent_id: "a1", skill_id: "s1", name: "Agent próbny" } }),
      "GET /agents/a1": () => ({ json: { id: "a1", name: "Agent próbny" } }),
    });
    renderApp(<App />, { route: "/config/mcp/catalog" });
    expect(await screen.findByRole("button", { name: "Utwórz agenta: Agent Google" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Utwórz agenta: Agent próbny" }));
    await waitFor(() => expect(called).toBe(true));
  });

  it("pokazuje paczki i przełącza widok na tabelę", async () => {
    api();
    renderApp(<App />, { route: "/config/mcp/catalog" });
    expect((await screen.findAllByText(/Repozytoria/)).length).toBeGreaterThan(0);
    expect(screen.getByText("Gmail")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: "Tabela" }));
    expect(await screen.findByRole("button", { name: "Zainstaluj: GitHub" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Szczegóły: Gmail" })).toBeInTheDocument();
  });

  it("formularz nowego serwera ma przycisk „Wybierz z gotowych” prowadzący do katalogu", async () => {
    api();
    renderApp(<App />, { route: "/config/mcp/new" });
    await userEvent.click(await screen.findByRole("link", { name: "Wybierz z gotowych" }));
    expect((await screen.findAllByText(/Repozytoria/)).length).toBeGreaterThan(0);
  });

  it("instalacja wymaga zatwierdzenia polecenia i wysyła zmienne", async () => {
    let body: unknown = null;
    api({
      "POST /mcp/packages/github/install": (sent: unknown) => {
        body = sent;
        return { status: 201, json: { id: "m1" } };
      },
      "GET /mcp/servers": () => ({ json: { items: [] } }),
      "GET /mcp/tools": () => ({ json: { items: [], builtins: [], server_url: "x" } }),
    });
    renderApp(<App />, { route: "/config/mcp/catalog/github" });
    expect(await screen.findByTestId("mcp-pkg-command")).toHaveTextContent("npx -y @x/github");
    await userEvent.type(screen.getByLabelText(/Token GitHub/), "ghp_test");
    await userEvent.click(screen.getByRole("switch"));
    await userEvent.click(screen.getByRole("button", { name: "Zainstaluj" }));
    await waitFor(() => expect(body).toEqual({ env: { GITHUB_TOKEN: "ghp_test" }, credential_id: null, confirm_commands: true }));
  });
});
