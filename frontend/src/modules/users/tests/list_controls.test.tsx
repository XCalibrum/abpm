// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, within } from "@testing-library/react";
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
    mockApi({ "GET /me": () => ({ json: ADMIN }), "GET /users": () => ({ json: { items: NAMES.map(user) } }) });
    renderApp(<App />, { route: "/config/users" });
  };

  it("dzieli listę na strony i zmienia je", async () => {
    const u = userEvent.setup();
    open();
    const list = await screen.findByRole("list", { name: "Użytkownicy" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(16);
    await u.click(screen.getByRole("radio", { name: "12" }));
    expect(within(screen.getByRole("list", { name: "Użytkownicy" })).getAllByRole("listitem")).toHaveLength(12);
    await u.click(screen.getByRole("button", { name: "Następna strona" }));
    expect(within(screen.getByRole("list", { name: "Użytkownicy" })).getAllByRole("listitem")).toHaveLength(4);
  });

  it("filtr alfabetyczny zawęża do litery, Ł liczy się jako L, a widok można zapisać", async () => {
    const u = userEvent.setup();
    open();
    await screen.findByRole("list", { name: "Użytkownicy" });
    await u.click(screen.getByRole("button", { name: "L" }));
    const items = within(screen.getByRole("list", { name: "Użytkownicy" })).getAllByRole("listitem");
    expect(items).toHaveLength(1);
    expect(items[0]).toHaveTextContent("Łukasz");
    await u.click(screen.getByRole("button", { name: /Zapisz jako widok/ }));
    await u.type(screen.getByLabelText("Nazwa widoku"), "Na L");
    await u.click(screen.getByRole("button", { name: "Zapisz" }));
    const views = await screen.findByRole("button", { name: "Widoki listy: Na L" });
    expect(JSON.parse(localStorage.getItem("abpm.views.users") ?? "[]")).toMatchObject([{ name: "Na L", state: { letter: "L" } }]);
    await u.click(views);
    await u.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Wszystkie" }));
    expect(within(screen.getByRole("list", { name: "Użytkownicy" })).getAllByRole("listitem")).toHaveLength(16);
  });
});
