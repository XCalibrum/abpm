// SPDX-License-Identifier: LicenseRef-ABPM
import { act, cleanup, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { GuideColumn } from "../GuideColumn";
import { GuidePage } from "../GuidePage";
import { activeGuideId, promptParts, setActiveGuide, stepTarget, type GuideStep } from "../model";

const STEPS: GuideStep[] = [
  { id: "s1", kind: "create", title: "Utwórz agenta", text: "Dodaj **agenta**", menu: "agents", menu_label_key: "nav.agents", route: "/agents" },
  { id: "s2", kind: "verify", title: "Sprawdź agenta", text: "", menu: "agents", menu_label_key: "nav.agents", item_id: "a1", item_name: "Analityk", route: "/agents/a1" },
  { id: "s3", kind: "talk", title: "Zapytaj", text: "", agent_id: "a1", agent_name: "Analityk", prompt: "Opisz [temat] dla mnie" },
];
const GUIDE = { id: "g1", name: "Start", description: "", visibility: "private", folder_id: null, can_edit: true, steps: STEPS };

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
    await userEvent.click(screen.getAllByRole("button", { name: "Oznacz jako wykonane" })[0] as HTMLElement);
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

  it("znika, gdy przewodnika już nie ma", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }) });
    setActiveGuide("g1");
    renderApp(<GuideColumn />);
    await waitFor(() => expect(activeGuideId()).toBeNull());
  });
});

describe("edytor przewodnika", () => {
  it("nie pozwala zapisać kroków bez wskazanego celu", async () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /guides/menus": () => ({ json: { items: [{ key: "agents", label_key: "nav.agents", route: "/agents" }] } }) });
    renderApp(<GuidePage />, { route: "/guides/new" });
    const save = screen.getByRole("button", { name: "Zapisz" });
    await userEvent.type(screen.getByLabelText(/^Nazwa/), "Start");
    expect(save).toBeEnabled();
    await userEvent.click(screen.getByRole("button", { name: "Rozmawiaj" }));
    await userEvent.type(screen.getByLabelText(/^Tytuł kroku/), "Zapytaj");
    // krok rozmowy bez agenta
    expect(save).toBeDisabled();
    expect(screen.getByRole("button", { name: "Wybierz agenta" })).toBeInTheDocument();
  });
});
