// SPDX-License-Identifier: LicenseRef-ABPM
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RunPlayer, formatDuration, summarize, type TimelineEvent } from "../RunPlayer";
import { buildAxis, buildLanes, SYSTEM_LANE, windowSize } from "../timelineAxis";
import { mergeTimeline } from "../timelineMerge";
import { mockApi } from "@/test/utils";

const at = (seconds: number) => new Date(Date.parse("2026-11-24T10:00:00Z") + seconds * 1000).toISOString();
const ev = (seq: number, step_id: string, title: string, from: number, to: number | null, extra: Partial<TimelineEvent> = {}): TimelineEvent => ({
  seq, step_id, title, kind: "task", status: to === null ? "waiting" : "done", round: 1, run_id: "r1", started_at: at(from), finished_at: to === null ? null : at(to), duration_ms: to === null ? null : (to - from) * 1000, output: `Wynik ${title}`, note: "", edge: null, ...extra,
});
const EVENTS: TimelineEvent[] = [
  ev(1, "kod", "Kod", 0, 2, { edge: { id: "e1", kind: "next", source: "kod", target: "rec" } }),
  ev(2, "rec", "Recenzja", 2, 7, { status: "rejected", note: "brak testów", edge: { id: "e3", kind: "rework", source: "rec", target: "kod" } }),
  ev(3, "kod", "Kod", 7, 9, { round: 2, edge: { id: "e1", kind: "next", source: "kod", target: "rec" } }),
  ev(4, "rec", "Recenzja", 9, 10, { round: 2 }),
];
const TIMELINE = { run_id: "r1", status: "succeeded", started_at: at(0), finished_at: at(10), events: EVENTS };
const PARALLEL = [
  ev(1, "rozdziel", "Rozdziel", 0, null, { kind: "fork" }),
  ev(1, "a", "Umowa", 0, null, { run_id: "p", branch: "Prawny" }),
  ev(1, "b", "Budżet", 0, 5, { run_id: "f", branch: "Finanse" }),
  ev(2, "c", "Kontrola", 5, null, { run_id: "f", branch: "Finanse" }),
];

const slider = () => screen.findByRole("slider", { name: "Oś czasu przebiegu" });
const panel = () => screen.getByRole("region", { name: "Szczegóły kroku" });

afterEach(() => vi.useRealTimers());

describe("Przebieg w czasie", () => {
  it("zakończony przebieg pokazuje koniec i podsumowanie, a strzałki przeskakują po zdarzeniach", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /process-runs/r1/timeline": () => ({ json: TIMELINE }) });
    render(<RunPlayer runId="r1" />);
    const axis = await slider();
    expect(axis).toHaveAttribute("aria-valuetext", "Krok 4 z 4: Recenzja");
    const summary = screen.getByRole("region", { name: "Podsumowanie" });
    expect(summary).toHaveTextContent("Najdłuższy krok: Recenzja (5,0 s)");
    expect(summary).toHaveTextContent("Powroty do poprawki: 1");
    expect(summary).toHaveTextContent("Odrzucenia: 1");
    axis.focus();
    await user.keyboard("{ArrowLeft}{ArrowLeft}");
    expect(axis).toHaveAttribute("aria-valuetext", "Krok 2 z 4: Recenzja");
    expect(panel()).toHaveTextContent("brak testów");
    await user.keyboard("{Home}");
    expect(axis).toHaveAttribute("aria-valuenow", "1");
    await user.keyboard("{End}");
    expect(axis).toHaveAttribute("aria-valuenow", "4");
  });

  it("kliknięcie paska na torze ustawia chwilę, a lista pokazuje drogę z rundami i przewodami", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /process-runs/r1/timeline": () => ({ json: TIMELINE }) });
    render(<RunPlayer runId="r1" />);
    await slider();
    fireEvent.pointerDown(screen.getByTitle("Recenzja · 5,0 s"), { button: 0 });
    expect(screen.getByText("Krok 2 z 4")).toBeInTheDocument();
    expect(panel()).toHaveTextContent("5,0 s");
    await user.click(screen.getByText("Droga przebiegu"));
    const path = await screen.findByRole("list", { name: "Droga przebiegu" });
    expect(path.querySelectorAll("li")).toHaveLength(4);
    expect(path).toHaveTextContent("gdy odrzucone");
    expect(path).toHaveTextContent("runda 2");
    await user.click(within(path).getAllByRole("button", { name: /Kod/ })[1] as HTMLElement);
    expect(screen.getByText("Krok 3 z 4")).toBeInTheDocument();
  });

  it("gałęzie równoległe mają własne tory i widać wszystko, co trwa jednocześnie", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /process-runs/r1/timeline": () => ({ json: { ...TIMELINE, status: "waiting_human", finished_at: null, events: PARALLEL } }) });
    render(<RunPlayer runId="r1" />);
    await slider();
    const lanes = screen.getByRole("group", { name: "Równoległe pasy" });
    expect([...lanes.querySelectorAll("[data-lane]")].map((l) => l.getAttribute("data-lane"))).toEqual(["", "Prawny", "Finanse"]);
    const together = screen.getByRole("group", { name: "Jednocześnie" });
    expect(within(together).getAllByRole("button").map((b) => b.textContent)).toEqual(["Prawny: Umowa", "Finanse: Kontrola"]);
    await user.click(within(together).getByRole("button", { name: "Prawny: Umowa" }));
    expect(panel()).toHaveTextContent("Umowa");
    expect(panel()).toHaveTextContent("Prawny");
  });

  it("trwający przebieg dopisuje się na żywo, a cofnięta chwila zostaje w miejscu", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let events = [ev(1, "a", "Pierwszy", 0, 2), ev(2, "b", "Drugi", 2, null)];
    mockApi({ "GET /process-runs/r1/timeline": () => ({ json: { ...TIMELINE, status: "running", finished_at: null, events } }) });
    render(<RunPlayer runId="r1" />);
    const axis = await slider();
    expect(axis).toHaveAttribute("aria-valuetext", "Krok 2 z 2: Drugi");
    expect(screen.getByText("na żywo")).toBeInTheDocument();
    events = [events[0]!, ev(2, "b", "Drugi", 2, 4), ev(3, "c", "Trzeci", 4, null)];
    await act(() => vi.advanceTimersByTimeAsync(2600));
    expect(axis).toHaveAttribute("aria-valuetext", "Krok 3 z 3: Trzeci");
    fireEvent.keyDown(axis, { key: "Home" });
    events = [...events, ev(4, "d", "Czwarty", 5, null)];
    await act(() => vi.advanceTimersByTimeAsync(2600));
    expect(axis).toHaveAttribute("aria-valuetext", "Krok 1 z 4: Pierwszy");
    fireEvent.click(screen.getByRole("button", { name: "Wróć na żywo" }));
    expect(axis).toHaveAttribute("aria-valuetext", "Krok 4 z 4: Czwarty");
  });

  it("przy trwającym przebiegu dociąga same zmiany i skleja je z tym, co ma", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const first = [ev(1, "a", "Pierwszy", 0, 2, { final: true }), ev(2, "b", "Drugi", 2, null)];
    const calls = mockApi({
      "GET /process-runs/r1/timeline": () => ({ json: { ...TIMELINE, status: "running", finished_at: null, cursor: "1.aa", events: first } }),
      "GET /process-runs/r1/timeline?since=1.aa": () => ({ json: { run_id: "r1", status: "running", delta: true, cursor: "2.bb", events: [ev(2, "b", "Drugi", 2, 4), ev(3, "c", "Trzeci", 4, null)] } }),
      "GET /process-runs/r1/timeline?since=2.bb": () => ({ json: { run_id: "r1", status: "running", delta: true, cursor: "2.bb", events: [ev(3, "c", "Trzeci", 4, null)] } }),
    });
    render(<RunPlayer runId="r1" status="running" />);
    const axis = await slider();
    await act(() => vi.advanceTimersByTimeAsync(2600));
    expect(axis).toHaveAttribute("aria-valuetext", "Krok 3 z 3: Trzeci");
    await act(() => vi.advanceTimersByTimeAsync(2600));
    expect(calls.map((c) => c.path)).toContain("/process-runs/r1/timeline?since=2.bb");
    // unieważniony krok (nieustalony i nieprzysłany) znika, ustalony zostaje
    expect(axis).toHaveAttribute("aria-valuemax", "2");
  });

  it("odtwarza przebieg od początku, daje się zatrzymać i kończy na ostatnim kroku", async () => {
    mockApi({ "GET /process-runs/r1/timeline": () => ({ json: TIMELINE }) });
    render(<RunPlayer runId="r1" />);
    const axis = await slider();
    vi.useFakeTimers();
    fireEvent.click(screen.getByRole("button", { name: "Odtwórz przebieg" }));
    expect(axis).toHaveAttribute("aria-valuenow", "1");
    await act(() => vi.advanceTimersByTimeAsync(3000));
    expect(axis).not.toHaveAttribute("aria-valuenow", "1");
    fireEvent.click(screen.getByRole("button", { name: "Zatrzymaj odtwarzanie" }));
    const stopped = axis.getAttribute("aria-valuetext")!;
    await act(() => vi.advanceTimersByTimeAsync(3000));
    expect(axis).toHaveAttribute("aria-valuetext", stopped);
    fireEvent.keyDown(axis, { key: " " });
    await act(() => vi.advanceTimersByTimeAsync(10_000));
    expect(axis).toHaveAttribute("aria-valuenow", "4");
    expect(screen.getByRole("button", { name: "Odtwórz przebieg" })).toBeInTheDocument();
  });

  it("600 kroków: miniatura całości i tylko część pasków w oknie", async () => {
    const events = Array.from({ length: 600 }, (_, i) => ev(i + 1, `s${i}`, `Krok nr ${i}`, i * 10, i * 10 + 9));
    mockApi({ "GET /process-runs/r1/timeline": () => ({ json: { ...TIMELINE, finished_at: at(6000), events } }) });
    render(<RunPlayer runId="r1" />);
    const axis = await slider();
    expect(screen.getByTestId("run-overview")).toBeInTheDocument();
    expect(axis.querySelectorAll("[data-bar]").length).toBeLessThan(60);
    fireEvent.keyDown(axis, { key: "Home" });
    expect(axis.querySelector('[data-bar="0"]')).toHaveAttribute("data-selected");
  });
});

describe("pomocniki osi czasu", () => {
  it("doklejanie zmian zostawia ustalone, usuwa zniknięte, a pełna odpowiedź zastępuje wszystko", () => {
    const held = { events: [ev(1, "a", "A", 0, 1, { final: true }), ev(2, "b", "B", 1, null)] };
    const merged = mergeTimeline<{ delta?: boolean; events: TimelineEvent[] }>(held, { delta: true, events: [ev(3, "c", "C", 3, null)] });
    expect(merged.events.map((e) => e.title)).toEqual(["A", "C"]);
    const full = { events: [ev(9, "z", "Z", 0, null)] };
    expect(mergeTimeline<{ events: TimelineEvent[] }>(held, full)).toBe(full);
  });

  it("formatuje czas i liczy podsumowanie z błędem", () => {
    expect(formatDuration(null)).toBe("—");
    expect(formatDuration(450)).toBe("450 ms");
    expect(formatDuration(65_000)).toBe("1 min 5 s");
    expect(formatDuration(119_600)).toBe("2 min 0 s");
    expect(formatDuration(7_500_000)).toBe("2 h 5 min");
    expect(formatDuration(187_200_000)).toBe("2 d 4 h");
    const s = summarize([ev(1, "a", "A", 0, 1, { status: "failed", duration_ms: 10 }), ev(2, "b", "B", 1, 2, { duration_ms: 30 })]);
    expect(s.total).toBe(40);
    expect(s.longest?.title).toBe("B");
    expect(s.errors.map((e) => e.title)).toEqual(["A"]);
  });

  it("skraca długie czekanie, zachowując kolejność i przeliczenie w obie strony", () => {
    const day = 86_400_000;
    const spans = [{ start: 0, end: 30_000 }, { start: 30_000, end: 30_000 + day }, { start: 30_000 + day, end: 60_000 + day }];
    const axis = buildAxis(spans, 0, 60_000 + day);
    const wait = axis.toUnit(30_000 + day) - axis.toUnit(30_000);
    expect(wait).toBeLessThan(axis.total * 0.75);
    expect(wait).toBeGreaterThan(axis.toUnit(30_000));
    expect(axis.breaks.map((b) => b.ms)).toEqual([day]);
    expect(axis.toTime(axis.toUnit(12_345))).toBeCloseTo(12_345, 0);
  });

  it("układa tory po gałęziach i dokłada wiersz, gdy kroki jednego toru nachodzą na siebie", () => {
    const lanes = buildLanes([
      { branch: "", start: 0, end: 10 },
      { branch: "A", start: 1, end: 5 },
      { branch: "A", start: 2, end: 6 },
      { branch: "A", start: 7, end: 8 },
    ]);
    expect(lanes.map((l) => [l.name, l.rows, l.items.map((x) => x.row)])).toEqual([["", 1, [0]], ["A", 2, [0, 1, 0]]]);
    const pooled = buildLanes([
      { branch: "", start: 0, end: 1 },
      { branch: "", start: 1, end: 9, system: true },
      { branch: "A", start: 2, end: 3 },
      { branch: "A", start: 9, end: 10, system: true },
    ]);
    expect(pooled.map((l) => [l.name, l.items.map((x) => x.index)])).toEqual([["", [0]], [SYSTEM_LANE, [1, 3]], ["A", [2]]]);
    const spans = Array.from({ length: 200 }, (_, i) => ({ start: i * 1000, end: i * 1000 + 900 }));
    const axis = buildAxis(spans, 0, 199_900);
    expect(windowSize(axis, spans, 800, 40)).toBeLessThan(axis.total);
    expect(windowSize(axis, spans.slice(0, 10), 800, 40)).toBe(axis.total);
  });
});
