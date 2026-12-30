// SPDX-License-Identifier: LicenseRef-ABPM
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";
import type { AgentSummary } from "../agentsApi";

const agent = (i: number): AgentSummary => ({
  id: `a${i}`,
  name: `Agent ${String(i).padStart(2, "0")}`,
  role: "Analityk",
  avatar: { color: "teal", variant: 0 },
  model: "opus",
  effort: "high",
  parent_id: null,
  children_count: 0,
  descendants_count: 0,
  composite: false,
  skill_count: 2,
  knowledge_count: 0,
  tool_count: 0,
  sub_agent_count: 1,
  memory_mode: "remember",
  version: 1,
  updated_at: "2026-01-02T10:00:00Z",
});
const ALL = Array.from({ length: 30 }, (_, i) => agent(i));

/** Jak serwer: strona według `limit` i `offset`, filtr sub-agentów i modelu tylko zawęża liczbę. */
const list: Handler = (_body, _init, url) => {
  const found = url.searchParams.get("sub_agents") === "false" ? [] : ALL;
  const offset = Number(url.searchParams.get("offset"));
  const items = found.slice(offset, offset + Number(url.searchParams.get("limit")));
  return { json: { items, total: found.length, letters: [["A", found.length], ["B", 1]], folder_counts: {}, all_total: ALL.length, models: ["@default", "opus"] } };
};

const open = () => {
  const calls = mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /agents": list, "GET /folders": () => ({ json: { items: [] } }) });
  renderApp(<App />, { route: "/agents" });
  return calls;
};
const lastQuery = (calls: { path: string }[]) => new URL(calls.filter((c) => c.path.startsWith("/agents?")).at(-1)!.path, "http://x").searchParams;

beforeEach(() => {
  localStorage.clear();
  document.cookie = "abpm_list_views=; path=/; max-age=0";
});

describe("lista agentów na serwerze", () => {
  it("strony i filtry idą jako parametry, a zapisany widok je przywraca", async () => {
    const u = userEvent.setup();
    const calls = open();
    await screen.findByRole("link", { name: /^Agent 00/ }, { timeout: 10000 });
    // liczby liter przychodzą z serwera, pozycje bieżącej strony nie liczą się drugi raz
    expect(screen.getByTitle("Pozycji: 30")).toHaveTextContent("A");
    expect(lastQuery(calls).get("in_folder")).toBe("root");
    expect(lastQuery(calls).get("limit")).toBe("24");
    await u.click(screen.getByRole("button", { name: "Następna strona" }));
    await screen.findByRole("link", { name: /^Agent 24/ }, { timeout: 10000 });
    expect(lastQuery(calls).get("offset")).toBe("24");

    await u.click(screen.getByRole("button", { name: "Filtry" }));
    await u.click(within(screen.getByRole("radiogroup", { name: "Sub-agenci" })).getByRole("radio", { name: "Nie" }));
    await waitFor(() => expect(lastQuery(calls).get("sub_agents")).toBe("false"));
    // filtr przeszukuje wszystkie foldery i wraca na pierwszą stronę
    expect(lastQuery(calls).get("in_folder")).toBeNull();
    expect(lastQuery(calls).get("offset")).toBe("0");

    await u.click(screen.getByRole("button", { name: "Zapisz jako widok" }));
    await u.type(screen.getByLabelText("Nazwa widoku"), "Samodzielni");
    await u.click(screen.getByRole("button", { name: "Zapisz" }));
    await u.click(screen.getByRole("button", { name: "Widoki listy: Samodzielni" }));
    await u.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Wszystkie" }));
    await waitFor(() => expect(lastQuery(calls).get("sub_agents")).toBeNull());
    await u.click(screen.getByRole("button", { name: "Widoki listy" }));
    await u.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Samodzielni" }));
    await waitFor(() => expect(lastQuery(calls).get("sub_agents")).toBe("false"));
  });

  it("wybór i kolejność kolumn w tabeli zostają w widoku użytkownika", async () => {
    const u = userEvent.setup();
    open();
    await screen.findByRole("link", { name: /^Agent 00/ }, { timeout: 10000 });
    expect(screen.queryByRole("button", { name: "Kolumny" })).toBeNull();
    await u.click(screen.getByRole("radio", { name: "Tabela" }));
    const headers = () => within(screen.getByRole("table")).getAllByRole("columnheader").map((h) => h.textContent);
    expect(headers()).toEqual(["Nazwa", "Opis", "Informacje", "Utworzył", "Zmienił", "Akcje"].map((x) => expect.stringContaining(x.slice(0, 3))));

    await u.click(screen.getByRole("button", { name: "Kolumny" }));
    await u.click(screen.getByRole("checkbox", { name: "Model" }));
    await u.click(screen.getByRole("checkbox", { name: "Opis" }));
    expect(headers()).toHaveLength(6);
    expect(headers()).toContain("Model");
    expect(headers()).not.toContain("Opis");
    expect(screen.getAllByRole("cell", { name: "Opus" }).length).toBeGreaterThan(0);

    // kolejność: Alt + strzałka i przeciągnięcie
    fireEvent.keyDown(screen.getByRole("checkbox", { name: "Model" }), { key: "ArrowUp", altKey: true });
    expect(headers().indexOf("Model")).toBe(3);
    const row = (name: string) => screen.getByRole("checkbox", { name }).closest("li") as HTMLElement;
    fireEvent.dragStart(row("Model"));
    fireEvent.drop(row("Informacje"));
    expect(headers().indexOf("Model")).toBe(1);

    await u.click(screen.getByRole("button", { name: "Zapisz jako widok" }));
    await u.type(screen.getByLabelText("Nazwa widoku"), "Modele");
    await u.click(screen.getByRole("button", { name: "Zapisz" }));
    const stored = JSON.parse(localStorage.getItem("abpm.views./agents") ?? "[]") as { state: { columns: string[] } }[];
    expect(stored[0]!.state.columns).toEqual(["model", "info", "created", "updated"]);

    await u.click(screen.getByRole("button", { name: "Kolumny" }));
    await u.click(screen.getByRole("button", { name: "Domyślne kolumny" }));
    expect(headers()).not.toContain("Model");
    await u.click(screen.getByRole("button", { name: "Widoki listy: Modele" }));
    await u.click(within(screen.getByRole("dialog", { name: "Widoki listy: Modele" })).getByRole("button", { name: "Modele" }));
    expect(headers().indexOf("Model")).toBe(1);
  }, 20000);

  it("dawny widok bez filtrów i kolumn wczytuje się", async () => {
    localStorage.setItem("abpm.views./agents", JSON.stringify([{ id: "v1", name: "Dawny", state: { query: "age", scope: "all", sort: "updated", letter: "" } }]));
    const u = userEvent.setup();
    const calls = open();
    await screen.findByRole("link", { name: /^Agent 00/ }, { timeout: 10000 });
    await u.click(screen.getByRole("button", { name: "Widoki listy" }));
    await u.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Dawny" }));
    await waitFor(() => expect(lastQuery(calls).get("q")).toBe("age"));
    expect(lastQuery(calls).get("sort")).toBe("updated");
    expect(lastQuery(calls).get("dir")).toBe("desc");
  });
});
