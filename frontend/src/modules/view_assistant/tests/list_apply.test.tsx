// SPDX-License-Identifier: LicenseRef-ABPM
/** Zmiana listy przez agenta: karta stosuje ustawienia po kolei, czeka na wczytanie i odsyła nowy stan. */
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect, useState } from "react";
import { Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it } from "vitest";
import { AgentsPage } from "@/modules/agents/AgentsPage";
import { api as request } from "@/shared/api";
import { useAssistantList } from "@/shared/assistantList";
import { currentView } from "@/shared/assistantView";
import { mockApi, renderApp } from "@/test/utils";
import { rememberAgent } from "../choice";
import { ScreenAssistant } from "../ScreenAssistant";

const CONV = { id: "c1", agent_id: "a1", title: "Nowa rozmowa", favorite: false, created_at: "", updated_at: "", messages: [], pending_attachments: [] };
const AGENT = { agent_id: "a1", name: "Pomocnik", color: "blue" };
const agent = (id: string, name: string) => ({ id, name, role: "", avatar: { color: "blue" }, skill_count: 0, updated_at: "2026-01-01T10:00:00", created_at: "2026-01-01T10:00:00", version: 1 });

function api(params: Record<string, unknown>) {
  let served = false;
  return mockApi({
    "GET /agents": (_b, _i, url) => {
      const found = url.searchParams.get("q") === "fak" ? [agent("a2", "Faktury")] : [agent("a1", "Kadry"), agent("a2", "Faktury")];
      return { json: { items: found, total: found.length, letters: [], folder_counts: {}, all_total: 2, models: [] } };
    },
    "GET /folders": () => ({ json: { items: [] } }),
    "GET /view-assistant/agents": () => ({ json: { items: [AGENT], total: 1 } }),
    "POST /view-assistant/conversations": () => ({ json: CONV }),
    "GET /conversations/c1": () => ({ json: CONV }),
    "GET /view-assistant/conversations/c1/actions": () => {
      const first = !served;
      served = true;
      return { json: { pending: first ? [{ id: "act1", op: "set", args: { params }, screen: { kind: "list", object_id: "", record_id: "", path: "/agents" } }] : [], changes: [] } };
    },
    "POST /view-assistant/actions/act1/result": () => ({ status: 204 }),
  });
}

async function run(params: Record<string, unknown>) {
  const calls = api(params);
  const user = userEvent.setup();
  renderApp(
    <>
      <main>
        <Routes>
          <Route path="agents" element={<AgentsPage />} />
        </Routes>
      </main>
      <ScreenAssistant />
    </>,
    { route: "/agents" },
  );
  await screen.findByText("Kadry");
  await user.click(await screen.findByRole("button", { name: "Czat z agentem na tym ekranie" }));
  await waitFor(() => expect(calls.some((c) => c.path === "/view-assistant/actions/act1/result")).toBe(true), { timeout: 8000 });
  const body = calls.find((c) => c.path === "/view-assistant/actions/act1/result")!.body as { ok: boolean; message: string; screen: { kind: string; state: { params: { key: string; value: unknown }[]; total: number; items: { name: string }[] } } };
  return { calls, body };
}

const value = (body: Awaited<ReturnType<typeof run>>["body"], key: string) => body.screen.state.params.find((p) => p.key === key)?.value;

beforeEach(() => {
  document.cookie = "abpm_view_agents=; max-age=0; path=/";
  localStorage.clear();
  rememberAgent("agents", "a1");
});

describe("zmiana listy przez agenta", () => {
  it("ustawia szukanie i sortowanie, zapisuje widok i odsyła stan po wczytaniu", async () => {
    const { body } = await run({ save_view: "Faktury", dir: "desc", search: "fak", sort: "updated" });
    expect(body.ok).toBe(true);
    expect([value(body, "search"), value(body, "sort"), value(body, "dir")]).toEqual(["fak", "updated", "desc"]);
    expect(body.screen.state.total).toBe(1);
    expect(body.screen.state.items).toEqual([{ id: "a2", name: "Faktury" }]);
    const saved = JSON.parse(localStorage.getItem("abpm.views./agents")!) as { name: string; state: { query: string; sort: string; dir: string } }[];
    expect(saved).toMatchObject([{ name: "Faktury", state: { query: "fak", sort: "updated", dir: "desc" } }]);
  }, 15_000);

  it("przy błędnej wartości nie zmienia niczego", async () => {
    const { body } = await run({ search: "fak", sort: "cena" });
    expect(body.ok).toBe(false);
    expect(body.message).toContain("Sortowanie");
    expect(value(body, "search")).toBe("");
  }, 15_000);
});

/** Lista, która w trakcie wczytywania trzyma poprzednią stronę i nie mówi, że się wczytuje. */
function StaleList() {
  const [sort, setSort] = useState("created");
  const [items, setItems] = useState<{ id: string; name: string }[] | null>(null);
  useEffect(() => void request<{ id: string; name: string }[]>(`/rows?sort=${sort}`).then(setItems), [sort]);
  useAssistantList({ params: [{ key: "sort", label: "Sortowanie", value: sort, set: setSort, options: [{ value: "created", label: "Data" }, { value: "cost", label: "Koszt" }] }], items: items ?? [], ready: items !== null });
  return <p>{items?.[0]?.name}</p>;
}

describe("stan po zmianie listy", () => {
  it("czeka na odpowiedź serwera, nie odsyła poprzedniej strony", async () => {
    mockApi({
      "GET /rows": (_b, _i, url) => {
        const json = [{ id: "1", name: url.searchParams.get("sort") === "cost" ? "Najdroższe" : "Najnowsze" }];
        return url.searchParams.get("sort") === "cost" ? new Promise((done) => setTimeout(() => done({ json }), 900)) : { json };
      },
    });
    renderApp(<StaleList />, { route: "/" });
    await screen.findByText("Najnowsze");
    const done = await currentView()!.apply("set", { params: { sort: "cost" } });
    expect(done.ok).toBe(true);
    expect(currentView()!.state).toMatchObject({ items: [{ id: "1", name: "Najdroższe" }] });
  }, 15_000);
});
