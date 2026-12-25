// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";

const GROUP = { key: "k1", process_name: "Faktury", title: "Sprawdź fakturę", kind: "review", final: false, allow_reject: true, count: 3, oldest_at: "2026-12-01T10:00:00+00:00" };
const field = (key: string, label: string) => ({ key, label, type: "text", required: true, help: "", options: [] });
const item = (id: string, numer: string) => ({ id, title: "Sprawdź fakturę", body: "", text: "", values: { numer }, created_at: "2026-12-01T10:00:00+00:00" });
const ITEMS = [item("t1", "F1"), item("t2", "F2"), item("t3", "F3")];
const DETAIL = {
  ...GROUP,
  run_id: "r1",
  step_id: "s1",
  form: { sections: [{ title: "", columns: 1, fields: [field("numer", "Numer"), field("waluta", "Waluta")] }] },
  varying: ["numer"],
  common_text: "",
  common_values: { waluta: "PLN" },
  max_batch: 100,
  total: 3,
  items: ITEMS,
};

const task = (id: string) => ({ id, run_id: `run-${id}`, step_id: "s1", kind: "approval", title: "Sprawdź fakturę", body: `Treść ${id}`, form: null, final: false, status: "open", created_at: "2026-12-01T10:00:00+00:00", process_name: "Faktury" });

function start(route: string, detail: Handler, answer: Handler = () => ({ json: { done: ["t1"], skipped: [], stalled: [] } }), groups: unknown[] = [GROUP]) {
  const calls = mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /tasks": () => ({ json: { items: [task("t1"), task("t2")] } }),
    "GET /attention/groups": () => ({ json: { items: groups } }),
    "GET /attention/groups/k1": detail,
    "POST /attention/groups/k1/answer": answer,
  });
  renderApp(<App />, { route });
  return calls;
}
const answers = (calls: ReturnType<typeof mockApi>) => calls.filter((c) => c.method === "POST" && c.path.endsWith("/answer")).map((c) => c.body);
const open = () => start("/tasks/together/k1", () => ({ json: DETAIL }));

afterEach(() => localStorage.clear());

describe("jedna decyzja dla wielu spraw", () => {
  it("karta na górze Zadań pokazuje liczbę spraw i prowadzi do podglądu, a kolejka działa jak dotąd", async () => {
    const user = userEvent.setup();
    start("/tasks", () => ({ json: DETAIL }));
    const card = await screen.findByRole("region", { name: "Jedna decyzja dla wielu spraw" });
    expect(within(card).getByText("Sprawy: 3")).toBeInTheDocument();
    expect(await screen.findByText("Treść t1")).toBeInTheDocument();
    expect(screen.getAllByRole("tab", { name: "Do zrobienia" })).toHaveLength(1);
    await user.click(within(card).getByRole("link", { name: /Sprawdź fakturę/ }));
    expect(await screen.findByRole("region", { name: "Sprawy" })).toBeInTheDocument();
  });

  it("bez grup nie ma karty", async () => {
    start("/tasks", () => ({ status: 404 }), undefined, []);
    expect(await screen.findByText("Treść t1")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Jedna decyzja dla wielu spraw" })).not.toBeInTheDocument();
  });

  it("pokazuje część wspólną osobno od różnic i wysyła tylko zaznaczone sprawy", async () => {
    const user = userEvent.setup();
    const calls = open();
    const common = await screen.findByRole("region", { name: "Wspólne dla wszystkich spraw" });
    expect(within(common).getByText("PLN")).toBeInTheDocument();
    const cases = screen.getByRole("list", { name: "Sprawy" });
    expect(within(cases).getByText("F2")).toBeInTheDocument();
    expect(within(cases).queryByText("PLN")).not.toBeInTheDocument();
    // nic nie jest zaznaczone z góry
    expect(screen.getByRole("button", { name: "Zaakceptuj (0)" })).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: /Zaznacz sprawę 1/ }));
    await user.click(screen.getByRole("checkbox", { name: /Zaznacz sprawę 3/ }));
    await user.click(screen.getByRole("button", { name: "Zaakceptuj (2)" }));
    await waitFor(() => expect(answers(calls)).toEqual([{ task_ids: ["t1", "t3"], decision: "approve", text: "" }]));
  });

  it("sprawa, która doszła po zaznaczeniu, nie trafia do odpowiedzi", async () => {
    const user = userEvent.setup();
    let items = ITEMS.slice(0, 2);
    const calls = start("/tasks/together/k1", () => ({ json: { ...DETAIL, items, total: 60 } }));
    await user.click(await screen.findByRole("checkbox", { name: "Zaznacz stronę" }));
    items = ITEMS;
    await user.click(screen.getByRole("button", { name: "Następna strona" }));
    expect(await screen.findByText("F3")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Zaznacz stronę" })).not.toBeChecked();
    await user.click(screen.getByRole("button", { name: "Zaakceptuj (2)" }));
    await waitFor(() => expect(answers(calls)).toEqual([{ task_ids: ["t1", "t2"], decision: "approve", text: "" }]));
  });

  it("odrzucenie wymaga jednego powodu", async () => {
    const user = userEvent.setup();
    const calls = open();
    await user.click(await screen.findByRole("checkbox", { name: "Zaznacz stronę" }));
    await user.click(screen.getByRole("button", { name: "Odrzuć (3)" }));
    // pierwszy przycisk (nagłówek) jest już nieaktywny, drugi potwierdza pod polem powodu
    const [header, confirm] = screen.getAllByRole("button", { name: "Odrzuć (3)" });
    expect(header).toBeDisabled();
    await user.click(confirm!);
    expect(await screen.findByText("Napisz powód odrzucenia.")).toBeInTheDocument();
    expect(answers(calls)).toEqual([]);
  });

  it("pominięte sprawy są wymienione z powodem, także gdy grupy już nie ma", async () => {
    const user = userEvent.setup();
    let left = true;
    start(
      "/tasks/together/k1",
      () => (left ? { json: DETAIL } : { status: 404, json: { error: { code: "attention.no_group", message: "Nie ma", issues: [] } } }),
      () => ((left = false), { json: { done: ["t1", "t2"], skipped: [{ id: "t3", title: "Sprawdź fakturę", code: "human.closed", message: "To zadanie zostało już zamknięte." }], stalled: [] } }),
    );
    await user.click(await screen.findByRole("checkbox", { name: "Zaznacz stronę" }));
    await user.click(screen.getByRole("button", { name: "Zaakceptuj (3)" }));
    expect(await screen.findByText("Rozstrzygnięte: 2 · Pominięte: 1")).toBeInTheDocument();
    expect(screen.getByText(/To zadanie zostało już zamknięte/)).toBeInTheDocument();
    expect(await screen.findByText("Nie ma już spraw do wspólnej decyzji.")).toBeInTheDocument();
  });

  it("po rozstrzygnięciu wszystkiego wraca do Zadań", async () => {
    const user = userEvent.setup();
    let left = true;
    start("/tasks/together/k1", () => (left ? { json: DETAIL } : { status: 404 }), () => ((left = false), { json: { done: ["t1", "t2", "t3"], skipped: [], stalled: [] } }));
    await user.click(await screen.findByRole("checkbox", { name: "Zaznacz stronę" }));
    await user.click(screen.getByRole("button", { name: "Zaakceptuj (3)" }));
    expect(await screen.findByText("Treść t1")).toBeInTheDocument();
  });

  it("zadania do odhaczenia nie mają odrzucenia", async () => {
    start("/tasks/together/k1", () => ({ json: { ...DETAIL, kind: "ack", allow_reject: false, form: null, varying: [], common_text: "Stałe", common_values: {}, items: ITEMS.map((i) => ({ ...i, values: {} })) } }));
    expect(await screen.findByRole("button", { name: "Zrobione (0)" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Odrzuć/ })).not.toBeInTheDocument();
    expect(screen.getAllByText("Bez różnic")).toHaveLength(3);
  });
});
