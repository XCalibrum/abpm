// SPDX-License-Identifier: LicenseRef-ABPM
import { configure, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";
import type { ProcessDetail, ProcessSpec } from "../processApi";

const live = vi.hoisted(() => ({ changed: [] as (() => void)[] }));

// pierwsze wczytanie ekranu (leniwe moduły) trwa dłużej niż domyślna sekunda
configure({ asyncUtilTimeout: 15_000 });
vi.mock("@/shared/live", async (original) => ({
  ...(await original<typeof import("@/shared/live")>()),
  useElementLive: (element: string, _id: string | null, reload: () => void) => {
    if (element === "process") live.changed.splice(0, live.changed.length, reload);
  },
}));

const spec = (description: string): ProcessSpec => ({ name: "Reklamacje", description, pools: [], steps: [], edges: [], start: null });
const detail = (description: string, revision: string): ProcessDetail => ({
  id: "w1",
  name: "Reklamacje",
  description,
  pools: [],
  step_count: 0,
  ready: true,
  issue_count: 0,
  version: 0,
  published_version: null,
  has_unpublished_changes: true,
  updated_at: "",
  revision,
  spec: spec(description),
  issues: [],
});

/** Serwer z jedną wersją szkicu: `other` zmienia ją „u kogoś innego”. */
function server() {
  let current = detail("opis pierwotny", "r1");
  const put: Handler = (body) => ({ status: 200, json: (current = detail((body as ProcessSpec).description, `${current.revision}+`)) });
  const routes: Record<string, Handler> = {
    "GET /me": () => ({ json: ADMIN }),
    "GET /processes/w1": () => ({ json: current }),
    "GET /processes": () => ({ json: { items: [] } }),
    "GET /settings": () => ({ json: { items: [] } }),
    "PUT /processes/w1": (body, init, url) => put(body, init, url),
    "PUT /processes/w1?base=r1": (body, init, url) => (current.revision === "r1" ? put(body, init, url) : { status: 409, json: { error: { code: "processes.stale", message: "Nieaktualne.", issues: [] } } }),
  };
  return { calls: mockApi(routes), other: (description: string, revision = "r2") => (current = detail(description, revision)) };
}

const puts = (calls: { method: string; path: string }[]) => calls.filter((c) => c.method === "PUT" && c.path.startsWith("/processes/"));
const description = () => screen.getByRole("textbox", { name: "Opis" });

describe("zapis z nieaktualnej wersji", () => {
  it("pokazuje wybór i zapisuje mimo to dopiero po decyzji, na świeżej wersji", async () => {
    const api = server();
    renderApp(<App />, { route: "/processes/w1/properties" });
    await userEvent.clear(await screen.findByRole("textbox", { name: "Opis" }));
    await userEvent.type(description(), "mój opis");
    api.other("cudzy opis");
    await userEvent.click(screen.getByRole("button", { name: "Zapisz" }));
    expect(await screen.findByText("Ktoś zmienił ten proces, zanim zapisały się Twoje zmiany.")).toBeInTheDocument();
    expect(puts(api.calls).map((c) => c.path)).toEqual(["/processes/w1?base=r1"]);
    expect(description()).toHaveTextContent("mój opis");
    await userEvent.click(screen.getByRole("button", { name: "Zapisz mimo to" }));
    await waitFor(() => expect(puts(api.calls).map((c) => c.path)).toContain("/processes/w1?base=r2"));
  });

  it("cudza zmiana pojawia się od razu, gdy nic nie zmieniono, a przy zmianach tylko informuje", async () => {
    const api = server();
    renderApp(<App />, { route: "/processes/w1/properties" });
    await screen.findByRole("textbox", { name: "Opis" });
    api.other("cudzy opis");
    live.changed[0]!();
    await waitFor(() => expect(description()).toHaveTextContent("cudzy opis"));
    await userEvent.type(description(), " i mój");
    const mine = description().textContent!.trim();
    api.other("jeszcze inny", "r3");
    live.changed[0]!();
    expect(await screen.findByText("Ktoś zmienił ten proces. Twoje zmiany zostają na ekranie.")).toBeInTheDocument();
    expect(description()).toHaveTextContent(mine);
    await userEvent.click(screen.getByRole("button", { name: "Wczytaj nową wersję" }));
    await waitFor(() => expect(description()).toHaveTextContent("jeszcze inny"));
  });
});
