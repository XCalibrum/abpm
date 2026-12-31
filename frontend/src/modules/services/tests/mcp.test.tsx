// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";

const CATALOG = {
  items: [
    { name: "crm__get_client", title: "Klient", description: "", read_only: true, service_id: "s1", service_name: "CRM", operation: "get_client", input_schema: {} },
    { name: "crm__delete_client", title: "Usuń klienta", description: "", read_only: false, service_id: "s1", service_name: "CRM", operation: "delete_client", input_schema: {} },
  ],
  builtins: [],
  server_url: "http://localhost:8100/api/mcp",
};
const CRM = { id: "s1", name: "CRM", base_url: "https://crm.example.com/api", format: "manual", source_url: null, credential_id: null, settings: { active_environment: "production", environments: {} }, timeout_seconds: 30, operation_count: 2, enabled_count: 2, created_at: "2026-12-01T10:00:00Z", updated_at: "2026-12-01T10:00:00Z" };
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
  it("zakładki rozdzielają serwery MCP od Narzędzi XBPM", async () => {
    api({ "GET /mcp/servers": () => ({ json: { items: [SERVER] } }), "GET /services": () => ({ json: { items: [CRM], total: 1 } }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/mcp" });
    expect(await screen.findByRole("tab", { name: "Serwery MCP" })).toHaveAttribute("aria-selected", "true");
    expect(await screen.findByRole("link", { name: /^Przeglądarka/ })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^CRM/ })).not.toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: "Narzędzia XBPM" }));
    expect(await screen.findByRole("link", { name: /^CRM/ })).toHaveAttribute("href", "/config/mcp/abpm/s1");
    expect(screen.queryByRole("link", { name: /^Przeglądarka/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Nowy folder" })).not.toBeInTheDocument();
  });

  it("Budowniczy i narzędzia wbudowane mają osobne kafelki, a w środku narzędzia z oznaczeniem odczyt/zapis", async () => {
    api({
      "GET /mcp/tools": () => ({
        json: {
          items: [],
          server_url: "x",
          builtins: [
            { name: "memory_search", description: "Szukaj w pamięci", read_only: true },
            { name: "builder_create_agent", description: "Tworzy agenta", read_only: false },
          ],
        },
      }),
      "GET /services": () => ({ json: { items: [], total: 0 } }),
      "GET /agents/toolsets/builder/usage": () => ({ json: { used_by_agents: [{ id: "a1", name: "Analityk" }], used_by_skills: [], used_by_knowledge: [] } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/mcp/abpm" });
    expect(await screen.findByRole("link", { name: /^Narzędzia wbudowane/ })).toBeInTheDocument();
    await user.click(screen.getByRole("link", { name: /^Budowniczy XBPM/ }));
    expect(await screen.findByText("Tworzy agenta")).toBeInTheDocument();
    expect(screen.getByText("zapis")).toBeInTheDocument();
    expect(screen.queryByText("Szukaj w pamięci")).not.toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Używane przez" })).getByRole("link", { name: "Analityk" })).toBeInTheDocument();
  });

  it("usługa bez włączonych operacji ma kafelek z tą informacją", async () => {
    api({
      "GET /mcp/tools": () => ({ json: { items: [], builtins: [], server_url: "x" } }),
      "GET /services": () => ({ json: { items: [{ ...CRM, enabled_count: 0 }], total: 1 } }),
    });
    renderApp(<App />, { route: "/config/mcp/abpm" });
    expect(await screen.findByRole("link", { name: /^CRM.*Brak włączonych operacji/ })).toBeInTheDocument();
  });

  it("podgląd usługi: nazwa, konfiguracja, narzędzia i użycie, bez edycji i odpinania", async () => {
    api({
      "GET /mcp/tools": () => ({ json: CATALOG }),
      "GET /services/s1": () => ({ json: CRM }),
      "GET /agents/toolsets/s1/usage": () => ({ json: { used_by_agents: [{ id: "a1", name: "Analityk" }], used_by_skills: [{ id: "k1", name: "Zgłoszenia" }], used_by_knowledge: [] } }),
    });
    renderApp(<App />, { route: "/config/mcp/abpm/s1" });
    const config = await screen.findByRole("region", { name: "Konfiguracja" });
    expect(within(config).getByText("https://crm.example.com/api")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Klient" })).toHaveAttribute("href", "/config/services/s1/operations/get_client");
    expect(screen.getAllByText("tylko odczyt")).toHaveLength(1);
    const used = screen.getByRole("region", { name: "Używane przez" });
    expect(within(used).getByRole("link", { name: "Zgłoszenia" })).toHaveAttribute("href", "/config/skills/k1");
    expect(within(used).queryByRole("button", { name: /Odepnij|Usuń/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Otwórz usługę" })).toHaveAttribute("href", "/config/services/s1");
  });

  it("dodaje serwer stdio: polecenie, argumenty i zmienne środowiskowe z okien", async () => {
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
    await user.click(screen.getByRole("button", { name: "Dodaj argument" }));
    let dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Argument"), "@playwright/mcp@latest{Enter}--headless{Enter}");
    await user.click(within(dialog).getByRole("button", { name: "Gotowe" }));
    await user.click(screen.getByRole("button", { name: "Dodaj zmienną" }));
    dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Nazwa"), "TOKEN");
    await user.type(within(dialog).getByLabelText("Wartość"), "a=b{Enter}");
    await user.click(within(dialog).getByRole("button", { name: "Gotowe" }));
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

  it("zmiana serwera: nietknięte zmienne zostają, nowa dochodzi obok zapisanej", async () => {
    const saved = { ...SERVER, env_names: ["TOKEN"] };
    const calls = api({
      "GET /mcp/servers": () => ({ json: { items: [saved] } }),
      "GET /agents/mcp-servers/m1/usage": () => ({ json: { used_by: [], used_by_agents: [] } }),
      "PUT /mcp/servers/m1": () => ({ json: saved }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/mcp/m1" });
    await user.click(await screen.findByRole("button", { name: "Dodaj zmienną" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Nazwa"), "DRUGA");
    await user.type(within(dialog).getByLabelText("Wartość"), "2{Enter}");
    await user.click(within(dialog).getByRole("button", { name: "Gotowe" }));
    await user.click(screen.getByRole("button", { name: "Zapisz i wczytaj narzędzia" }));
    await screen.findByRole("link", { name: /^Przeglądarka/ });
    expect(calls.find((c) => c.method === "PUT")?.body).toMatchObject({ env: { DRUGA: "2" }, env_keep: ["TOKEN"] });
  });
});
