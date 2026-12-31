// SPDX-License-Identifier: LicenseRef-ABPM
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Link, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ObjectDataPage, RecordFormPage } from "@/modules/objects/ObjectDataPage";
import { mockApi, renderApp } from "@/test/utils";
import { setOctopusHidden } from "@/shared/octopusChoice";
import { chosenAgent, rememberAgent, screenKey } from "../choice";
import { ScreenAssistant } from "../ScreenAssistant";
import { useOwnAssistant } from "../screen";

const OBJECT = {
  id: "o1",
  name: "Klient",
  fields: [
    { key: "nazwa", label: "Nazwa", type: "text", required: true, options: [] },
    { key: "miasto", label: "Miasto", type: "text", options: [] },
    { key: "haslo", label: "Hasło", type: "text", confidential: true, options: [] },
  ],
};
const AGENT = { agent_id: "a1", name: "Pomocnik", color: "blue" };
const RECORD = { id: "r1", object_id: "o1", data: { nazwa: "Jan Testowy", miasto: "Kraków", haslo: "tajne" }, created_at: "2026-01-01T10:00:00", updated_at: "2026-01-01T10:00:00", created_by: "u1", def_version: 1 };
const CONV = { id: "c1", agent_id: "a1", title: "Nowa rozmowa", favorite: false, created_at: "", updated_at: "", messages: [], pending_attachments: [] };
const RUN = { id: "run1", agent_id: "a1", conversation_id: "c1", status: "running", prompt: "pokaż", result_text: null, error: null, model: null, runtime_version: null, cost_usd: null, num_turns: null, created_at: "", started_at: null, finished_at: null };

function api(over: Record<string, Parameters<typeof mockApi>[0][string]> = {}) {
  let sent = false;
  return mockApi({
    "GET /objects/o1": () => ({ json: OBJECT }),
    "GET /objects/o1/views": () => ({ json: { items: [] } }),
    "GET /objects/o1/records": () => ({ json: { items: [RECORD], total: 1 } }),
    "GET /objects/o1/records/r1": () => ({ json: RECORD }),
    "GET /view-assistant/agents": () => ({ json: { items: [AGENT], total: 1 } }),
    "POST /view-assistant/conversations": () => ({ json: CONV }),
    "GET /conversations/c1": () => ({ json: { ...CONV, messages: sent ? [RUN] : [] } }),
    "POST /view-assistant/conversations/c1/messages": () => {
      sent = true;
      return { status: 201, json: RUN };
    },
    "GET /runs/run1/stream": () => new Promise(() => undefined),
    "GET /view-assistant/conversations/c1/actions": () => ({ json: { pending: [], changes: [] } }),
    ...over,
  });
}

function app(route: string, extra?: React.ReactNode) {
  return renderApp(
    <>
      <main>
        <Routes>
          <Route path="config/objects/:objectId/data" element={<ObjectDataPage />} />
          <Route path="config/objects/:objectId/data/:recordId" element={<RecordFormPage />} />
          <Route path="*" element={<h1>Start</h1>} />
        </Routes>
      </main>
      {extra}
      <ScreenAssistant />
    </>,
    { route },
  );
}

async function ask(user: ReturnType<typeof userEvent.setup>, text: string) {
  await user.click(await screen.findByRole("button", { name: "Czat z agentem na tym ekranie" }));
  const panel = await screen.findByRole("complementary", { name: /Pomocnik/ });
  const input = within(panel).getByRole("textbox");
  await waitFor(() => expect(within(panel).getByRole("button", { name: "Wyślij" })).toBeEnabled());
  await user.type(input, `${text}{Enter}`);
  return panel;
}

beforeEach(() => {
  document.cookie = "abpm_view_agents=; max-age=0; path=/";
});

describe("czat na ekranie", () => {
  it("wysyła stan listy, wykonuje filtr agenta i potwierdza go", async () => {
    rememberAgent("object_data", "a1");
    let served = false;
    const calls = api({
      "GET /view-assistant/conversations/c1/actions": () => {
        const first = !served;
        served = true;
        const filters = { op: "and", items: [{ field: "miasto", op: "eq", value: "Kraków" }] };
        return { json: { pending: first ? [{ id: "act1", op: "set", args: { filters, sort: "nazwa", desc: true, page: 1 }, screen: { kind: "object_data", object_id: "o1", record_id: "", path: "/config/objects/o1/data" } }] : [], changes: [] } };
      },
      "POST /view-assistant/actions/act1/result": () => ({ status: 204 }),
    });
    const user = userEvent.setup();
    app("/config/objects/o1/data");
    await screen.findAllByText("Jan Testowy");
    await ask(user, "pokaż z Krakowa");
    await waitFor(() => expect(calls.some((c) => c.path === "/view-assistant/actions/act1/result")).toBe(true), { timeout: 3000 });
    const message = calls.find((c) => c.path === "/view-assistant/conversations/c1/messages")!.body as { screen: { kind: string; object_id: string } };
    expect(message.screen).toMatchObject({ kind: "object_data", object_id: "o1" });
    const result = calls.find((c) => c.path === "/view-assistant/actions/act1/result")!.body as { ok: boolean; tab: string };
    expect(result.ok).toBe(true);
    await waitFor(() => expect(calls.some((c) => c.method === "GET" && c.path.startsWith("/objects/o1/records?") && c.path.includes("sort=nazwa") && c.path.includes("filters="))).toBe(true));
    expect(screen.getByText("Sortowanie: Nazwa ↓")).toBeInTheDocument();
  });

  it("spóźniona starsza rozmowa nie przejmuje odbierania działań", async () => {
    rememberAgent("object_data", "a1");
    let release = () => undefined as void;
    let starts = 0;
    const calls = api({
      "POST /view-assistant/conversations": () => {
        starts += 1;
        if (starts !== 2) return { json: CONV };
        return new Promise<{ json: unknown }>((done) => {
          release = () => done({ json: { ...CONV, id: "c9" } });
        });
      },
      "GET /view-assistant/conversations/c9/actions": () => ({ json: { pending: [], changes: [] } }),
    });
    const user = userEvent.setup();
    app("/config/objects/o1/data");
    await user.click(await screen.findByRole("button", { name: "Czat z agentem na tym ekranie" }));
    await waitFor(() => expect(starts).toBe(1));
    await user.click(await screen.findByRole("button", { name: "Nowa rozmowa" }));
    await waitFor(() => expect(starts).toBe(2));
    await user.click(await screen.findByRole("button", { name: "Nowa rozmowa" }));
    await waitFor(() => expect(starts).toBe(3));
    release();
    await new Promise((r) => setTimeout(r, 50));
    expect(calls.some((c) => c.path.startsWith("/view-assistant/conversations/c9/"))).toBe(false);
  });

  it("nie wykonuje działania, gdy człowiek przeszedł na inny ekran", async () => {
    rememberAgent("object_data", "a1");
    let served = false;
    const calls = api({
      "GET /view-assistant/conversations/c1/actions": () => {
        const first = !served;
        served = true;
        return { json: { pending: first ? [{ id: "act2", op: "set", args: { search: "x" }, screen: { kind: "object_data", object_id: "inny", record_id: "", path: "/" } }] : [], changes: [] } };
      },
      "POST /view-assistant/actions/act2/result": () => ({ status: 204 }),
    });
    const user = userEvent.setup();
    app("/config/objects/o1/data");
    await screen.findAllByText("Jan Testowy");
    await ask(user, "szukaj");
    await waitFor(() => expect(calls.find((c) => c.path === "/view-assistant/actions/act2/result")?.body).toMatchObject({ ok: false }), { timeout: 3000 });
  });

  it("wypisuje zmiany i cofa je przyciskiem", async () => {
    rememberAgent("object_data", "a1");
    const change = { id: "ch1", op: "delete", status: "applied", object: "Klient", record_id: "r9", title: "Ewa Próbna", fields: [], message: "" };
    const calls = api({
      "GET /view-assistant/conversations/c1/actions": () => ({ json: { pending: [], changes: [change] } }),
      "POST /view-assistant/actions/ch1/undo": () => ({ json: { ...change, status: "undone" } }),
    });
    const user = userEvent.setup();
    app("/config/objects/o1/data");
    await user.click(await screen.findByRole("button", { name: "Czat z agentem na tym ekranie" }));
    await user.click(await screen.findByRole("button", { name: "Cofnij: Usunięto: Ewa Próbna" }));
    expect(await screen.findByText("Cofnięte")).toBeInTheDocument();
    expect(calls.some((c) => c.method === "POST" && c.path === "/view-assistant/actions/ch1/undo")).toBe(true);
  });

  it("na formularzu rekordu nie wysyła wartości poufnych", async () => {
    rememberAgent("record", "a1");
    const calls = api();
    const user = userEvent.setup();
    app("/config/objects/o1/data/r1");
    await screen.findByDisplayValue("Jan Testowy");
    await ask(user, "co tu jest");
    await waitFor(() => expect(calls.some((c) => c.path === "/view-assistant/conversations/c1/messages")).toBe(true));
    const body = calls.find((c) => c.path === "/view-assistant/conversations/c1/messages")!.body as { screen: { kind: string; record_id: string; state: { values: Record<string, unknown> } } };
    expect(body.screen).toMatchObject({ kind: "record", record_id: "r1" });
    expect(body.screen.state.values).toEqual({ nazwa: "Jan Testowy", miasto: "Kraków" });
  });

  it("bez pasującego agenta mówi, co zrobić, a z wyborem otwiera okno", async () => {
    api({ "GET /view-assistant/agents": () => ({ json: { items: [], total: 0 } }) });
    const user = userEvent.setup();
    app("/tasks");
    await user.click(await screen.findByRole("button", { name: "Czat z agentem na tym ekranie" }));
    expect(await screen.findByText(/nie ma „Obsługi ekranu”/)).toBeInTheDocument();
  });

  it("znika na ekranie z własnym czatem", async () => {
    api();
    const Own = () => {
      useOwnAssistant();
      return null;
    };
    app("/tasks", <Own />);
    await screen.findByRole("heading", { name: "Start" });
    expect(screen.queryByRole("button", { name: "Czat z agentem na tym ekranie" })).not.toBeInTheDocument();
  });

  it("po przejściu człowieka na ekran z innym wybranym agentem przechodzi do niego", async () => {
    rememberAgent("home", "a2");
    rememberAgent("tasks", "a1");
    api({
      "GET /view-assistant/agents": (_b, _i, url) => {
        const id = url.searchParams.get("ids") ?? "a1";
        return { json: { items: [id === "a2" ? { agent_id: "a2", name: "Drugi", color: "blue" } : AGENT], total: 2 } };
      },
    });
    const user = userEvent.setup();
    app("/", <Link to="/tasks">do zadań</Link>);
    await user.click(await screen.findByRole("button", { name: "Czat z agentem na tym ekranie" }));
    await screen.findByRole("complementary", { name: /Drugi/ });
    await user.click(screen.getByRole("link", { name: "do zadań" }));
    expect(await screen.findByRole("complementary", { name: /Pomocnik/ })).toBeInTheDocument();
  });

  it("pamięta agenta dla rodzaju ekranu, nie dla rekordu, najwyżej 50 wyborów", () => {
    expect(screenKey({ kind: "record", path: "/config/objects/o1/data/r1", title: "" })).toBe("record");
    expect(screenKey({ kind: "generic", path: "/config/services/abc?x=1", title: "" })).toBe("config/services");
    expect(screenKey({ kind: "generic", path: "/processes/abc/history", title: "" })).toBe("processes");
    const id = "0123456789abcdef0123456789abcdef0123";
    for (let i = 0; i < 60; i++) rememberAgent(`config/ekran-${i}`, id);
    expect(chosenAgent("config/ekran-59")).toBe(id);
    expect(chosenAgent("config/ekran-0")).toBeNull();
    expect(document.cookie.length).toBeLessThan(4096);
    vi.restoreAllMocks();
  });
});

describe("ukryta ośmiornica", () => {
  it("znika z rogu, a Ctrl+. nadal otwiera czat", async () => {
    rememberAgent("home", "a1");
    api();
    const user = userEvent.setup();
    app("/");
    await screen.findByRole("button", { name: "Czat z agentem na tym ekranie" });
    act(() => setOctopusHidden(true));
    expect(screen.queryByRole("button", { name: "Czat z agentem na tym ekranie" })).not.toBeInTheDocument();
    await user.keyboard("{Control>}.{/Control}");
    expect(await screen.findByRole("complementary", { name: /Pomocnik/ })).toBeInTheDocument();
    act(() => setOctopusHidden(false));
  });
});
