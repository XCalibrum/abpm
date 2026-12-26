// SPDX-License-Identifier: LicenseRef-ABPM
import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/shared/api";
import { typingNow, useVersioned } from "../useVersioned";

const live = vi.hoisted(() => ({ changed: () => undefined as void }));
vi.mock("@/shared/live", () => ({
  useElementLive: (_element: string, _id: string | null, reload: () => void) => {
    live.changed = reload;
  },
}));

type Item = { revision: string; text: string };

function setup(dirty = { now: false }) {
  const server = { revision: "r1", text: "a" };
  const shown: string[] = [];
  const hook = renderHook(() =>
    useVersioned<Item>({ kind: "agent", id: "x", load: async () => ({ ...server }), adopt: (i) => shown.push(i.text), dirty: () => dirty.now }),
  );
  act(() => hook.result.current.seen({ ...server }));
  const queries: string[] = [];
  const put = (text: string) =>
    hook.result.current.write(async (query) => {
      queries.push(query);
      if (query && query !== `?base=${server.revision}`) throw new ApiError(409, "agents.stale", "Nieaktualne.", []);
      await new Promise((r) => setTimeout(r, 5));
      server.text = text;
      server.revision += "+";
      return { ...server };
    });
  return { hook, server, shown, queries, put, dirty };
}

beforeEach(() => {
  document.body.innerHTML = "";
});

describe("useVersioned", () => {
  it("własne szybkie zapisy idą po kolei z wersją z poprzedniej odpowiedzi i nie zderzają się", async () => {
    const s = setup();
    await act(async () => {
      await Promise.all([s.put("b"), s.put("c"), s.put("d")]);
    });
    expect(s.queries).toEqual(["?base=r1", "?base=r1+", "?base=r1++"]);
    expect(s.hook.result.current.conflict).toBe(false);
  });

  it("po cudzej zmianie zapis daje wybór, a „zapisz mimo to” staje na świeżej wersji", async () => {
    const s = setup();
    Object.assign(s.server, { revision: "r2", text: "cudze" });
    await act(async () => {
      expect(await s.put("moje")).toBeNull();
    });
    expect(s.hook.result.current.conflict).toBe(true);
    await act(async () => {
      await s.hook.result.current.rebase();
      await s.put("moje");
    });
    expect(s.server.text).toBe("moje");
    expect(s.hook.result.current.conflict).toBe(false);
  });

  it("cudza zmiana pojawia się od razu tylko, gdy nic nie czeka na zapis", async () => {
    const s = setup();
    Object.assign(s.server, { revision: "r2", text: "cudze" });
    await act(async () => live.changed());
    await waitFor(() => expect(s.shown).toEqual(["cudze"]));
    s.dirty.now = true;
    Object.assign(s.server, { revision: "r3", text: "kolejne" });
    await act(async () => live.changed());
    await waitFor(() => expect(s.hook.result.current.stale).toBe(true));
    expect(s.shown).toEqual(["cudze"]);
    await act(async () => void (await s.hook.result.current.reload()));
    expect(s.shown).toEqual(["cudze", "kolejne"]);
    expect(s.hook.result.current.stale).toBe(false);
  });

  it("kursor w polu tekstowym liczy się jako niezapisane dane, przełącznik nie", () => {
    document.body.innerHTML = '<input id="t" /><input id="c" type="checkbox" />';
    (document.getElementById("c") as HTMLElement).focus();
    expect(typingNow()).toBe(false);
    (document.getElementById("t") as HTMLElement).focus();
    expect(typingNow()).toBe(true);
  });
});
