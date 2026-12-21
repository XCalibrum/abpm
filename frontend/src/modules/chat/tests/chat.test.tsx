// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { Markdown } from "@/shared/markdown";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";
import type { ConversationDetail, RunItem } from "../chatApi";

const AGENT = { id: "a1", name: "Analityk", role: "Analityk biznesowy", avatar: { color: "teal", variant: 1 }, model: null, skills: [], tool_count: 1, memory_mode: "remember", version: 1, updated_at: "", spec: {}, resolved_tools: [], resolved_mcp: [] };
const RUN: RunItem = { id: "r1", agent_id: "a1", conversation_id: "c1", status: "running", prompt: "Sprawdź zgłoszenie ABC-1", result_text: null, error: null, model: "sonnet", runtime_version: "2.1.330", cost_usd: null, num_turns: null, created_at: "2026-11-23T10:00:00Z", started_at: "2026-11-23T10:00:00Z", finished_at: null, attachments: [] };
const DONE: RunItem = { ...RUN, status: "succeeded", result_text: "Zgłoszenie **ABC-1** jest gotowe: https://jira.example.com/browse/ABC-1", cost_usd: 0.0123, num_turns: 3, finished_at: "2026-11-23T10:00:07Z" };
const CATALOG = { items: [{ name: "jira__get_issue", title: "Pobierz zgłoszenie", service_name: "Jira", description: "", read_only: true, service_id: "s1", operation: "get_issue", input_schema: {} }], builtins: [], server_url: "" };
const SSE = [
  { kind: "tool_use", seq: 2, data: { id: "t1", name: "mcp__abpm__jira__get_issue", input: { key: "ABC-1" } } },
  { kind: "tool_result", seq: 3, data: { tool_use_id: "t1", is_error: false, text: "{}" } },
  { kind: "text_delta", data: { text: "Zgłoszenie " } },
  { kind: "text_delta", data: { text: "jest gotowe" } },
  { kind: "status", data: { status: "succeeded", error: null } },
]
  .map((e) => `data: ${JSON.stringify(e)}\n\n`)
  .join("");

function conv(messages: RunItem[], pending: ConversationDetail["pending_attachments"] = []): ConversationDetail {
  return { id: "c1", agent_id: "a1", title: "Sprawdź zgłoszenie ABC-1", favorite: false, created_at: "", updated_at: "", messages, pending_attachments: pending };
}

function api(extra: Record<string, Handler> = {}) {
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /agents/a1": () => ({ json: AGENT }),
    "GET /agents/a1/conversations": () => ({ json: { items: [] } }),
    "GET /mcp/tools": () => ({ json: CATALOG }),
    "GET /runs/r1": () => ({ json: { ...DONE, events: [{ seq: 2, kind: "tool_use", data: { id: "t1", name: "mcp__abpm__jira__get_issue", input: {} } }, { seq: 3, kind: "tool_result", data: { tool_use_id: "t1", is_error: false, text: "{}" } }] } }),
    "GET /runs/r1/artifacts": () => ({ json: { items: [{ id: "f1", run_id: "r1", kind: "file", name: "raport.md", location: "raport.md", size: 10 }] } }),
    ...extra,
  });
}

describe("Czat z agentem", () => {
  it("pierwsza wiadomość zakłada rozmowę, odpowiedź płynie na żywo, potem wynik z narzędziami i plikami", async () => {
    let detail = conv([]);
    const calls = api({
      "POST /agents/a1/conversations": () => ({ status: 201, json: conv([]) }),
      "POST /conversations/c1/messages": () => {
        detail = conv([RUN]);
        return { status: 201, json: RUN };
      },
      "GET /conversations/c1": () => ({ json: detail }),
      "GET /runs/r1/stream": () => {
        detail = conv([DONE]);
        return { text: SSE };
      },
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/agents/a1/chat" });
    const crumbs = await screen.findByRole("navigation", { name: "Ścieżka" });
    await waitFor(() => expect(within(crumbs).getAllByRole("link").map((l) => l.textContent)).toEqual(["Agenci", "Analityk"]));

    await user.type(screen.getByLabelText("Wiadomość do agenta"), "Sprawdź zgłoszenie ABC-1{Enter}");
    const answer = await screen.findByText(/jest gotowe:/);
    expect(answer.closest("p")).toHaveTextContent("Zgłoszenie ABC-1 jest gotowe: https://jira.example.com/browse/ABC-1");
    expect(screen.getByRole("link", { name: "https://jira.example.com/browse/ABC-1" })).toHaveAttribute("rel", "noopener noreferrer");
    expect(within(screen.getByRole("list", { name: "Użyte narzędzia" })).getByText("Jira · Pobierz zgłoszenie")).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: /raport\.md/ })).toHaveAttribute("href", "/api/artifacts/f1/download");
    expect(calls.find((c) => c.method === "POST" && c.path === "/conversations/c1/messages")?.body).toEqual({ text: "Sprawdź zgłoszenie ABC-1", attachment_ids: [] });
    expect(screen.getByLabelText("Wiadomość do agenta")).toHaveValue("");
    expect(screen.queryByTestId("run-meta")).not.toBeInTheDocument(); // szczegóły tylko w widoku zaawansowanym
  });

  it("błąd uruchomienia pokazuje komunikat; widok zaawansowany pokazuje model, tury i koszt", async () => {
    localStorage.setItem("abpm.advanced", "1");
    const failed = { ...DONE, id: "r1", status: "failed" as const, result_text: null, error: "Zaloguj Claude CLI na serwerze XBPM poleceniem: claude login." };
    api({ "GET /conversations/c1": () => ({ json: conv([failed, { ...DONE, id: "r2", prompt: "Druga" }]) }), "GET /runs/r2": () => ({ json: { ...DONE, events: [] } }), "GET /runs/r2/artifacts": () => ({ json: { items: [] } }) });
    renderApp(<App />, { route: "/agents/a1/chat/c1" });
    expect(await screen.findByRole("alert")).toHaveTextContent("claude login");
    const metas = await screen.findAllByTestId("run-meta");
    expect(metas[1]).toHaveTextContent("sonnet · 3 tur · 7 s · $0.0123 · CLI 2.1.330");
  });

  it("załącznik trafia na listę oczekujących i jest wysyłany z wiadomością", async () => {
    let detail = conv([]);
    const att = { id: "f9", name: "wymagania.pdf", size: 3, content_type: "application/pdf", run_id: null };
    const calls = api({
      "GET /agents/a1": () => ({ json: { ...AGENT, effective_builtin: [{ key: "files_read", via: [] }] } }),
      "GET /conversations/c1": () => ({ json: detail }),
      "POST /conversations/c1/attachments": () => {
        detail = conv([], [att]);
        return { status: 201, json: att };
      },
      "POST /conversations/c1/messages": () => {
        detail = conv([{ ...DONE, attachments: [{ ...att, run_id: "r1" }] }]);
        return { status: 201, json: DONE };
      },
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/agents/a1/chat/c1" });
    await user.upload(await screen.findByLabelText("Dołącz plik", { selector: "input" }), new File(["pdf"], "wymagania.pdf", { type: "application/pdf" }));
    expect(await screen.findByRole("button", { name: "Usuń załącznik wymagania.pdf" })).toBeInTheDocument();
    await user.type(screen.getByLabelText("Wiadomość do agenta"), "Przeanalizuj{Enter}");
    await waitFor(() => expect(calls.find((c) => c.path === "/conversations/c1/messages")?.body).toEqual({ text: "Przeanalizuj", attachment_ids: ["f9"] }));
    expect(calls.find((c) => c.path === "/conversations/c1/attachments")?.body).toBeInstanceOf(FormData);
  });

  it("„Przerwij” wysyła anulowanie trwającej odpowiedzi", async () => {
    const calls = api({
      "GET /conversations/c1": () => ({ json: conv([RUN]) }),
      "GET /runs/r1/stream": () => ({ text: "" }),
      "POST /runs/r1/cancel": () => ({ status: 202, json: { status: "cancelling" } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/agents/a1/chat/c1" });
    await user.click(await screen.findByRole("button", { name: "Przerwij" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/runs/r1/cancel")).toBe(true));
  });
});

describe("Markdown", () => {
  it("renderuje listy, pogrubienie, kod i bezpieczne linki; nie wykonuje HTML", () => {
    render(<Markdown text={"# Wynik\n- **ważne**\n- `kod`\n\n[raport](https://ex.com/r) i [zły](javascript:alert(1)) <img src=x onerror=alert(1)>\n```\nx < y\n```"} />);
    expect(screen.getByText("ważne").tagName).toBe("STRONG");
    expect(screen.getByText("kod").tagName).toBe("CODE");
    expect(screen.getByRole("link", { name: "raport" })).toHaveAttribute("href", "https://ex.com/r");
    expect(screen.queryByRole("link", { name: "zły" })).not.toBeInTheDocument();
    expect(document.querySelector("img")).toBeNull();
    expect(screen.getByText("x < y").tagName).toBe("PRE");
  });

  it("odnośnik do ekranu XBPM prowadzi wewnątrz aplikacji, adres z dwoma ukośnikami nie jest linkiem", () => {
    render(<Markdown text={"Gotowe: [Kursy NBP](/config/services/s1) oraz [obcy](//zly.example.com/x)"} />);
    const link = screen.getByRole("link", { name: "Kursy NBP" });
    expect(link).toHaveAttribute("href", "/config/services/s1");
    expect(link).not.toHaveAttribute("target");
    expect(screen.queryByRole("link", { name: "obcy" })).not.toBeInTheDocument();
  });

  it("ikona agenta daje podsumowanie, a historia rozmów jest zwijana i zapamiętana", async () => {
    localStorage.removeItem("abpm.chat.history");
    api({
      "GET /agents/a1": () => ({ json: { ...AGENT, model: "sonnet", skill_count: 2, spec: { description: "Analizuje zgłoszenia", goal: "Szybko klasyfikować", skills: [] } } }),
      "GET /agents/a1/conversations": () => ({ json: { items: [{ id: "c1", agent_id: "a1", title: "Pierwsza rozmowa", favorite: false, created_at: "", updated_at: "" }] } }),
      "GET /conversations/c1": () => ({ json: conv([]) }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/agents/a1/chat/c1" });
    const info = await screen.findByRole("tooltip", { hidden: true });
    expect(screen.getByRole("button", { name: "Podsumowanie agenta" })).toHaveAttribute("aria-describedby", info.id);
    expect(info).toHaveTextContent("Analizuje zgłoszenia");
    expect(info).toHaveTextContent("Model: sonnet");
    expect(info).toHaveTextContent("Skille: 2");

    expect(await screen.findByRole("link", { name: "Pierwsza rozmowa" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Ukryj historię rozmów" }));
    expect(screen.queryByRole("link", { name: "Pierwsza rozmowa" })).not.toBeInTheDocument();
    expect(localStorage.getItem("abpm.chat.history")).toBe("0");
    await user.click(screen.getByRole("button", { name: "Pokaż historię rozmów" }));
    expect(await screen.findByRole("link", { name: "Pierwsza rozmowa" })).toBeInTheDocument();
  });
});

describe("Elementy utworzone w rozmowie", () => {
  const ITEMS = [
    { type: "service", id: "s1", title: "Kursy NBP", link: "/config/services/s1" },
    { type: "agent", id: "g1", title: "Analityk kursów", link: "/agents/g1" },
  ];

  it("panel pokazuje elementy z odnośnikami do ich ekranów", async () => {
    api({
      "GET /conversations/c1": () => ({ json: conv([DONE]) }),
      "GET /conversations/c1/builder-items": () => ({ json: { items: ITEMS } }),
      "GET /runs/r1": () => ({ json: { ...DONE, events: [] } }),
    });
    renderApp(<App />, { route: "/agents/a1/chat/c1" });
    const table = await screen.findByRole("table", { name: "Utworzone w tej rozmowie" });
    expect(within(table).getByRole("link", { name: "Kursy NBP" })).toHaveAttribute("href", "/config/services/s1");
    expect(within(table).getByRole("link", { name: "Analityk kursów" })).toHaveAttribute("href", "/agents/g1");
    expect(within(table).getByText("Usługa")).toBeInTheDocument();
  });

  it("bez elementów panel się nie pojawia", async () => {
    api({
      "GET /conversations/c1": () => ({ json: conv([DONE]) }),
      "GET /conversations/c1/builder-items": () => ({ json: { items: [] } }),
      "GET /runs/r1": () => ({ json: { ...DONE, events: [] } }),
    });
    renderApp(<App />, { route: "/agents/a1/chat/c1" });
    await screen.findByText(/jest gotowe/);
    expect(screen.queryByText("Utworzone w tej rozmowie")).not.toBeInTheDocument();
  });
});

describe("Historia i ulubione rozmowy", () => {
  const LIST = [
    { id: "c1", agent_id: "a1", title: "Pierwsza rozmowa", favorite: false, created_at: "", updated_at: "2026-12-01T10:00:00Z" },
    { id: "c2", agent_id: "a1", title: "Raport kwartalny", favorite: true, created_at: "", updated_at: "2026-12-02T10:00:00Z" },
  ];

  it("panel historii jest po prawej, przycisk ukrywania zostaje skrajnie po prawej w nagłówku, a rozmowa ma gwiazdkę i zmianę tytułu", async () => {
    localStorage.removeItem("abpm.chat.history");
    const calls = api({
      "GET /agents/a1/conversations": () => ({ json: { items: LIST, total: 2 } }),
      "GET /conversations/c1": () => ({ json: conv([]) }),
      "PATCH /conversations/c1": (b) => ({ json: { ...LIST[0], ...(b as object) } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/agents/a1/chat/c1" });
    const panel = await screen.findByRole("navigation", { name: "Rozmowy" });
    const main = screen.getByRole("list", { name: "Wiadomości" });
    expect(main.compareDocumentPosition(panel) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy(); // panel po treści = po prawej
    expect(calls.find((c) => c.path.startsWith("/agents/a1/conversations"))?.path).toContain("limit=8");
    const toggle = () => screen.getByRole("button", { name: /historię rozmów/ });
    const actions = toggle().parentElement!;
    expect(actions.lastElementChild).toBe(toggle());
    await user.click(toggle());
    expect(screen.queryByRole("navigation", { name: "Rozmowy" })).not.toBeInTheDocument();
    expect(toggle().parentElement!.lastElementChild).toBe(toggle());
    await user.click(toggle());

    await user.click(await screen.findByRole("button", { name: "Dodaj do ulubionych: Pierwsza rozmowa" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH" && c.path === "/conversations/c1")?.body).toEqual({ favorite: true }));
    await user.click(screen.getByRole("button", { name: "Zmień tytuł: Pierwsza rozmowa" }));
    const field = screen.getByLabelText("Tytuł rozmowy");
    await user.clear(field);
    await user.type(field, "Nowy tytuł{Enter}");
    await waitFor(() => expect(calls.filter((c) => c.method === "PATCH").at(-1)?.body).toEqual({ title: "Nowy tytuł" }));
  });

  it("ikona ulubionych otwiera okno z oznaczonymi rozmowami agenta", async () => {
    api({
      "GET /agents/a1/conversations": () => ({ json: { items: LIST, total: 2 } }),
      "GET /agents/a1/conversations?favorite=true": () => ({ json: { items: [LIST[1]], total: 1 } }),
      "GET /conversations/c1": () => ({ json: conv([]) }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/agents/a1/chat/c1" });
    await user.click(await screen.findByRole("button", { name: "Ulubione rozmowy" }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByRole("link", { name: /Raport kwartalny/ })).toHaveAttribute("href", "/agents/a1/chat/c2");
    expect(within(dialog).queryByText("Pierwsza rozmowa")).not.toBeInTheDocument();
  });

  it("pełna lista rozmów: szukanie, usuwanie po potwierdzeniu", async () => {
    let list = [...LIST];
    const calls = api({
      "GET /agents/a1/conversations": () => ({ json: { items: list, total: list.length } }),
      "DELETE /conversations/c1": () => ((list = list.filter((c) => c.id !== "c1")), { status: 204 }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/agents/a1/chats" });
    expect(await screen.findByRole("link", { name: "Raport kwartalny" })).toBeInTheDocument();
    await user.type(screen.getByLabelText("Szukaj w tytułach"), "Pierw");
    await waitFor(() => expect(calls.some((c) => c.path.includes("q=Pierw"))).toBe(true));
    await user.click(screen.getByRole("button", { name: "Usuń rozmowę: Pierwsza rozmowa" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Usuń" }));
    await waitFor(() => expect(screen.queryByRole("link", { name: "Pierwsza rozmowa" })).not.toBeInTheDocument());
  });

  it("pełna lista rozmów: tagi dodawane z podpowiedzią, usuwane krzyżykiem i filtr tagów w zwijanym pasku", async () => {
    let list = LIST.map((c) => ({ ...c, tags: c.id === "c2" ? ["pilne"] : [] }));
    const calls = api({
      "GET /agents/a1/conversations": () => ({ json: { items: list, total: list.length } }),
      "GET /conversation-tags?agent_id=a1": () => ({ json: { items: [{ tag: "pilne", count: 1 }] } }),
      "GET /conversation-tags": () => ({ json: { items: [{ tag: "pilne", count: 1 }, { tag: "Klient A", count: 3 }] } }),
      "PATCH /conversations/c1": (b) => {
        list = list.map((c) => (c.id === "c1" ? { ...c, tags: (b as { tags: string[] }).tags } : c));
        return { json: list[0] };
      },
      "PATCH /conversations/c2": (b) => {
        list = list.map((c) => (c.id === "c2" ? { ...c, tags: (b as { tags: string[] }).tags } : c));
        return { json: list[1] };
      },
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/agents/a1/chats" });
    expect(await screen.findByText("#pilne")).toBeInTheDocument();
    // podpowiedź z tagów tej osoby, wpisana inną wielkością liter przyjmuje istniejącą pisownię
    await user.click(screen.getByRole("button", { name: "Dodaj tag: Pierwsza rozmowa" }));
    const field = screen.getByLabelText("Nowy tag");
    expect([...document.querySelectorAll(`#${CSS.escape(field.getAttribute("list") ?? "")} option`)].map((o) => o.getAttribute("value"))).toEqual(["pilne", "Klient A"]);
    await user.type(field, "klient a{Enter}");
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH" && c.path === "/conversations/c1")?.body).toEqual({ tags: ["Klient A"] }));
    expect(await screen.findByText("#Klient A")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Usuń tag pilne z rozmowy Raport kwartalny" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH" && c.path === "/conversations/c2")?.body).toEqual({ tags: [] }));
    // filtr tagów jest schowany pod przyciskiem „Filtry” i podsumowany na nim
    expect(screen.queryByRole("group", { name: "Tagi" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Filtry" }));
    await user.click(within(screen.getByRole("group", { name: "Tagi" })).getByRole("button", { name: /#pilne/ }));
    await waitFor(() => expect(calls.some((c) => c.path.startsWith("/agents/a1/conversations") && c.path.includes("tag=pilne"))).toBe(true));
    expect(screen.getByRole("button", { name: "Filtry: #pilne" })).toBeInTheDocument();
  });

  it("agent bez skilla z odczytem plików nie dostaje przycisku załącznika, model i kontekst są pod polem", async () => {
    api({
      "GET /agents/a1/conversations": () => ({ json: { items: [], total: 0 } }),
      "GET /conversations/c1": () => ({ json: { ...conv([DONE]), can_read_files: false, context: { model: "sonnet", runtime: "claude-cli", used: 20000, window: 200000 } } }),
      "GET /runs/r1": () => ({ json: { ...DONE, events: [] } }),
    });
    renderApp(<App />, { route: "/agents/a1/chat/c1" });
    expect(screen.queryByRole("button", { name: "Dołącz plik" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Dołącz plik", { selector: "input" })).not.toBeInTheDocument();
    expect(await screen.findByTestId("chat-context")).toHaveTextContent("Model: sonnet · kontekst 20k z 200k (10%)");
  });

  it("obraz z wyniku agenta jest pokazany pod odpowiedzią przez bezpieczny podgląd", async () => {
    api({
      "GET /agents/a1/conversations": () => ({ json: { items: [], total: 0 } }),
      "GET /conversations/c1": () => ({ json: conv([DONE]) }),
      "GET /runs/r1": () => ({ json: { ...DONE, events: [] } }),
      "GET /runs/r1/artifacts": () => ({ json: { items: [{ id: "g1", run_id: "r1", kind: "file", name: "wykres.svg", location: "wykres.svg", size: 10 }] } }),
    });
    renderApp(<App />, { route: "/agents/a1/chat/c1" });
    expect(await screen.findByRole("img", { name: "wykres.svg" })).toHaveAttribute("src", "/api/artifacts/g1/preview");
  });
});
