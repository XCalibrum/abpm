// SPDX-License-Identifier: LicenseRef-ABPM
import { act, render, screen, type RenderResult } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactElement, ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import { AdvancedViewProvider, CurrentUserProvider, type Me } from "@/modules/shell";

type Reply = { status?: number; json?: unknown; text?: string; contentType?: string };
/** Odpowiedź atrapy: `json` albo surowy `text` (np. strumień SSE z ramkami `data: …`). */
export type Handler = (body: unknown, init: RequestInit, url: URL) => Reply | Promise<Reply>;

/** Atrapa ``fetch``: klucz ``"METODA /ścieżka"`` (bez prefiksu /api); nieznane trasy → 404. */
export function mockApi(routes: Record<string, Handler>) {
  const calls: { method: string; path: string; body: unknown }[] = [];
  const fn = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const url = new URL(String(input), "http://localhost");
    const method = (init.method ?? "GET").toUpperCase();
    const path = url.pathname.replace(/^\/api/, "") + url.search;
    const body = typeof init.body === "string" ? JSON.parse(init.body) : init.body instanceof FormData ? init.body : undefined;
    // tło (tłumaczenia pól) nie jest akcją użytkownika, więc testy go nie liczą
    // strumień na żywo i pulsy obecności to tło, nie akcje użytkownika
    if (path !== "/translations/fields/resolve" && path !== "/live/stream" && !path.startsWith("/presence/")) calls.push({ method, path, body });
    const handler = routes[`${method} ${path}`] ?? routes[`${method} ${url.pathname.replace(/^\/api/, "")}`];
    const res = handler ? await handler(body, init, url) : { status: 404, json: { error: { code: "not_found", message: "Nie znaleziono.", issues: [] } } };
    const status = res.status ?? 200;
    if (res.text !== undefined) return new Response(res.text, { status, headers: { "Content-Type": res.contentType ?? "text/event-stream" } });
    return new Response(status === 204 ? null : JSON.stringify(res.json ?? {}), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fn);
  return calls;
}

export const ADMIN: Me = {
  id: "u1",
  username: "admin",
  display_name: "Administrator",
  is_technical: true,
  permissions: ["*"],
  auth_enabled: false,
};

/** Render z routerem, użytkownikiem i widokiem zaawansowanym (jak `main.tsx`). */
export function renderApp(ui: ReactElement, { route = "/" } = {}): RenderResult {
  const Wrapper = ({ children }: { children: ReactNode }) => (
    <MemoryRouter initialEntries={[route]}>
      <CurrentUserProvider>
        <AdvancedViewProvider>{children}</AdvancedViewProvider>
      </CurrentUserProvider>
    </MemoryRouter>
  );
  return render(ui, { wrapper: Wrapper });
}

/**
 * „Zatwierdź formularz”: tworzenie ma przycisk, a edycja zapisuje się sama po wyjściu z pola
 * (wtedy wychodzimy z pola i czekamy, aż zapis ruszy).
 */
export async function saveForm(user: Pick<ReturnType<typeof userEvent.setup>, "click"> = userEvent) {
  const button = screen.queryByRole("button", { name: /^(Zapisz|Utwórz)$/ });
  if (button) return user.click(button);
  await act(async () => {
    (document.activeElement as HTMLElement | null)?.blur();
    await new Promise((r) => setTimeout(r, 600));
  });
}
