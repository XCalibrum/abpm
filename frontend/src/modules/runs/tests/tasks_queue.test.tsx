// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import type { HumanTask } from "../runsApi";

const question = (id: string, title: string, process: string, run = `run-${id}`): HumanTask => ({
  id,
  run_id: run,
  step_id: "s1",
  kind: "question",
  title,
  body: `Pytanie ${id}`,
  form: null,
  final: false,
  status: "open",
  created_at: "2026-12-01T10:00:00+00:00",
  process_name: process,
});

const TASKS = [question("t1", "Pierwsze", "Faktury", "r1"), question("t2", "Drugie", "Wnioski"), question("t3", "Trzecie", "Faktury", "r1")];

/** Zadanie manualne ze zwykłym polem (edytor Markdown w jsdom potrafi gubić litery). */
const MANUAL: HumanTask = {
  ...question("t1", "Pierwsze", "Faktury", "r1"),
  kind: "manual",
  form: { sections: [{ title: "", columns: 1, fields: [{ key: "kwota", label: "Kwota", type: "text", required: true, help: "", options: [] }] }] },
};

/** Serwer w miniaturze: filtry, strony i liczniki jak w `GET /api/tasks`. */
function serve(open: HumanTask[], q: URLSearchParams) {
  const needle = (q.get("q") ?? "").toLowerCase();
  const process = q.get("process");
  const found = open.filter((t) => (process === null || t.process_name === process) && (!needle || `${t.title} ${t.process_name}`.toLowerCase().includes(needle)));
  const limit = Number(q.get("limit") ?? 200);
  const around = found.findIndex((t) => t.id === q.get("around"));
  const offset = around >= 0 ? around - (around % limit) : Math.min(Number(q.get("offset") ?? 0), Math.max(found.length - 1, 0));
  const names = [...new Set(open.map((t) => t.process_name!))];
  return {
    items: found.slice(offset, offset + limit).map((t) => {
      const near = open.filter((o) => o.run_id === t.run_id && o.id !== t.id);
      return { ...t, same_run: near.length ? { count: near.length, id: near[0]!.id } : null };
    }),
    total: found.length,
    offset,
    processes: names.map((name) => ({ name, count: open.filter((t) => t.process_name === name).length })).sort((a, b) => b.count - a.count),
    total_all: open.length,
  };
}

function start(route = "/tasks", tasks = TASKS) {
  let open = tasks;
  const calls = mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /tasks": (_body, _init, url) => ({ json: serve(open, url.searchParams) }),
    "POST /tasks/t1/complete": () => ((open = open.filter((t) => t.id !== "t1")), { json: {} }),
  });
  renderApp(<App />, { route });
  return calls;
}

const queue = () => screen.getByRole("navigation", { name: "Kolejka zadań" });

afterEach(() => localStorage.removeItem("tasks.order"));

describe("kolejka zadań", () => {
  it("pokazuje jedno zadanie, od najstarszych, i przechodzi do następnych bez gubienia wpisanego tekstu", async () => {
    const user = userEvent.setup();
    const calls = start("/tasks", [MANUAL, ...TASKS.slice(1)]);
    expect(await screen.findByText("Pytanie t1")).toBeInTheDocument();
    expect(calls.some((c) => c.path.startsWith("/tasks?order=oldest&limit=10"))).toBe(true);
    expect(screen.queryByText("Pytanie t2")).not.toBeInTheDocument();
    expect(within(queue()).getByText("Zadanie 1 z 3")).toBeInTheDocument();

    await user.type(screen.getByRole("textbox", { name: /Kwota/ }), "szkic");
    await user.click(screen.getByRole("button", { name: "Następne zadanie" }));
    expect(await screen.findByText("Pytanie t2")).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: /Kwota/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Poprzednie zadanie" }));
    expect(screen.getByRole("textbox", { name: /Kwota/ })).toHaveValue("szkic");
  });

  it("po odpowiedzi wchodzi następne zadanie", async () => {
    const user = userEvent.setup();
    start();
    await user.type(await screen.findByLabelText("Odpowiedź"), "tak");
    await user.click(screen.getByRole("button", { name: "Odpowiedz" }));
    expect(await screen.findByText("Pytanie t2")).toBeInTheDocument();
    expect(within(queue()).getByText("Zadanie 1 z 2")).toBeInTheDocument();
  });

  it("podsumowanie po procesach filtruje, a z listy można skoczyć do wybranego zadania", async () => {
    const user = userEvent.setup();
    start();
    await screen.findByText("Pytanie t1");
    await user.click(screen.getByRole("button", { name: /Proces: wszystkie/ }));
    const dialog = await screen.findByRole("dialog", { name: "Proces" });
    await user.type(within(dialog).getByRole("searchbox", { name: "Szukaj procesu" }), "fakt");
    await user.click(within(dialog).getByRole("button", { name: /Faktury/ }));
    await user.keyboard("{Escape}");
    expect(screen.getByRole("button", { name: "Proces: Faktury (2)" })).toBeInTheDocument();
    expect(within(queue()).getByText("Zadanie 1 z 2")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Pokaż kolejkę" }));
    await user.click(within(screen.getByRole("list", { name: "Zadania w kolejce" })).getByRole("button", { name: /Trzecie/ }));
    expect(await screen.findByText("Pytanie t3")).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Zadania w kolejce" })).not.toBeInTheDocument();
  });

  it("więcej zadań niż strona: kolejne przez granicę strony, lista stronami z serwera i szukanie po serwerze", async () => {
    const user = userEvent.setup();
    const many = Array.from({ length: 23 }, (_, i) => question(`t${i + 1}`, `Sprawa ${i + 1}`, "Faktury"));
    const calls = start("/tasks?task=t10", many);
    expect(await screen.findByText("Pytanie t10")).toBeInTheDocument();
    expect(within(queue()).getByText("Zadanie 10 z 23")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Następne zadanie" }));
    expect(await screen.findByText("Pytanie t11")).toBeInTheDocument();
    expect(within(queue()).getByText("Zadanie 11 z 23")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Poprzednie zadanie" }));
    expect(await screen.findByText("Pytanie t10")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Pokaż kolejkę" }));
    await user.click(screen.getByRole("button", { name: "Następne" }));
    const list = screen.getByRole("list", { name: "Zadania w kolejce" });
    expect(await within(list).findByRole("button", { name: /Sprawa 11/ })).toBeInTheDocument();
    expect(screen.getByText("Pytanie t10")).toBeInTheDocument();
    await user.click(within(list).getByRole("button", { name: /Sprawa 14/ }));
    expect(await screen.findByText("Pytanie t14")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Filtry/ }));
    await user.type(screen.getByRole("searchbox", { name: /Szukaj/ }), "Sprawa 2");
    expect(await within(queue()).findByText("Zadanie 1 z 5")).toBeInTheDocument();
    expect(calls.some((c) => c.path.includes("q=Sprawa+2"))).toBe(true);
  });

  it("adres wskazuje zadanie, a kolejne z tego samego przebiegu są pod ręką", async () => {
    const user = userEvent.setup();
    start("/tasks?task=t3");
    expect(await screen.findByText("Pytanie t3")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "W tym przebiegu czeka jeszcze: 1" }));
    expect(await screen.findByText("Pytanie t1")).toBeInTheDocument();
  });

  it("tryb procesu: tylko zadania przebiegu, po ostatnim ośmiornica czeka i pokazuje koniec procesu", async () => {
    const user = userEvent.setup();
    let open = [MANUAL, question("t2", "Drugie", "Wnioski")];
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /tasks": () => ({ json: { items: open } }),
      "GET /results": () => ({ json: { items: [], unread: 0 } }),
      "POST /tasks/t1/complete": () => ((open = open.filter((t) => t.id !== "t1")), { json: {} }),
      "GET /process-runs/r1": () => ({ json: { id: "r1", process_id: "p1", name: "Faktury", status: "succeeded", current_step: null, current_title: null, result: "Wynik: 3 z 5", error: null, tasks: [], steps: [] } }),
    });
    renderApp(<App />, { route: "/tasks?run=r1" });
    expect(await screen.findByText("Proces Faktury. Kolejne zadania pojawią się tutaj.")).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Kolejka zadań" })).toBeNull();
    await user.type(await screen.findByRole("textbox", { name: /Kwota/ }), "12");
    await user.click(screen.getByRole("button", { name: "Wyślij" }));
    expect(await screen.findByText("Proces „Faktury” zakończony")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Uruchom jeszcze raz/ })).toHaveAttribute("href", "/runs/new?process=p1");
    await user.click(screen.getByRole("button", { name: "Wróć do zadań (1)" }));
    expect(await screen.findByText("Pytanie t2")).toBeInTheDocument();
  });

  it("tryb procesu: przebieg czeka na człowieka, a zadania jeszcze nie ma, więc ośmiornica czeka zamiast mówić o kimś innym", async () => {
    mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /tasks": () => ({ json: { items: [] } }),
      "GET /results": () => ({ json: { items: [], unread: 0 } }),
      "GET /process-runs/r1": () => ({ json: { id: "r1", process_id: "p1", name: "Faktury", status: "waiting_human", current_step: "s2", current_title: "Drugie pytanie", result: null, error: null, tasks: [], steps: [] } }),
    });
    renderApp(<App />, { route: "/tasks?run=r1" });
    expect(await screen.findByText("Teraz: Drugie pytanie")).toBeInTheDocument();
    expect(screen.getByText("Czekam na kolejne zadanie")).toBeInTheDocument();
    expect(screen.queryByText("Kolejny krok wykonuje ktoś inny")).toBeNull();
  });

  it("kolejność od najnowszych jest zapamiętana", async () => {
    const user = userEvent.setup();
    const calls = start();
    await screen.findByText("Pytanie t1");
    await user.click(screen.getByRole("button", { name: /Filtry/ }));
    await user.click(screen.getByRole("radio", { name: "Od najnowszych" }));
    await waitFor(() => expect(calls.some((c) => c.path.startsWith("/tasks?order=newest"))).toBe(true));
    expect(localStorage.getItem("tasks.order")).toBe("newest");
  });
});
