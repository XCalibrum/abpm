// SPDX-License-Identifier: LicenseRef-ABPM
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler, saveForm } from "@/test/utils";
import type { PoolOut, ProcessDetail, ProcessSpec } from "../processApi";
import { dragScheduler, resetDrag } from "../pointerDnd";
import { installFlowPolyfills } from "./flow-polyfills";

beforeAll(() => {
  installFlowPolyfills();
  dragScheduler.request = (cb) => cb(); // rozpoznanie celu od razu, bez klatki animacji
});
afterEach(resetDrag);

/** Przeciągnięcie wskaźnikiem: wciśnięcie na źródle, ruch nad celem (≥ 4 px), puszczenie. */
function pointerDrag(source: Element, target: Element) {
  fireEvent.pointerDown(source, { button: 0, clientX: 10, clientY: 10, pointerId: 1 });
  fireEvent.pointerMove(target, { clientX: 60, clientY: 60, buttons: 1, pointerId: 1 });
  fireEvent.pointerMove(target, { clientX: 61, clientY: 61, buttons: 1, pointerId: 1 });
  fireEvent.pointerUp(target, { clientX: 61, clientY: 61, pointerId: 1 });
}

const SPEC: ProcessSpec = {
  name: "Wytwarzanie",
  description: "Od wymagań do kodu",
  pools: [
    { id: "p1", name: "", agent_id: "a1" },
    { id: "p2", name: "Wdrożenia", agent_id: "a2" },
  ],
  steps: [
    { id: "s1", pool: "p1", kind: "task", title: "Analiza", instructions: "Opisz wymagania", max_rounds: 3 },
    { id: "s2", pool: "p2", kind: "end", title: "Koniec", instructions: "", max_rounds: 3 },
  ],
  edges: [{ id: "e1", source: "s1", target: "s2", kind: "next", condition: "" }],
  start: "s1",
};
const POOLS: PoolOut[] = [
  { id: "p1", name: "Analityk", agent_id: "a1", agent_name: "Analityk", description: "Zbiera wymagania i opisuje je dla zespołu.", avatar: { color: "teal", variant: 0 }, missing: false },
  { id: "p2", name: "Wdrożenia", agent_id: "a2", agent_name: "Developer", description: "Pisze kod i poprawki według wymagań.", avatar: { color: "violet", variant: 0 }, missing: false },
];
const ISSUE = { code: "processes.no_instructions", message: "Napisz, co ma zrobić agent w kroku „Analiza”.", path: "steps.0.instructions", params: { step: "s1" } };
const PROCESS: ProcessDetail = {
  id: "w1",
  name: "Wytwarzanie",
  description: "Od wymagań do kodu",
  pools: POOLS,
  step_count: 1,
  ready: false,
  issue_count: 1,
  version: 3,
  published_version: 3,
  has_unpublished_changes: false,
  updated_at: "",
  spec: SPEC,
  issues: [ISSUE],
};
const AGENTS = [
  { id: "a1", name: "Analityk", role: "Analityk biznesowy", description: "Zbiera wymagania i opisuje je dla zespołu.", avatar: { color: "teal", variant: 0 } },
  { id: "a2", name: "Developer", role: "Senior", description: "Pisze kod i poprawki według wymagań.", avatar: { color: "blue", variant: 0 } },
  { id: "a3", name: "Tester", role: "QA", description: "Sprawdza jakość przed wdrożeniem.", avatar: { color: "teal", variant: 1 } },
];

const AGENT_A1 = {
  ...AGENTS[0],
  model: null,
  skill_count: 0,
  knowledge_count: 0,
  tool_count: 0,
  memory_mode: "remember",
  version: 1,
  updated_at: "",
  spec: {
    name: "Analityk",
    role: "Analityk biznesowy",
    description: "Zbiera wymagania i opisuje je dla zespołu.",
    goal: "Zbierz wymagania od klienta.",
    avatar: { color: "teal", variant: 0 },
    runtime: "claude-cli",
    model: null,
    skills: [],
    tools: [],
    mcp_servers: [],
    knowledge: [],
    rules: [{ kind: "focus", text: "Kryteria akceptacji" }],
    memory_mode: "remember",
    anonymize: false,
    output_template: "",
  },
  resolved_tools: [],
  resolved_mcp: [],
  resolved_skills: [{ id: "k1", name: "Analiza zgłoszenia", missing: false }],
  resolved_knowledge: [],
};

function api(extra: Record<string, Handler> = {}) {
  let current = PROCESS;
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /processes": () => ({ json: { items: [current, { ...current, id: "w2", name: "Gotowy", ready: true, issue_count: 0, description: "" }] } }),
    "GET /processes/w1": () => ({ json: current }),
    "PUT /processes/w1": (body) => {
      const spec = body as ProcessSpec;
      current = { ...current, spec, name: spec.name, version: current.version + 1, issues: [] };
      return { json: current };
    },
    "GET /agents": () => ({ json: { items: AGENTS } }),
    "GET /agents/a1": () => ({ json: AGENT_A1 }),
    ...extra,
  });
}

const lastPut = (calls: { method: string; body: unknown }[]) => calls.filter((c) => c.method === "PUT").at(-1)?.body as ProcessSpec;
const pairs = (spec: ProcessSpec) => spec.edges.map((e) => `${e.source}>${e.target}:${e.kind}`).sort();

/** Komunikaty stanu; wskaźnik zapisu też ma rolę `status` i potrafi zostać po wcześniejszym teście. */
const statusText = () => screen.getAllByRole("status").map((e) => e.textContent).join(" ");

describe("Procesy", () => {
  it("lista kafelków z gotowością; nowy proces to podwidok, po utworzeniu edytor", async () => {
    const calls = api({ "POST /processes": () => ({ status: 201, json: PROCESS }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes" });
    const tile = await screen.findByRole("link", { name: /Wytwarzanie.*Od wymagań do kodu/ });
    expect(within(tile).getByText("1 do uzupełnienia")).toBeInTheDocument();
    expect(within(screen.getByRole("link", { name: /^Gotowy/ })).getByText("gotowy")).toBeInTheDocument();

    await user.click(screen.getByRole("link", { name: "Nowy proces" }));
    await user.type(screen.getByLabelText(/Nazwa/), "Wytwarzanie");
    await user.click(screen.getByRole("button", { name: "Utwórz" }));
    expect(await screen.findByRole("group", { name: "Przebieg" })).toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ name: "Wytwarzanie", description: "" });
  });

  it("kafelek: ołówek prowadzi do edycji, a kosz usuwa dopiero po potwierdzeniu", async () => {
    let list = [PROCESS];
    const calls = api({
      "GET /processes": () => ({ json: { items: list } }),
      "DELETE /processes/w1": () => {
        list = [];
        return { status: 204 };
      },
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes" });
    expect(await screen.findByRole("link", { name: /Wytwarzanie.*Od wymagań do kodu/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Edytuj: Wytwarzanie" })).toHaveAttribute("href", "/processes/w1");
    await user.click(screen.getByRole("button", { name: "Usuń: Wytwarzanie" }));
    const confirm = await screen.findByRole("dialog", { name: "Usunąć proces?" });
    await user.click(within(confirm).getByRole("button", { name: "Usuń" }));
    await waitFor(() => expect(screen.getByText("Nie masz jeszcze procesów.")).toBeInTheDocument());
    expect(calls.find((c) => c.method === "DELETE")?.path).toBe("/processes/w1");
  });

  it("kanwa: poole z krokami, start, plakietka uwag; uwaga i klik w krok otwierają jego ustawienia", async () => {
    api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1" });
    expect(await screen.findByRole("group", { name: "Agent Analityk, kroków: 1" })).toHaveAttribute("title", "Zbiera wymagania i opisuje je dla zespołu.");
    expect(screen.getByRole("group", { name: "Agent Wdrożenia, kroków: 1" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Zadanie · Analiza · 1 do uzupełnienia" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start: Z rozmowy" })).toBeInTheDocument();

    const issues = screen.getByRole("region", { name: "Do uzupełnienia" });
    await user.click(within(issues).getByRole("button", { name: "1 do uzupełnienia" }));
    await user.click(within(issues).getByRole("button", { name: ISSUE.message }));
    expect(await screen.findByRole("heading", { name: "Analiza" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Ścieżka" })).toHaveTextContent("Wytwarzanie");
  });

  it("zwijanie poola: pasek z liczbą kroków, „Zwiń pozostałe”, stan zapamiętany w widoku, bez zapisu definicji", async () => {
    const calls = api();
    const user = userEvent.setup();
    const view = renderApp(<App />, { route: "/processes/w1" });
    await screen.findByRole("group", { name: "Agent Analityk, kroków: 1" });
    await user.click(screen.getByRole("button", { name: "Zwiń agenta Analityk" }));
    expect(screen.getByRole("group", { name: "Agent Analityk, kroków: 1 · zwinięty" })).toBeInTheDocument();
    // krok zostaje jako sama ikona z podpowiedzią (nazwa i rodzaj)
    expect(screen.getByRole("button", { name: /Zadanie · Analiza/ })).toHaveAttribute("title", expect.stringContaining("Analiza"));
    expect(screen.queryByRole("button", { name: "Wstaw krok między „Analiza” a „Koniec”" })).toBeNull();
    expect(JSON.parse(localStorage.getItem("abpm.process.folded.w1") ?? "[]")).toEqual(["p1"]);
    // po ponownym otwarciu procesu pool zostaje zwinięty
    view.unmount();
    renderApp(<App />, { route: "/processes/w1" });
    await user.click(await screen.findByRole("button", { name: "Rozwiń agenta Analityk" }));
    expect(await screen.findByRole("button", { name: /Zadanie · Analiza/ })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Zwiń pozostałych agentów, zostaw Analityk" }));
    expect(screen.getByRole("group", { name: "Agent Wdrożenia, kroków: 1 · zwinięty" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Zadanie · Analiza/ })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Rozwiń wszystkich agentów" }));
    expect(await screen.findByRole("group", { name: "Agent Wdrożenia, kroków: 1" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Rozwiń wszystkich agentów" })).toBeNull();
    expect(calls.filter((c) => c.method === "PUT")).toEqual([]);
  });

  it("„+” na przejściu: menu rodzajów wg poola wstawia krok pomiędzy", async () => {
    const calls = api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1" });
    await user.click(await screen.findByRole("button", { name: "Wstaw krok między „Analiza” a „Koniec”" }));
    const menu = screen.getByRole("menu", { name: "Wstaw krok" });
    expect(within(menu).queryByRole("menuitem", { name: /Koniec/ })).not.toBeInTheDocument();
    expect(within(menu).queryByRole("menuitem", { name: /Przegląd/ })).not.toBeInTheDocument();
    await user.click(within(menu).getByRole("menuitem", { name: "Zadanie u agenta Analityk" }));
    await waitFor(() => expect(lastPut(calls)).toBeDefined());
    const spec = lastPut(calls);
    expect(spec.steps.at(-1)).toMatchObject({ id: "s3", pool: "p1", kind: "task", title: "Zadanie" });
    expect(pairs(spec)).toEqual(["s1>s3:next", "s3>s2:next"]);
    expect(await screen.findByRole("button", { name: /^Zadanie · Zadanie/ })).toBeInTheDocument();
  });

  it("paleta: przeciągnięcie rodzaju na „+” pokazuje ducha z opisem miejsca i wstawia krok", async () => {
    const calls = api();
    renderApp(<App />, { route: "/processes/w1" });
    const palette = await screen.findByRole("complementary", { name: "Rodzaje kroków" });
    expect(within(palette).queryByRole("button", { name: /Pytanie|Akceptacja/ })).not.toBeInTheDocument();
    const tile = within(palette).getByRole("button", { name: "Dodaj krok: Zadanie" });
    const point = screen.getByRole("button", { name: "Wstaw krok między „Analiza” a „Koniec”" });
    fireEvent.pointerDown(tile, { button: 0, clientX: 10, clientY: 10, pointerId: 1 });
    fireEvent.pointerMove(point, { clientX: 60, clientY: 60, buttons: 1, pointerId: 1 });
    expect(await screen.findByTestId("drag-ghost")).toHaveTextContent("Między „Analiza” a „Koniec” · Wdrożenia");
    expect(point).toHaveAttribute("data-drop-state", "hot");
    fireEvent.pointerUp(point, { clientX: 60, clientY: 60, pointerId: 1 });
    await waitFor(() => expect(lastPut(calls)?.steps.at(-1)).toMatchObject({ kind: "task", pool: "p2" }));
    expect(pairs(lastPut(calls))).toEqual(["s1>s3:next", "s3>s2:next"]);
    expect(screen.queryByTestId("drag-ghost")).not.toBeInTheDocument();
  });

  it("krok przeciągnięty na „+” przenosi się (klik bez ruchu nadal otwiera ustawienia); Escape anuluje", async () => {
    const spec: ProcessSpec = {
      ...SPEC,
      steps: [...SPEC.steps, { id: "s3", pool: "p1", kind: "task", title: "Projekt", instructions: "x", max_rounds: 3 }],
      edges: [
        { id: "e1", source: "s1", target: "s3", kind: "next", condition: "" },
        { id: "e2", source: "s3", target: "s2", kind: "next", condition: "" },
      ],
    };
    const calls = api({ "GET /processes/w1": () => ({ json: { ...PROCESS, spec } }) });
    renderApp(<App />, { route: "/processes/w1" });
    const card = await screen.findByRole("button", { name: /^Zadanie · Projekt/ });
    // Escape w trakcie — nic się nie zapisuje
    fireEvent.pointerDown(card, { button: 0, clientX: 10, clientY: 10, pointerId: 1 });
    fireEvent.pointerMove(screen.getByRole("button", { name: "Wstaw krok przed „Analiza”" }), { clientX: 60, clientY: 60, buttons: 1, pointerId: 1 });
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByTestId("drag-ghost")).not.toBeInTheDocument();
    // miejsca obok samego siebie nie są pokazywane (bez martwych kropek)
    fireEvent.pointerDown(card, { button: 0, clientX: 10, clientY: 10, pointerId: 1 });
    const own = screen.getByRole("button", { name: "Wstaw krok między „Analiza” a „Projekt”" });
    fireEvent.pointerMove(own, { clientX: 60, clientY: 60, buttons: 1, pointerId: 1 });
    expect(screen.queryByRole("button", { name: "Wstaw krok między „Analiza” a „Projekt”" })).not.toBeInTheDocument();
    fireEvent.pointerUp(own, { clientX: 60, clientY: 60, pointerId: 1 });
    expect(calls.filter((c) => c.method === "PUT")).toHaveLength(0);

    pointerDrag(card, screen.getByRole("button", { name: "Wstaw krok przed „Analiza”" }));
    await waitFor(() => expect(lastPut(calls)).toBeDefined());
    const moved = lastPut(calls);
    expect(moved.start).toBe("s3");
    expect(pairs(moved)).toEqual(["s1>s2:next", "s3>s1:next"]);
    expect(moved.steps.find((s) => s.id === "s3")).toMatchObject({ title: "Projekt", instructions: "x" });
  });

  it("nowy pool z agentem — podwidok, zapis całej definicji", async () => {
    // serwer pomija agentów, którzy mają już tor w tym procesie
    const calls = api({ "GET /agents": (_body, _init, url) => ({ json: { items: AGENTS.filter((a) => !(url.searchParams.get("exclude") ?? "").split(",").includes(a.id)) } }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1" });
    await user.click(await screen.findByRole("link", { name: "Nowy agent" }));
    expect(screen.getByText("Wybrany agent")).toBeInTheDocument();
    expect(screen.queryByLabelText("Nazwa agenta")).not.toBeInTheDocument();
    await saveForm(user);
    expect(await screen.findByText("Wybierz agenta.")).toBeInTheDocument();
    const tester = await screen.findByRole("radio", { name: /Tester/ });
    expect(screen.queryByRole("radio", { name: /Developer/ })).not.toBeInTheDocument();
    expect(tester).toHaveAttribute("title", "Sprawdza jakość przed wdrożeniem.");
    await user.click(tester);
    // po utworzeniu toru formularz sam wraca na proces
    await saveForm(user);
    await screen.findByRole("group", { name: "Przebieg" });
    expect(lastPut(calls).pools.at(-1)).toEqual({ id: "p3", agent_id: "a3", name: "", error: false });
  });

  it("nagłówek toru: kosz usuwa agenta z procesu po potwierdzeniu", async () => {
    const calls = api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1" });
    await user.click(await screen.findByRole("button", { name: "Usuń agenta Analityk z procesu" }));
    const dialog = await screen.findByRole("alertdialog").catch(() => screen.findByRole("dialog"));
    expect(calls.some((c) => c.method === "PUT")).toBe(false);
    await user.click(within(dialog).getByRole("button", { name: "Usuń" }));
    await waitFor(() => expect(lastPut(calls).pools.some((p) => p.agent_id === "a1")).toBe(false));
  });

  it("nagłówek toru: nazwa agenta otwiera jego szczegóły", async () => {
    api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1" });
    await user.click(await screen.findByRole("button", { name: "Agent Analityk: szczegóły" }));
    expect(await screen.findByRole("region", { name: "Podstawowe informacje" })).toBeInTheDocument();
  });

  it("ustawienia kroku: tylko treść; bramka z warunkami słownymi gałęzi z kanwy", async () => {
    const gate = { id: "g", pool: "p2", kind: "gate" as const, title: "Wdrożyć?", instructions: "", max_rounds: 3 };
    const edges = [...SPEC.edges, { id: "g1", source: "g", target: "s2", kind: "next" as const, condition: "" }, { id: "g2", source: "g", target: "s1", kind: "next" as const, condition: "" }];
    const calls = api({ "GET /processes/w1": () => ({ json: { ...PROCESS, spec: { ...SPEC, steps: [...SPEC.steps, gate], edges } } }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/steps/g" });
    await user.type(await screen.findByLabelText("Co rozstrzyga bramka"), "Czy właściciel zgodził się?");
    for (const gone of ["Pool", "Rodzaj kroku", "Proces zaczyna się tutaj"]) expect(screen.queryByLabelText(gone)).not.toBeInTheDocument();
    expect(screen.getAllByRole("radiogroup")).toHaveLength(2); // „Którędy iść dalej” i „Jak wybierać drogę”
    await user.type(screen.getByLabelText("Warunek 1"), "zgoda");
    await saveForm(user);
    await user.click(screen.getByRole("link", { name: "Wytwarzanie" }));
    await screen.findByRole("group", { name: "Przebieg" });
    const spec = lastPut(calls);
    expect(spec.steps.find((s) => s.id === "g")?.instructions).toBe("Czy właściciel zgodził się?");
    expect(spec.edges.filter((e) => e.source === "g").map((e) => [e.target, e.condition])).toEqual([
      ["s2", "zgoda"],
      ["s1", ""],
    ]);
  });

  it("koniec pętli tylko ją zamyka, bez liczenia zgodnych przejść", async () => {
    const loop = { id: "l", pool: "p1", kind: "loop" as const, title: "Dla każdego", instructions: "", max_rounds: 3 };
    const loopEnd = { id: "le", pool: "p1", kind: "loop_end" as const, title: "Następny", instructions: "", max_rounds: 3, loop_of: "l" };
    const spec = { ...SPEC, steps: [...SPEC.steps, loop, loopEnd] };
    const calls = api({ "GET /processes/w1": () => ({ json: { ...PROCESS, spec } }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/steps/le" });
    expect(await screen.findByText("Kroki między pętlą „Dla każdego” a tym krokiem powtarzają się. Po ostatnim przejściu proces idzie dalej.")).toBeInTheDocument();
    expect(screen.queryByText("Licz zgodne przejścia")).not.toBeInTheDocument();
    await user.type(screen.getByLabelText("Nazwa kroku"), "!");
    await saveForm(user);
    await user.click(screen.getByRole("link", { name: "Wytwarzanie" }));
    await screen.findByRole("group", { name: "Przebieg" });
    expect(lastPut(calls).steps.find((step) => step.id === "le")).not.toHaveProperty("loop_check");
  });

  it("bramka z warunkami z danych: porównanie i wartość zamiast słów, jeden rodzaj warunków w zapisie", async () => {
    const gate = { id: "g", pool: "p2", kind: "gate" as const, title: "Wynik", instructions: "", max_rounds: 3 };
    const when = { source: "data:s1.decyzja", op: "eq" as const, value: "odmowa" };
    const edges = [...SPEC.edges, { id: "g1", source: "g", target: "s2", kind: "next" as const, condition: "", when }, { id: "g2", source: "g", target: "s1", kind: "next" as const, condition: "" }];
    const calls = api({ "GET /processes/w1": () => ({ json: { ...PROCESS, spec: { ...SPEC, steps: [...SPEC.steps, gate], edges } } }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/steps/g" });
    const value = await screen.findByLabelText("Oczekiwana wartość 1");
    expect(screen.queryByLabelText("Co rozstrzyga bramka")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Oczekiwana wartość 2")).not.toBeInTheDocument(); // druga gałąź bez wartości = pozostałe przypadki
    await user.clear(value);
    await user.type(value, " akceptuj ");
    await user.click(screen.getByRole("radio", { name: "≠" }));
    await saveForm(user);
    await user.click(screen.getByRole("link", { name: "Wytwarzanie" }));
    await screen.findByRole("group", { name: "Przebieg" });
    expect(lastPut(calls).edges.filter((e) => e.source === "g").map((e) => [e.target, e.condition, e.when])).toEqual([
      ["s2", "", { source: "data:s1.decyzja", op: "ne", value: "akceptuj" }],
      ["s1", "", null],
    ]);
  });

  it("bramka wszystkimi naraz: każda gałąź ma w swojej sekcji osobno wybrane, kiedy rusza", async () => {
    const gate = { id: "g", pool: "p2", kind: "gate" as const, title: "Sprawdzenia", instructions: "", max_rounds: 3 };
    const edges = [...SPEC.edges, { id: "g1", source: "g", target: "s2", kind: "next" as const, condition: "" }, { id: "g2", source: "g", target: "s1", kind: "next" as const, condition: "" }];
    const calls = api({ "GET /processes/w1": () => ({ json: { ...PROCESS, spec: { ...SPEC, steps: [...SPEC.steps, gate], edges } } }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/steps/g" });
    await user.click(await screen.findByRole("radio", { name: "Wszystkimi naraz" }));
    const first = within(screen.getByRole("group", { name: "Gałąź 1" }));
    expect(first.queryByLabelText("Warunek 1")).not.toBeInTheDocument();
    await user.click(first.getByRole("radio", { name: "Rozstrzyga AI" }));
    await user.type(first.getByLabelText(/^Warunek 1/), "klient nowy");
    expect(within(screen.getByRole("group", { name: "Gałąź 2" })).getByRole("radio", { name: "Zawsze" })).toBeChecked();
    await saveForm(user);
    await user.click(screen.getByRole("link", { name: "Wytwarzanie" }));
    await screen.findByRole("group", { name: "Przebieg" });
    const saved = lastPut(calls);
    expect(saved.steps.find((s) => s.id === "g")?.kind).toBe("fork");
    expect(saved.edges.filter((e) => e.source === "g").map((e) => [e.condition, e.when ?? null])).toEqual([
      ["klient nowy", null],
      ["", null],
    ]);
  });

  it("właściwości procesu: ikona ołówka otwiera podwidok z nazwą i opisem", async () => {
    const calls = api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1" });
    await user.click(await screen.findByRole("link", { name: "Właściwości procesu" }));
    for (const title of ["Podstawowe informacje", "Konfiguracja"]) expect(await screen.findByRole("region", { name: title })).toBeInTheDocument();
    const name = await screen.findByLabelText(/Nazwa/, { selector: "input" });
    await user.clear(name);
    await user.type(name, "Wytwarzanie v2");
    await saveForm(user);
    await user.click(screen.getByRole("link", { name: "Wytwarzanie v2" }));
    await screen.findByRole("group", { name: "Przebieg" });
    expect(lastPut(calls).name).toBe("Wytwarzanie v2");
  });

  it("właściwości procesu: obsługa błędów domyślna z nazwą, inny proces albo brak", async () => {
    const list = [PROCESS, { ...PROCESS, id: "w2", name: "Gotowy" }];
    const calls = api({
      "GET /settings": () => ({ json: { items: [{ key: "processes.default_error_process_id", value: "w2" }] } }),
      "GET /processes": (_body, _init, url) => ({ json: { items: list.filter((p) => (url.searchParams.get("ids") ?? p.id) === p.id && url.searchParams.get("exclude") !== p.id) } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/properties" });
    expect(await screen.findByRole("radio", { name: "Domyślna systemowa (Gotowy)" })).toBeChecked();
    await user.click(screen.getByRole("radio", { name: "Inny proces" }));
    await user.click(await screen.findByRole("radio", { name: "Gotowy" }));
    expect(screen.queryByRole("radio", { name: "Wytwarzanie" })).not.toBeInTheDocument();
    await saveForm(user);
    await user.click(screen.getByRole("link", { name: "Wytwarzanie" }));
    await screen.findByRole("group", { name: "Przebieg" });
    expect(lastPut(calls)).toMatchObject({ error_handling: "process", error_process_id: "w2" });
  });

  it("zadanie: człowiek może być dopytany albo akceptować wynik — znaczki na karcie", async () => {
    const calls = api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/steps/s1" });
    await user.click(await screen.findByRole("switch", { name: "Agent może dopytać człowieka" }));
    await user.click(screen.getByRole("switch", { name: "Człowiek akceptuje wynik" }));
    await saveForm(user);
    await user.click(screen.getByRole("link", { name: "Wytwarzanie" }));
    await screen.findByRole("group", { name: "Przebieg" });
    expect(lastPut(calls).steps.find((s) => s.id === "s1")).toMatchObject({ ask_human: true, approval: true });
    expect(screen.getByRole("button", { name: /^Zadanie · Analiza · może dopytać człowieka, wynik akceptuje człowiek/ })).toBeInTheDocument();
  });

  it("zadanie: zamiast polecenia — dodatkowy focus; obok podsumowanie agenta, pełny podgląd w oknie", async () => {
    api();
    renderApp(<App />, { route: "/processes/w1/steps/s1" });
    expect(await screen.findByRole("textbox", { name: "Na czym się skupić" })).toBeInTheDocument();
    expect(screen.queryByText("Co ma zrobić agent")).not.toBeInTheDocument();
    const summary = await screen.findByRole("complementary", { name: "Agent Analityk" });
    expect(within(summary).getByText("Zbiera wymagania i opisuje je dla zespołu.")).toBeInTheDocument();
    expect(within(summary).getByText("Kryteria akceptacji")).toBeInTheDocument();
    expect(within(summary).getByText("Analiza zgłoszenia")).toBeInTheDocument();
    expect(within(summary).getByText("Zbierz wymagania od klienta.")).toBeInTheDocument();
    // pełny podgląd w oknie — bez wychodzenia z procesu; edycja agenta z okna
    await userEvent.setup().click(within(summary).getByRole("button", { name: "Otwórz agenta" }));
    const dialog = await screen.findByRole("dialog", { name: "Analityk" });
    for (const name of ["Główne zadanie", "Zasady", "Forma wyniku"]) expect(within(dialog).getByRole("region", { name })).toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "Edytuj agenta" })).toHaveAttribute("href", "/agents/a1");
    expect(within(dialog).queryByRole("textbox", { name: "Co agent robi" })).not.toBeInTheDocument();
  });

  it("oczekiwanie trafia do poola systemowego (bez ustawień) i może ponowić wcześniejszy krok", async () => {
    const calls = api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1" });
    await user.click(await screen.findByRole("button", { name: "Wstaw krok między „Analiza” a „Koniec”" }));
    await user.click(within(screen.getByRole("menu", { name: "Wstaw krok" })).getByRole("menuitem", { name: "Oczekiwanie u agenta System" }));
    await waitFor(() => expect(lastPut(calls)?.pools.at(-1)).toEqual({ id: "system", name: "", agent_id: null, system: true }));
    const wait = lastPut(calls).steps.at(-1)!;
    expect(wait).toMatchObject({ kind: "wait", pool: "system", wait_minutes: 5 });
    const pool = await screen.findByRole("group", { name: /^Agent System/ });
    expect(within(pool).queryByRole("button", { name: /ustawienia/ })).not.toBeInTheDocument();

    // ponowienie = strzałka z kotwicy oczekiwania do wcześniejszego kroku (bez wskazywania w ustawieniach)
    await user.click(screen.getByRole("button", { name: "Połącz „Oczekiwanie” z następnym krokiem (przeciągnij strzałkę)" }));
    await user.click(screen.getByRole("button", { name: /^Zadanie · Analiza/ }));
    await waitFor(() => expect(pairs(lastPut(calls))).toContain(`${wait.id}>s1:rework`));
    expect(await screen.findByText("ponów")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^Oczekiwanie · Oczekiwanie/ }));
    await user.click(await screen.findByRole("button", { name: "1 godz." }));
    expect(screen.getByLabelText("Ile razy najwyżej ponowić")).toBeInTheDocument();
    await saveForm(user);
    await user.click(screen.getByRole("link", { name: "Wytwarzanie" }));
    await screen.findByRole("group", { name: "Przebieg" });
    expect(lastPut(calls).steps.find((s) => s.id === wait.id)).toMatchObject({ wait_minutes: 60 });

    // usunięcie ostatniego oczekiwania usuwa pool systemowy
    await user.click(screen.getByRole("button", { name: "Usuń krok „Oczekiwanie”" }));
    await waitFor(() => expect(lastPut(calls).pools.map((p) => p.id)).toEqual(["p1", "p2"]));
  });

  it("strzałki: przeciągnięcie z kotwicy łączy kroki, klik w strzałkę pozwala ją usunąć; akceptacja ma kotwicę „gdy odrzucone”", async () => {
    const spec: ProcessSpec = {
      ...SPEC,
      steps: [...SPEC.steps, { id: "s3", pool: "p1", kind: "task", title: "Projekt", instructions: "", max_rounds: 3, approval: true }],
    };
    const calls = api({ "GET /processes/w1": () => ({ json: { ...PROCESS, spec } }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1" });
    // przeciągnięcie wskaźnikiem: z kotwicy „Analiza” na „Projekt”
    const anchor = await screen.findByRole("button", { name: "Połącz „Analiza” z następnym krokiem (przeciągnij strzałkę)" });
    const target = screen.getByRole("button", { name: /^Zadanie · Projekt/ });
    vi.spyOn(document, "elementFromPoint").mockReturnValue(target);
    fireEvent.pointerDown(anchor, { clientX: 10, clientY: 10, pointerId: 1 });
    fireEvent.pointerMove(window, { clientX: 80, clientY: 80, pointerId: 1 });
    fireEvent.pointerUp(window, { clientX: 80, clientY: 80, pointerId: 1 });
    await waitFor(() => expect(pairs(lastPut(calls))).toEqual(["s1>s3:next"]));
    // zadanie z akceptacją: kotwica „gdy odrzucone” — tu z powrotem do „Analiza”
    await user.click(screen.getByRole("button", { name: "„Projekt”: dokąd, gdy człowiek odrzuci wynik (przeciągnij strzałkę)" }));
    await user.click(screen.getByRole("button", { name: /^Zadanie · Analiza/ }));
    await waitFor(() => expect(pairs(lastPut(calls))).toEqual(["s1>s3:next", "s3>s1:rework"]));
    expect(await screen.findByText("gdy odrzucone")).toBeInTheDocument();
    // klik w strzałkę i kosz
    const edgeId = lastPut(calls).edges.find((e) => e.kind === "rework")!.id;
    fireEvent.click(document.querySelector(`[data-wire="${edgeId}"]`)!);
    await user.click(await screen.findByRole("button", { name: "Usuń strzałkę „Projekt” → „Analiza”" }));
    await waitFor(() => expect(pairs(lastPut(calls))).toEqual(["s1>s3:next"]));
  });

  it("każdy krok poza końcem ma kotwicę „gdy błąd”: przeciągnięcie tworzy czerwony przewód", async () => {
    const spec: ProcessSpec = {
      ...SPEC,
      steps: [...SPEC.steps, { id: "s3", pool: "p1", kind: "task", title: "Projekt", instructions: "", max_rounds: 3 }],
    };
    const calls = api({ "GET /processes/w1": () => ({ json: { ...PROCESS, spec } }) });
    renderApp(<App />, { route: "/processes/w1" });
    const anchor = await screen.findByRole("button", { name: "„Analiza”: dokąd, gdy ten krok zakończy się błędem (przeciągnij strzałkę)" });
    const target = screen.getByRole("button", { name: /^Zadanie · Projekt/ });
    vi.spyOn(document, "elementFromPoint").mockReturnValue(target);
    fireEvent.pointerDown(anchor, { clientX: 10, clientY: 10, pointerId: 1 });
    fireEvent.pointerMove(window, { clientX: 80, clientY: 80, pointerId: 1 });
    fireEvent.pointerUp(window, { clientX: 80, clientY: 80, pointerId: 1 });
    await waitFor(() => expect(pairs(lastPut(calls))).toContain("s1>s3:error"));
    expect(await screen.findByText("gdy błąd")).toBeInTheDocument();
  });

  it("pool można oznaczyć jako ścieżkę błędu", async () => {
    const calls = api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/pools/p2" });
    await user.click(await screen.findByRole("switch", { name: "Ścieżka błędu" }));
    await saveForm(user);
    await user.click(screen.getByRole("link", { name: "Wytwarzanie" }));
    await screen.findByRole("group", { name: "Przebieg" });
    expect(lastPut(calls).pools.find((p) => p.id === "p2")).toMatchObject({ error: true });
    expect(screen.getByRole("group", { name: /^Agent Wdrożenia, kroków: 1 · Ścieżka błędu/ })).toBeInTheDocument();
  });

  it("krok usuwa się prosto z kanwy, a „Cofnij” go przywraca", async () => {
    const calls = api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1" });
    await user.click(await screen.findByRole("button", { name: "Usuń krok „Analiza”" }));
    await waitFor(() => expect(lastPut(calls).steps.map((s) => s.id)).toEqual(["s2"]));
    expect(screen.queryByRole("heading", { name: "Analiza" })).not.toBeInTheDocument(); // bez wchodzenia w krok
    await user.click(screen.getByRole("button", { name: "Cofnij" }));
    await waitFor(() => expect(lastPut(calls)).toEqual(SPEC));
    expect(await screen.findByRole("button", { name: /^Zadanie · Analiza/ })).toBeInTheDocument();
  });

  it("start z obiektu: wybór obiektu pokazuje jego formularz i dodaje parametr z rekordem", async () => {
    const calls = api({
      "GET /objects": () => ({ json: { items: [{ id: "o1", name: "Klient" }] } }),
      "GET /objects/o1": () => ({ json: { name: "Klient", fields: [{ key: "nazwa", label: "Nazwa firmy", type: "text", required: true }] } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/start" });
    await user.click(await screen.findByRole("radio", { name: "Z obiektu" }));
    await user.click(await screen.findByRole("button", { name: "Wybierz: Obiekt" }));
    await user.click(await screen.findByRole("radio", { name: "Klient" }));
    expect(await screen.findByLabelText(/Nazwa firmy/)).toBeInTheDocument();
    await saveForm(user);
    await waitFor(() => expect(lastPut(calls).trigger).toMatchObject({ kind: "object", object_id: "o1" }));
    expect(lastPut(calls).inputs?.sections[0]?.fields[0]).toMatchObject({ type: "record", object_id: "o1", label: "Klient" });
  });

  it("zakładka „Wartości”: stałe wartości parametrów, bez wymagania, zapisane w starcie procesu", async () => {
    const calls = api({
      "GET /processes/w1": () => ({ json: { ...PROCESS, spec: { ...SPEC, inputs: { sections: [{ title: "", fields: [{ key: "klient", label: "Klient", type: "text", required: true, help: "", options: [] }] }] } } } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/start" });
    await user.click(await screen.findByRole("tab", { name: "Wartości" }));
    const field = screen.getByRole("textbox", { name: "Klient" });
    expect(field).not.toBeRequired();
    await user.type(field, "ACME");
    await saveForm(user);
    await waitFor(() => expect(lastPut(calls).trigger).toMatchObject({ kind: "manual", params: { klient: "ACME" } }));
    expect(lastPut(calls).inputs?.sections[0]?.fields[0]).toMatchObject({ required: true });
  });

  it("start z formularza: podpowiedź z odnośnikiem do usługi i zapis rodzaju", async () => {
    const calls = api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/start" });
    await user.click(await screen.findByRole("radio", { name: "Z formularza" }));
    expect(screen.getByRole("link", { name: /Nowa usługa wyzwalająca/ })).toHaveAttribute("href", "/config/triggers/new?kind=form");
    await saveForm(user);
    await waitFor(() => expect(lastPut(calls).trigger).toMatchObject({ kind: "form" }));
  });

  it("bloczek startowy: klik otwiera ustawienia startu, bez osobnego harmonogramu (to zwykłe zdarzenie)", async () => {
    const calls = api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1" });
    await user.click(await screen.findByRole("button", { name: "Start: Z rozmowy" }));
    expect(screen.queryByRole("radio", { name: "Harmonogram" })).not.toBeInTheDocument();
    await user.click(await screen.findByRole("radio", { name: "Zdarzenie" }));
    await user.type(screen.getByLabelText(/Nazwa zdarzenia|Zdarzenie/, { selector: "input" }), "nowe");
    await saveForm(user);
    await user.click(screen.getByRole("link", { name: "Wytwarzanie" }));
    await screen.findByRole("group", { name: "Przebieg" });
    expect(lastPut(calls).trigger).toMatchObject({ kind: "event", event: "nowe" });
    expect(lastPut(calls).start).toBe("s1");
  });

  it("wygaszanie ścieżki: oko na gałęzi bramki, przygaszenie do scalenia, suwak, odsłonięcie, stan po ponownym otwarciu", async () => {
    const spec: ProcessSpec = {
      ...SPEC,
      steps: [
        SPEC.steps[0]!,
        { id: "g", pool: "p1", kind: "gate", title: "Decyzja", instructions: "", max_rounds: 3 },
        { id: "s3", pool: "p1", kind: "task", title: "Poprawka", instructions: "", max_rounds: 3 },
        SPEC.steps[1]!,
      ],
      edges: [
        { id: "e1", source: "s1", target: "g", kind: "next", condition: "" },
        { id: "b1", source: "g", target: "s2", kind: "next", condition: "dobrze" },
        { id: "b2", source: "g", target: "s3", kind: "next", condition: "źle" },
        { id: "e3", source: "s3", target: "s2", kind: "next", condition: "" },
      ],
    };
    const calls = api({ "GET /processes/w1": () => ({ json: { ...PROCESS, spec } }) });
    const user = userEvent.setup();
    const view = renderApp(<App />, { route: "/processes/w1" });
    const cardOf = (name: RegExp) => screen.getByRole("button", { name }).parentElement as HTMLElement;
    // gałąź bramki ma oko bez wcześniejszego klikania w przewód
    await user.click(await screen.findByRole("button", { name: "Przygaś ścieżkę: „Decyzja” → „Poprawka”" }));
    expect(statusText()).toContain("Przygaszono ścieżkę od „Decyzja” → „Poprawka”.");
    expect(cardOf(/^Zadanie · Poprawka/)).toHaveStyle({ opacity: "0.25" });
    // scalenie: koniec ma jeszcze widoczne wejście, zostaje w pełnym kontraście, bramka też
    expect(cardOf(/^Koniec · Koniec/)).not.toHaveAttribute("data-dim");
    expect(cardOf(/^Bramka · Decyzja/)).not.toHaveAttribute("data-dim");
    expect(document.querySelector('path[d][data-dim]')).not.toBeNull();
    // suwak zmienia przezroczystość
    fireEvent.change(screen.getByRole("slider", { name: "Przygaszenie ścieżek" }), { target: { value: "0.5" } });
    expect(cardOf(/^Zadanie · Poprawka/)).toHaveStyle({ opacity: "0.5" });
    // wygaszony pośrednio przewód: klik i „Pokaż” odsłania całą ścieżkę
    fireEvent.click(document.querySelector('[data-wire="e3"]')!);
    await user.click(await screen.findByRole("button", { name: "Pokaż ścieżkę: „Poprawka” → „Koniec”" }));
    expect(cardOf(/^Zadanie · Poprawka/)).not.toHaveAttribute("data-dim");
    expect(screen.queryByRole("slider")).not.toBeInTheDocument();
    // wybrany przewód: oko obok kosza; stan wraca po ponownym otwarciu
    fireEvent.click(document.querySelector('[data-wire="e1"]')!);
    await user.click(await screen.findByRole("button", { name: "Przygaś ścieżkę: „Analiza” → „Decyzja”" }));
    expect(screen.getByRole("button", { name: "Usuń strzałkę „Analiza” → „Decyzja”" })).toBeInTheDocument();
    expect(cardOf(/^Koniec · Koniec/)).toHaveAttribute("data-dim");
    view.unmount();
    renderApp(<App />, { route: "/processes/w1" });
    await screen.findByRole("button", { name: "Pokaż ścieżkę: „Decyzja” → „Poprawka”" });
    expect(cardOf(/^Bramka · Decyzja/)).toHaveStyle({ opacity: "0.5" });
    await user.click(screen.getByRole("button", { name: "Pokaż wszystko" }));
    expect(cardOf(/^Bramka · Decyzja/)).not.toHaveAttribute("data-dim");
    // stan widokowy: żadnego zapisu definicji
    expect(calls.filter((c) => c.method === "PUT")).toHaveLength(0);
    window.localStorage.clear();
  });

  it("oko w palecie: tylko kroki jednego rodzaju, reszta przygaszona, bez zapisu definicji", async () => {
    const calls = api({});
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1" });
    const cardOf = (name: RegExp) => screen.getByRole("button", { name }).parentElement as HTMLElement;
    await user.click(await screen.findByRole("button", { name: "Pokaż tylko kroki: Zadanie" }));
    expect(statusText()).toContain("Widać tylko kroki: Zadanie.");
    expect(cardOf(/^Koniec · Koniec/)).toHaveAttribute("data-dim");
    expect(cardOf(/^Zadanie · Analiza/)).not.toHaveAttribute("data-dim");
    // rodzaj bez kroków w procesie nie ma oka
    expect(screen.queryByRole("button", { name: "Pokaż tylko kroki: Bramka" })).not.toBeInTheDocument();
    // kolejny rodzaj się dokłada: widać oba
    await user.click(screen.getByRole("button", { name: "Pokaż też kroki: Koniec" }));
    expect(statusText()).toContain("Widać tylko kroki: Zadanie, Koniec.");
    expect(cardOf(/^Koniec · Koniec/)).not.toHaveAttribute("data-dim");
    expect(cardOf(/^Zadanie · Analiza/)).not.toHaveAttribute("data-dim");
    // zdjęcie jednego zostawia drugi
    await user.click(screen.getByRole("button", { name: "Przygaś kroki: Zadanie" }));
    expect(cardOf(/^Zadanie · Analiza/)).toHaveAttribute("data-dim");
    expect(cardOf(/^Koniec · Koniec/)).not.toHaveAttribute("data-dim");
    await user.click(screen.getByRole("button", { name: "Pokaż wszystkie kroki" }));
    expect(cardOf(/^Zadanie · Analiza/)).not.toHaveAttribute("data-dim");
    // „Pokaż wszystko” przy powiększeniu też zdejmuje oko
    await user.click(screen.getByRole("button", { name: "Pokaż tylko kroki: Koniec" }));
    expect(cardOf(/^Zadanie · Analiza/)).toHaveAttribute("data-dim");
    await user.click(screen.getByRole("button", { name: "Pokaż wszystko" }));
    expect(cardOf(/^Zadanie · Analiza/)).not.toHaveAttribute("data-dim");
    expect(calls.filter((c) => c.method === "PUT")).toHaveLength(0);
  });
});

describe("Uruchom proces", () => {
  it("proces pomocniczy na górze, polecenie dla AI i w widoku zaawansowanym źródło albo opis przy parametrze", async () => {
    localStorage.setItem("abpm.advanced", "1");
    const spec: ProcessSpec = {
      ...SPEC,
      pools: [...SPEC.pools, { id: "system", name: "", agent_id: null, system: true } as ProcessSpec["pools"][number]],
      steps: [...SPEC.steps, { id: "sub", pool: "system", kind: "subprocess", title: "Podproces", instructions: "", max_rounds: 3, process_id: null }],
    };
    const helper = { ...PROCESS, id: "h1", name: "Pomocniczy", trigger_kind: "process" as const, spec: { ...SPEC, name: "Pomocniczy", trigger: { kind: "process" as const, event: "", schedule: "" }, inputs: { sections: [{ title: "", columns: 1, fields: [{ key: "klient", label: "Klient", type: "text", required: true, help: "Nazwa firmy", options: [] }, { key: "kwota", label: "Kwota", type: "number", required: false, help: "", options: [] }] }] } } } as unknown as ProcessDetail;
    const calls = api({
      // serwer: bez edytowanego procesu, pomocnicze na początku
      "GET /processes": (_body, _init, url) => ({ json: { items: url.searchParams.get("first_trigger") === "process" ? [helper, { ...PROCESS, id: "z1", name: "Zwykły" }] : [] } }),
      "GET /processes/w1": () => ({ json: { ...PROCESS, spec } }),
      "GET /processes/h1": () => ({ json: helper }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/steps/sub" });
    const first = await screen.findAllByRole("radio");
    expect(first[0]).toHaveAccessibleName(/Pomocniczy/);
    await user.click(screen.getByRole("radio", { name: /Pomocniczy/ }));
    await user.type(await screen.findByLabelText("Polecenie dla AI: jakie dane przekazać"), "Przekaż klienta");
    expect(screen.getByText("Nazwa firmy")).toBeInTheDocument();
    await user.click(within(screen.getByRole("radiogroup", { name: "Skąd wartość: Kwota" })).getByRole("radio", { name: "Opis dla AI" }));
    await user.type(screen.getByLabelText("Co AI ma tu wpisać: Kwota"), "suma zamówienia");
    await saveForm(user);
    await waitFor(() => {
      const sub = lastPut(calls)?.steps.find((s) => s.id === "sub");
      expect(sub).toMatchObject({ process_id: "h1", param_prompt: "Przekaż klienta", param_map: { kwota: "ask:suma zamówienia" } });
    });
    localStorage.removeItem("abpm.advanced");
  });

  it("kafelek podprocesu pokazuje awatar i nazwę agenta, który zaczyna pracę w podprocesie", async () => {
    const spec: ProcessSpec = {
      ...SPEC,
      pools: [...SPEC.pools, { id: "system", name: "", agent_id: null, system: true } as ProcessSpec["pools"][number]],
      steps: [...SPEC.steps, { id: "sub", pool: "system", kind: "subprocess", title: "Weryfikacja", instructions: "", max_rounds: 3, process_id: "sub-agent-1" }],
    };
    const helper = { ...PROCESS, id: "sub-agent-1", name: "Weryfikacja" } as ProcessDetail;
    api({
      "GET /processes/w1": () => ({ json: { ...PROCESS, spec } }),
      "GET /processes/sub-agent-1": () => ({ json: helper }),
    });
    renderApp(<App />, { route: "/processes/w1" });
    const card = await screen.findByRole("button", { name: /^Uruchom proces · Weryfikacja/ });
    await waitFor(() => expect(within(card).getByText("Zaczyna: Analityk")).toBeInTheDocument());
    expect(within(card).getByTestId("sub-agent")).toHaveAttribute("title", "Zaczyna: Analityk");
  });
});

describe("Grupy kroków", () => {
  it("lista zwiniętej grupy leży nad kolejnymi krokami", async () => {
    const save = (id: string, title: string) => ({ id, pool: "p1", kind: "object_save" as const, title, instructions: "", max_rounds: 3 });
    const spec: ProcessSpec = {
      ...SPEC,
      steps: [SPEC.steps[0]!, save("o1", "Klient"), save("o2", "Adres"), SPEC.steps[1]!],
      edges: [
        { id: "e1", source: "s1", target: "o1", kind: "next", condition: "" },
        { id: "e2", source: "o1", target: "o2", kind: "next", condition: "" },
        { id: "e3", source: "o2", target: "s2", kind: "next", condition: "" },
      ],
    };
    api({ "GET /processes/w1": () => ({ json: { ...PROCESS, spec } }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1" });
    const card = await screen.findByRole("button", { name: /grupa 2 kroków/ });
    const node = card.closest(".react-flow__node") as HTMLElement;
    expect(node.style.zIndex).toBe("10");
    await user.click(card);
    expect(screen.getByRole("list", { name: "Kroki w grupie" })).toBeInTheDocument();
    expect(node.style.zIndex).toBe("30");
    await user.click(card);
    expect(node.style.zIndex).toBe("10");
  });
});

describe("Krok „Zapisz do obiektu”", () => {
  const FIELDS = [
    { key: "nip", label: "NIP", type: "text", unique: true, filterable: true, required: false },
    { key: "email", label: "E-mail", type: "text", unique: false, filterable: true, required: false },
    { key: "telefon", label: "Telefon", type: "text", unique: false, filterable: true, required: false },
    { key: "nazwa", label: "Nazwa", type: "text", unique: false, filterable: false, required: true },
    ...Array.from({ length: 36 }, (_, i) => ({ key: `p${i + 1}`, label: `Pole ${i + 1}`, type: "text", unique: false, filterable: false, required: false })),
  ];
  const spec = (extra: Partial<ProcessSpec["steps"][number]> = {}): ProcessSpec => ({
    ...SPEC,
    pools: [...SPEC.pools, { id: "system", name: "", agent_id: null, system: true } as ProcessSpec["pools"][number]],
    steps: [
      ...SPEC.steps,
      { id: "read", pool: "system", kind: "object_read", title: "Odczyt klientów", instructions: "", max_rounds: 3, object_id: "o1" },
      { id: "save", pool: "system", kind: "object_save", title: "Zapis klienta", instructions: "", max_rounds: 3, object_id: "o1", record_mode: "upsert", record_key: "nip", record_keys: ["email"], record_map: { p7: "const:PL" }, ...extra },
    ],
  });
  const setup = (s = spec()) =>
    api({
      "GET /processes/w1": () => ({ json: { ...PROCESS, spec: s } }),
      "GET /objects/o1": () => ({ json: { id: "o1", name: "Klienci", fields: FIELDS } }),
      "GET /objects": () => ({ json: { items: [{ id: "o1", name: "Klienci" }] } }),
    });

  it("rodzaj kroku, wybrany obiekt, sekcje z podsumowaniem i krótka lista pól", async () => {
    setup();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/steps/save" });
    expect(await screen.findByTestId("step-kind")).toHaveTextContent("Zapis do obiektu");
    expect(await screen.findByText("Wybrany obiekt")).toBeVisible();
    const values = await screen.findByRole("region", { name: "Wartości pól" });
    // tylko uzupełnione (Pole 7), wymagane (Nazwa) i pola dopasowania (NIP, E-mail), reszta przez „Dodaj pole”
    await waitFor(() => expect(within(values).getByText("Pole 7")).toBeInTheDocument());
    for (const name of ["Nazwa", "NIP", "E-mail"]) expect(within(values).getByText(name)).toBeInTheDocument();
    expect(within(values).queryByText("Pole 30")).toBeNull();
    await user.click(within(values).getByRole("button", { name: "Dodaj pole" }));
    const dialog = await screen.findByRole("dialog", { name: "Dodaj pole do uzupełnienia" });
    await user.type(within(dialog).getByLabelText("Szukaj pola"), "Pole 30");
    await user.click(within(dialog).getByRole("button", { name: "Pole 30" }));
    expect(within(values).getByText("Pole 30")).toBeInTheDocument();
    await user.click(within(values).getByRole("button", { name: "Zwiń: Wartości pól" }));
    expect(values).toHaveTextContent("Uzupełnione 1 z 40 pól");
    const action = screen.getByRole("region", { name: "Co zrobić z rekordem" });
    await user.click(within(action).getByRole("button", { name: "Zwiń: Co zrobić z rekordem" }));
    expect(action).toHaveTextContent("Aktualizuj lub dodaj, szukaj po: NIP, potem E-mail");
    await user.click(within(action).getByRole("button", { name: "Rozwiń: Co zrobić z rekordem" }));
    await user.click(within(values).getByRole("button", { name: "Rozwiń: Wartości pól" }));
  });

  it("kolejność pól dopasowania, dodanie pola z okna i zapis jako record_key + record_keys", async () => {
    const calls = setup();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/steps/save" });
    const match = await screen.findByRole("region", { name: "Jak znaleźć rekord" });
    expect(within(match).getByRole("button", { name: "Więcej informacji: Jak znaleźć rekord" })).toBeInTheDocument();
    await waitFor(() => expect(within(match).getByRole("button", { name: "Przesuń wyżej: E-mail" })).toBeInTheDocument());
    await user.click(within(match).getByRole("button", { name: "Przesuń wyżej: E-mail" }));
    await user.click(within(match).getByRole("button", { name: "Dodaj pole dopasowania" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).queryByRole("button", { name: "Pole 1" })).toBeNull(); // tylko pola unikalne i filtrowalne
    await user.click(within(dialog).getByRole("button", { name: "Telefon" }));
    await saveForm(user);
    await waitFor(() => expect(lastPut(calls)?.steps.find((s) => s.id === "save")).toMatchObject({ record_key: "email", record_keys: ["nip", "telefon"], record_map: { p7: "const:PL" } }));
  });

  it("ile rekordów: wiersze tylko z tabel i odczytów, bez dopisku „Wynik kroku”", async () => {
    const calls = setup(spec({ record_mode: "create", record_key: "", record_keys: [] }));
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/steps/save" });
    expect(await screen.findByRole("region", { name: "Co zrobić z rekordem" })).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Jak znaleźć rekord" })).toBeNull();
    const count = screen.getByRole("region", { name: "Ile rekordów" });
    await user.click(within(count).getByRole("radio", { name: "Rekord dla każdego wiersza tabeli" }));
    const choices = within(count).getAllByRole("radio").map((r) => r.getAttribute("aria-label") ?? r.parentElement?.textContent);
    expect(choices.join("|")).not.toMatch(/Wynik kroku|Analiza/);
    await user.click(within(count).getByRole("radio", { name: "Tabela: Odczyt klientów" }));
    await saveForm(user);
    await waitFor(() => expect(lastPut(calls)?.steps.find((s) => s.id === "save")).toMatchObject({ record_mode: "create", record_rows: "step:read" }));
  });
});

describe("Krok „Wywołaj usługę”", () => {
  const OPERATION = {
    name: "credit",
    title: "Kredyt",
    description: "",
    protocol: "rest",
    method: "POST",
    path: "/credit/{city}",
    read_only: false,
    enabled: true,
    params: [
      { name: "city", label: "Miasto", location: "path", required: true, description: "", schema: { type: "string" } },
      { name: "token", label: "Token", location: "header", required: false, description: "", schema: { type: "string" }, fixed: "x" },
    ],
    body_schema: { type: "object", properties: { Amount: { type: "number", title: "Kwota" }, Note: { type: "string" } }, required: ["Amount"] },
    body_required: true,
    input_schema: {},
  };
  const spec = (): ProcessSpec => ({
    ...SPEC,
    pools: [...SPEC.pools, { id: "system", name: "", agent_id: null, system: true } as ProcessSpec["pools"][number]],
    steps: [...SPEC.steps, { id: "call", pool: "system", kind: "service_call", title: "Sprawdź limit", instructions: "", max_rounds: 3, service_id: "svc1", service_operation: "credit", call_params: { city: "const:Lublin" } }],
  });

  it("argumenty z definicji operacji: parametry bez stałych i pola ciała z gwiazdką przy wymaganych, zapis call_params", async () => {
    const calls = api({
      "GET /processes/w1": () => ({ json: { ...PROCESS, spec: spec() } }),
      "GET /services/svc1": () => ({ json: { id: "svc1", name: "Kredyty", operations: [OPERATION] } }),
      "GET /services": () => ({ json: { items: [{ id: "svc1", name: "Kredyty" }] } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/steps/call" });
    expect(await screen.findByTestId("step-kind")).toHaveTextContent("Wywołanie usługi");
    const args = await screen.findByRole("region", { name: "Argumenty" });
    await waitFor(() => expect(within(args).getByText("Kwota")).toBeInTheDocument());
    for (const name of ["Miasto", "Kwota", "Note"]) expect(within(args).getByText(name)).toBeInTheDocument();
    expect(within(args).queryByText("Token")).toBeNull(); // stała wartość operacji nie jest argumentem
    expect(within(args).getAllByText("Nie wybrano")).toHaveLength(2); // Miasto ma stałą, Kwota i Note czekają
    await user.type(screen.getByLabelText("Nazwa kroku"), "!");
    await saveForm(user);
    await waitFor(() => expect(lastPut(calls)?.steps.find((s) => s.id === "call")).toMatchObject({ kind: "service_call", service_id: "svc1", service_operation: "credit", call_params: { city: "const:Lublin" } }));
  });
});

describe("Środowisko kroku usługi", () => {
  it("wybrane aktywne środowisko zapisuje się w kroku", async () => {
    const spec: ProcessSpec = {
      ...SPEC,
      pools: [...SPEC.pools, { id: "system", name: "", agent_id: null, system: true } as ProcessSpec["pools"][number]],
      steps: [...SPEC.steps, { id: "call", pool: "system", kind: "service_call", title: "Limit", instructions: "", max_rounds: 3, service_id: "svc1", service_operation: "get", call_params: {} }],
    };
    const environments = { test: { base_url: "https://t.example.com" }, integration: { base_url: null }, preproduction: { base_url: null }, production: { base_url: "https://p.example.com" } };
    const get = { name: "get", title: "Pobierz", method: "GET", path: "/x", params: [], body_schema: null, body_required: false, enabled: true };
    const calls = api({
      "GET /processes/w1": () => ({ json: { ...PROCESS, spec } }),
      "GET /services/svc1": () => ({ json: { id: "svc1", name: "Bank", operations: [get], settings: { environments } } }),
      "GET /services": () => ({ json: { items: [{ id: "svc1", name: "Bank" }] } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/steps/call" });
    const group = await screen.findByRole("radiogroup", { name: "Środowisko wywołania" });
    expect(within(group).queryByRole("radio", { name: "Integracyjne" })).toBeNull();
    await user.click(within(group).getByRole("radio", { name: "Produkcyjne" }));
    await saveForm(user);
    await waitFor(() => expect(lastPut(calls)?.steps.find((s) => s.id === "call")).toMatchObject({ service_environment: "const:production" }));
  });
});

describe("Wyjątek od poczekalni", () => {
  it("krok wywołania operacji z poczekalnią zapisuje skip_hold", async () => {
    const spec: ProcessSpec = {
      ...SPEC,
      pools: [...SPEC.pools, { id: "system", name: "", agent_id: null, system: true } as ProcessSpec["pools"][number]],
      steps: [...SPEC.steps, { id: "call", pool: "system", kind: "service_call", title: "Przelew", instructions: "", max_rounds: 3, service_id: "svc1", service_operation: "pay", call_params: {} }],
    };
    const pay = { name: "pay", title: "Przelew", method: "POST", path: "/pay", params: [], body_schema: null, body_required: false, enabled: true, effect_class: "irreversible", hold_minutes: 5 };
    const calls = api({
      "GET /processes/w1": () => ({ json: { ...PROCESS, spec } }),
      "GET /services/svc1": () => ({ json: { id: "svc1", name: "Bank", operations: [pay] } }),
      "GET /services": () => ({ json: { items: [{ id: "svc1", name: "Bank" }] } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/steps/call" });
    await user.click(await screen.findByRole("switch", { name: "Wysyłaj od razu, bez poczekalni" }));
    await saveForm(user);
    await waitFor(() => expect(lastPut(calls)?.steps.find((s) => s.id === "call")).toMatchObject({ skip_hold: true }));
  });
});

describe("Wybór źródła ze schematu procesu", () => {
  const FIELDS = [
    { key: "nip", label: "NIP", type: "text", unique: true, filterable: true, required: false },
    { key: "miasto", label: "Miasto", type: "text", unique: false, filterable: false, required: true },
  ];
  const spec: ProcessSpec = {
    ...SPEC,
    pools: [...SPEC.pools, { id: "system", name: "", agent_id: null, system: true } as ProcessSpec["pools"][number]],
    steps: [
      { id: "s1", pool: "p1", kind: "task", title: "Weryfikacja klienta", instructions: "Sprawdź", max_rounds: 3 },
      { id: "save", pool: "system", kind: "object_save", title: "Zapis klienta", instructions: "", max_rounds: 3, object_id: "o1", record_mode: "create", record_map: { nip: "tpl:{data:s1.nip}-{row:#}" } },
      { id: "after", pool: "p1", kind: "task", title: "Po zapisie", instructions: "Dalej", max_rounds: 3 },
      { id: "s2", pool: "p2", kind: "end", title: "Koniec", instructions: "", max_rounds: 3 },
    ],
    edges: [
      { id: "e1", source: "s1", target: "save", kind: "next", condition: "" },
      { id: "e2", source: "save", target: "after", kind: "next", condition: "" },
      { id: "e3", source: "after", target: "s2", kind: "next", condition: "" },
    ],
  };

  it("klik w krok na schemacie, gałąź i pole odpowiedzi narzędzia zapisuje wyrażenie, kroki po zapisie są wygaszone", async () => {
    const calls = api({
      "GET /processes/w1": () => ({ json: { ...PROCESS, spec } }),
      "GET /objects/o1": () => ({ json: { id: "o1", name: "Klienci", fields: FIELDS } }),
      "GET /objects": () => ({ json: { items: [{ id: "o1", name: "Klienci" }] } }),
      "GET /process-runs/step-samples": () => ({ json: { event: null, data: null, tools: [{ operation: "getCustomer", response: { nip: "123", adres: { miasto: "Gdańsk" } } }], from: "mock" } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/steps/save" });
    const values = await screen.findByRole("region", { name: "Wartości pól" });
    // stare ręczne wyrażenie: czytelny opis zamiast wyrażenia
    const nip = await within(values).findByRole("button", { name: "Wybierz źródło: NIP" });
    expect(nip).toHaveTextContent("Wartość z kroku Weryfikacja klienta (ścieżka niestandardowa)");
    await user.click(within(values).getByRole("button", { name: "Wybierz źródło: Miasto" }));
    const view = await screen.findByRole("dialog");
    expect(within(view).getByRole("navigation", { name: "Ścieżka" })).toHaveTextContent(/Wytwarzanie.*Zapis klienta.*Miasto.*Źródło/);
    expect(within(view).queryByLabelText(/Wyrażenie/)).toBeNull();
    // krok za blokiem znika ze schematu wyboru (pokazujemy tylko drogę od startu do bloku)
    expect(within(view).queryByRole("button", { name: /Po zapisie/ })).toBeNull();
    expect(within(view).queryByTestId("step-offer")).toBeNull();
    expect(within(view).getByRole("button", { name: /Zapis klienta/ }).closest("[data-mark]")).toHaveAttribute("data-mark", "current");
    // krok i pole (gałęzie pierwszego poziomu są otwarte)
    await user.click(within(view).getByRole("button", { name: /Weryfikacja klienta/ }));
    const tool = await within(view).findByRole("group", { name: "Odpowiedź narzędzia: getCustomer" });
    await user.click(await within(tool).findByRole("button", { name: /miasto/ }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(within(values).getByRole("button", { name: "Wybierz źródło: Miasto" })).toHaveTextContent("Weryfikacja klienta > getCustomer > adres > miasto");
    await saveForm(user);
    await waitFor(() => expect(lastPut(calls)?.steps.find((s) => s.id === "save")?.record_map).toMatchObject({ miasto: "tool:s1.getCustomer.adres.miasto", nip: "tpl:{data:s1.nip}-{row:#}" }));
  });

  it("pole z podglądu formularza kroku i pole zapisanego rekordu jako źródło", async () => {
    const form = { sections: [{ title: "Firma", columns: 2 as const, fields: [
      { key: "firma", label: "Nazwa firmy", type: "text" as const, required: false, help: "", options: [] },
      { key: "kraj", label: "Kraj", type: "text" as const, required: false, help: "", options: [] },
    ] }] };
    const two: ProcessSpec = {
      ...spec,
      steps: [
        { id: "m", pool: "p1", kind: "manual", title: "Dane klienta", instructions: "Wpisz", max_rounds: 3, form },
        { id: "save", pool: "system", kind: "object_save", title: "Zapis klienta", instructions: "", max_rounds: 3, object_id: "o1", record_mode: "create", record_map: { nip: "field:m.firma" } },
        { id: "t", pool: "p1", kind: "task", title: "Sprawdzenie", instructions: "Sprawdź", max_rounds: 3 },
        { id: "save2", pool: "system", kind: "object_save", title: "Drugi zapis", instructions: "", max_rounds: 3, object_id: "o1", record_mode: "create", record_map: { nip: "const:x" } },
        { id: "s2", pool: "p2", kind: "end", title: "Koniec", instructions: "", max_rounds: 3 },
      ],
      edges: [
        { id: "e1", source: "m", target: "save", kind: "next", condition: "" },
        { id: "e2", source: "save", target: "t", kind: "next", condition: "" },
        { id: "e4", source: "t", target: "save2", kind: "next", condition: "" },
        { id: "e3", source: "save2", target: "s2", kind: "next", condition: "" },
      ],
      start: "m",
    };
    const calls = api({
      "GET /processes/w1": () => ({ json: { ...PROCESS, spec: two } }),
      "GET /objects/o1": () => ({ json: { id: "o1", name: "Klienci", fields: FIELDS } }),
      "GET /objects": () => ({ json: { items: [{ id: "o1", name: "Klienci" }] } }),
      "GET /process-runs/step-samples": () => ({ json: { event: null, data: null, tools: [], from: "mock" } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/steps/save2" });
    const values = await screen.findByRole("region", { name: "Wartości pól" });
    // krok zapisu daje pola zapisanego rekordu (tylko te, które wypełnia)
    await user.click(await within(values).findByRole("button", { name: "Wybierz źródło: Miasto" }));
    let view = await screen.findByRole("dialog");
    await user.click(within(view).getByRole("button", { name: /Zapis klienta/ }));
    const saved = await within(view).findByRole("region", { name: "Pola zapisanego rekordu" });
    expect(within(saved).queryByRole("button", { name: /Miasto/ })).toBeNull();
    await user.click(within(saved).getByRole("button", { name: /^NIP/ }));
    // podgląd formularza kroku: pole wybiera się kliknięciem w podglądzie
    await user.click(within(values).getByRole("button", { name: "Wybierz z procesu: NIP" }));
    view = await screen.findByRole("dialog");
    await user.click(within(view).getByRole("button", { name: /Dane klienta/ }));
    const preview = await within(view).findByRole("group", { name: "Pola formularza" });
    expect(within(preview).getByRole("region", { name: "Firma" })).toBeInTheDocument();
    await user.click(within(preview).getByRole("button", { name: /Kraj/ }));
    await saveForm(user);
    await waitFor(() => expect(lastPut(calls)?.steps.find((s) => s.id === "save2")?.record_map).toMatchObject({ miasto: "field:save.nip", nip: "field:m.kraj" }));
  });

  it("na telefonie lista kroków poprzedzających zamiast schematu", async () => {
    const mql = (matches: boolean) => ({ matches, addEventListener: () => undefined, removeEventListener: () => undefined });
    vi.stubGlobal("matchMedia", (q: string) => mql(!q.includes("min-width: 768px")));
    api({
      "GET /processes/w1": () => ({ json: { ...PROCESS, spec } }),
      "GET /objects/o1": () => ({ json: { id: "o1", name: "Klienci", fields: FIELDS } }),
      "GET /objects": () => ({ json: { items: [{ id: "o1", name: "Klienci" }] } }),
      "GET /process-runs/step-samples": () => ({ json: { event: null, data: null, tools: [], from: "mock" } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/steps/save" });
    await user.click(await screen.findByRole("button", { name: "Wybierz źródło: Miasto" }));
    const view = await screen.findByRole("dialog");
    const list = within(view).getByRole("list", { name: "Kroki przed tym krokiem" });
    expect(within(list).getAllByRole("button").map((b) => b.textContent)).toEqual(["Dane startowe procesu", "Weryfikacja klienta"]);
    await user.click(within(list).getByRole("button", { name: "Weryfikacja klienta" }));
    await user.click(within(view).getByRole("button", { name: "Cały wynik" }));
    expect(screen.getByRole("button", { name: "Wybierz źródło: Miasto" })).toHaveTextContent("Weryfikacja klienta > Cały wynik");
    vi.unstubAllGlobals();
  });
});

describe("Zaawansowane odszukanie rekordu", () => {
  const FIELDS = [
    { key: "nip", label: "NIP", type: "text", unique: true, filterable: true, required: false },
    { key: "email", label: "E-mail", type: "text", unique: false, filterable: true, required: false },
    { key: "nazwisko", label: "Nazwisko", type: "text", unique: false, filterable: true, required: false },
    { key: "opis", label: "Opis", type: "text", unique: false, filterable: false, required: false },
  ];
  const spec: ProcessSpec = {
    ...SPEC,
    pools: [...SPEC.pools, { id: "system", name: "", agent_id: null, system: true } as ProcessSpec["pools"][number]],
    steps: [
      ...SPEC.steps,
      { id: "save", pool: "system", kind: "object_save", title: "Zapis klienta", instructions: "", max_rounds: 3, object_id: "o1", record_mode: "upsert", record_key: "nip", record_keys: ["email"], record_map: { nip: "input:nip", email: "input:email" } },
    ],
  };

  it("przełącznik Zaawansowanie zamienia pola dopasowania na reguły, zapis jako record_match", async () => {
    const calls = api({
      "GET /processes/w1": () => ({ json: { ...PROCESS, spec } }),
      "GET /objects/o1": () => ({ json: { id: "o1", name: "Klienci", fields: FIELDS } }),
      "GET /objects": () => ({ json: { items: [{ id: "o1", name: "Klienci" }] } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/steps/save" });
    const match = await screen.findByRole("region", { name: "Jak znaleźć rekord" });
    await waitFor(() => expect(within(match).getByRole("button", { name: "Przesuń wyżej: E-mail" })).toBeInTheDocument());
    await user.click(within(match).getByRole("radio", { name: "Zaawansowanie" }));
    expect(within(match).getByRole("region", { name: "Reguła 1" })).toBeInTheDocument();
    expect(within(match).getByRole("region", { name: "Reguła 2" })).toBeInTheDocument();
    await user.click(within(match).getByRole("button", { name: "Dodaj regułę" }));
    const third = within(match).getByRole("region", { name: "Reguła 3" });
    await user.click(within(third).getByRole("radio", { name: "Następna reguła" }));
    const second = within(match).getByRole("region", { name: "Reguła 2" });
    await user.click(within(within(second).getByRole("radiogroup", { name: "Gdy znaleziono jeden" })).getByRole("radio", { name: "Zatrzymaj z błędem" }));
    await user.click(within(within(match).getByRole("region", { name: "Gdy żadna reguła nie znajdzie rekordu" })).getByRole("radio", { name: "Pomiń zapis" }));
    await user.click(within(match).getByRole("button", { name: "Zwiń: Jak znaleźć rekord" }));
    expect(match).toHaveTextContent("3 reguły, na końcu pomiń");
    await saveForm(user);
    await waitFor(() => {
      const saved = lastPut(calls)?.steps.find((s) => s.id === "save");
      expect(saved).toMatchObject({ record_key: "", record_keys: [], record_match_fallback: "skip" });
      expect(saved?.record_match).toEqual([
        { filters: { op: "and", items: [{ field: "nip", op: "eq", value: "input:nip" }] }, on_one: "update", on_many: "update_first" },
        { filters: { op: "and", items: [{ field: "email", op: "eq", value: "input:email" }] }, on_one: "fail", on_many: "update_first" },
        { filters: { op: "and", items: [] }, on_one: "update", on_many: "next" },
      ]);
    });
  });
});
