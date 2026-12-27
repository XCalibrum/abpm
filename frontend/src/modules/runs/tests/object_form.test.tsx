// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { TaskForm } from "../TaskForm";
import type { HumanTask } from "../runsApi";

const TASK = {
  id: "t1",
  run_id: "r1",
  step_id: "sprawdz",
  kind: "manual",
  title: "Sprawdź dane",
  body: "",
  status: "open",
  form: { sections: [{ title: "", columns: 1, fields: [{ key: "klient", label: "Klient do sprawdzenia", type: "object", required: false, help: "", options: [] }] }] },
  prefill: {
    klient: {
      object_id: "o1",
      object: "Klient",
      save: true,
      fields: [
        { key: "nazwa", label: "Nazwa", type: "text", required: true, unique: true, options: [] },
        { key: "obrot", label: "Obrót", type: "number", required: false, unique: false, options: [] },
      ],
      records: [
        { id: "a", data: { nazwa: "Acme", obrot: 500 } },
        { id: "b", data: { nazwa: "Beta", obrot: 50 } },
      ],
    },
  },
} as unknown as HumanTask;

describe("Zadanie z formularzem obiektu", () => {
  it("pokazuje rekordy, poprawka w wierszu wysyła tylko zmienione pole", async () => {
    const calls = mockApi({ "GET /me": () => ({ json: ADMIN }), "POST /tasks/t1/complete": () => ({ json: {} }) });
    const done = vi.fn();
    const user = userEvent.setup();
    renderApp(<TaskForm task={TASK} onDone={done} />);
    expect(screen.getByText("Poprawki zapiszą się w obiekcie i pójdą dalej w procesie.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Popraw: Beta" }));
    const obrot = screen.getByLabelText("Obrót");
    await user.clear(obrot);
    await user.type(obrot, "75");
    expect(screen.getByText("poprawiony")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Wyślij" }));
    await waitFor(() => expect(done).toHaveBeenCalled());
    const body = calls.find((c) => c.method === "POST")?.body as { values: { klient: Record<string, Record<string, unknown>> } };
    expect(Object.keys(body.values.klient)).toEqual(["b"]);
    expect(String(body.values.klient.b?.obrot)).toBe("75");
  });

  it("mówi, że pokazuje tylko część rekordów", () => {
    mockApi({ "GET /me": () => ({ json: ADMIN }) });
    const payload = { ...(TASK.prefill as { klient: object }).klient, total: 52 };
    renderApp(<TaskForm task={{ ...TASK, prefill: { klient: payload } }} onDone={vi.fn()} />);
    expect(screen.getByRole("status")).toHaveTextContent("Pokazano 2 z 52 rekordów.");
  });
});
