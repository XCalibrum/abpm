// SPDX-License-Identifier: LicenseRef-ABPM
/** Ekran, który zapisuje od razu, po obcej treści: „Zapisz” i „Anuluj” w panelu, zapis żądaniem człowieka. */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, describe, expect, it } from "vitest";
import { api as request } from "@/shared/api";
import { textField, useAssistantForm } from "@/shared/assistantForm";
import { mockApi, renderApp } from "@/test/utils";
import { rememberAgent } from "../choice";
import { ScreenAssistant } from "../ScreenAssistant";

const AGENT = { agent_id: "a1", name: "Pomocnik", color: "blue" };
const CONV = { id: "c1", agent_id: "a1", title: "Nowa rozmowa", favorite: false, created_at: "", updated_at: "", messages: [], pending_attachments: [] };
const ASK = {
  id: "q1",
  op: "fill",
  status: "pending",
  object: "Ola",
  items: [],
  message: "",
  path: "/config/users/u1",
  fields: [{ key: "display_name", label: "Nazwa wyświetlana", before: "Ola", after: "Ola Nowa" }],
  values: { display_name: "Ola Nowa" },
  before: { display_name: "Ola" },
};

function User() {
  const [name, setName] = useState("Ola");
  const patch = (next: string) => void request("/users/u1", { method: "PATCH", body: { display_name: next } }).then(() => setName(next), () => undefined);
  useAssistantForm({ saves: true, fields: [textField("display_name", "Nazwa wyświetlana", name, patch)] });
  return (
    <main>
      <h1>Ola</h1>
      <p>teraz: {name}</p>
    </main>
  );
}

function api(over: Record<string, Parameters<typeof mockApi>[0][string]> = {}, ask: Record<string, unknown> = ASK) {
  let answered = false;
  return mockApi({
    "GET /view-assistant/agents": () => ({ json: { items: [AGENT], total: 1 } }),
    "POST /view-assistant/conversations": () => ({ json: CONV }),
    "GET /conversations/c1": () => ({ json: CONV }),
    "GET /view-assistant/conversations/c1/actions": () => ({ json: { pending: [], changes: [], confirms: answered ? [] : [ask] } }),
    "POST /view-assistant/actions/q1/confirm": (body) => {
      answered = true;
      return { json: { ...ask, status: (body as { accept: boolean }).accept ? "done" : "rejected" } };
    },
    "PATCH /users/u1": () => ({ json: {} }),
    ...over,
  });
}

async function open(route = "/config/users/u1") {
  const user = userEvent.setup();
  renderApp(
    <>
      <User />
      <ScreenAssistant />
    </>,
    { route },
  );
  await user.click(await screen.findByRole("button", { name: "Czat z agentem na tym ekranie" }));
  const card = await screen.findByRole("region", { name: "Zapisać? (Ola)" });
  return { user, card };
}

beforeEach(() => {
  document.cookie = "abpm_view_agents=; max-age=0; path=/";
  rememberAgent("config/users", "a1");
});

describe("zapis czekający na przycisk", () => {
  it("pokazuje, co było i co będzie, a po „Zapisz” ekran wysyła zapis", async () => {
    const calls = api();
    const { user, card } = await open();
    expect(card).toHaveTextContent("Było: Ola");
    expect(card).toHaveTextContent("Będzie: Ola Nowa");
    expect(calls.some((c) => c.method === "PATCH")).toBe(false);
    await user.click(within(card).getByRole("button", { name: "Zapisz" }));
    expect(await screen.findByText("teraz: Ola Nowa")).toBeInTheDocument();
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ display_name: "Ola Nowa" });
    expect(await screen.findByText("Zmienione i zapisane")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Zapisać? (Ola)" })).not.toBeInTheDocument();
  });

  it("„Anuluj” nic nie zapisuje", async () => {
    const calls = api();
    const { user, card } = await open();
    await user.click(within(card).getByRole("button", { name: "Anuluj" }));
    await waitFor(() => expect(card).not.toBeInTheDocument());
    expect(calls.find((c) => c.path === "/view-assistant/actions/q1/confirm")?.body).toEqual({ accept: false });
    expect(calls.some((c) => c.method === "PATCH")).toBe(false);
  });

  it("odmowa serwera przy zapisie zostaje w panelu", async () => {
    let failed: Record<string, unknown> | null = null;
    const calls = api({
      "GET /view-assistant/conversations/c1/actions": () => ({ json: { pending: [], changes: [], confirms: [failed ?? ASK] } }),
      "PATCH /users/u1": () => ({ status: 403, json: { error: { code: "identity.forbidden", message: "Nie masz uprawnień." } } }),
      "POST /view-assistant/actions/q1/failed": (body) => {
        failed = { ...ASK, status: "conflict", message: (body as { message: string }).message };
        return { json: failed };
      },
    });
    const { user, card } = await open();
    await user.click(within(card).getByRole("button", { name: "Zapisz" }));
    expect(await within(await screen.findByRole("region", { name: "Zapisać? (Ola)" })).findByRole("button", { name: "Zamknij" })).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/view-assistant/actions/q1/failed")?.body).toEqual({ message: "Nie zapisano wszystkiego: Nie masz uprawnień." });
    expect(screen.queryByText("Zmienione i zapisane")).not.toBeInTheDocument();
  });

  it.each([
    ["inny ekran", { ...ASK, path: "/config/users/u2" }, "Otwórz ekran „Ola” i kliknij jeszcze raz."],
    ["zmienione pole", { ...ASK, before: { display_name: "Inna" } }, "Te pola zmieniły się"],
  ])("nie zatwierdza, gdy to %s", async (_name, ask, message) => {
    const calls = api({}, ask);
    const { user, card } = await open();
    await user.click(within(card).getByRole("button", { name: "Zapisz" }));
    expect(await within(card).findByRole("alert")).toHaveTextContent(message);
    expect(calls.some((c) => c.path === "/view-assistant/actions/q1/confirm" || c.method === "PATCH")).toBe(false);
  });
});
