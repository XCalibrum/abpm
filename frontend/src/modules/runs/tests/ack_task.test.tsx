// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { TaskForm } from "../TaskForm";
import type { HumanTask } from "../runsApi";

const TASK = { id: "t1", run_id: "r1", step_id: "info", kind: "ack", title: "Przerwa", body: "Serwer stoi o 18.", status: "open", form: null, final: false, notify: true } as unknown as HumanTask;

describe("Zadanie do odhaczenia", () => {
  it("pokazuje treść, a „Zrobione” zamyka zadanie", async () => {
    const calls = mockApi({ "GET /me": () => ({ json: ADMIN }), "POST /tasks/t1/complete": () => ({ json: {} }) });
    const done = vi.fn();
    const user = userEvent.setup();
    renderApp(<TaskForm task={TASK} onDone={done} />);
    expect(screen.getByText("Serwer stoi o 18.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Zrobione" }));
    await waitFor(() => expect(done).toHaveBeenCalled());
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ decision: "approve" });
  });
});
