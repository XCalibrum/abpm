// SPDX-License-Identifier: LicenseRef-ABPM
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, describe, expect, it } from "vitest";
import { App } from "@/App";
import { ADMIN, mockApi, renderApp, type Handler } from "@/test/utils";
import { installFlowPolyfills } from "./flow-polyfills";

beforeAll(installFlowPolyfills);

const SPEC = { name: "Obieg", description: "", pools: [], steps: [], edges: [], start: null, trigger: { kind: "manual", event: "", schedule: "" }, inputs: { sections: [] } };
const BASE = { id: "w1", name: "Obieg", description: "", pools: [], step_count: 0, ready: true, issue_count: 0, version: 2, published_version: 2, has_unpublished_changes: false, updated_at: "", spec: SPEC, issues: [] };

function api(detail: Record<string, unknown>, extra: Record<string, Handler> = {}) {
  return mockApi({
    "GET /me": () => ({ json: ADMIN }),
    "GET /processes/w1": () => ({ json: { ...BASE, ...detail } }),
    "GET /processes": () => ({ json: { items: [{ ...BASE, ...detail }] } }),
    "GET /agents": () => ({ json: { items: [] } }),
    ...extra,
  });
}

describe("wersje procesu", () => {
  it("pasek stanu pokazuje szkic z niepublikowanymi zmianami i wersję, na której działają przebiegi", async () => {
    api({ has_unpublished_changes: true });
    renderApp(<App />, { route: "/processes/w1" });
    expect(await screen.findByText(/Szkic ma niepublikowane zmiany. Uruchomienie użyje opublikowanej wersji v2/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Opublikuj" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Odrzuć zmiany" })).toBeInTheDocument();
  });

  it("proces bez zmian: „Brak zmian” i bez przycisku publikacji", async () => {
    api({});
    renderApp(<App />, { route: "/processes/w1" });
    expect(await screen.findByText(/Brak zmian, opublikowana wersja v2/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Opublikuj" })).not.toBeInTheDocument();
  });

  it("proces nieopublikowany nie ma przycisku uruchomienia", async () => {
    api({ published_version: null, version: 0, has_unpublished_changes: true });
    renderApp(<App />, { route: "/processes/w1" });
    expect(await screen.findByText(/Proces nie jest opublikowany/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Uruchom/ })).not.toBeInTheDocument();
  });

  it("publikacja to podwidok z notatką; zapis wysyła ją do API i wraca do edytora", async () => {
    let sent: unknown = null;
    api({ has_unpublished_changes: true }, { "POST /processes/w1/publish": (body) => ((sent = body), { json: BASE }) });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/publish" });
    // wklejenie zamiast pisania: w jsdom edytor gubi pojedyncze znaki z `user.type`
    await user.click(await screen.findByLabelText("Notatka do wersji"));
    await user.paste("Nowy krok");
    await user.click(screen.getByRole("button", { name: "Opublikuj" }));
    await waitFor(() => expect(sent).toEqual({ note: "Nowy krok" }));
  });

  it("publikacja pokazuje uwagi grafu blokujące publikację", async () => {
    api({ ready: false, has_unpublished_changes: true, issues: [{ code: "x", message: "Brak kroku końcowego", path: "", params: {} }] }, {
      "POST /processes/w1/publish": () => ({ status: 422, json: { error: { code: "processes.not_ready", message: "Proces ma uwagi do poprawy.", issues: [] } } }),
    });
    renderApp(<App />, { route: "/processes/w1/publish" });
    const list = await screen.findByRole("list", { name: "Uwagi blokujące publikację" });
    expect(within(list).getByText("Brak kroku końcowego")).toBeInTheDocument();
  });

  it("historia: wersje z notatką, porównanie ze szkicem i przywrócenie do szkicu", async () => {
    let restored = false;
    api({ has_unpublished_changes: true }, {
      "GET /processes/w1/versions": () => ({ json: { published_version: 2, items: [
        { version: 2, note: "Druga", created_at: "2026-11-20T10:00:00Z", created_by: { id: "u", name: "Anna Nowak" } },
        { version: 1, note: "Pierwsza", created_at: "2026-11-10T10:00:00Z", created_by: null },
      ] } }),
      "GET /processes/w1/diff?from=1": () => ({ json: { changed: true, fields: ["description"], steps: [{ id: "a", title: "Analiza", change: "changed", fields: ["title"] }], pools: [], edges: [] } }),
      "POST /processes/w1/versions/1/restore": () => ((restored = true), { json: BASE }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/history" });
    const list = await screen.findByRole("list", { name: "Historia wersji" });
    expect(within(list).getByText("Druga")).toBeInTheDocument();
    expect(within(list).getByText("obowiązuje")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Porównaj z aktualną: v1" }));
    expect(await screen.findByText(/Krok: Analiza \(zmieniono: title\)/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Przywróć do szkicu: v1" }));
    await waitFor(() => expect(restored).toBe(true));
  });

  it("kafelek procesu pokazuje wersję i znacznik szkicu", async () => {
    api({ has_unpublished_changes: true });
    renderApp(<App />, { route: "/processes" });
    expect(await screen.findByText(/v2 · szkic ze zmianami/)).toBeInTheDocument();
  });

  it("podgląd wersji: kanwa tylko do odczytu, różnice ze szkicem i przywrócenie po potwierdzeniu", async () => {
    let restored = false;
    const spec = { ...SPEC, pools: [{ id: "p1", name: "Agent", agent_id: null }], steps: [{ id: "a", pool: "p1", kind: "task", title: "Analiza", instructions: "", max_rounds: 2 }], start: "a" };
    api({ has_unpublished_changes: true }, {
      "GET /processes/w1/versions/1": () => ({ json: { version: 1, note: "Pierwsza", created_at: "2026-11-10T10:00:00Z", created_by: null, spec } }),
      "GET /processes/w1/diff?from=1": () => ({ json: { changed: true, fields: [], steps: [{ id: "a", title: "Analiza", change: "changed", fields: ["title"] }], pools: [], edges: [] } }),
      "POST /processes/w1/versions/1/restore": () => ((restored = true), { json: BASE }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/versions/1" });
    expect(await screen.findByText(/Podgląd tylko do odczytu/)).toBeInTheDocument();
    expect(await screen.findByText(/Krok: Analiza/)).toBeInTheDocument();
    expect(screen.queryByRole("complementary", { name: "Paleta bloczków" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Usuń krok/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Przywróć do szkicu" }));
    expect(restored).toBe(false);
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Przywróć do szkicu" }));
    await waitFor(() => expect(restored).toBe(true));
  });

  it("podgląd wersji: ścieżki błędów można przygasić", async () => {
    const spec = {
      ...SPEC,
      pools: [{ id: "p1", name: "Agent", agent_id: null }],
      steps: [
        { id: "a", pool: "p1", kind: "task", title: "Analiza", instructions: "", max_rounds: 2 },
        { id: "z", pool: "p1", kind: "end", title: "Koniec", instructions: "", max_rounds: 2 },
        { id: "x", pool: "p1", kind: "task", title: "Zgłoś błąd", instructions: "", max_rounds: 2 },
      ],
      edges: [
        { id: "az", source: "a", target: "z", kind: "next", condition: "" },
        { id: "ax", source: "a", target: "x", kind: "error", condition: "" },
      ],
      start: "a",
    };
    api({}, {
      "GET /processes/w1/versions/1": () => ({ json: { version: 1, note: "", created_at: "2026-11-10T10:00:00Z", created_by: null, spec } }),
      "GET /processes/w1/diff?from=1": () => ({ json: { changed: false, fields: [], steps: [], pools: [], edges: [] } }),
    });
    const user = userEvent.setup();
    renderApp(<App />, { route: "/processes/w1/versions/1" });
    await user.click(await screen.findByRole("button", { name: "Przygaś ścieżki błędów" }));
    expect(screen.getByRole("button", { name: /^Zadanie · Zgłoś błąd/ }).parentElement).toHaveAttribute("data-dim");
    expect(screen.getByRole("button", { name: /^Zadanie · Analiza/ }).parentElement).not.toHaveAttribute("data-dim");
    expect(screen.getByRole("button", { name: "Pokaż ścieżkę: „Analiza” → „Zgłoś błąd”" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.queryByRole("button", { name: /Usuń strzałkę/ })).not.toBeInTheDocument();
    window.localStorage.clear();
  });
});
