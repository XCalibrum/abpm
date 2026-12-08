// SPDX-License-Identifier: LicenseRef-ABPM
import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RunPlayer, formatDuration, summarize, type TimelineEvent } from "../RunPlayer";
import { mockApi } from "@/test/utils";

const ev = (seq: number, step_id: string, title: string, extra: Partial<TimelineEvent> = {}): TimelineEvent => ({
  seq, step_id, title, kind: "task", status: "done", round: 1, started_at: "2026-11-24T10:00:00Z", finished_at: "2026-11-24T10:00:02Z", duration_ms: 2000, output: `Wynik ${title}`, note: "", edge: null, ...extra,
});
const EVENTS: TimelineEvent[] = [
  ev(1, "kod", "Kod", { edge: { id: "e1", kind: "next", source: "kod", target: "rec" } }),
  ev(2, "rec", "Recenzja", { status: "rejected", note: "brak testów", duration_ms: 5000, edge: { id: "e3", kind: "rework", source: "rec", target: "kod" } }),
  ev(3, "kod", "Kod", { round: 2, edge: { id: "e1", kind: "next", source: "kod", target: "rec" } }),
  ev(4, "rec", "Recenzja", { round: 2, edge: null }),
];
const TIMELINE = { run_id: "r1", status: "succeeded", started_at: "2026-11-24T10:00:00Z", finished_at: "2026-11-24T10:00:10Z", events: EVENTS };

afterEach(() => vi.useRealTimers());

describe("Odtwarzacz przebiegu", () => {
  it("pokazuje drogę z rundami i przewodem „gdy odrzucone”, a kliknięcie kroku przełącza panel", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /process-runs/r1/timeline": () => ({ json: TIMELINE }) });
    render(<RunPlayer runId="r1" />);
    const path = await screen.findByRole("list", { name: "Droga przebiegu" });
    expect(path.querySelectorAll("li")).toHaveLength(4);
    expect(path).toHaveTextContent("gdy odrzucone");
    expect(path).toHaveTextContent("runda 2");
    expect(screen.getByRole("region", { name: "Szczegóły kroku" })).toHaveTextContent("Wynik Kod");
    await user.click(screen.getAllByRole("button", { name: /Recenzja/ })[0] as HTMLElement);
    const panel = screen.getByRole("region", { name: "Szczegóły kroku" });
    expect(panel).toHaveTextContent("brak testów");
    expect(panel).toHaveTextContent("5,0 s");
    expect(screen.getByText("Krok 2 z 4")).toBeInTheDocument();
  });

  it("krok dalej i wstecz oraz suwak osi czasu; podsumowanie dopiero na końcu", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /process-runs/r1/timeline": () => ({ json: TIMELINE }) });
    render(<RunPlayer runId="r1" />);
    await screen.findByRole("list", { name: "Droga przebiegu" });
    expect(screen.getByRole("button", { name: "Krok wstecz" })).toBeDisabled();
    expect(screen.queryByRole("region", { name: "Podsumowanie" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Krok dalej" }));
    expect(screen.getByText("Krok 2 z 4")).toBeInTheDocument();
    const slider = screen.getByRole("slider", { name: "Oś czasu przebiegu" });
    fireEvent.change(slider, { target: { value: "3" } });
    expect(screen.getByText("Krok 4 z 4")).toBeInTheDocument();
    const summary = screen.getByRole("region", { name: "Podsumowanie" });
    expect(summary).toHaveTextContent("Najdłuższy krok: Recenzja (5,0 s)");
    expect(summary).toHaveTextContent("Powroty do poprawki: 1");
    expect(summary).toHaveTextContent("Odrzucenia: 1");
  });

  it("odtwarzanie przesuwa kroki z czasem zależnym od prędkości i klawiatura (spacja) wstrzymuje", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    mockApi({ "GET /process-runs/r1/timeline": () => ({ json: TIMELINE }) });
    render(<RunPlayer runId="r1" />);
    await screen.findByRole("list", { name: "Droga przebiegu" });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await user.click(screen.getByRole("radio", { name: "2x" }));
    await user.click(screen.getByRole("button", { name: "Odtwórz" }));
    await act(async () => {
      vi.advanceTimersByTime(750);
    });
    expect(screen.getByText("Krok 2 z 4")).toBeInTheDocument();
    screen.getByRole("group", { name: "Odtwarzacz przebiegu" }).focus();
    await user.keyboard(" ");
    expect(screen.getByRole("button", { name: "Odtwórz" })).toBeInTheDocument();
    await act(async () => {
      vi.advanceTimersByTime(5000);
    });
    expect(screen.getByText("Krok 2 z 4")).toBeInTheDocument();
  });
});

describe("pomocniki osi czasu", () => {
  it("formatuje czas i liczy podsumowanie z błędem", () => {
    expect(formatDuration(null)).toBe("—");
    expect(formatDuration(450)).toBe("450 ms");
    expect(formatDuration(65_000)).toBe("1 min 5 s");
    const s = summarize([ev(1, "a", "A", { status: "failed", duration_ms: 10 }), ev(2, "b", "B", { duration_ms: 30 })]);
    expect(s.total).toBe(40);
    expect(s.longest?.title).toBe("B");
    expect(s.errors.map((e) => e.title)).toEqual(["A"]);
  });
});
