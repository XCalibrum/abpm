// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { lineState } from "../RunPlayer";
import { statusKey } from "../runsApi";
import { TaskForm } from "../TaskForm";
import type { HumanTask } from "../runsApi";

const TASK = {
  id: "t1",
  run_id: "r1",
  step_id: "k1",
  kind: "checkpoint",
  title: "Kontrola kwot",
  body: "",
  status: "open",
  form: null,
  final: false,
  prefill: {
    $checkpoint: {
      id: "k1",
      summary: "Kwota brutto się nie zgadza.",
      remarks: ["Brak daty"],
      effects: ["Publikacja „Ogłoś”"],
      corrections: [
        { id: "c1", step_title: "Faktura", label: "Brutto", before: "120", after: "123", reason: "netto plus VAT" },
        { id: "c2", step_title: "Faktura", label: "Termin", before: "", after: "2026-01-14" },
      ],
    },
  },
} as unknown as HumanTask;

function draw() {
  const calls = mockApi({ "GET /me": () => ({ json: ADMIN }), "POST /tasks/t1/complete": () => ({ json: {} }) });
  const done = vi.fn();
  renderApp(<TaskForm task={TASK} onDone={done} />);
  const sent = async () => {
    await waitFor(() => expect(done).toHaveBeenCalled());
    return calls.find((c) => c.method === "POST")?.body;
  };
  return { user: userEvent.setup(), sent };
}

describe("Zadanie z punktu kontrolnego", () => {
  it("pokazuje poprawki „było, będzie” i przyjmuje wszystkie", async () => {
    const { user, sent } = draw();
    const list = screen.getByRole("region", { name: "Proponowane poprawki" });
    expect(within(list).getByText("120")).toBeInTheDocument();
    expect(within(list).getByText("123")).toBeInTheDocument();
    expect(within(list).getByText("(puste)")).toBeInTheDocument();
    expect(screen.getByText("Publikacja „Ogłoś”")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Przyjmij poprawki" }));
    expect(await sent()).toEqual({ decision: "approve", text: "", values: { accept: ["c1", "c2"] } });
  });

  it("przyjmuje tylko wybrane", async () => {
    const { user, sent } = draw();
    await user.click(screen.getByRole("checkbox", { name: "Przyjmij: Faktura, Termin" }));
    await user.click(screen.getByRole("button", { name: "Przyjmij wybrane (1)" }));
    expect(await sent()).toEqual({ decision: "approve", text: "", values: { accept: ["c1"] } });
  });

  it("idzie dalej bez zmian", async () => {
    const { user, sent } = draw();
    await user.click(screen.getByRole("button", { name: "Dalej bez zmian" }));
    expect(await sent()).toEqual({ decision: "approve", text: "", values: { accept: [] } });
  });

  it("odrzuca proces dopiero z powodem i po potwierdzeniu", async () => {
    const { user, sent } = draw();
    await user.click(screen.getByRole("button", { name: "Odrzuć proces" }));
    expect(screen.getByText("Napisz, dlaczego odrzucasz proces.")).toBeInTheDocument();
    await user.type(screen.getByRole("textbox"), "Zła faktura");
    await user.click(screen.getByRole("button", { name: "Odrzuć proces" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Odrzuć proces" }));
    expect(await sent()).toEqual({ decision: "reject", text: "Zła faktura" });
  });
});

describe("Stan linii i przebiegu", () => {
  it("wynika ze zdarzenia punktu", () => {
    expect(lineState({ status: "running" }, true)).toBe("checking");
    expect(lineState({ status: "waiting" }, true)).toBe("human");
    expect(lineState({ status: "done" }, false)).toBe("passed");
    expect(lineState({ status: "done", corrected: true }, false)).toBe("corrected");
    expect(lineState({ status: "rejected" }, false)).toBe("rejected");
    expect(statusKey({ status: "waiting_time", waiting_checkpoint: true })).toBe("run.status.waiting_checkpoint");
  });
});
