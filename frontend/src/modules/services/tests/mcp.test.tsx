// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";
import { parseEnv } from "../McpPage";

const CATALOG = {
  items: [
    { name: "crm__get_client", title: "Klient", description: "", read_only: true, service_id: "s1", service_name: "CRM", operation: "get_client", input_schema: {} },
    { name: "crm__delete_client", title: "Usuń klienta", description: "", read_only: false, service_id: "s1", service_name: "CRM", operation: "delete_client", input_schema: {} },
  ],
  builtins: [],
  server_url: "http://localhost:8100/api/mcp",
};
const SERVER = { id: "m1", name: "Przeglądarka", transport: "stdio", command: "npx", args: ["@playwright/mcp@latest"], env_names: [], url: null, credential_id: null, tools: [{ name: "browser_navigate", description: "Otwórz stronę", read_only: false }], discovered_at: "2026-11-22T10:00:00Z", last_error: null };

function api(extra: Record<string, Handler> = {}) {
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /mcp/tools": () => ({ json: CATALOG }),
    "GET /mcp/servers": () => ({ json: { items: [] } }),
    "GET /credentials?limit=100": () => ({ json: { items: [], total: 0 } }),
    ...extra,
  });
}

describe("MCP", () => {
  it("narzędzia Budowniczego są w osobnej grupie od pamięci, z oznaczeniem odczyt/zapis", async () => {
    api({
      "GET /mcp/tools": () => ({
        json: {
          items: [],
          server_url: "x",
          builtins: [
            { name: "memory_search", description: "Szukaj w pamięci", read_only: true },
            { name: "builder_list_agents", description: "Lista agentów", read_only: true },
            { name: "builder_create_agent", description: "Tworzy agenta", read_only: false },
          ],
        },
      }),
    });
    renderApp(<App />, { route: "/config/mcp" });
    const builder = await screen.findByTestId("mcp-builder-tools");
    expect(within(builder).queryByText("Tworzy agenta")).not.toBeInTheDocument();
    await userEvent.setup().click(within(builder).getByRole("button", { name: /Budowniczy XBPM/ }));
    expect(within(builder).getByText("Tworzy agenta")).toBeInTheDocument();
    expect(within(builder).getByText("zapis")).toBeInTheDocument();
    expect(within(builder).queryByText("Szukaj w pamięci")).not.toBeInTheDocument();
    await userEvent.setup().click(within(screen.getByTestId("mcp-memory-tools")).getByRole("button", { name: /Pamięć/ }));
    expect(within(screen.getByTestId("mcp-memory-tools")).getByText("Szukaj w pamięci")).toBeInTheDocument();
  });

  it("podpowiada, że usługa bez operacji nie daje narzędzi, i linkuje do dodania operacji", async () => {
    api({
      "GET /mcp/tools": () => ({ json: { items: [], builtins: [], server_url: "x" } }),
      "GET /services?limit=100": () => ({ json: { items: [{ id: "s9", name: "Rest", operation_count: 0, enabled_count: 0 }], total: 1 } }),
    });
    renderApp(<App />, { route: "/config/mcp" });
    const hint = await screen.findByTestId("mcp-idle-services");
    expect(within(hint).getByText(/Usługa „Rest” nie ma włączonych operacji/)).toBeInTheDocument();
    expect(within(hint).getByRole("link", { name: "Dodaj operację REST" })).toHaveAttribute("href", "/config/services/s9/operations/new");
  });

  it("pokazuje najpierw zewnętrzne serwery jako kafelki, a narzędzia XBPM pod spodem", async () => {
    api({ "GET /mcp/servers": () => ({ json: { items: [SERVER] } }) });
    renderApp(<App />, { route: "/config/mcp" });
    const external = await screen.findByRole("list", { name: "MCP" });
    expect(within(external).getByText("Przeglądarka")).toBeInTheDocument();
    const abpm = screen.getByRole("region", { name: "Narzędzia XBPM" });
    expect(external.compareDocumentPosition(abpm) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();

    const toggle = await within(abpm).findByRole("button", { name: /CRM/ });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(within(abpm).queryByText("Klient")).not.toBeInTheDocument();
    await userEvent.setup().click(toggle);
    const list = toggle.closest("div")!.parentElement as HTMLElement;
    // kliknięcie narzędzia usługi przenosi do tej usługi
    expect(within(list).getByRole("link", { name: "Klient" })).toHaveAttribute("href", "/config/services/s1/operations/get_client");
    expect(within(list).getByRole("link", { name: "Otwórz usługę" })).toHaveAttribute("href", "/config/services/s1");
    expect(within(list).getAllByText("tylko odczyt")).toHaveLength(1);
    expect(screen.queryByTestId("mcp-url")).not.toBeInTheDocument();
  });

  it("dodaje serwer stdio: polecenie, argumenty w wierszach, zmienne środowiskowe", async () => {
    let servers: unknown[] = [];
    const calls = api({
      "GET /mcp/servers": () => ({ json: { items: servers } }),
      "POST /mcp/servers": () => {
        servers = [SERVER];
        return { status: 201, json: SERVER };
      },
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/mcp" });
    await user.click(await screen.findByRole("link", { name: "Dodaj serwer MCP" }));
    expect(screen.getByRole("heading", { level: 1, name: "Dodaj serwer MCP" })).toBeInTheDocument();
    await user.type(screen.getByLabelText(/Nazwa/), "Przeglądarka");
    await user.type(screen.getByLabelText(/^Polecenie/), "npx");
    await user.type(screen.getByLabelText(/Argumenty/), "@playwright/mcp@latest{Enter}--headless");
    await user.type(screen.getByLabelText(/Zmienne/), "TOKEN=a=b");
    await user.click(screen.getByRole("button", { name: "Zapisz i wczytaj narzędzia" }));
    await screen.findByText("Przeglądarka");
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ name: "Przeglądarka", transport: "stdio", command: "npx", args: ["@playwright/mcp@latest", "--headless"], env: { TOKEN: "a=b" } });
    await user.click(await screen.findByRole("link", { name: /^Przeglądarka/ }));
    expect(await screen.findByText("browser_navigate")).toBeInTheDocument();
  });

  it("błąd wykrycia narzędzi widać przy serwerze; odświeżenie pyta ponownie", async () => {
    let current = { ...SERVER, tools: [] as unknown[], last_error: "Nie udało się uruchomić serwera MCP." as string | null };
    const calls = api({
      "GET /mcp/servers": () => ({ json: { items: [current] } }),
      "POST /mcp/servers/m1/discover": () => {
        current = SERVER;
        return { json: SERVER };
      },
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/mcp" });
    expect(await screen.findByText("Nie udało się uruchomić serwera MCP.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Wczytaj ponownie narzędzia: Przeglądarka" }));
    expect(await screen.findByText("1 narzędzi")).toBeInTheDocument();
    expect(calls.some((c) => c.path === "/mcp/servers/m1/discover")).toBe(true);
  });

  it("szczegóły serwera MCP pokazują agentów, którzy go używają", async () => {
    api({
      "GET /mcp/servers": () => ({ json: { items: [SERVER] } }),
      "GET /agents/mcp-servers/m1/usage": () => ({
        json: { used_by: ["Analityk", "Bezpośredni"], used_by_agents: [{ id: "a1", name: "Analityk" }, { id: "a2", name: "Bezpośredni" }] },
      }),
    });
    renderApp(<App />, { route: "/config/mcp/m1" });
    const related = await screen.findByRole("region", { name: "Używane przez" });
    expect(within(related).getByRole("link", { name: "Bezpośredni" })).toBeInTheDocument();
    expect(screen.getByLabelText(/Nazwa/).compareDocumentPosition(related) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("serwer HTTP pozwala wybrać istniejące poświadczenie, ale nie tworzyć go w formularzu", async () => {
    const http = { ...SERVER, id: "m2", name: "Trailhead", transport: "http", command: null, args: [], url: "https://mcp.example.com/mcp" };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /mcp/tools": () => ({ json: CATALOG }),
      "GET /mcp/servers": () => ({ json: { items: [http] } }),
      "GET /agents/mcp-servers/m2/usage": () => ({ json: { used_by: [], used_by_agents: [] } }),
      "GET /credentials": () => ({ json: { items: [{ id: "c9", name: "Token Trailhead", kind: "bearer", meta: {}, has_secret: true, created_at: "", rotated_at: null }], total: 1 } }),
      "PUT /mcp/servers/m2": () => ({ json: { ...http, credential_id: "c9" } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/mcp" });
    await user.click(await screen.findByRole("link", { name: /^Trailhead/ }));
    expect(await screen.findByLabelText(/Adres serwera MCP/)).toHaveValue("https://mcp.example.com/mcp");
    await user.click(screen.getByRole("button", { name: /Wybierz.*Logowanie do serwera/ }));
    await user.click(await screen.findByRole("radio", { name: /Token Trailhead/ }));
    await user.click(screen.getByRole("button", { name: "Zapisz i wczytaj narzędzia" }));
    await screen.findByRole("link", { name: /^Trailhead/ });
    expect(calls.some((c) => c.method === "POST" && c.path === "/credentials")).toBe(false);
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ name: "Trailhead", transport: "http", url: "https://mcp.example.com/mcp", credential_id: "c9" });
  });

  it("parseEnv: wartość może zawierać znak =, puste wiersze pomijane", () => {
    expect(parseEnv("A=1\n\nB=x=y\nzły")).toEqual({ A: "1", B: "x=y" });
  });
});

describe("MCP, stronicowanie grup", () => {
  it("przy wielu usługach pokazuje 10 grup na stronę", async () => {
    const items = Array.from({ length: 12 }, (_, i) => ({ name: `s${i}__op`, title: `Op ${i}`, description: "", read_only: true, service_id: `s${i}`, service_name: `Usługa ${String(i).padStart(2, "0")}`, operation: "op", input_schema: {} }));
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /mcp/tools": () => ({ json: { items, builtins: [], server_url: "x" } }),
      "GET /mcp/servers": () => ({ json: { items: [] } }),
    });
    renderApp(<App />, { route: "/config/mcp" });
    expect(await screen.findByRole("button", { name: /Usługa 09/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Usługa 10/ })).not.toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "Następne" }));
    expect(await screen.findByRole("button", { name: /Usługa 10/ })).toBeInTheDocument();
  });
});
