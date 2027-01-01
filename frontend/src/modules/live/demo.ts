// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Tryb demonstracyjny Zatoki (`/log?view=sea&demo=1`, przycisk „Sztuczna bitwa”): generator fałszywych zdarzeń w tym samym formacie co prawdziwy strumień.
 * Zamiast serwera podstawiamy atrapę `fetch`, więc scena, liczniki i dziennik działają tym samym kodem co produkcyjnie.
 * Służy do rozwoju, testów i zrzutów. Parametry: `agents` (liczba agentów), `ships` (docelowa liczba uruchomień), `slots`.
 */

import { LiveClient, type LiveEvent, type LiveKind, type LiveRunSummary } from "@/shared/live";
import { ASSISTANT_ID } from "./scene/model";

export interface DemoOptions {
  agents: number;
  ships: number;
  slots: number;
  /** wszystkie uruchomienia należą do tej rozmowy (scena w trybie czatu, przykład wyglądu w Ustawieniach) */
  conversationId?: string;
}

const NAMES = ["Analityk", "Księgowy", "Tłumacz", "Recenzent", "Researcher", "Kurier", "Audytor", "Redaktor", "Planista", "Testerka", "Archiwista", "Doradca"];
const COLORS = ["blue", "teal", "green", "amber", "orange", "red", "pink", "violet"];
const TOOLS = ["jira__get_issue", "crm__find_client", "mail__send", "files__read", "web__search"];

interface DemoRun {
  id: string;
  agent: number;
  parent: string | null;
  status: "queued" | "running";
  age: number;
  life: number;
  pendingResults: { at: number; ok: boolean }[];
}

export function parseDemoOptions(search: string): DemoOptions {
  const q = new URLSearchParams(search);
  const num = (key: string, fallback: number, max: number) => {
    const n = Number(q.get(key));
    return Number.isFinite(n) && n > 0 ? Math.min(max, Math.floor(n)) : fallback;
  };
  const agents = num("agents", 6, 60);
  return { agents, ships: num("ships", agents * 2, 300), slots: num("slots", Math.max(5, Math.ceil(agents * 1.5)), 300) };
}

export function createDemoClient(opts: DemoOptions, tickMs = 150): LiveClient {
  const fetchImpl = ((_url: string, init?: RequestInit) => {
    const encoder = new TextEncoder();
    let timer: ReturnType<typeof setInterval> | null = null;
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        const send = (o: unknown) => {
          try {
            controller.enqueue(encoder.encode(`data: ${JSON.stringify(o)}\n\n`));
          } catch {
            /* strumień zamknięty */
          }
        };
        const agents = Array.from({ length: opts.agents }, (_, i) => ({ id: `demo-a${i}`, name: `${NAMES[i % NAMES.length]}${i >= NAMES.length ? ` ${Math.floor(i / NAMES.length) + 1}` : ""}`, avatar: { color: COLORS[i % COLORS.length], variant: 1 } }));
        // drugi agent to asystent tekstu: po sukcesie jego statek leci za horyzont zamiast tonąć
        const second = agents[1];
        if (second) Object.assign(second, { id: ASSISTANT_ID, name: "Asystent" });
        const runs = new Map<string, DemoRun>();
        let counter = 0;
        let hourRuns = 0;
        let hourFailed = 0;
        const summary = (r: DemoRun): LiveRunSummary => ({ run_id: r.id, agent_id: agents[r.agent]!.id, agent_name: agents[r.agent]!.name, avatar: agents[r.agent]!.avatar, parent_run_id: r.parent, conversation_id: opts.conversationId ?? null, status: r.status, t: new Date().toISOString() });
        const emit = (kind: LiveKind, r: DemoRun, extra: Partial<LiveEvent> = {}) => {
          const a = agents[r.agent]!;
          send({ t: new Date().toISOString(), kind, run_id: r.id, agent_id: a.id, agent_name: a.name, avatar: a.avatar, parent_run_id: r.parent, conversation_id: opts.conversationId ?? null, ...extra });
        };
        const running = () => [...runs.values()].filter((r) => r.status === "running" && !r.parent);
        const spawn = (parent: DemoRun | null) => {
          // agenci pracują nierówno: kilku z dużym ruchem, reszta rzadziej
          const agent = Math.floor(Math.random() ** 2 * opts.agents);
          const r: DemoRun = { id: `demo-r${(counter += 1)}`, agent, parent: parent?.id ?? null, status: "queued", age: 0, life: 6 + Math.random() * 16, pendingResults: [] };
          runs.set(r.id, r);
          hourRuns += 1;
          emit("run.queued", r, { status: "queued" });
          if (parent) emit("run.delegated", r, { status: "queued" });
        };
        const finish = (r: DemoRun) => {
          const roll = Math.random();
          const status = roll < 0.7 ? "succeeded" : roll < 0.85 ? "failed" : roll < 0.9 ? "timeout" : "cancelled";
          if (status === "failed" || status === "timeout") hourFailed += 1;
          emit("run.finished", r, { status, duration_ms: Math.round(r.life * 1000), cost_usd: 0.01 });
          runs.delete(r.id);
        };
        // migawka początkowa: trochę trwających i kilka w kolejce
        for (let i = 0; i < Math.min(opts.ships, opts.slots) / 2; i += 1) {
          const agent = Math.floor(Math.random() ** 2 * opts.agents);
          const r: DemoRun = { id: `demo-r${(counter += 1)}`, agent, parent: null, status: "running", age: Math.random() * 6, life: 6 + Math.random() * 16, pendingResults: [] };
          runs.set(r.id, r);
        }
        const stats = () => ({ runs: hourRuns, failed: hourFailed, avg_ms: 9000, cost_usd: Math.round(hourRuns * 0.01 * 100) / 100 });
        const snap = () => {
          const all = [...runs.values()];
          send({ kind: "snapshot", t: new Date().toISOString(), runs: all.map(summary), slots: { used: running().length, limit: opts.slots }, queued: all.filter((r) => r.status === "queued").length, last_hour: stats() });
        };
        snap();
        timer = setInterval(() => {
          const dt = tickMs / 1000;
          // utrzymuj docelową liczbę uruchomień
          const missing = opts.ships - runs.size;
          for (let i = 0; i < Math.min(missing, 1 + Math.floor(missing / 20)); i += 1) {
            if (Math.random() < 0.55) {
              const pool = running();
              spawn(Math.random() < 0.08 && pool.length ? pool[Math.floor(Math.random() * pool.length)]! : null);
            }
          }
          for (const r of [...runs.values()]) {
            r.age += dt;
            if (r.status === "queued") {
              if ((r.parent || running().length < opts.slots) && r.age > 0.8) {
                r.status = "running";
                r.age = 0;
                emit("run.started", r, { status: "running", model: "sonnet", runtime: "demo" });
              }
              continue;
            }
            if (Math.random() < 0.12 * dt * 4) emit("run.thinking", r);
            if (Math.random() < 0.3 * dt * 4) emit("run.speak", r, { chars: 20 + Math.floor(Math.random() * 400) });
            if (Math.random() < 0.18 * dt * 4) {
              emit("run.tool_use", r, { tool: TOOLS[Math.floor(Math.random() * TOOLS.length)]! });
              r.pendingResults.push({ at: r.age + 0.4 + Math.random() * 1.6, ok: Math.random() > 0.15 });
            }
            for (const p of r.pendingResults.filter((x) => x.at <= r.age)) emit("run.tool_result", r, { ok: p.ok });
            r.pendingResults = r.pendingResults.filter((x) => x.at > r.age);
            if (r.age > r.life) finish(r);
          }
        }, tickMs);
        init?.signal?.addEventListener("abort", () => {
          if (timer) clearInterval(timer);
          timer = null;
          try {
            controller.close();
          } catch {
            /* już zamknięty */
          }
        });
      },
      cancel() {
        if (timer) clearInterval(timer);
      },
    });
    return Promise.resolve(new Response(stream, { status: 200 }));
  }) as unknown as typeof fetch;
  return new LiveClient({ fetchImpl });
}
