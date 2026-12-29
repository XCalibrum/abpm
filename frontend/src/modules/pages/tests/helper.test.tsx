// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";
import { newComponent } from "../pagesApi";

const text = (id: string, value: string) => ({ ...newComponent("markdown", []), id, title: value, text: value });
const PAGE = { id: "p1", name: "Wizyty", description: "", version: 0, published_version: null, has_unpublished_changes: true, parent_id: null, in_menu: true, folder_id: null, can_edit: true, revision: "r1", components: [text("t", "Stary tekst")] };
const AGENT = { agent_id: "page_helper", name: "Pomocnik stron", color: "violet" };
const CONV = { id: "c1", agent_id: "h1", title: "Strona: Wizyty", favorite: false, created_at: "", updated_at: "", pending_attachments: [] };
const RUN = { id: "r1", agent_id: "h1", conversation_id: "c1", prompt: "Zmień", result_text: null, error: null, model: null, runtime_version: null, cost_usd: null, num_turns: null, created_at: "", started_at: null, finished_at: null };

/** Atrapa serwera: agent po otwarciu bramki `release` zmienia szkic i kończy odpowiedź. */
function server(extra: Record<string, Handler> = {}) {
  let current: Record<string, unknown> = PAGE;
  let status: "none" | "running" | "succeeded" = "none";
  let release = () => undefined as void;
  let revision = 1;
  const gate = new Promise<void>((done) => (release = done));
  const save: Handler = (body) => {
    current = { ...current, ...(body as object), revision: `r${++revision}` };
    return { json: current };
  };
  const conv = () => ({ json: { ...CONV, messages: status === "none" ? [] : [{ ...RUN, status, result_text: status === "succeeded" ? "Gotowe" : null }] } });
  const calls = mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /objects": () => ({ json: { items: [], total: 0 } }),
    "GET /pages/p1": () => ({ json: current }),
    "PUT /pages/p1": save,
    "GET /page-helper": () => ({ json: { agent: AGENT, busy: false } }),
    "POST /page-helper/p1": conv,
    "GET /conversations/c1": conv,
    "POST /conversations/c1/messages": () => {
      status = "running";
      return { status: 201, json: { ...RUN, status } };
    },
    "GET /runs/r1/stream": async () => {
      await gate;
      current = { ...current, components: [text("t", "Nowy tekst")], revision: `r${++revision}` };
      status = "succeeded";
      return { text: 'data: {"kind":"tool_result","data":{}}\n\ndata: {"kind":"status","data":{"status":"succeeded"}}\n\n' };
    },
    "GET /runs/r1": () => ({ json: { ...RUN, status, events: [] } }),
    "GET /runs/r1/artifacts": () => ({ json: { items: [] } }),
    ...extra,
  });
  return { calls, release: () => release() };
}

describe("Strony: pomocnik w edytorze", () => {
  it("bez prawa (albo agenta) nie ma przycisku", async () => {
    const { calls } = server({ "GET /page-helper": () => ({ json: { agent: null, busy: false } }) });
    renderApp(<App />, { route: "/config/pages/p1" });
    await screen.findByDisplayValue("Wizyty");
    await waitFor(() => expect(calls.some((c) => c.path.startsWith("/page-helper"))).toBe(true));
    expect(screen.queryByRole("button", { name: "Pomocnik" })).toBeNull();
  });

  it("zapisuje niezapisane zmiany, czeka na agenta, pokazuje jego zmianę i umie ją cofnąć", async () => {
    const user = userEvent.setup();
    const { calls, release } = server();
    renderApp(<App />, { route: "/config/pages/p1" });
    const name = await screen.findByDisplayValue("Wizyty");
    await user.type(name, " u lekarza");
    await user.click(screen.getByRole("button", { name: "Pomocnik" }));
    const panel = await screen.findByRole("complementary", { name: "Asystent: Pomocnik stron" });
    // niezapisana zmiana nazwy trafiła do szkicu, zanim agent cokolwiek zrobił
    expect(calls.find((c) => c.method === "PUT")?.body).toMatchObject({ name: "Wizyty u lekarza" });
    await waitFor(() => expect(within(panel).getByRole("button", { name: "Wyślij" })).toBeEnabled());
    await user.type(within(panel).getByRole("textbox"), "Zmień tekst{Enter}");
    await waitFor(() => expect(screen.getByRole("group", { name: "Układ strony" }).closest("[inert]")).not.toBeNull());
    release();

    const canvas = () => screen.getByRole("group", { name: "Układ strony" });
    await waitFor(() => expect(canvas()).toHaveTextContent("Nowy tekst"));
    await waitFor(() => expect(screen.getByRole("group", { name: "Układ strony" }).closest("[inert]")).toBeNull());
    await user.click(await within(panel).findByRole("button", { name: "Cofnij" }));
    await waitFor(() => expect(canvas()).toHaveTextContent("Stary tekst"));
    expect(calls.filter((c) => c.method === "PUT").at(-1)?.body).toMatchObject({ name: "Wizyty u lekarza", components: [{ title: "Stary tekst" }] });
  });

  it("nową stronę najpierw zapisuje jako szkic i otwiera rozmowę", async () => {
    const user = userEvent.setup();
    const made = { ...PAGE, id: "p1", name: "Nowa strona 2", components: [] };
    const { calls } = server({
      "POST /pages": (body) => ((body as { name: string }).name === "Nowa strona" ? { status: 409, json: { error: { code: "pages.exists", message: "Zajęta.", issues: [] } } } : { status: 201, json: made }),
      "GET /pages/p1": () => ({ json: made }),
    });
    renderApp(<App />, { route: "/config/pages/new" });
    await user.click(await screen.findByRole("button", { name: "Pomocnik" }));
    expect(await screen.findByRole("complementary", { name: "Asystent: Pomocnik stron" })).toBeInTheDocument();
    expect(calls.filter((c) => c.method === "POST" && c.path === "/pages").map((c) => (c.body as { name: string }).name)).toEqual(["Nowa strona", "Nowa strona 2"]);
    expect(await screen.findByDisplayValue("Nowa strona 2")).toBeInTheDocument();
  });
});
