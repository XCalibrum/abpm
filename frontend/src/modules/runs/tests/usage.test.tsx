// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { setSystemPageLook } from "@/shared/look";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { formatCost } from "../UsagePage";

const SUMMARY = {
  calls: 3,
  tokens: 1_250_000,
  input_tokens: 1000,
  output_tokens: 2000,
  cache_read_tokens: 1_200_000,
  cache_write_tokens: 47_000,
  cost_usd: 1.5,
  avg_ms: 2000,
  max_ms: 65000,
  turns: 7,
  errors: 1,
  priced_calls: 3,
  unit: "day",
  series: [
    { at: "2026-12-19", calls: 1, tokens: 100, cost_usd: 0.5 },
    { at: "2026-12-20", calls: 2, tokens: 200, cost_usd: 1 },
  ],
};
const GROUP = { calls: 2, tokens: 900, input_tokens: 0, output_tokens: 0, cache_read_tokens: 0, cache_write_tokens: 0, avg_ms: 1000, max_ms: 3000, turns: 0, last_at: null };
const CALL = {
  id: "u1",
  source: "process",
  kind: "process",
  status: "failed",
  model: "opus",
  agent_id: "a1",
  agent_name: "Analityk",
  user_id: "u1",
  user_name: "Ola",
  process_id: "p1",
  process_name: "Zamówienia",
  tokens: 500,
  input_tokens: 10,
  output_tokens: 20,
  cost_usd: 0.25,
  num_turns: 3,
  duration_ms: 4000,
  created_at: "2026-12-20T10:00:00Z",
  link: "/runs/r1",
};

function api() {
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /usage/models": () => ({ json: { items: ["haiku", "opus"] } }),
    "GET /usage/summary": () => ({ json: SUMMARY }),
    "GET /usage/groups": () => ({ json: { total: 2, items: [{ ...GROUP, key: "p1", name: "Zamówienia", cost_usd: 1.2 }, { ...GROUP, key: "p2", name: null, cost_usd: null }] } }),
    "GET /usage/calls": () => ({ json: { total: 1, items: [CALL] } }),
  });
}

describe("Wykorzystanie AI", () => {
  it("pokazuje kafelki, wykres i zużycie per proces, a klik w proces zawęża listę wywołań", async () => {
    const calls = api();
    renderApp(<App />, { route: "/usage" });
    expect(await screen.findByLabelText("Koszt: $1.50")).toBeInTheDocument();
    expect(screen.getByLabelText("Najdłuższy czas: 1 min 5 s")).toBeInTheDocument();
    expect(screen.getByText("błędy: 1")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /Wykorzystanie w czasie/ })).toBeInTheDocument();
    const list = await screen.findByRole("list", { name: "Procesy" });
    const rows = within(list).getAllByRole("listitem");
    expect(rows).toHaveLength(2);
    expect(rows[1]).toHaveTextContent("Usunięty element");
    expect(calls.some((c) => c.path.startsWith("/usage/groups?") && c.path.includes("by=process") && c.path.includes("sort=cost"))).toBe(true);

    await userEvent.click(within(rows[0]!).getByRole("button", { name: "Pokaż wywołania: Zamówienia" }));
    const callList = await screen.findByRole("list", { name: "Wywołania" });
    const link = within(callList).getByRole("link", { name: "Otwórz: Analityk" });
    expect(link).toHaveAttribute("href", "/runs/r1");
    expect(link).toHaveTextContent("Zamówienia");
    expect(link).toHaveTextContent("błąd");
    await waitFor(() => expect(calls.some((c) => c.path.startsWith("/usage/calls?") && c.path.includes("process_id=p1"))).toBe(true));
    expect(screen.getByRole("button", { name: "Filtry: Proces (1)" })).toBeInTheDocument();
  });

  it("kafelki i wykres biorą systemowy styl graficzny stron", async () => {
    api();
    setSystemPageLook("neon");
    try {
      renderApp(<App />, { route: "/usage" });
      const tile = await screen.findByLabelText("Koszt: $1.50");
      expect(tile.closest("[data-xlook]")).toHaveAttribute("data-xlook", "neon");
      expect(screen.getByRole("img", { name: /Wykorzystanie w czasie/ }).closest('[data-xlook="neon"]')).not.toBeNull();
    } finally {
      setSystemPageLook("plain");
    }
  });

  it("sortuje widok i zmienia okres", async () => {
    const calls = api();
    renderApp(<App />, { route: "/usage?tab=agent" });
    await screen.findByRole("list", { name: "Agenci" });
    await userEvent.click(screen.getByRole("radio", { name: "Najdłuższy czas" }));
    await waitFor(() => expect(calls.some((c) => c.path.includes("by=agent") && c.path.includes("sort=max_ms"))).toBe(true));
    await userEvent.click(screen.getByRole("radio", { name: "7 dni" }));
    await waitFor(() => {
      const all = calls.filter((c) => c.path.startsWith("/usage/summary?")).map((c) => new URLSearchParams(c.path.split("?")[1]).get("since"));
      expect(new Set(all).size).toBe(2);
    });
  });

  it("pokazuje koszt w dolarach z dokładnością do groszy albo do czterech miejsc", () => {
    expect(formatCost(null)).toBe("—");
    expect(formatCost(1.5)).toBe("$1.50");
    expect(formatCost(0.0004857)).toBe("$0.0005");
  });
});
