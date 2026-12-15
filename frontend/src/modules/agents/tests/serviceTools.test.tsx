// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { mockApi, renderApp } from "@/test/utils";
import type { ToolRef } from "../agentsApi";
import { ServiceToolsPicker } from "../ServiceToolsPicker";

const SERVICES = Array.from({ length: 25 }, (_, i) => ({ id: `s${i}`, name: `Usługa ${String(i).padStart(2, "0")}`, folder_id: null, tool_count: 2 }));
const TOOLS = [
  { name: "u00__a", title: "Pobierz", description: "", read_only: true, service_id: "s0", service_name: "Usługa 00", operation: "get", input_schema: {} },
  { name: "u00__b", title: "Zapisz", description: "", read_only: false, service_id: "s0", service_name: "Usługa 00", operation: "put", input_schema: {} },
];

function Host() {
  const [value, setValue] = useState<ToolRef[]>([]);
  return <ServiceToolsPicker label="Usługi" addLabel="Dodaj…" value={value} onChange={setValue} badge={() => null} small={() => <p>mała lista</p>} />;
}

describe("ServiceToolsPicker", () => {
  it("przy wielu usługach wybiera narzędzia w oknie: usługa rozwija się leniwie", async () => {
    const calls = mockApi({
      "GET /folders": () => ({ json: { items: [] } }),
      "GET /mcp/tools/services?limit=6": () => ({ json: { items: SERVICES.slice(0, 6), total: 25 } }),
      "GET /mcp/tools/services?folder_id=root&limit=20&offset=0": () => ({ json: { items: SERVICES.slice(0, 20), total: 25 } }),
      "GET /mcp/tools?service_id=s0": () => ({ json: { items: TOOLS, builtins: [], server_url: "" } }),
    });
    renderApp(<Host />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Dodaj…" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(await within(dialog).findByRole("button", { name: /Usługa 00/ }));
    expect(calls.filter((c) => c.path.startsWith("/mcp/tools?service_id")).map((c) => c.path)).toEqual(["/mcp/tools?service_id=s0"]); // inne usługi nie są wczytywane
    await user.click(await within(dialog).findByRole("switch", { name: "Pobierz" }));
    await user.keyboard("{Escape}");
    expect(await screen.findByText("Wybrano: 1")).toBeInTheDocument();
    expect(await screen.findByText("Usługa 00 · Pobierz")).toBeInTheDocument();
  });

  it("kliknięcie nazwy rozwija drzewo, a ikona obok licznika prowadzi do usługi", async () => {
    mockApi({
      "GET /folders": () => ({ json: { items: [] } }),
      "GET /mcp/tools/services?limit=6": () => ({ json: { items: SERVICES.slice(0, 6), total: 25 } }),
      "GET /mcp/tools/services?folder_id=root&limit=20&offset=0": () => ({ json: { items: SERVICES.slice(0, 20), total: 25 } }),
      "GET /mcp/tools?service_id=s0": () => ({ json: { items: TOOLS, builtins: [], server_url: "" } }),
    });
    renderApp(<Host />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Dodaj…" }));
    const dialog = await screen.findByRole("dialog");
    // kliknięcie nazwy rozwija wiersz zamiast przenosić do usługi
    await user.click(await within(dialog).findByRole("button", { name: /Usługa 00/ }));
    expect(await within(dialog).findByText("Pobierz")).toBeInTheDocument();
    // przejście do usługi to ikona po prawej, obok licznika wybranych narzędzi
    const openLinks = within(dialog).getAllByRole("link", { name: "Otwórz usługę" });
    expect(openLinks.length).toBeGreaterThan(0);
    expect(openLinks[0]).toHaveAttribute("href", "/config/services/s0");
    expect(within(dialog).queryAllByRole("link", { name: "Usługa 00" })).toHaveLength(0);
  });

  it("przy niewielu usługach pokazuje zwykły widok", async () => {
    mockApi({
      "GET /mcp/tools/services": () => ({ json: { items: SERVICES.slice(0, 3), total: 3 } }),
      "GET /mcp/tools": () => ({ json: { items: TOOLS, builtins: [], server_url: "" } }),
    });
    renderApp(<Host />);
    expect(await screen.findByText("mała lista")).toBeInTheDocument();
  });
});
