// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { newComponent, problem } from "../pagesApi";
import { busyDay, busyIn, dayKey, daySlots, pick, viewDays, type Busy } from "../slots";

const base = (type: "calendar" | "kanban" | "gallery" | "form", extra: object) => ({ ...newComponent(type, []), object_id: "o1", ...extra });
const page = (components: unknown[]) => ({ id: "p1", name: "Terminy", description: "", version: 1, can_edit: true, components });
const item = (id: string, title: string) => ({ id, title, lines: [], media: null });

describe("Strony: kalendarz, kanban i galeria", () => {
  it("terminy: tydzień od poniedziałku, zajętość bez stykających się i wydłużanie wyboru", () => {
    expect(viewDays(new Date("2027-03-07T12:00"), "week", "workdays").map(dayKey)).toEqual(["2027-03-01", "2027-03-02", "2027-03-03", "2027-03-04", "2027-03-05"]);
    const slots = daySlots(new Date("2027-03-01T00:00"), 10, 12, 30);
    expect(slots.map((s) => s.start.slice(11))).toEqual(["10:00", "10:30", "11:00", "11:30"]);
    expect(daySlots(new Date("2027-03-01T00:00"), 23, 24, 60)[0]?.end).toBe("2027-03-02T00:00");
    const busy: Busy[] = [{ id: "a", start: "2027-03-01T11:00", end: "2027-03-01T11:30", lines: [] }];
    expect(slots.map((s) => !!busyIn(busy, s))).toEqual([false, false, true, false]);
    expect(busyDay([{ id: "b", start: "2027-03-01", end: "2027-03-03", lines: [] }], "2027-03-02")).toBeTruthy();
    const free = (s: { start: string; end: string }) => !busyIn(busy, s);
    const [a, b, , d] = slots;
    expect(pick(slots, free, null, a!)).toEqual(a);
    expect(pick(slots, free, a!, b!)).toEqual({ start: a!.start, end: b!.end });
    expect(pick(slots, free, a!, d!)).toEqual(d);
    expect(pick(slots, free, a!, a!)).toBeNull();
    expect(problem(newComponent("kanban", []))).toBe("object");
    expect(problem(base("kanban", {}))).toBe("status_field");
    expect(problem(base("calendar", { start_field: "od", day_from: 10, day_to: 9 }))).toBe("hours");
  });

  it("wybrany termin trafia do formularza, a po rezerwacji kalendarz czyta dane od nowa", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /pages/p1": () => ({ json: page([base("calendar", { id: "kal", start_field: "od", end_field: "do", weekdays: "all", day_from: 10, day_to: 11 }), base("form", { id: "rez", prefill: [{ field: "od", param: "_start" }] })]) }),
      "GET /pages/p1/components/kal/data": () => ({ json: { timed: true, items: [], truncated: false } }),
      "GET /pages/p1/components/rez/form": (_b, _i, url) =>
        url.searchParams.get("params")
          ? { json: { object: "Wizyta", mode: "create", fields: [{ key: "pacjent", label: "Pacjent", type: "text", required: true, options: [] }], sections: [{ title: "", columns: 1 }], fixed: [{ key: "od", label: "Od", value: "10:00 jutro" }] } }
          : { json: { object: "Wizyta", mode: "create", empty: true, need: "slot" } },
      "POST /pages/p1/components/rez/form": () => ({ status: 201, json: { id: "r1" } }),
    });
    renderApp(<App />, { route: "/pages/p1" });
    expect(await screen.findByText("Wybierz wolny termin w kalendarzu.")).toBeInTheDocument();
    // następny tydzień: na pewno są terminy w przyszłości
    await user.click(await screen.findByRole("button", { name: "Następny tydzień" }));
    const slot = (await screen.findAllByRole("button", { name: /10:30: Wolne/ }))[0]!;
    await user.click(slot);
    expect(await screen.findByText("10:00 jutro")).toBeInTheDocument();
    await user.type(screen.getByRole("textbox", { name: /Pacjent/ }), "Ola");
    const before = calls.filter((c) => c.path.startsWith("/pages/p1/components/kal/data")).length;
    await user.click(screen.getByRole("button", { name: "Dodaj" }));
    expect(await screen.findByText("Zarezerwowano.")).toBeInTheDocument();
    const post = calls.find((c) => c.method === "POST" && c.path.startsWith("/pages/p1/components/rez/form"))!;
    expect(decodeURIComponent(post.path)).toContain('"_start"');
    await waitFor(() => expect(calls.filter((c) => c.path.startsWith("/pages/p1/components/kal/data")).length).toBeGreaterThan(before));
  });

  it("kanban: przeniesienie przyciskiem (dotyk i klawiatura), błąd wraca kartę", async () => {
    const user = userEvent.setup();
    let fail = false;
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /pages/p1": () => ({ json: page([base("kanban", { id: "tab", group_by: "status" })]) }),
      "GET /pages/p1/components/tab/data": () => ({ json: { movable: true, columns: [{ key: "nowe", label: "Nowe", items: [item("r1", "Oferta")], total: 1 }, { key: "gotowe", label: "Gotowe", items: [], total: 0 }] } }),
      "PUT /pages/p1/components/tab/cards/r1": () => (fail ? { status: 422, json: { error: { code: "x", message: "Nie można przenieść.", issues: [] } } } : { json: { id: "r1", to: "gotowe" } }),
    });
    renderApp(<App />, { route: "/pages/p1" });
    fail = true;
    await user.click(await screen.findByRole("button", { name: "Przenieś: Oferta" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("radio", { name: "Gotowe" }));
    expect(await screen.findByText("Nie można przenieść.")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Nowe" })).getByText("Oferta")).toBeInTheDocument();
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ to: "gotowe" });
  });

  it("galeria w rzędach: kategorie i strzałki bez wczytywania wszystkiego", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /pages/p1": () => ({ json: page([base("gallery", { id: "gal", gallery_view: "rows", group_by: "rodzaj", limit: 4 })]) }),
      "GET /pages/p1/components/gal/data": (_b, _i, url) =>
        url.searchParams.has("column")
          ? { json: { items: [item("5", "Piąty"), item("6", "Szósty")], total: 6 } }
          : { json: { rows: [{ key: "a", label: "Kardiolodzy", items: ["1", "2", "3", "4"].map((i) => item(i, `Lekarz ${i}`)), total: 6 }], categories: 1, next: 1 } },
    });
    renderApp(<App />, { route: "/pages/p1" });
    await screen.findByText("Lekarz 1");
    await user.click(screen.getByRole("button", { name: "Następna strona: Kardiolodzy" }));
    await waitFor(() => expect(calls.some((c) => c.path.includes("column=a") && c.path.includes("offset=4"))).toBe(true));
    expect(await screen.findByText("Piąty")).toBeInTheDocument();
  });
});
