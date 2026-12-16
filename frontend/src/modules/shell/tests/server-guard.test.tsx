// SPDX-License-Identifier: LicenseRef-ABPM
import { act, fireEvent, render, screen } from "@testing-library/react";
import { useEffect } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "@/shared/api";
import { CONFIRM_MS, PROBE_MS, ServerGuard } from "../ServerGuard";

let up = false;
let mounts = 0;

function Screen() {
  useEffect(() => {
    mounts += 1;
  }, []);
  return <input aria-label="pole" />;
}

const advance = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

async function fail() {
  await act(async () => {
    await api("/processes").catch(() => undefined);
  });
  await advance(0);
}

describe("ServerGuard", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    up = false;
    mounts = 0;
    vi.stubGlobal("fetch", vi.fn(async () => (up ? new Response("{}") : new Response(null, { status: 502 }))));
    render(
      <MemoryRouter>
        <ServerGuard>
          <Screen />
        </ServerGuard>
      </MemoryRouter>,
    );
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("pokazuje przerwę po potwierdzeniu, a po powrocie serwera wczytuje ekran od nowa", async () => {
    await fail();
    expect(screen.queryByRole("alertdialog")).toBeNull();
    await advance(CONFIRM_MS);
    expect(screen.getByRole("alertdialog")).toHaveTextContent("Przerwa techniczna");
    up = true;
    await advance(PROBE_MS);
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(mounts).toBe(2);
  });

  it("nie zeruje wpisanych danych", async () => {
    fireEvent.input(screen.getByLabelText("pole"), { target: { value: "szkic" } });
    await fail();
    await advance(CONFIRM_MS);
    up = true;
    await advance(PROBE_MS);
    expect(screen.getByLabelText("pole")).toHaveValue("szkic");
    expect(mounts).toBe(1);
  });

  it("jednorazowy błąd przy działającym serwerze niczego nie zasłania", async () => {
    await fail();
    up = true;
    await advance(CONFIRM_MS);
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(mounts).toBe(1);
  });
});
