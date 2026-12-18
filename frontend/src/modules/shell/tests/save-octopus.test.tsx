// SPDX-License-Identifier: LicenseRef-ABPM
import { act, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { isTrackedSave, savedLocally, saveFinished, saveStarted } from "@/shared/saveStatus";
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

  it("autozapis lokalny (preferencja w przeglądarce) też pokazuje „Zapisane”", () => {
    vi.useFakeTimers();
    render(<SaveOctopus lifted />);
    act(() => savedLocally());
    expect(screen.getByRole("status").textContent).toContain("Zapisane");
    act(() => void vi.advanceTimersByTime(3000));
    act(() => void vi.advanceTimersByTime(1000));
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("zapisy ustawień pod /auth/ liczą się, logowanie i próby połączeń nie", () => {
    expect(isTrackedSave("PUT", "/auth/mail")).toBe(true);
    expect(isTrackedSave("PUT", "/auth/provider")).toBe(true);
    expect(isTrackedSave("POST", "/auth/password")).toBe(true);
    expect(isTrackedSave("POST", "/auth/login")).toBe(false);
    expect(isTrackedSave("POST", "/auth/logout")).toBe(false);
    expect(isTrackedSave("POST", "/auth/mail/test")).toBe(false);
    expect(isTrackedSave("POST", "/auth/provider/test?kind=ldap")).toBe(false);
    expect(isTrackedSave("GET", "/auth/mail")).toBe(false);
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
