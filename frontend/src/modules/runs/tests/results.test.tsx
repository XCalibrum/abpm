// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";

const ITEM = { id: "r1", run_id: "run1", step_id: "podglad", process_name: "Kursy NBP", title: "Kursy walut", created_at: "2026-11-24T08:00:00Z", read: false };
const DETAIL = {
  ...ITEM,
  form: {
    read_only: true,
    sections: [
      {
        title: "",
        columns: 2,
        fields: [
          { key: "kursy", label: "Kursy", type: "table", required: false, help: "", options: [], source: "step", step: "pobierz", part: "table", ai: false, prompt: "", value: "", columns: [{ key: "waluta", label: "Waluta" }, { key: "kurs", label: "Kurs" }], select: "none", field: "", editable: false },
          { key: "podsumowanie", label: "Podsumowanie", type: "textarea", required: false, help: "", options: [], source: "step", step: "pobierz", part: "summary", ai: false, prompt: "", value: "", columns: [], select: "one", field: "", editable: false },
        ],
      },
    ],
  },
  values: { kursy: { rows: [{ waluta: "USD", kurs: "3,98" }, { waluta: "EUR", kurs: "4,31" }], selected: [] }, podsumowanie: "Kursy z dziś" },
  sources: [
    { key: "kursy", label: "Kursy", source: "step", part: "table", step_id: "pobierz", step_title: "Pobierz kursy" },
    { key: "podsumowanie", label: "Podsumowanie", source: "step", part: "summary", step_id: "pobierz", step_title: "Pobierz kursy" },
  ],
};

function api(extra: Record<string, Handler> = {}) {
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /tasks": () => ({ json: { items: [] } }),
    "GET /results?limit=1": () => ({ json: { items: [], total: 1, unread: 1 } }),
    "GET /results": () => ({ json: { items: [ITEM], total: 1, unread: 1 } }),
    "GET /results/r1": () => ({ json: DETAIL }),
    "POST /results/r1/read": () => ({ status: 204 }),
    ...extra,
  });
}

describe("Wyniki zadań", () => {
  afterEach(() => localStorage.removeItem("abpm.advanced"));

  it("raport końcowy agenta jest poza formularzem, w zwiniętej sekcji widoku zaawansowanego", async () => {
    const text = "Kursy pochodzą z tabeli A NBP.\n\nPodsumowanie:\n\n**Co zrobiłem:** Pobrałem kursy.\n**Co zostało do zrobienia:** Nic.";
    const detail = { ...DETAIL, values: { ...DETAIL.values, podsumowanie: text } };
    api({ "GET /results/r1": () => ({ json: detail }) });
    const user = userEvent.setup();
    localStorage.setItem("abpm.advanced", "1");
    renderApp(<App />, { route: "/tasks/results/r1" });
    await screen.findByRole("group", { name: "Kursy walut" });
    expect(screen.getByText("Kursy pochodzą z tabeli A NBP.")).toBeInTheDocument();
    expect(screen.queryByText(/Pobrałem kursy/)).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Pokaż raport agenta" }));
    expect(screen.getByText(/Pobrałem kursy/)).toBeInTheDocument();
  });

  it("lista pokazuje tytuł, opis i najważniejsze informacje od AI zamiast nazwy kroku", async () => {
    const digest = { ...ITEM, headline: "Kursy walut z 24 listopada", summary: "Dolar po 3,98 zł.", highlights: [{ label: "USD", value: "3,98" }] };
    api({ "GET /results": () => ({ json: { items: [digest], total: 1, unread: 1 } }) });
    renderApp(<App />, { route: "/tasks/results" });
    expect(await screen.findByText("Kursy walut z 24 listopada")).toBeInTheDocument();
    expect(screen.getByText("Dolar po 3,98 zł.")).toBeInTheDocument();
    expect(screen.getByText("USD: 3,98")).toBeInTheDocument();
  });

  it("widok zwykły nie pokazuje raportu agenta ani sekcji z nim", async () => {
    const text = "Kursy pochodzą z tabeli A NBP.\n\nPodsumowanie:\n\nCo zrobiłem: Pobrałem kursy.";
    api({ "GET /results/r1": () => ({ json: { ...DETAIL, values: { ...DETAIL.values, podsumowanie: text } } }) });
    renderApp(<App />, { route: "/tasks/results/r1" });
    await screen.findByRole("group", { name: "Kursy walut" });
    expect(screen.queryByText(/Pobrałem kursy/)).not.toBeInTheDocument();
    expect(screen.queryByText("Raport agenta")).not.toBeInTheDocument();
  });

  it("podmenu Zadań ma zakładkę Wyniki z liczbą nowych i prowadzi do listy", async () => {
    api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/tasks" });
    await user.click(await screen.findByRole("tab", { name: "Wyniki zadań (1)" }));
    const list = await screen.findByRole("list", { name: "Wyniki zadań" });
    expect(within(list).getByText("Kursy walut")).toBeInTheDocument();
    expect(within(list).getByText("Kursy NBP")).toBeInTheDocument();
    expect(within(list).getByText("Nowy")).toBeInTheDocument();
  });

  it("widok zwykły: formularz w całości, bez panelu „Skąd te dane”", async () => {
    api();
    renderApp(<App />, { route: "/tasks/results/r1" });
    await screen.findByRole("group", { name: "Kursy walut" });
    expect(screen.getByText("Kursy z dziś")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Pokaż, skąd pochodzą dane" })).not.toBeInTheDocument();
  });

  it("szczegóły: prawdziwa tabela z wierszami, oznaczenie jako przeczytane i panel „Skąd te dane”", async () => {
    localStorage.setItem("abpm.advanced", "1");
    const calls = api();
    const user = userEvent.setup();
    renderApp(<App />, { route: "/tasks/results/r1" });
    const table = await screen.findByRole("group", { name: "Kursy walut" });
    expect(within(screen.getByRole("group", { name: "Kursy" })).getByText("USD")).toBeInTheDocument();
    expect(table).toBeInTheDocument();
    expect(screen.getByText("Kursy z dziś")).toBeInTheDocument();
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/results/r1/read")).toBe(true));
    expect(screen.getByRole("link", { name: "Wyniki zadań" })).toHaveAttribute("href", "/tasks/results");

    expect(screen.queryByRole("list", { name: "Przepływ danych" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Pokaż, skąd pochodzą dane" }));
    const flow = screen.getByRole("list", { name: "Przepływ danych" });
    expect(within(flow).getByText("Pobierz kursy")).toBeInTheDocument();
    expect(within(flow).getByText("Kursy walut")).toBeInTheDocument();
    expect(screen.getAllByText("z kroku „Pobierz kursy” (tabela)")).toHaveLength(1);
  });

  it("wyniki kilku procesów leżą w folderach, folder otwiera listę procesu z okruszkiem", async () => {
    const folders = [
      { name: "Kursy NBP", count: 3, unread: 1, last: "2026-11-24T08:00:00Z" },
      { name: "Faktury", count: 2, unread: 0, last: "2026-11-23T08:00:00Z" },
    ];
    const calls = api({ "GET /results": () => ({ json: { items: [ITEM], total: 1, unread: 1, folders } }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/tasks/results" });
    const grid = await screen.findByRole("list", { name: "Foldery wyników" });
    expect(within(grid).getByText("Faktury")).toBeInTheDocument();
    expect(within(grid).getByText("Nowe: 1")).toBeInTheDocument();
    expect(screen.queryByText("Kursy walut")).not.toBeInTheDocument();
    await user.click(within(grid).getByText("Kursy NBP"));
    expect(await screen.findByText("Kursy walut")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Wyniki zadań" })).toHaveAttribute("href", "/tasks/results");
    await waitFor(() => expect(calls.some((c) => c.path.includes("process=Kursy"))).toBe(true));
  });

  it("pusta lista pokazuje komunikat", async () => {
    api({ "GET /results": () => ({ json: { items: [], total: 0, unread: 0 } }) });
    renderApp(<App />, { route: "/tasks/results" });
    expect(await screen.findByText("Nie ma jeszcze wyników zadań.")).toBeInTheDocument();
  });
});

describe("Foldery wyników", () => {
  const FOLDERS = [{ name: "Kursy NBP", label: "Waluty", count: 1, unread: 1, last: null }];
  const OWN = { id: "f1", name: "Na potem", parent_id: null, editable: true };

  it("w katalogu głównym widać własne foldery i foldery procesów z nadaną nazwą", async () => {
    api({
      "GET /results": () => ({ json: { items: [ITEM], total: 1, unread: 1, folders: FOLDERS, folder_counts: { f1: 2 } } }),
      "GET /folders?scope=results": () => ({ json: { items: [OWN] } }),
    });
    renderApp(<App />, { route: "/tasks/results" });
    const grid = await screen.findByRole("list", { name: "Foldery wyników" });
    expect(await within(grid).findByText("Na potem")).toBeInTheDocument();
    expect(within(grid).getByText("Waluty")).toBeInTheDocument();
    expect(within(grid).getByText("Kursy NBP")).toBeInTheDocument();
  });

  it("wynik przenosi się do własnego folderu przyciskiem, a nazwę folderu procesu można zmienić", async () => {
    const sent: { path: string; body: unknown }[] = [];
    api({
      "GET /results": () => ({ json: { items: [ITEM], total: 1, unread: 1, folders: FOLDERS } }),
      "GET /folders?scope=results": () => ({ json: { items: [OWN] } }),
      "POST /results/r1/move": (body) => (sent.push({ path: "move", body }), { json: ITEM }),
      "PUT /results/shelves": (body) => (sent.push({ path: "shelves", body }), { status: 204 }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/tasks/results?process=Kursy+NBP" });
    await user.click(await screen.findByRole("button", { name: "Przenieś: Kursy walut" }));
    await user.click(await screen.findByRole("button", { name: "Na potem" }));
    await waitFor(() => expect(sent).toContainEqual({ path: "move", body: { folder_id: "f1" } }));
    const name = screen.getByRole("textbox", { name: "Nazwa folderu" });
    await user.clear(name);
    await user.type(name, "Kursy dnia");
    await user.tab();
    await waitFor(() => expect(sent).toContainEqual({ path: "shelves", body: { process: "Kursy NBP", label: "Kursy dnia" } }));
  });
});
