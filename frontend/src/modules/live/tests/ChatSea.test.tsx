// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { AgentSummary } from "@/modules/agents/agentsApi";
import { mockApi } from "@/test/utils";
import { ChatSea } from "../ChatSea";
import { readChatSea, saveChatSea } from "../liveSettings";

const AGENT = { id: "a1", name: "Analityk", avatar: { color: "teal", variant: 1 }, model: "sonnet", skill_count: 1, tool_count: 2, knowledge_count: 0, memory_mode: "remember" } as unknown as AgentSummary;
const snapshot = (convId: string | null) => ({ kind: "snapshot", t: "", runs: [{ run_id: "r1", agent_id: "a1", agent_name: "Analityk", avatar: { color: "teal" }, parent_run_id: null, conversation_id: convId, status: "running", t: "" }], slots: { used: 1, limit: 3 }, queued: 0, last_hour: { runs: 1, failed: 0, avg_ms: null, cost_usd: 0 } });
const sse = (o: unknown) => `data: ${JSON.stringify(o)}\n\n`;

describe("Scena w czacie", () => {
  it("otwiera się dla aktywnego uruchomienia tej rozmowy", async () => {
    mockApi({ "GET /live/stream": () => ({ text: sse(snapshot("c1")) }) });
    render(<ChatSea agent={AGENT} conversationId="c1" />);
    await waitFor(() => expect(screen.getByTestId("chat-sea")).toHaveAttribute("data-open", "1"));
  });

  it("zostaje zwinięta, gdy aktywne jest uruchomienie innej rozmowy", async () => {
    mockApi({ "GET /live/stream": () => ({ text: sse(snapshot("inna")) }) });
    render(<ChatSea agent={AGENT} conversationId="c1" />);
    await new Promise((r) => setTimeout(r, 300));
    expect(screen.getByTestId("chat-sea")).toHaveAttribute("data-open", "0");
  });
});

describe("Scena po przełączeniu rozmowy", () => {
  it("pokazuje ośmiornicę rozmowy, do której się wraca", async () => {
    const width = vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(800);
    const height = vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(120);
    mockApi({ "GET /live/stream": () => ({ text: sse(snapshot("c2")) }) });
    const view = render(<ChatSea agent={AGENT} conversationId="c1" />);
    const scene = () => screen.getByTestId("sea-scene");
    await new Promise((r) => setTimeout(r, 100));
    expect(scene().querySelector("svg")).toBeNull();
    view.rerender(<ChatSea agent={AGENT} conversationId="c2" />);
    await waitFor(() => expect(scene().querySelector("svg")).not.toBeNull());
    width.mockRestore();
    height.mockRestore();
  });
});

describe("Preferencja sceny w czacie", () => {
  it("jest osobna dla konta, bez własnego wyboru bierze dawny wspólny", () => {
    saveChatSea(false);
    expect(readChatSea("u1")).toBe(false);
    saveChatSea(true, "u1");
    expect(readChatSea("u1")).toBe(true);
    expect(readChatSea("u2")).toBe(false);
    localStorage.clear();
  });


  it("domyślnie włączona, zapis w localStorage", () => {
    expect(readChatSea()).toBe(true);
    saveChatSea(false);
    expect(localStorage.getItem("abpm.chat.sea")).toBe("0");
    expect(readChatSea()).toBe(false);
  });
});
