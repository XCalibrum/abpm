// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ADMIN, mockApi, renderApp } from "@/test/utils";
import { TaskForm } from "../TaskForm";
import type { HumanTask } from "../runsApi";

const TASK: HumanTask = {
  id: "t1",
  run_id: "r1",
  step_id: "s1",
  kind: "manual",
  title: "Sprawdź wniosek",
  body: "",
  final: false,
  status: "open",
  created_at: "",
  form: { sections: [{ title: "", columns: 1, fields: [{ key: "kwota", label: "Kwota", type: "number", required: true, help: "", options: [] }] }] },
  assistant: { agent_id: "a1", name: "Doradca", color: "teal" },
  draft: {},
  proposals: [{ id: "p1", status: "pending", changes: [{ field: "Kwota", before: "", after: "1500" }] }],
};

const CONVERSATION = { id: "c1", agent_id: "a1", title: "Zadanie", favorite: false, created_at: "", updated_at: "", messages: [], pending_attachments: [] };

describe("Asystent zadania manualnego", () => {
  it("pokazuje dokładnie, co się zmieni, i wpisuje dopiero po zgodzie", async () => {
    const user = userEvent.setup();
    const accepted: HumanTask = { ...TASK, draft: { rev: 1, values: { kwota: "1500" }, agent: { values: { kwota: 1 } } }, proposals: [{ ...TASK.proposals![0]!, status: "accepted" }] };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "POST /tasks/t1/conversation": () => ({ json: CONVERSATION }),
      "POST /tasks/t1/proposals/p1": () => ({ json: accepted }),
      "PATCH /tasks/t1/draft": () => ({ json: accepted }),
    });
    renderApp(<TaskForm task={TASK} onDone={vi.fn()} />);
    expect(screen.getByLabelText(/Kwota/)).toHaveValue(null);
    expect(screen.getByText("Czeka na Twoją zgodę: 1")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Asystent: Doradca/ }));
    const panel = await screen.findByRole("complementary", { name: "Asystent: Doradca" });
    const card = within(panel).getByRole("region", { name: "Asystent chce zmienić formularz" });
    expect(card).toHaveTextContent("Kwota");
    expect(card).toHaveTextContent("Jest: (puste)");
    expect(card).toHaveTextContent("Będzie: 1500");
    expect(screen.getByLabelText(/Kwota/)).toHaveValue(null);

    await user.click(within(card).getByRole("button", { name: "Zgadzam się, wpisz" }));
    await waitFor(() => expect(screen.getByLabelText(/Kwota/)).toHaveValue(1500));
    expect(calls.find((c) => c.path === "/tasks/t1/proposals/p1")?.body).toEqual({ accept: true });
    expect(within(panel).queryByRole("region", { name: "Asystent chce zmienić formularz" })).toBeNull();
  });

  it("przy ocenie też jest czat, ale tylko do czytania", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /me": () => ({ json: ADMIN }), "POST /tasks/t1/conversation": () => ({ json: CONVERSATION }) });
    renderApp(<TaskForm task={{ ...TASK, kind: "review", proposals: [] }} onDone={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: /Asystent: Doradca/ }));

    const panel = await screen.findByRole("complementary", { name: "Asystent: Doradca" });
    expect(await within(panel).findByText(/decyzję podejmujesz Ty/)).toBeInTheDocument();
  });

  it("zapisuje w szkicu to, co wpisuje człowiek", async () => {
    const user = userEvent.setup();
    const calls = mockApi({ "GET /me": () => ({ json: ADMIN }), "PATCH /tasks/t1/draft": () => ({ json: TASK }) });
    renderApp(<TaskForm task={TASK} onDone={vi.fn()} />);
    await user.type(screen.getByLabelText(/Kwota/), "42");
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ values: { kwota: "42" }, records: {} }), { timeout: 3000 });
  });

  it("pozwala wybrać innego agenta, gdy krok nie ma własnego", async () => {
    const user = userEvent.setup();
    const other = { agent_id: "a9", name: "Analityk", color: "blue" };
    const calls = mockApi({
      "GET /me": () => ({ json: ADMIN }),
      "GET /tasks/t1/assistant": () => ({ json: { agent: null, total: 2 } }),
      "GET /tasks/t1/assistant/agents": () => ({ json: { items: [other], total: 1 } }),
      "POST /tasks/t1/conversation": () => ({ json: { ...CONVERSATION, agent_id: "a9" } }),
    });
    renderApp(<TaskForm task={{ ...TASK, assistant: null, proposals: [] }} onDone={vi.fn()} />);
    await user.click(await screen.findByRole("button", { name: "Wybierz agenta do pomocy" }));
    await user.click(await screen.findByRole("radio", { name: /Analityk/ }));
    expect(await screen.findByRole("complementary", { name: "Asystent: Analityk" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Asystent: Analityk" })).toBeInTheDocument();
    await waitFor(() => expect(calls.find((c) => c.method === "POST" && c.path === "/tasks/t1/conversation")?.body).toEqual({ agent_id: "a9" }));
  });

  it("ośmiornica w rogu otwiera rozmowę z agentem zadania i znika, gdy panel jest otwarty", async () => {
    const user = userEvent.setup();
    mockApi({ "GET /me": () => ({ json: ADMIN }), "POST /tasks/t1/conversation": () => ({ json: CONVERSATION }) });
    renderApp(<TaskForm task={TASK} onDone={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: "Poproś agenta o pomoc w tym zadaniu" }));
    expect(await screen.findByRole("complementary", { name: "Asystent: Doradca" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Poproś agenta o pomoc w tym zadaniu" })).toBeNull();
  });
});
