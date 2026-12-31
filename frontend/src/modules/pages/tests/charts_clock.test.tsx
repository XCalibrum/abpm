// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { Chart, makeFormat, niceTicks, OTHER, prepare, type ChartLook } from "../charts";
import { Clock, clockParts, formatTime, safeZone } from "../Clock";

const LOOK: ChartLook = { kind: "column", stack: "none", palette: "default", legend: "auto", show_values: false, grid: true, x_title: "", y_title: "", target: null, target_label: "" };
const POINTS = [
  { label: "2026-01", value: 150 },
  { label: "2026-02", value: 30 },
];
const SERIES = [
  { label: "A", values: [150, 0] },
  { label: "B", values: [0, 30] },
];

describe("Wykresy stron", () => {
  it("format liczb: całkowite, dwa miejsca, procent oraz przedrostek i przyrostek", () => {
    expect(makeFormat({ number_format: "integer", suffix: "zł" }, "pl")(1234.56)).toBe("1235\u00a0zł");
    expect(makeFormat({ prefix: "PLN", suffix: "%" }, "en")(5)).toBe("PLN\u00a05%");
    expect(makeFormat({ number_format: "decimal" }, "en")(2)).toBe("2.00");
    expect(makeFormat({ number_format: "percent" }, "en")(0.25)).toBe("25%");
    expect(makeFormat({ prefix: "$", number_format: "compact" }, "en")(12_300)).toBe("$12.3K");
  });

  it("podziałki osi są okrągłe i obejmują największą wartość", () => {
    const ticks = niceTicks(0, 180);
    expect(ticks[0]).toBe(0);
    expect(ticks[ticks.length - 1]).toBeGreaterThanOrEqual(180);
    expect(ticks).toContain(50);
  });

  it("stos 100% liczy udział serii w każdej grupie", () => {
    const p = prepare([{ label: "x", value: 4 }], [{ label: "A", values: [1] }, { label: "B", values: [3] }], "percent", null);
    expect(p.percent).toBe(true);
    expect(p.spans[0]?.[0]).toEqual([0, 25]);
    expect(p.spans[1]?.[0]).toEqual([25, 100]);
  });

  it("kolumny z seriami mają legendę, linię celu i tytuły osi", () => {
    render(<Chart points={POINTS} series={SERIES} look={{ ...LOOK, stack: "stacked", target: 100, target_label: "Plan", x_title: "Miesiąc", y_title: "Obrót" }} fmt={makeFormat({}, "pl")} label="Obrót" />);
    const fig = screen.getByRole("figure", { name: "Obrót" });
    expect(within(fig).getByRole("list")).toHaveTextContent("AB");
    expect(screen.getByText("Plan")).toBeInTheDocument();
    expect(screen.getByText("Miesiąc")).toBeInTheDocument();
    expect(screen.getByText("Obrót", { selector: "text" })).toBeInTheDocument();
  });

  it("pierścień pokazuje sumę w środku, a grupa reszty ma nazwę „Inne”", () => {
    render(<Chart points={[{ label: "A", value: 3 }, { label: OTHER, value: 1 }]} look={{ ...LOOK, kind: "donut" }} fmt={makeFormat({}, "pl")} label="Udział" />);
    expect(screen.getByRole("img", { name: "A: 3, Inne: 1" })).toBeInTheDocument();
    expect(screen.getByText("4")).toBeInTheDocument();
    expect(screen.getByText("75%")).toBeInTheDocument();
  });

  it("słupki poziome bez serii zachowują opis wartości każdej grupy", () => {
    render(<Chart points={POINTS} look={{ ...LOOK, kind: "bar" }} fmt={makeFormat({ suffix: "h" }, "pl")} label="Czas" />);
    expect(screen.getByRole("img", { name: "2026-01: 150\u00a0h" })).toBeInTheDocument();
  });
});

describe("Zegar", () => {
  afterEach(() => vi.useRealTimers());

  it("godzina w wybranej strefie, 12 albo 24 godziny, z sekundami albo bez", () => {
    const now = new Date("2026-12-21T13:05:09Z");
    expect(clockParts(now, "Europe/Warsaw")).toEqual({ h: 14, m: 5, s: 9 });
    expect(formatTime(now, "en", { timezone: "UTC", hour12: false, seconds: true })).toBe("13:05:09");
    expect(formatTime(now, "en", { timezone: "UTC", hour12: true, seconds: false })).toMatch(/^01:05\sPM$/);
    expect(safeZone("Nie/Ma")).toBeUndefined();
  });

  it("styl cyfrowy, tekstowy i analogowy pokazują godzinę i datę", () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-21T13:05:09Z"));
    const { rerender } = render(<Clock cfg={{ clock_style: "digital", timezone: "UTC", seconds: true, show_date: true }} />);
    expect(screen.getByText("13:05:09")).toBeInTheDocument();
    expect(screen.getByText(/grudnia 2026/)).toBeInTheDocument();
    rerender(<Clock cfg={{ clock_style: "text", timezone: "UTC", seconds: false, show_date: false }} />);
    expect(screen.getByText("13:05")).toBeInTheDocument();
    expect(screen.queryByText(/grudnia/)).not.toBeInTheDocument();
    rerender(<Clock cfg={{ clock_style: "analog", timezone: "UTC" }} />);
    expect(screen.getByRole("img", { name: /^Zegar: 13:05:09/ })).toBeInTheDocument();
  });
});

describe("Builder: zegar i wykres", () => {
  it("zegar z palety: styl i strefa trafiają do zapisu bez wyboru obiektu", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects": () => ({ json: { items: [], total: 0 } }),
      "POST /pages": () => ({ status: 201, json: { id: "p1", name: "Zegary", description: "", version: 1, can_edit: true, components: [] } }),
      "GET /pages": () => ({ json: { items: [], total: 0 } }),
    });
    renderApp(<App />, { route: "/config/pages/new" });
    await user.type(await screen.findByLabelText(/^Nazwa \*/), "Zegary");
    await user.dblClick(screen.getByRole("button", { name: "Dodaj: Zegar" }));
    const dialog = (await screen.findByRole("button", { name: "Gotowe" })).ownerDocument.body;
    await user.click(within(dialog).getByRole("radio", { name: "Analogowy" }));
    await user.click(within(dialog).getByRole("button", { name: "Wybierz: Strefa czasowa" }));
    const zones = await screen.findByRole("dialog", { name: "Strefa czasowa" });
    await user.type(within(zones).getByRole("textbox"), "Warsaw");
    await user.click(await within(zones).findByRole("radio", { name: "Europe/Warsaw" }));
    await user.click(within(dialog).getByRole("switch", { name: "Format 12 godzin" }));
    await user.click(screen.getByRole("button", { name: "Gotowe" }));
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => {
      const body = calls.find((c) => c.method === "POST" && c.path === "/pages")?.body as { components: unknown[] };
      expect(body.components).toMatchObject([{ type: "clock", object_id: null, clock_style: "analog", timezone: "Europe/Warsaw", hour12: true }]);
    });
  });

  it("wykres: rodzaj, serie, stos, top N i wygląd trafiają do zapisu", async () => {
    const user = userEvent.setup();
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /objects": () => ({ json: { items: [{ id: "o1", name: "Klient" }], total: 1 } }),
      "GET /objects/o1": () => ({ json: { id: "o1", name: "Klient", fields: [{ key: "segment", label: "Segment", type: "choice" }, { key: "region", label: "Region", type: "text" }, { key: "obrot", label: "Obrót", type: "number" }] } }),
      "POST /pages": () => ({ status: 201, json: { id: "p1", name: "Raport", description: "", version: 1, can_edit: true, components: [] } }),
      "GET /pages": () => ({ json: { items: [], total: 0 } }),
    });
    renderApp(<App />, { route: "/config/pages/new" });
    await user.type(await screen.findByLabelText(/^Nazwa \*/), "Raport");
    await user.dblClick(screen.getByRole("button", { name: "Dodaj: Wykres" }));
    const dialog = (await screen.findByRole("button", { name: "Gotowe" })).ownerDocument.body;
    const pick = async (label: string, option: string) => {
      await user.click(await within(dialog).findByRole("button", { name: `Wybierz: ${label}` }));
      await user.click(await within(await screen.findByRole("dialog", { name: label })).findByRole("radio", { name: option }));
    };
    await pick("Obiekt", "Klient");
    await user.click(within(dialog).getByRole("radio", { name: "Kolumnowy" }));
    await pick("Grupuj po polu", "Segment");
    await pick("Serie według pola", "Region");
    await user.click(within(dialog).getByRole("radio", { name: "Stos 100%" }));
    await user.type(within(dialog).getByLabelText("Tylko pierwsze grupy"), "5");
    await user.click(within(dialog).getByRole("switch", { name: "Resztę pokaż jako „Inne”" }));
    await user.click(within(dialog).getByRole("radio", { name: /Ciepłe/ }));
    await user.click(within(dialog).getByRole("radio", { name: "Z prawej" }));
    await user.type(within(dialog).getByLabelText("Po liczbie"), " zł");
    await user.click(screen.getByRole("button", { name: "Gotowe" }));
    await user.click(screen.getByRole("button", { name: "Zapisz" }));
    await waitFor(() => {
      const body = calls.find((c) => c.method === "POST" && c.path === "/pages")?.body as { components: unknown[] };
      expect(body.components).toMatchObject([{ type: "chart", chart: "column", group_by: "segment", series_by: "region", stack: "percent", top: 5, others: true, palette: "warm", legend: "right", suffix: " zł" }]);
    });
  });
});
