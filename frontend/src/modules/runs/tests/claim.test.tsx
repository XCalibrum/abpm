// SPDX-License-Identifier: LicenseRef-ABPM
import { configure, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";

const live = vi.hoisted(() => ({ changed: new Set<() => void>() }));

// pierwsze wczytanie ekranu (leniwe moduły) trwa dłużej niż domyślna sekunda
configure({ asyncUtilTimeout: 15_000 });
vi.mock("@/shared/live", async (original) => ({
  ...(await original<typeof import("@/shared/live")>()),
  useElementLive: (_element: string, _id: string | null, reload: () => void) => {
    live.changed.add(reload);
  },
}));

const TASK = {
  id: "t1",
  run_id: "r1",
  step_id: "s1",
  kind: "approval",
  title: "Akceptacja urlopu",
  body: "Wniosek o dwa dni.",
  form: null,
  final: false,
  assignees: null,
  status: "open",
  response: null,
  created_at: "2026-12-26T10:00:00Z",
  completed_at: null,
  process_name: "Urlopy",
  can_decide: true,
};
const OLA = { user_id: "ola", name: "Ola", since: "2026-12-26T10:12:00Z", mine: false };

function server(start: { claim: typeof OLA | null }) {
  let claim: unknown = start.claim;
  let items: unknown[] = [TASK];
  const view = () => ({ json: { status: "open", claim, shared: true, can_decide: true } });
  const routes: Record<string, Handler> = {
    "GET /me": () => ({ json: ADMIN }),
    "GET /tasks?order=oldest": () => ({ json: { items } }),
    "GET /tasks": () => ({ json: { items } }),
    "GET /results?limit=1": () => ({ json: { items: [], total: 0, unread: 0 } }),
    "GET /attention/groups": () => ({ json: { items: [] } }),
    "GET /tasks/t1/claim": view,
    "POST /tasks/t1/claim": () => {
      claim = { ...OLA, name: "Ja", mine: true };
      return view();
    },
    "DELETE /tasks/t1/claim": () => {
      claim = null;
      return view();
    },
  };
  return { calls: mockApi(routes), close: () => (items = []) };
}

describe("przyjmowanie zadania", () => {
  it("przyjmuje i oddaje zadanie", async () => {
    server({ claim: null });
    renderApp(<App />, { route: "/tasks" });
    await userEvent.click(await screen.findByRole("button", { name: "Biorę to" }));
    await userEvent.click(await screen.findByRole("button", { name: "Oddaj" }));
    expect(await screen.findByRole("button", { name: "Biorę to" })).toBeInTheDocument();
  });

  it("przejęcie cudzego wymaga potwierdzenia i podaje, od kogo", async () => {
    const api = server({ claim: OLA });
    renderApp(<App />, { route: "/tasks" });
    expect(await screen.findByText(/Ma je: Ola/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Przejmij" }));
    expect(api.calls.filter((c) => c.method === "POST")).toHaveLength(0);
    await userEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Przejmij" }));
    await waitFor(() => expect(api.calls.find((c) => c.method === "POST")?.body).toEqual({ take_from: "ola" }));
  });

  it("zadanie zamknięte przez kogoś innego zostaje na ekranie z wpisanym tekstem", async () => {
    const api = server({ claim: null });
    renderApp(<App />, { route: "/tasks" });
    const notes = await screen.findByRole("textbox", { name: /Uwagi/ });
    await userEvent.type(notes, "popraw datę");
    api.close();
    live.changed.forEach((reload) => reload());
    expect(await screen.findByText(/zamknął już ktoś inny/)).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /Uwagi/ })).toHaveTextContent("popraw datę");
    await userEvent.click(screen.getByRole("button", { name: "Następne zadanie" }));
    await waitFor(() => expect(screen.queryByRole("textbox", { name: /Uwagi/ })).not.toBeInTheDocument());
  });
});
