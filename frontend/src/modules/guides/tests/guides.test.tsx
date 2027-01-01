// SPDX-License-Identifier: LicenseRef-ABPM
import { act, cleanup, fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, saveForm } from "@/test/utils";
import { GuideColumn } from "../GuideColumn";
import { GuidePage } from "../GuidePage";
import { PresentOctopus } from "@/modules/shell/PresentOctopus";
import { activeGuideId, promptParts, setActiveGuide, showPresented, stepTarget, type GuideStep } from "../model";

const STEPS: GuideStep[] = [
  { id: "s1", kind: "create", title: "Utwórz agenta", text: "Dodaj **agenta**", menu: "agents", menu_label_key: "nav.agents", route: "/agents" },
  { id: "s2", kind: "verify", title: "Sprawdź agenta", text: "", menu: "agents", menu_label_key: "nav.agents", item_id: "a1", item_name: "Analityk", route: "/agents/a1" },
  { id: "s3", kind: "talk", title: "Zapytaj", text: "", agent_id: "a1", agent_name: "Analityk", prompt: "Opisz [temat] dla mnie" },
];
const GUIDE = { id: "g1", name: "Start", description: "", visibility: "private", shared_progress: false, folder_id: null, can_edit: true, steps: STEPS };

afterEach(() => {
  cleanup();
  setActiveGuide(null);
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("model przewodnika", () => {
  it("rozdziela pytanie na zwykły tekst i fragmenty do uzupełnienia", () => {
    expect(promptParts("Opisz [temat] i [zakres].")).toEqual([
      { text: "Opisz ", slot: false },
      { text: "[temat]", slot: true },
      { text: " i ", slot: false },
      { text: "[zakres]", slot: true },
      { text: ".", slot: false },
    ]);
  });

  it("krok prowadzi do ekranu, a rozmowa niesie pytanie w stanie nawigacji", () => {
    expect(stepTarget(STEPS[0] as GuideStep)).toEqual({ to: "/agents" });
    expect(stepTarget(STEPS[1] as GuideStep)).toEqual({ to: "/agents/a1" });
    expect(stepTarget(STEPS[2] as GuideStep)).toEqual({ to: "/agents/a1/chat", state: { guidePrompt: "Opisz [temat] dla mnie" } });
    expect(stepTarget({ ...(STEPS[1] as GuideStep), missing: true })).toBeNull();
    expect(stepTarget({ ...(STEPS[1] as GuideStep), show_comments: true })).toEqual({ to: "/agents/a1", state: { showComments: true } });
  });
});

describe("krok Prezentuj", () => {
  const PRESENT: GuideStep = { id: "p1", kind: "present", title: "Ustawienia poczty", text: "Tu ustawisz **SMTP**", route: "/settings" };

  it("prowadzi do ekranu, a bez ekranu nigdzie", () => {
    expect(stepTarget(PRESENT)).toEqual({ to: "/settings" });
    expect(stepTarget({ ...PRESENT, route: undefined })).toBeNull();
  });

  it("dymek ośmiornicy zostaje, dopóki go nie zamkniesz, a „Rozumiem” zaznacza krok", async () => {
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "POST /guides/g1/steps/p1/done": () => ({ json: { done: ["p1"] } }),
    });
    renderApp(<PresentOctopus lifted={false} />);
    expect(screen.queryByRole("dialog")).toBeNull();
    act(() => showPresented({ guideId: "g1", stepId: "p1", title: PRESENT.title, text: PRESENT.text }));
    expect(await screen.findByRole("dialog", { name: "Ustawienia poczty" })).toBeInTheDocument();
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.getByRole("dialog")).toBeInTheDocument(); // nie znika sam
    await userEvent.click(screen.getByRole("button", { name: "Rozumiem" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(calls.some((c) => c.method === "POST" && c.path === "/guides/g1/steps/p1/done")).toBe(true);
    act(() => showPresented({ guideId: "g1", stepId: "p1", title: "x", text: "y" }));
    await userEvent.click(await screen.findByRole("button", { name: "Zamknij dymek" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });
});

describe("kolumna z krokami", () => {
  const routes = (done: string[]) => ({
    "GET /me": () => ({ json: ADMIN }),
    "GET /guides/g1": () => ({ json: GUIDE }),
    "GET /guides/g1/progress": () => ({ json: { guide_id: "g1", status: "active", started_at: "x", done, total: 3 } }),
  });

  it("pokazuje kroki z postępem i pozwala oznaczyć krok ręcznie", async () => {
    const calls = mockApi({
      ...routes(["s1"]),
      "POST /guides/g1/steps/s2/done": () => ({ json: { guide_id: "g1", status: "active", started_at: "x", done: ["s1", "s2"], total: 3 } }),
    });
    setActiveGuide("g1");
    renderApp(<GuideColumn />);
    expect(await screen.findByText("Sprawdź agenta")).toBeInTheDocument();
    expect(screen.getByText("Kroki: 1 z 3")).toBeInTheDocument();
    // pytanie ma kolorowy fragment do uzupełnienia
    expect(screen.getByText("[temat]").tagName).toBe("MARK");
    await userEvent.click(screen.getByRole("button", { name: "Oznacz jako wykonane: Sprawdź agenta" }));
    await waitFor(() => expect(screen.getByText("Kroki: 2 z 3")).toBeInTheDocument());
    expect(calls.some((c) => c.method === "POST" && c.path === "/guides/g1/steps/s2/done")).toBe(true);
  });

  it("zamykanie kolumny nie kasuje postępu", async () => {
    const calls = mockApi(routes([]));
    setActiveGuide("g1");
    renderApp(<GuideColumn />);
    await screen.findByText("Utwórz agenta");
    await userEvent.click(screen.getByRole("button", { name: "Zamknij kolumnę" }));
    expect(screen.queryByText("Utwórz agenta")).toBeNull();
    expect(activeGuideId()).toBeNull();
    expect(calls.some((c) => c.method === "POST")).toBe(false);
  });

  it("po wykonaniu wszystkich kroków pokazuje toast i chowa kolumnę", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /guides/g1": () => ({ json: GUIDE }),
      "GET /guides/g1/progress": () => ({ json: { guide_id: "g1", status: "done", started_at: "x", done: ["s1", "s2", "s3"], total: 3 } }),
    });
    setActiveGuide("g1");
    vi.useFakeTimers({ shouldAdvanceTime: true });
    renderApp(<GuideColumn />);
    expect(await screen.findByRole("status")).toHaveTextContent("Przewodnik „Start” wykonany");
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2000);
    });
    expect(activeGuideId()).toBeNull();
    expect(screen.queryByText("Utwórz agenta")).toBeNull();
  });

  it("przy otwartym czacie z agentem zostaje widoczny obok niego", async () => {
    mockApi(routes([]));
    setActiveGuide("g1");
    renderApp(<GuideColumn />);
    await screen.findByText("Utwórz agenta");
    const column = screen.getByRole("complementary", { name: /przewodnik/i });
    expect(column).not.toHaveClass("mr-[26rem]");
    document.body.dataset.assistant = "open";
    await waitFor(() => expect(column).toHaveClass("mr-[26rem]"));
    delete document.body.dataset.assistant;
    await waitFor(() => expect(column).not.toHaveClass("mr-[26rem]"));
  });

  it("znika, gdy przewodnika już nie ma", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }) });
    setActiveGuide("g1");
    renderApp(<GuideColumn />);
    await waitFor(() => expect(activeGuideId()).toBeNull());
  });
});

describe("edytor przewodnika", () => {
  it("zapis z brakami pyta w oknie, czego brakuje, i zapisuje mimo to po potwierdzeniu", async () => {
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /guides/menus": () => ({ json: { items: [{ key: "agents", label_key: "nav.agents", route: "/agents" }] } }),
      "POST /guides?lenient=true": () => ({ status: 201, json: { id: "g9", name: "Start", steps: [], can_edit: true } }),
    });
    renderApp(<GuidePage />, { route: "/guides/new" });
    // bez nazwy nie da się zapisać
    await userEvent.click(screen.getByRole("button", { name: "Utwórz" }));
    expect(await screen.findByText("Nazwa przewodnika jest wymagana, a nie jest wpisana.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Zapisz mimo to" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Wróć do edycji" }));
    await userEvent.type(screen.getByLabelText(/^Nazwa/), "Start");
    await userEvent.click(screen.getByRole("button", { name: "Dodaj krok: Rozmawiaj" }));
    await userEvent.type(screen.getByLabelText(/^Tytuł kroku/), "Zapytaj");
    await userEvent.click(screen.getByRole("button", { name: "Utwórz" }));
    expect(await screen.findByText("krok 1: agent")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Zapisz mimo to" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/guides?lenient=true")).toBe(true));
  });

  it("schemat: „+” wstawia krok między bloczkami, a strzałki zmieniają kolejność", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /guides/menus": () => ({ json: { items: [] } }) });
    renderApp(<GuidePage />, { route: "/guides/new" });
    await userEvent.click(screen.getByRole("button", { name: "Dodaj krok: Utwórz" }));
    await userEvent.type(screen.getByLabelText(/^Tytuł kroku/), "Pierwszy");
    // „+” przed pierwszym krokiem wstawia nowy na początek
    await userEvent.click(screen.getAllByRole("button", { name: "Wstaw krok tutaj" })[0] as HTMLElement);
    await userEvent.click(screen.getByRole("menuitem", { name: "Zweryfikuj" }));
    await userEvent.type(screen.getAllByLabelText(/^Tytuł kroku/).at(-1) as HTMLElement, "Zero");
    const titles = () => screen.getAllByRole("button", { expanded: true }).length;
    expect(titles()).toBeGreaterThan(0);
    expect(screen.getByText("1. Zweryfikuj")).toBeInTheDocument();
    expect(screen.getByText("2. Utwórz")).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Krok niżej" })[0] as HTMLElement);
    expect(screen.getByText("1. Utwórz")).toBeInTheDocument();
    expect(screen.getByText("2. Zweryfikuj")).toBeInTheDocument();
  });

  /** jsdom nie liczy układu: schemat od (0, 0) 600×400, bloczki po 100 px jeden pod drugim */
  const fakeLayout = () => {
    const flow = document.querySelector<HTMLElement>("[data-flow]") as HTMLElement;
    flow.getBoundingClientRect = () => ({ left: 0, top: 0, width: 600, height: 400, right: 600, bottom: 400, x: 0, y: 0, toJSON: () => ({}) });
    flow.querySelectorAll<HTMLElement>("[data-step]").forEach((el, i) => {
      Object.defineProperty(el, "offsetTop", { configurable: true, value: 60 + i * 100 });
      Object.defineProperty(el, "offsetHeight", { configurable: true, value: 100 });
    });
  };
  const dragTo = (source: HTMLElement, y: number) => {
    fireEvent.pointerDown(source, { button: 0, clientX: 10, clientY: 10, pointerId: 1 });
    fireEvent.pointerMove(window, { clientX: 100, clientY: y, pointerId: 1 });
  };
  const drop = (y: number) => fireEvent.pointerUp(window, { clientX: 100, clientY: y, pointerId: 1 });

  it("przeciągnięcie bloczka z palety wstawia go tam, gdzie się upuści", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /guides/menus": () => ({ json: { items: [] } }) });
    // jsdom nie ma zdarzeń wskaźnika: MouseEvent niesie współrzędne i przycisk
    vi.stubGlobal("PointerEvent", MouseEvent);
    renderApp(<GuidePage />, { route: "/guides/new" });
    await userEvent.click(screen.getByRole("button", { name: "Dodaj krok: Utwórz" }));
    await userEvent.click(screen.getByRole("button", { name: "Dodaj krok: Utwórz" }));
    fakeLayout();
    // nad górną połową drugiego bloczka: wstawia między nie, a drugi się odsuwa
    dragTo(screen.getByRole("button", { name: "Dodaj krok: Rozmawiaj" }), 180);
    expect(await screen.findByText("Wstawię tutaj")).toBeInTheDocument();
    const steps = document.querySelectorAll<HTMLElement>("[data-step]");
    expect(steps[0]?.style.transform).toBe("");
    expect(steps[1]?.style.transform).toBe("translateY(72px)");
    drop(180);
    expect(await screen.findByText("2. Rozmawiaj")).toBeInTheDocument();
    expect(screen.getByText("3. Utwórz")).toBeInTheDocument();
  });

  it("przeciągany krok zamienia się miejscem z sąsiadem, a poza schematem nic się nie zmienia", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /guides/menus": () => ({ json: { items: [] } }) });
    vi.stubGlobal("PointerEvent", MouseEvent);
    renderApp(<GuidePage />, { route: "/guides/new" });
    await userEvent.click(screen.getByRole("button", { name: "Dodaj krok: Utwórz" }));
    await userEvent.click(screen.getByRole("button", { name: "Dodaj krok: Rozmawiaj" }));
    fakeLayout();
    const first = () => screen.getByRole("button", { name: /1\. Utwórz/ });
    dragTo(first(), 900);
    expect(screen.queryByText("Wstawię tutaj")).toBeNull();
    drop(900);
    expect(screen.getByText("2. Rozmawiaj")).toBeInTheDocument();
    dragTo(first(), 300);
    const steps = document.querySelectorAll<HTMLElement>("[data-step]");
    expect(steps[0]?.style.transform).toBe("translateY(100px)");
    expect(steps[1]?.style.transform).toBe("translateY(-100px)");
    drop(300);
    expect(await screen.findByText("1. Rozmawiaj")).toBeInTheDocument();
    expect(screen.getByText("2. Utwórz")).toBeInTheDocument();
  });

  it("dla obiektu można wskazać rekord", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /guides/menus": () => ({ json: { items: [{ key: "objects", label_key: "nav.objects", route: "/config/objects" }] } }) });
    renderApp(<GuidePage />, { route: "/guides/new" });
    await userEvent.click(screen.getByRole("button", { name: "Dodaj krok: Zweryfikuj" }));
    await userEvent.click(await screen.findByRole("button", { name: /Pozycja menu/ }));
    await userEvent.click(await screen.findByRole("radio", { name: "Obiekty" }));
    await userEvent.click(screen.getByRole("switch", { name: /Chodzi o rekord obiektu/ }));
    expect(screen.getByRole("button", { name: "Wybierz obiekt" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Wybierz rekord" })).toBeDisabled();
  });
});

describe("edycja zapisanego przewodnika", () => {
  it("zapisuje się sama, a nowy krok dostaje identyfikator tylko raz", async () => {
    const guide = { id: "g1", name: "Start", description: "", visibility: "private", shared_progress: false, folder_id: null, can_edit: true, steps: [] };
    const bodies: { steps: { id: string; title: string }[] }[] = [];
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /guides/menus": () => ({ json: { items: [] } }),
      "GET /guides/g1": () => ({ json: guide }),
      "PUT /guides/g1?lenient=true": (body) => {
        const sent = body as (typeof bodies)[number];
        bodies.push(sent);
        return { json: { ...guide, steps: sent.steps.map((step, i) => ({ ...step, id: step.id || `new${i}` })) } };
      },
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/guides/g1" });
    await user.click(await screen.findByRole("button", { name: "Dodaj krok: Rozmawiaj" }));
    await saveForm(user);
    await waitFor(() => expect(bodies).toHaveLength(1));
    await user.type(screen.getByLabelText(/^Tytuł kroku/), "Zapytaj");
    await saveForm(user);
    await waitFor(() => expect(bodies).toHaveLength(2));
    expect(bodies[1]!.steps).toEqual([expect.objectContaining({ id: "new0", title: "Zapytaj" })]);
    expect(screen.queryByRole("button", { name: "Zapisz" })).toBeNull();
  });
});

describe("odsłuch w dymku", () => {
  const show = () => act(() => showPresented({ guideId: "g1", stepId: "p1", title: "Poczta", text: "Tu SMTP", listen: true }));

  it("ikona jest tylko, gdy serwer mowy działa", async () => {
    const calls = mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /guides/g1/steps/p1/listen": () => ({ json: { available: false } }) });
    renderApp(<PresentOctopus lifted={false} />);
    show();
    await waitFor(() => expect(calls.some((c) => c.path.startsWith("/guides/g1/steps/p1/listen"))).toBe(true));
    expect(screen.queryByRole("button", { name: "Odsłuchaj" })).toBeNull();
  });

  it("klik odtwarza nagranie, a błąd chowa ikonę", async () => {
    const started = vi.fn();
    vi.stubGlobal(
      "AudioContext",
      class {
        destination = {};
        resume = async () => undefined;
        close = async () => undefined;
        decodeAudioData = async () => ({});
        createBufferSource = () => ({ connect: vi.fn(), start: started, stop: vi.fn() });
      },
    );
    let fail = false;
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /guides/g1/steps/p1/listen": () => ({ json: { available: true } }),
      "POST /guides/g1/steps/p1/listen": () => (fail ? { status: 502, json: { error: { code: "guides.listen_failed", message: "x", issues: [] } } } : { json: { audio: "UklGRg==" } }),
    });
    renderApp(<PresentOctopus lifted={false} />);
    show();
    await userEvent.click(await screen.findByRole("button", { name: "Odsłuchaj" }));
    await waitFor(() => expect(started).toHaveBeenCalled());
    fail = true;
    await userEvent.click(screen.getByRole("button", { name: "Zatrzymaj odsłuch" }));
    await userEvent.click(screen.getByRole("button", { name: "Odsłuchaj" }));
    expect(await screen.findByText("Odsłuch jest teraz niedostępny.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Odsłuchaj" })).toBeNull();
  });
});
