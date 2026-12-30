// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";
import type { HumanTask, RunDetail } from "../runsApi";

const BASE: RunDetail = {
  id: "r1",
  summary: "",
  process_id: "p1",
  process_version: 2,
  name: "Wytwarzanie",
  status: "running",
  current_step: "s1",
  current_title: "Analiza",
  input: "",
  error: null,
  wake_at: null,
  created_at: "2026-11-23T10:00:00Z",
  finished_at: null,
  steps: [],
  tasks: [],
  result: "",
  handled_error: null,
};
const MANUAL: HumanTask = {
  id: "t1",
  run_id: "r1",
  step_id: "dane",
  kind: "manual",
  title: "Dane klienta",
  body: "Uzupełnij dane",
  final: false,
  status: "open",
  created_at: "2026-11-23T10:00:00Z",
  form: { sections: [{ title: "", fields: [{ key: "kwota", label: "Kwota", type: "number", required: true, help: "", options: [] }] }] },
};

function api(extra: Record<string, Handler> = {}) {
  return mockApi({ "GET /me": () => ({ json: ADMIN }), ...extra });
}

describe("Przebiegi", () => {
  it("lista pokazuje przebiegi ze statusem i prowadzi do szczegółów", async () => {
    api({ "GET /process-runs": () => ({ json: { items: [{ ...BASE, status: "waiting_human" }] } }) });
    renderApp(<App />, { route: "/runs" });
    const tile = await screen.findByRole("link", { name: /Wytwarzanie/ });
    expect(tile).toHaveTextContent("Czeka na Ciebie");
    expect(tile).toHaveAttribute("href", "/runs/r1");
  });

  it("lista jest stronicowana, filtr i szukanie trafiają do zapytania", async () => {
    const user = userEvent.setup();
    const queries: string[] = [];
    const many = Array.from({ length: 50 }, (_, i) => ({ ...BASE, id: `r${i}`, name: `Proces ${i}`, status: "succeeded" as const }));
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /process-runs?limit=50&offset=0": () => ({ json: { items: many, total: 53 } }),
      "GET /process-runs?limit=50&offset=50": () => ({ json: { items: [{ ...BASE, id: "x1", name: "Ostatni", status: "failed" }], total: 53 } }),
      "GET /process-runs?limit=50&offset=0&status=waiting_human": () => ({ json: { items: [], total: 0 } }),
    });
    renderApp(<App />, { route: "/runs" });
    expect(await screen.findByText("1-50 z 53")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Następna strona" }));
    expect(await screen.findByRole("link", { name: /Ostatni/ })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Proces 0/ })).not.toBeInTheDocument();
    expect(screen.getByText("51-53 z 53")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Czekają na mnie" }));
    expect(await screen.findByText("Brak przebiegów pasujących do filtra.")).toBeInTheDocument();
    queries.push(...calls.map((c) => c.path));
    expect(queries).toContain("/process-runs?limit=50&offset=0&status=waiting_human");
  });

  it("filtr procesu z adresu i źródło startu przy przebiegu", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /processes": () => ({ json: { items: [{ id: "p9", name: "Order" }] } }),
      "GET /process-runs?limit=50&offset=0&process_id=p9": () => ({ json: { items: [{ ...BASE, id: "r7", name: "Order", status: "succeeded", source: { kind: "event", label: "NewOrder" } }], total: 1 } }),
      "GET /process-runs?limit=50&offset=0": () => ({ json: { items: [], total: 0 } }),
    });
    renderApp(<App />, { route: "/runs?process=p9" });
    expect(await screen.findByRole("link", { name: /Order/ })).toHaveTextContent("zdarzenie NewOrder");
    expect(await screen.findByRole("button", { name: "Wybierz: Proces" })).toHaveTextContent("Order");
    await user.click(screen.getByRole("button", { name: "Wyczyść filtry" }));
    await waitFor(() => expect(calls.at(-1)?.path).toBe("/process-runs?limit=50&offset=0"));
  });

  it("przerwany przebieg można wznowić od bieżącego kroku", async () => {
    const user = userEvent.setup();
    let detail: RunDetail = { ...BASE, status: "failed", error: "Przerwane — serwer XBPM został ponownie uruchomiony." };
    const calls = api({
      "GET /process-runs/r1": () => ({ json: detail }),
      "POST /process-runs/r1/resume": () => ((detail = { ...BASE, status: "running" }), { json: detail }),
    });
    renderApp(<App />, { route: "/runs/r1" });
    await user.click(await screen.findByRole("button", { name: "Wznów" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/process-runs/r1/resume")).toBe(true));
    expect(await screen.findByRole("button", { name: "Przerwij" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Wznów" })).toBeNull();
  });

  it("trwający krok pokazuje log pracy agenta, a ustawienie go wyłącza", async () => {
    const running: RunDetail = {
      ...BASE,
      status: "running",
      summary: "Krótko o zleceniu",
      steps: [{ id: "s1", step_id: "a", title: "Analiza", kind: "task", status: "running", output: "", note: "", agent_run_id: "ar1", agent: null, artifacts: [], started_at: "2026-11-23T10:00:00Z", finished_at: null }],
    };
    let live = true;
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /process-runs/r1": () => ({ json: running }),
      "GET /settings": () => ({ json: { items: [{ key: "ui.live_agent_log", value: live }] } }),
      "GET /runs/ar1": () => ({ json: { events: [{ seq: 1, kind: "thinking", data: { text: "Rozważam opcje" } }, { seq: 2, kind: "tool_use", data: { name: "Read", input: { path: "a.md" } } }] } }),
    });
    const view = renderApp(<App />, { route: "/runs/r1" });
    expect(await screen.findByText("Krótko o zleceniu")).toBeInTheDocument();
    expect(await screen.findByText(/Rozważam opcje/)).toBeInTheDocument();
    expect(screen.getByText(/Read/)).toBeInTheDocument();
    view.unmount();
    live = false;
    renderApp(<App />, { route: "/runs/r1" });
    await screen.findByText("Krótko o zleceniu");
    await waitFor(() => expect(screen.queryByText(/Rozważam opcje/)).toBeNull());
  });

  it("szczegóły: oczekujące zadanie to link do zadania, bez formularza w przebiegu", async () => {
    api({ "GET /process-runs/r1": () => ({ json: { ...BASE, status: "waiting_human", tasks: [MANUAL] } }) });
    renderApp(<App />, { route: "/runs/r1" });
    const link = await screen.findByRole("link", { name: MANUAL.title });
    expect(link).toHaveAttribute("href", `/tasks?run=r1&task=${MANUAL.id}`);
    expect(screen.queryByRole("region", { name: "Do zrobienia" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Wyślij" })).toBeNull();
  });

  it("akceptacja: odrzucenie wysyła uwagi, zaakceptowanie — decyzję", async () => {
    const user = userEvent.setup();
    const sent: unknown[] = [];
    const task: HumanTask = { ...MANUAL, id: "t2", kind: "approval", form: null, title: "Kod", body: "Wersja 1" };
    api({
      "GET /tasks": () => ({ json: { items: [task] } }),
      "POST /tasks/t2/complete": (body) => (sent.push(body), { json: { ...task, status: "done" } }),
    });
    renderApp(<App />, { route: "/tasks" });
    await screen.findByText("Wersja 1");
    await user.type(screen.getByRole("textbox", { name: /Uwagi do poprawy/ }), "Dodaj testy");
    await user.click(screen.getByRole("button", { name: "Odrzuć" }));
    await waitFor(() => expect(sent).toHaveLength(1));
    await user.click(screen.getByRole("button", { name: "Zaakceptuj" }));
    await waitFor(() => expect(sent).toHaveLength(2));
    expect(sent).toEqual([
      { decision: "reject", text: "Dodaj testy" },
      { decision: "approve", text: "Dodaj testy" },
    ]);
  });

  it("podgląd: formularz od razu, Akceptuję/Odrzucam z powodem; bez odrzucania jeden przycisk „Dalej”", async () => {
    const user = userEvent.setup();
    const sent: unknown[] = [];
    const form = { sections: [{ title: "", columns: 1 as const, fields: [{ key: "dane", label: "Dane", type: "text" as const, required: true, help: "", options: [] }, { key: "uwagi", label: "Uwagi", type: "text" as const, required: false, help: "", options: [], editable: true }] }] };
    const review: HumanTask = { ...MANUAL, id: "t5", kind: "review", form, title: "Sprawdź", body: "", prefill: { dane: "abc" } };
    const readOnly: HumanTask = { ...review, id: "t6", allow_reject: false };
    api({
      "GET /tasks": () => ({ json: { items: [review, readOnly] } }),
      "POST /tasks/t5/complete": (b) => (sent.push(b), { json: review }),
      "POST /tasks/t6/complete": (b) => (sent.push(b), { json: readOnly }),
    });
    renderApp(<App />, { route: "/tasks" });
    await screen.findAllByText("Dane");
    expect(screen.getAllByRole("button", { name: "Akceptuję" })).toHaveLength(1);
    expect(screen.getAllByRole("button", { name: "Odrzucam" })).toHaveLength(1);
    expect(screen.getAllByLabelText("Dlaczego odrzucasz dane?")).toHaveLength(1);
    await user.type(screen.getByLabelText("Dlaczego odrzucasz dane?"), "Źle");
    await user.click(screen.getByRole("button", { name: "Odrzucam" }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toMatchObject({ decision: "reject", text: "Źle" });
    await user.click(screen.getByRole("button", { name: "Następne zadanie" }));
    await user.click(screen.getByRole("button", { name: "Dalej" }));
    await waitFor(() => expect(sent).toHaveLength(2));
    expect(sent[1]).toMatchObject({ decision: "approve" });
  });

  it("skrzynka zadań pokazuje pytania agentów i pozwala odpowiedzieć", async () => {
    const user = userEvent.setup();
    const sent: unknown[] = [];
    const question: HumanTask = { ...MANUAL, id: "t3", kind: "question", form: null, title: "Analiza", body: "Jaki budżet?" };
    api({ "GET /tasks": () => ({ json: { items: [question] } }), "POST /tasks/t3/complete": (b) => (sent.push(b), { json: question }) });
    renderApp(<App />, { route: "/tasks" });
    expect(await screen.findByText("Jaki budżet?")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Odpowiedź"), "10 tys.");
    await user.click(screen.getByRole("button", { name: "Odpowiedz" }));
    expect(sent).toEqual([{ text: "10 tys." }]);
    expect(screen.getByRole("link", { name: "Przejdź do przebiegu" })).toHaveAttribute("href", "/runs/r1");
  });

  it("start procesu z czatu: dane wejściowe z rozmowy, tylko gotowe procesy", async () => {
    const user = userEvent.setup();
    let started: unknown;
    const calls = api({
      "GET /processes": () => ({ json: { items: [{ id: "p1", name: "Gotowy", description: "", pools: [], step_count: 1, ready: true, issue_count: 0, version: 1, updated_at: "" }], total: 1 } }),
      "GET /conversations/c1": () => ({ json: { id: "c1", agent_id: "a1", title: "X", created_at: "", updated_at: "", pending_attachments: [], messages: [{ prompt: "Zrób raport", result_text: "Gotowe" }] } }),
      "POST /process-runs": (body) => ((started = body), { status: 201, json: { ...BASE, id: "r9" } }),
      "GET /process-runs/r9": () => ({ json: { ...BASE, id: "r9" } }),
    });
    renderApp(<App />, { route: "/runs/new?conversation=c1" });
    await user.click(await screen.findByRole("button", { name: "Wybierz: Proces" }));
    await user.click(await screen.findByRole("radio", { name: /Gotowy/ }));
    // tylko gotowe: filtruje serwer, przed stroną
    expect(calls.filter((c) => c.path.startsWith("/processes?")).every((c) => c.path.startsWith("/processes?startable=true&"))).toBe(true);
    expect(screen.queryByRole("textbox", { name: "Dane wejściowe" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Uruchom" }));
    await waitFor(() => expect(started).toEqual({ process_id: "p1", source: "chat", values: {}, input: "**Ja:** Zrób raport\n\n**Agent:** Gotowe" }));
    expect(await screen.findByRole("heading", { name: "Wytwarzanie" })).toBeInTheDocument();
  });

  it("zaznaczone zakończone przebiegi można usunąć zbiorczo; trwające nie mają pola wyboru", async () => {
    const user = userEvent.setup();
    const items = [
      { ...BASE, id: "r1", name: "Gotowy", status: "succeeded" as const },
      { ...BASE, id: "r2", name: "Trwa", status: "running" as const },
    ];
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /process-runs?limit=50&offset=0": () => ({ json: { items, total: 2 } }),
      "POST /process-runs/delete": () => ({ json: { deleted: ["r1"] } }),
    });
    renderApp(<App />, { route: "/runs" });
    expect(await screen.findByRole("checkbox", { name: "Zaznacz: Trwa" })).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: "Zaznacz: Gotowy" }));
    await user.click(screen.getByRole("button", { name: "Usuń zaznaczone (1)" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Usuń" }));
    await waitFor(() => expect(calls.find((c) => c.path === "/process-runs/delete")?.body).toEqual({ ids: ["r1"] }));
    await waitFor(() => expect(screen.queryByRole("link", { name: /Gotowy/ })).not.toBeInTheDocument());
  });

  it("menu pokazuje liczbę otwartych zadań", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /tasks": () => ({ json: { items: [{ ...MANUAL }, { ...MANUAL, id: "t2" }] } }),
      "GET /process-runs?limit=50&offset=0": () => ({ json: { items: [], total: 0 } }),
    });
    renderApp(<App />, { route: "/runs" });
    expect(await screen.findByText("2 otwartych zadań")).toBeInTheDocument();
  });

  describe("dane wykonania", () => {
    const done: RunDetail = {
      ...BASE,
      status: "succeeded",
      result: "Gotowe",
      metrics: { duration_ms: 4200, num_turns: 3, input_tokens: 1500, output_tokens: null, cost_usd: 0.0123, tool_calls: 4, tool_errors: 1 },
      steps: [
        {
          id: "sr1",
          step_id: "s1",
          title: "Analiza",
          kind: "task",
          status: "done",
          output: "Wynik",
          note: "",
          agent_run_id: "ar1",
          metrics: { duration_ms: 4200, input_tokens: 1500, output_tokens: null, model: "claude-test" },
          agent: null,
          artifacts: [],
          started_at: "2026-11-23T10:00:00Z",
          finished_at: "2026-11-23T10:00:04Z",
        },
      ],
    };
    const open = () => {
      api({ "GET /process-runs/r1": () => ({ json: done }) });
      renderApp(<App />, { route: "/runs/r1" });
    };
    afterEach(() => localStorage.removeItem("abpm.advanced"));

    it("zwykły widok nie pokazuje metryk technicznych", async () => {
      open();
      expect(await screen.findByText("Gotowe")).toBeInTheDocument();
      expect(screen.queryByText("Dane wykonania")).not.toBeInTheDocument();
      expect(screen.queryByText("claude-test")).not.toBeInTheDocument();
    });

    it("widok zaawansowany: sumy; brak pomiaru to „—”, nie 0", async () => {
      localStorage.setItem("abpm.advanced", "1");
      open();
      expect(await screen.findByText("Dane wykonania")).toBeInTheDocument();
      expect(screen.getByText("4.2 s")).toBeInTheDocument();
      expect(screen.getByText("$0.01")).toBeInTheDocument();
      expect(screen.getByText("4 (błędy: 1)")).toBeInTheDocument();
      expect(screen.getByText("Tokeny wyjściowe").parentElement).toHaveTextContent("—");
    });
  });

  it("podgląd i akceptacja: pola wypełnione z procesu są tylko do odczytu, brak pewności wymaga decyzji", async () => {
    const user = userEvent.setup();
    const review: HumanTask = {
      ...MANUAL,
      id: "t9",
      kind: "review",
      title: "Sprawdź dane",
      form: {
        sections: [
          {
            title: "",
            fields: [
              { key: "raport", label: "Raport", type: "text", required: true, help: "", options: [], editable: false },
              { key: "kategoria", label: "Kategoria", type: "choice", required: true, help: "", options: [{ key: "A", label: "A" }, { key: "B", label: "B" }] },
            ],
          },
        ],
      },
      prefill: { raport: "Gotowy raport" },
      undecided: ["kategoria"],
    };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /tasks": () => ({ json: { items: [review] } }),
      "POST /tasks/t9/complete": () => ({ json: {} }),
    });
    renderApp(<App />, { route: "/tasks" });
    expect(await screen.findByText("Gotowy raport")).toBeInTheDocument();
    expect(screen.getByText("Wymaga decyzji")).toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "B" }));
    await user.click(screen.getByRole("button", { name: "Akceptuję" }));
    await waitFor(() => expect(calls.find((c) => c.path === "/tasks/t9/complete")?.body).toEqual({ decision: "approve", values: { raport: "Gotowy raport", kategoria: "B" } }));
  });

  it("proces z parametrami wejściowymi pokazuje formularz przed startem i wysyła wartości", async () => {
    const user = userEvent.setup();
    const proc = { id: "p1", name: "Z parametrami", description: "", ready: true, pools: [], step_count: 1, issue_count: 0, version: 1, updated_at: "" };
    const detail = {
      ...proc,
      spec: { inputs: { sections: [{ title: "", fields: [{ key: "klient", label: "Klient", type: "text", required: true, help: "", options: [] }] }] }, trigger: { kind: "schedule", event: "", schedule: "0 8 * * 1", params: { klient: "ACME" } } },
    };
    let body: unknown;
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /processes": () => ({ json: { items: [proc] } }),
      "GET /processes/p1": () => ({ json: detail }),
      "POST /process-runs": (b) => ((body = b), { status: 201, json: { ...BASE, id: "r5" } }),
      "GET /process-runs/r5": () => ({ json: BASE }),
    });
    renderApp(<App />, { route: "/runs/new?process=p1" });
    const field = await screen.findByLabelText(/Klient/);
    expect(field).toHaveValue("ACME"); // domyślna wartość z bloczka startowego
    await user.clear(field);
    await user.type(field, "Beta");
    await user.click(screen.getByRole("button", { name: "Uruchom" }));
    await waitFor(() => expect((body as { values: unknown }).values).toEqual({ klient: "Beta" }));
  });

  it("parametr wyzwalacza będący obiektem daje puste pole zamiast „[object Object]”", async () => {
    const proc = { id: "p1", name: "Z parametrami", description: "", ready: true, pools: [], step_count: 1, issue_count: 0, version: 1, updated_at: "" };
    const detail = {
      ...proc,
      spec: { inputs: { sections: [{ title: "", fields: [{ key: "klient", label: "Klient", type: "text", required: false, help: "", options: [] }] }] }, trigger: { kind: "form", event: "", schedule: "", params: { klient: { event: "x" } } } },
    };
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /processes": () => ({ json: { items: [proc] } }),
      "GET /processes/p1": () => ({ json: detail }),
    });
    renderApp(<App />, { route: "/runs/new?process=p1" });
    expect(await screen.findByLabelText(/Klient/)).toHaveValue("");
  });

  it("uruchomienie konkretnego procesu pokazuje tylko ten proces, bez listy pozostałych", async () => {
    const mk = (id: string, name: string) => ({ id, name, description: `Opis ${name}`, ready: true, pools: [], step_count: 1, issue_count: 0, version: 1, updated_at: "" });
    const [a, b, c] = [mk("pa", "Proces A"), mk("pb", "Proces B"), mk("pc", "Proces C")];
    let body: { process_id?: string } = {};
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /processes": () => ({ json: { items: [a, b, c] } }),
      "GET /processes/pa": () => ({ json: { ...a, spec: {} } }),
      "POST /process-runs": (x) => ((body = x as { process_id?: string }), { status: 201, json: { ...BASE, id: "r6" } }),
      "GET /process-runs/r6": () => ({ json: BASE }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/runs/new?process=pa" });
    expect(await screen.findByRole("heading", { name: "Uruchom: Proces A" })).toBeInTheDocument();
    expect(screen.getByText("Opis Proces A")).toBeInTheDocument();
    expect(screen.queryByText("Proces B")).not.toBeInTheDocument();
    expect(screen.queryByText("Proces C")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Uruchom" }));
    await waitFor(() => expect(body.process_id).toBe("pa"));
  });

  it("start „Z rozmowy” otwiera czat z agentem procesu, a przycisk uruchamia proces", async () => {
    const user = userEvent.setup();
    let started: unknown;
    const detail = { id: "p1", name: "Z czatu", description: "", ready: true, published_version: 1, step_count: 1, issue_count: 0, version: 1, updated_at: "", pools: [{ id: "a", name: "A", agent_id: "a1", missing: false }], spec: { start: "s1", steps: [{ id: "s1", pool: "a", kind: "task", title: "Praca" }], edges: [] } };
    api({
      "GET /processes/p1": () => ({ json: detail }),
      "POST /process-runs": (body) => ((started = body), { status: 201, json: { ...BASE, id: "r9" } }),
      "GET /process-runs/r9": () => ({ json: { ...BASE, id: "r9" } }),
    });
    renderApp(<App />, { route: "/runs/new?process=p1" });
    await user.type(await screen.findByRole("textbox", { name: "Wiadomość do agenta" }), "Pilne");
    await user.click(await screen.findByRole("button", { name: "Uruchom: Z czatu" }));
    await waitFor(() => expect(started).toEqual({ process_id: "p1", source: "chat", values: {}, input: "Pilne" }));
  });

  it("bez wskazanego procesu pokazuje listę do wyboru", async () => {
    const mk = (id: string, name: string) => ({ id, name, description: "", ready: true, pools: [], step_count: 1, issue_count: 0, version: 1, updated_at: "" });
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /processes": () => ({ json: { items: [mk("pa", "Proces A"), mk("pb", "Proces B")] } }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/runs/new" });
    await user.click(await screen.findByRole("button", { name: "Wybierz: Proces" }));
    expect(await screen.findByText("Proces A")).toBeInTheDocument();
    expect(screen.getByText("Proces B")).toBeInTheDocument();
  });
});
