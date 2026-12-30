// SPDX-License-Identifier: LicenseRef-ABPM
import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { FILTER_COOKIE_LIMIT, setFilterUser, useFilterState } from "../filterState";

const at =
  (path: string) =>
  ({ children }: { children: ReactNode }) => <MemoryRouter initialEntries={[path]}>{children}</MemoryRouter>;
const mount = <T,>(path: string, name: string, initial: T) => renderHook(() => useFilterState(name, initial), { wrapper: at(path) });
const cookie = () => decodeURIComponent(document.cookie);

describe("useFilterState", () => {
  it("zostaje po wyjściu i powrocie, a wartość domyślna znika z ciasteczka", () => {
    const first = mount("/runs", "status", "all");
    act(() => first.result.current[1]("failed"));
    expect(cookie()).toContain('"status":"failed"');
    first.unmount();

    const back = mount("/runs", "status", "all");
    expect(back.result.current[0]).toBe("failed");
    expect(mount("/tasks", "status", "all").result.current[0]).toBe("all");

    act(() => back.result.current[1]("all"));
    expect(cookie()).not.toContain("status");
  });

  it("czyta zapis z ciasteczka i pomija wartość innego rodzaju", () => {
    document.cookie = `abpm_filters=${encodeURIComponent(JSON.stringify({ "|/runs": { query: "faktury", tags: "x" } }))}; path=/`;
    expect(mount("/runs", "query", "").result.current[0]).toBe("faktury");
    expect(mount<string[]>("/runs", "tags", []).result.current[0]).toEqual([]);
  });

  it("każdy użytkownik ma swoje filtry", () => {
    const hook = mount("/runs", "query", "");
    act(() => setFilterUser("ala"));
    act(() => hook.result.current[1]("moje"));
    act(() => setFilterUser("ola"));
    expect(hook.result.current[0]).toBe("");
    act(() => setFilterUser("ala"));
    expect(hook.result.current[0]).toBe("moje");
  });

  it("ciasteczko ma limit: wypadają ekrany zmieniane najdawniej", () => {
    for (let i = 0; i < 40; i++) {
      const hook = mount(`/lista/${i}`, "query", "");
      act(() => hook.result.current[1]("x".repeat(100)));
      hook.unmount();
    }
    expect(document.cookie.length).toBeLessThan(FILTER_COOKIE_LIMIT + 50);
    expect(cookie()).toContain("/lista/39");
    expect(cookie()).not.toContain('/lista/0"');
  });
});
