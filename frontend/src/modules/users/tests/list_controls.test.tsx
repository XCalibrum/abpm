// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import type { UserItem } from "../usersApi";

const user = (name: string, i: number): UserItem => ({ id: `u${i}`, username: `login${i}`, display_name: name, email: null, is_active: true, locked: false, has_password: true, source: "local", roles: [], permissions: [], custom_permissions: false });
const NAMES = [...Array.from({ length: 14 }, (_, i) => `Anna ${String(i).padStart(2, "0")}`), "Łukasz", "Zofia"];

beforeEach(() => localStorage.clear());

describe("Lista użytkowników: strony, litery, własne widoki", () => {
  const open = () => {
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      // serwer liczy litery z wyników przed filtrem litery i oddaje stronę
      "GET /users": (_body, _init, url) => {
        const letter = url.searchParams.get("letter") ?? "";
        const offset = Number(url.searchParams.get("offset"));
        const found = NAMES.map(user).filter((u) => !letter || u.display_name.startsWith(letter === "L" ? "Ł" : letter));
        return { json: { items: found.slice(offset, offset + Number(url.searchParams.get("limit"))), total: found.length, letters: [["A", 14], ["L", 1], ["Z", 1]] } };
      },
    });
    renderApp(<App />, { route: "/config/users" });
    return calls;
  };

  it("dzieli listę na strony i zmienia je", async () => {
    const u = userEvent.setup();
    const calls = open();
    const rows = () => within(screen.getByRole("list", { name: "Użytkownicy" })).getAllByRole("listitem");
    await screen.findByRole("list", { name: "Użytkownicy" });
    await u.click(screen.getByRole("radio", { name: "12" }));
    await waitFor(() => expect(rows()).toHaveLength(12));
    await u.click(screen.getByRole("button", { name: "Następna strona" }));
    await waitFor(() => expect(rows()).toHaveLength(4));
    expect(calls.map((c) => c.path)).toContain("/users?limit=12&offset=12");
  });

  it("filtr alfabetyczny zawęża do litery, Ł liczy się jako L, a widok można zapisać", async () => {
    const u = userEvent.setup();
    open();
    await screen.findByRole("list", { name: "Użytkownicy" });
    await u.click(screen.getByRole("button", { name: "L" }));
    await waitFor(() => expect(within(screen.getByRole("list", { name: "Użytkownicy" })).getAllByRole("listitem")).toHaveLength(1));
    const items = within(screen.getByRole("list", { name: "Użytkownicy" })).getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("Łukasz");
    await u.click(screen.getByRole("button", { name: /Zapisz jako widok/ }));
    await u.type(screen.getByLabelText("Nazwa widoku"), "Na L");
    await u.click(screen.getByRole("button", { name: "Utwórz" }));
    const views = await screen.findByRole("button", { name: "Widoki listy: Na L" });
    expect(JSON.parse(localStorage.getItem("abpm.views.users") ?? "[]")).toMatchObject([{ name: "Na L", state: { letter: "L" } }]);
    await u.click(views);
    await u.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Wszystkie" }));
    await waitFor(() => expect(within(screen.getByRole("list", { name: "Użytkownicy" })).getAllByRole("listitem")).toHaveLength(16));
  });
});
