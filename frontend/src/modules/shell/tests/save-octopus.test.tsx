// SPDX-License-Identifier: LicenseRef-ABPM
import { act, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { saveFinished, saveStarted } from "@/shared/saveStatus";
import { SaveOctopus } from "../SaveOctopus";

describe("SaveOctopus", () => {
  afterEach(() => vi.useRealTimers());

  it("pokazuje zapis, sukces i znika", () => {
    vi.useFakeTimers();
    render(<SaveOctopus lifted />);
    expect(screen.queryByRole("status")).toBeNull();
    act(() => saveStarted());
    expect(screen.getByRole("status").textContent).toContain("Zapisuję");
    act(() => saveFinished());
    expect(screen.getByRole("status").textContent).toContain("Zapisane");
    act(() => void vi.advanceTimersByTime(3000));
    act(() => void vi.advanceTimersByTime(1000));
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("pokazuje błąd z przyczyną", () => {
    render(<SaveOctopus lifted={false} />);
    act(() => saveStarted());
    act(() => saveFinished("Brak połączenia"));
    expect(screen.getByRole("alert").textContent).toContain("Brak połączenia");
  });

  it("notowany zapis pokazuje własny komentarz zamiast ogólnego", () => {
    vi.useFakeTimers();
    render(<SaveOctopus lifted />);
    act(() => saveStarted("save.read"));
    act(() => saveFinished());
    expect(screen.getByRole("status").textContent).toContain("Przeczytano");
    act(() => void vi.advanceTimersByTime(3000));
    act(() => void vi.advanceTimersByTime(1000));
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("zmieszana partia (różne notki albo żądanie bez notki) zostaje przy ogólnym „Zapisane”", () => {
    vi.useFakeTimers();
    render(<SaveOctopus lifted />);
    act(() => {
      saveStarted("save.read");
      saveStarted("save.draft");
    });
    act(() => {
      saveFinished();
      saveFinished();
    });
    expect(screen.getByRole("status").textContent).toContain("Zapisane");
    act(() => void vi.advanceTimersByTime(3000));
    act(() => void vi.advanceTimersByTime(1000));
    expect(screen.queryByRole("status")).toBeNull();
    // notowana operacja wymieszana ze zwykłym zapisem też daje komunikat ogólny
    act(() => {
      saveStarted("save.read");
      saveStarted();
    });
    act(() => {
      saveFinished();
      saveFinished();
    });
    expect(screen.getByRole("status").textContent).toContain("Zapisane");
    act(() => void vi.advanceTimersByTime(3000));
    act(() => void vi.advanceTimersByTime(1000));
  });
});
