// SPDX-License-Identifier: LicenseRef-ABPM
import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";

const FILE = { mcpServers: { fs: { command: "npx", args: ["-y", "pkg"], env: { KEY: "${KEY}" } }, wiki: { url: "https://mcp.example.com/mcp" } } };
const PREVIEW = {
  warnings: [],
  items: [
    { index: 0, name: "fs", transport: "stdio", command: "npx", args: ["-y", "pkg"], url: null, env_names: ["KEY"], missing_env: ["KEY"], credential: null, conflict_id: null, warnings: [], error: null },
    { index: 1, name: "wiki", transport: "http", command: null, args: [], url: "https://mcp.example.com/mcp", env_names: [], missing_env: [], credential: { status: "new", name: "MCP wiki" }, conflict_id: "m1", warnings: ["Serwer SSE dodany jako HTTP."], error: null },
  ],
};

function api() {
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /mcp/tools": () => ({ json: { items: [], builtins: [], server_url: "x" } }),
    "GET /mcp/servers": () => ({ json: { items: [] } }),
    "POST /mcp/servers/import/preview": () => ({ json: PREVIEW }),
    "POST /mcp/servers/import": () => ({ status: 201, json: { created: ["fs"], replaced: ["wiki"], skipped: [], missing: {}, ids: ["n1", "m1"] } }),
  });
}

describe("Import serwerów MCP", () => {
  it("lista ma Importuj (podwidok) i Eksport całości", async () => {
    api();
    renderApp(<App />, { route: "/config/mcp" });
    expect(await screen.findByRole("link", { name: "Importuj" })).toHaveAttribute("href", "/config/mcp/import");
    expect(screen.getByRole("link", { name: "Eksport" })).toHaveAttribute("href", "/api/mcp/servers/export");
  });

  it("podgląd, kolizja, uzupełnienie wartości i zatwierdzenie poleceń", async () => {
    const calls = api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/config/mcp/import" });
    const area = await screen.findByLabelText(/Plik mcpServers/);
    fireEvent.change(area, { target: { value: JSON.stringify(FILE) } });
    await user.click(screen.getByRole("button", { name: "Sprawdź" }));
    const preview = await screen.findByTestId("mcp-import-preview");
    expect(within(preview).getByText("Token z pliku trafi do nowego poświadczenia „MCP wiki”")).toBeInTheDocument();
    expect(within(preview).getByText("npx -y pkg", { selector: "li" })).toBeInTheDocument();
    await user.click(within(preview).getByRole("radio", { name: "Zastąp" }));
    await user.type(within(preview).getByLabelText("KEY"), "wartosc");
    await user.click(within(preview).getByRole("switch", { name: "Zatwierdzam uruchamianie tych poleceń" }));
    await user.click(screen.getByRole("button", { name: "Importuj" }));
    expect(await screen.findByTestId("mcp-import-result")).toHaveTextContent("Dodane: fs");
    expect(calls.find((c) => c.path === "/mcp/servers/import")?.body).toEqual({
      text: JSON.stringify(FILE),
      confirm_commands: true,
      choices: [
        { index: 0, action: "create", env: { KEY: "wartosc" } },
        { index: 1, action: "replace", env: {} },
      ],
    });
  });
});
