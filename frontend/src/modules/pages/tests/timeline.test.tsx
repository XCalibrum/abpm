// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { fitRange, layoutItems, parseMoment, rangeOf, recordPath, shiftRange, ticksOf, zoomRange, type TimelineItem } from "../Timeline";

const item = (id: string, start: string, end: string | null = null, color: string | null = null): TimelineItem => ({ id, start, end, color, values: { nazwa: id } });

describe("Oś czasu: obliczenia", () => {
  it("sama data to północ czasu lokalnego, a tydzień zaczyna się w poniedziałek", () => {
    const d = parseMoment("2026-12-23");
    expect([d?.getFullYear(), d?.getMonth(), d?.getDate(), d?.getHours()]).toEqual([2026, 11, 23, 0]);
    expect(parseMoment("jutro")).toBeNull();
    const week = rangeOf("week", new Date(2026, 11, 23, 15));
    expect(week.lo).toEqual(new Date(2026, 11, 21));
    expect(week.hi).toEqual(new Date(2026, 11, 28));
    expect(rangeOf("quarter", new Date(2026, 10, 5)).lo).toEqual(new Date(2026, 9, 1));
  });

  it("przewijanie przesuwa okno o zakres, przybliżanie zmienia zakres wokół środka", () => {
    const month = rangeOf("month", new Date(2026, 11, 10));
    expect(shiftRange(month, 1).lo).toEqual(new Date(2027, 0, 1));
    expect(shiftRange(month, -1).lo).toEqual(new Date(2026, 10, 1));
    const zoomed = zoomRange(month, -1);
    expect(zoomed.scale).toBe("week");
    expect(zoomed.lo <= new Date(2026, 11, 16) && zoomed.hi > new Date(2026, 11, 16)).toBe(true);
    expect(zoomRange(month, 1).scale).toBe("quarter");
    expect(zoomRange(rangeOf("year", new Date(2026, 0, 1)), 1).scale).toBe("year");
  });

  it("okno automatyczne obejmuje wszystkie rekordy, a podziałki pasują do długości okna", () => {
    const fit = fitRange([item("a", "2026-01-10"), item("b", "2026-03-01", "2026-03-20")], new Date());
    expect(fit.scale).toBeNull();
    expect(fit.lo < new Date(2026, 0, 10) && fit.hi > new Date(2026, 2, 20)).toBe(true);
    const days = ticksOf(rangeOf("week", new Date(2026, 11, 23)));
    expect(days.map((t) => t.at.getDate())).toEqual([21, 22, 23, 24, 25, 26, 27, 28]);
    expect(ticksOf(rangeOf("year", new Date(2026, 5, 1))).every((t) => t.unit === "month")).toBe(true);
  });

  it("boxy, które na siebie zachodzą, trafiają do osobnych torów", () => {
    const r = rangeOf("month", new Date(2026, 11, 1));
    const { placed, lanes } = layoutItems([item("a", "2026-12-01", "2026-12-10"), item("b", "2026-12-05", "2026-12-08"), item("c", "2026-12-20"), item("poza", "2027-02-01")], r, 0.05);
    expect(lanes).toBe(2);
    expect(placed.map((p) => [p.item.id, p.lane, p.point])).toEqual([
      ["a", 0, false],
      ["b", 1, false],
      ["c", 0, true],
    ]);
  });

  it("adres rekordu niesie filtry strony", () => {
    expect(recordPath("p1", "os", "r1", {})).toBe("/pages/p1/records/os/r1");
    expect(decodeURIComponent(recordPath("p1", "os", "r1", { seg: "A" }))).toBe('/pages/p1/records/os/r1?params={"seg":"A"}');
  });
});

const BASE = { title: "", size: "full", column: 0, layout_columns: 2, object_id: "o1", filters: { op: "and", items: [] }, columns: [], sort: "", desc: false, limit: 100, metric: "count", field: "", group_by: "", by_month: false, chart: "bar", param: "", key_field: "", related: [], text: "" };
const TIMELINE = { ...BASE, id: "os", type: "timeline", title: "Umowy", start_field: "od", end_field: "do", color_field: "segment", scale: "month", orientation: "horizontal", show_now: true, box: [{ key: "nazwa", label: "", show_label: false }], detail_columns: [] };

describe("Oś czasu na stronie", () => {
  afterEach(() => vi.useRealTimers());

  it("boxy w zakresie, wskaźnik teraz, legenda kolorów i przewijanie z oknem w zapytaniu", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 11, 21, 12));
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /pages/p1": () => ({ json: { id: "p1", name: "Plan", description: "", version: 1, can_edit: false, components: [TIMELINE] } }),
      "GET /pages/p1/components/os/data": () => ({
        json: {
          columns: [{ key: "nazwa", label: "Nazwa", type: "text", show_label: false }],
          items: [
            { id: "r1", start: "2026-12-01", end: "2026-12-15", color: "A", values: { nazwa: "Acme" } },
            { id: "r2", start: "2026-12-28", end: null, color: "B", values: { nazwa: "Beta" } },
          ],
          total: 2,
          truncated: false,
        },
      }),
    });
    renderApp(<App />, { route: "/pages/p1" });
    const fig = await screen.findByRole("figure", { name: "Umowy" });
    expect(within(fig).getByRole("link", { name: "Acme" })).toHaveAttribute("href", "/pages/p1/records/os/r1");
    expect(within(fig).getByRole("link", { name: "Beta" })).toBeInTheDocument();
    expect(within(fig).getByRole("img", { name: "Teraz" })).toBeInTheDocument();
    expect(within(fig).getByRole("list", { name: "Legenda" })).toHaveTextContent("AB");
    expect(screen.getByText("grudzień 2026")).toBeInTheDocument();
    expect(calls.some((c) => c.path.includes("window_from=2026-12-01T00%3A00%3A00") && c.path.includes("window_to=2027-01-01T00%3A00%3A00"))).toBe(true);
    await user.click(screen.getByRole("button", { name: "Później" }));
    await waitFor(() => expect(calls.some((c) => c.path.includes("window_from=2027-01-01T00%3A00%3A00"))).toBe(true));
    expect(screen.getByText("styczeń 2027")).toBeInTheDocument();
    expect(screen.queryByRole("img", { name: "Teraz" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Przybliż" }));
    expect(await screen.findByText(/sty 2027/)).toBeInTheDocument();
  });

  it("kliknięcie boxa otwiera pełny rekord tylko do odczytu z breadcrumbem strony", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /pages/p1": () => ({ json: { id: "p1", name: "Plan", description: "", version: 1, can_edit: false, components: [{ ...TIMELINE, scale: "auto" }] } }),
      "GET /pages/p1/components/os/data": () => ({ json: { columns: [{ key: "nazwa", label: "Nazwa", type: "text", show_label: true }], items: [{ id: "r1", start: "2026-12-01", end: null, color: null, values: { nazwa: "Acme" } }], total: 1, truncated: false } }),
      "GET /pages/p1/components/os/records/r1": () => ({ json: { id: "r1", object: "Klient", title: "Acme", fields: [{ key: "nazwa", label: "Nazwa", type: "text", value: "Acme" }, { key: "opis", label: "Opis", type: "textarea", value: "Długi opis" }], sections: [{ title: "Dane", columns: 2, keys: ["nazwa", "opis"] }] } }),
    });
    renderApp(<App />, { route: "/pages/p1" });
    const box = await screen.findByRole("link", { name: "Acme" });
    expect(box).toHaveTextContent("Nazwa: Acme");
    await user.click(box);
    expect(await screen.findByRole("heading", { name: "Acme" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Plan" })).toHaveAttribute("href", "/pages/p1");
    expect(screen.getByText("Długi opis")).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Zapisz/ })).not.toBeInTheDocument();
  });
});

describe("Builder: oś czasu", () => {
  it("pola dat, zakres, kierunek i box rekordu trafiają do zapisu", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects": () => ({ json: { items: [{ id: "o1", name: "Umowa" }], total: 1 } }),
      "GET /objects/o1": () => ({ json: { id: "o1", name: "Umowa", fields: [{ key: "nazwa", label: "Nazwa", type: "text" }, { key: "kwota", label: "Kwota", type: "number" }, { key: "od", label: "Od", type: "date" }, { key: "do", label: "Do", type: "date" }, { key: "status", label: "Status", type: "choice" }] } }),
      "POST /pages": () => ({ status: 201, json: { id: "p1", name: "Plan", description: "", version: 1, can_edit: true, components: [] } }),
      "GET /pages": () => ({ json: { items: [], total: 0 } }),
    });
    renderApp(<App />, { route: "/config/pages/new" });
    await user.type(await screen.findByLabelText(/^Nazwa \*/), "Plan");
    await user.dblClick(screen.getByRole("button", { name: "Dodaj: Oś czasu" }));
    const dialog = (await screen.findByRole("button", { name: "Gotowe" })).ownerDocument.body;
    const pick = async (label: string, option: string) => {
      await user.click(await within(dialog).findByRole("button", { name: `Wybierz: ${label}` }));
      await user.click(await within(await screen.findByRole("dialog", { name: label })).findByRole("radio", { name: option }));
    };
    await pick("Obiekt", "Umowa");
    await pick("Początek", "Od");
    await pick("Koniec", "Do");
    await pick("Kolor według pola", "Status");
    await user.click(within(dialog).getByRole("radio", { name: "Tydzień" }));
    await user.click(within(dialog).getByRole("radio", { name: "Pionowa" }));
    await user.click(within(dialog).getByRole("button", { name: "Wybierz pola: Pola w boxie" }));
    const fieldsDialog = await screen.findByRole("dialog", { name: "Pola w boxie" });
    await user.click(within(fieldsDialog).getByRole("switch", { name: "Kwota" }));
    await user.click(within(fieldsDialog).getByRole("switch", { name: "Nazwa" }));
    await user.click(within(fieldsDialog).getByRole("button", { name: "Gotowe" }));
    await user.type(within(dialog).getByLabelText("Etykieta: Kwota"), "Wartość");
    await user.click(within(dialog).getByRole("switch", { name: "Pokaż etykietę: Nazwa" }));
    await user.click(within(dialog).getByRole("button", { name: "W górę: Nazwa" }));
    await user.click(screen.getByRole("button", { name: "Gotowe" }));
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => {
      const body = calls.find((c) => c.method === "POST" && c.path === "/pages")?.body as { components: unknown[] };
      expect(body.components).toMatchObject([
        {
          type: "timeline",
          object_id: "o1",
          start_field: "od",
          end_field: "do",
          color_field: "status",
          scale: "week",
          orientation: "vertical",
          show_now: true,
          box: [
            { key: "nazwa", label: "", show_label: false },
            { key: "kwota", label: "Wartość", show_label: true },
          ],
        },
      ]);
    });
  });
});
