// SPDX-License-Identifier: LicenseRef-ABPM
import { afterEach, describe, expect, it, vi } from "vitest";
import { UNAUTHORIZED_EVENT } from "../api";
import { EMPTY_STATE, LiveClient, reduce, type LiveEvent, type LiveMessage, type LiveSnapshot, type SharedTabs, type TabChannel, type TabLocks } from "../live";

const SNAP: LiveSnapshot = {
  t: "2026-11-25T10:00:00Z",
  runs: [{ run_id: "r1", agent_id: "a1", agent_name: "Analityk", avatar: { color: "teal" }, parent_run_id: null, conversation_id: null, status: "running", t: "2026-11-25T10:00:00Z" }],
  slots: { used: 1, limit: 3 },
  queued: 0,
  last_hour: { runs: 5, failed: 1, avg_ms: 2000, cost_usd: 0.5 },
};
const ev = (kind: LiveEvent["kind"], extra: Partial<LiveEvent> = {}): LiveEvent => ({ t: "2026-11-25T10:00:01Z", kind, run_id: "r2", agent_id: "a1", agent_name: "Analityk", ...extra });

/** Atrapa strumienia SSE: ramki wpychamy ręcznie, połączenie można zerwać. */
function fakeStream() {
  const encoder = new TextEncoder();
  const opened: { push: (o: unknown) => void; end: () => void; signal: AbortSignal }[] = [];
  const fetchImpl = vi.fn((_url: string, init?: RequestInit) => {
    let controller!: ReadableStreamDefaultController<Uint8Array>;
    const body = new ReadableStream<Uint8Array>({ start: (c) => (controller = c) });
    const signal = init!.signal!;
    signal.addEventListener("abort", () => {
      try {
        controller.error(new DOMException("abort", "AbortError"));
      } catch {
        /* już zamknięty */
      }
    });
    opened.push({
      push: (o) => controller.enqueue(encoder.encode(`data: ${JSON.stringify(o)}\n\n`)),
      end: () => controller.close(),
      signal,
    });
    return Promise.resolve(new Response(body, { status: 200 }));
  }) as unknown as typeof fetch;
  return { fetchImpl, opened };
}

const tick = () => new Promise((r) => setTimeout(r, 15));

afterEach(() => vi.useRealTimers());

describe("reduktor stanu na żywo", () => {
  it("migawka i zdarzenia budują stan: kolejka, start, koniec", () => {
    let s = reduce(EMPTY_STATE, { type: "snapshot", snapshot: SNAP });
    expect(s.status).toBe("live");
    expect(Object.keys(s.runs)).toEqual(["r1"]);
    s = reduce(s, { type: "event", event: ev("run.queued", { status: "queued" }) });
    expect(s.runs.r2?.status).toBe("queued");
    expect(s.queued).toBe(1);
    s = reduce(s, { type: "event", event: ev("run.started", { status: "running" }) });
    expect(s.runs.r2?.status).toBe("running");
    expect(s.queued).toBe(0);
    expect(s.slots).toEqual({ used: 2, limit: 3 });
    s = reduce(s, { type: "event", event: ev("run.finished", { status: "failed", cost_usd: 0.25 }) });
    expect(s.runs.r2).toBeUndefined();
    expect(s.lastHour.failed).toBe(2);
    expect(s.lastHour.cost_usd).toBe(0.75);
  });

  it("powtórzone zdarzenie queued nie dubluje statku", () => {
    let s = reduce(EMPTY_STATE, { type: "snapshot", snapshot: SNAP });
    const queued: LiveMessage = { type: "event", event: ev("run.queued", { status: "queued" }) };
    s = reduce(reduce(s, queued), queued);
    expect(Object.keys(s.runs).sort()).toEqual(["r1", "r2"]);
    expect(s.lastHour.runs).toBe(6);
  });

  it("nowa migawka zastępuje stan (uzgodnienie po reconnect)", () => {
    let s = reduce(EMPTY_STATE, { type: "snapshot", snapshot: SNAP });
    s = reduce(s, { type: "event", event: ev("run.queued", { status: "queued" }) });
    s = reduce(s, { type: "snapshot", snapshot: { ...SNAP, runs: [] } });
    expect(s.runs).toEqual({});
  });
});

describe("klient strumienia", () => {
  it("łączy się przy pierwszym subskrybencie, zamyka przy ostatnim", async () => {
    const { fetchImpl, opened } = fakeStream();
    const client = new LiveClient({ fetchImpl, backoff: [10, 10] });
    const got: LiveMessage[] = [];
    const off1 = client.subscribe((m) => got.push(m));
    const off2 = client.subscribe(() => undefined);
    await tick();
    expect(fetchImpl).toHaveBeenCalledTimes(1);
    opened[0]!.push({ kind: "snapshot", ...SNAP });
    opened[0]!.push(ev("run.queued", { status: "queued" }));
    opened[0]!.push({ kind: "ping" });
    await tick();
    expect(got.map((m) => m.type)).toEqual(["snapshot", "event"]);
    expect(client.getState().status).toBe("live");
    off1();
    expect(opened[0]!.signal.aborted).toBe(false);
    off2();
    expect(opened[0]!.signal.aborted).toBe(true);
    expect(client.active).toBe(false);
  });

  it("po zerwaniu łączy się ponownie i uzgadnia stan bez duplikatów", async () => {
    const { fetchImpl, opened } = fakeStream();
    const client = new LiveClient({ fetchImpl, backoff: [80, 80] });
    const off = client.subscribe(() => undefined);
    await tick();
    opened[0]!.push({ kind: "snapshot", ...SNAP });
    opened[0]!.push(ev("run.queued", { status: "queued" }));
    await tick();
    expect(Object.keys(client.getState().runs).sort()).toEqual(["r1", "r2"]);
    opened[0]!.end(); // zerwanie bez `bye`: pierwsze próby bez komunikatu o błędzie
    await tick();
    expect(client.getState()).toMatchObject({ status: "connecting", error: null });
    await new Promise((r) => setTimeout(r, 120));
    expect(opened.length).toBe(2);
    opened[1]!.push({ kind: "snapshot", ...SNAP });
    opened[1]!.push(ev("run.queued", { status: "queued" }));
    await tick();
    const s = client.getState();
    expect(s.status).toBe("live");
    expect(Object.keys(s.runs).sort()).toEqual(["r1", "r2"]);
    off();
  });

  it("cisza dłuższa niż limit (martwe połączenie bez zerwania) kończy się ponownym połączeniem bez komunikatu", async () => {
    const { fetchImpl, opened } = fakeStream();
    const client = new LiveClient({ fetchImpl, backoff: [10], silenceMs: 60 });
    const off = client.subscribe(() => undefined);
    await tick();
    opened[0]!.push({ kind: "snapshot", ...SNAP });
    await new Promise((r) => setTimeout(r, 40));
    opened[0]!.push({ kind: "ping" }); // ping odnawia licznik
    await new Promise((r) => setTimeout(r, 40));
    expect(opened.length).toBe(1);
    await new Promise((r) => setTimeout(r, 80));
    expect(opened[0]!.signal.aborted).toBe(true);
    expect(opened.length).toBe(2);
    expect(client.getState().error).toBeNull();
    off();
  });

  it("ramka bye wywołuje ponowne połączenie", async () => {
    const { fetchImpl, opened } = fakeStream();
    const client = new LiveClient({ fetchImpl, backoff: [10] });
    const off = client.subscribe(() => undefined);
    await tick();
    opened[0]!.push({ kind: "bye" });
    opened[0]!.end();
    await new Promise((r) => setTimeout(r, 50));
    expect(opened.length).toBe(2);
    off();
  });

  it("błąd HTTP (np. 429) daje stan offline i kolejne próby z narastającym opóźnieniem", async () => {
    vi.useFakeTimers();
    const fetchImpl = vi.fn(() => Promise.resolve(new Response("", { status: 429 }))) as unknown as typeof fetch;
    const client = new LiveClient({ fetchImpl, backoff: [1000, 2000, 5000, 10000] });
    const off = client.subscribe(() => undefined);
    await vi.advanceTimersByTimeAsync(0);
    expect(client.getState().status).toBe("offline");
    expect(fetchImpl).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(1000);
    expect(fetchImpl).toHaveBeenCalledTimes(2);
    await vi.advanceTimersByTimeAsync(1500);
    expect(fetchImpl).toHaveBeenCalledTimes(2);
    await vi.advanceTimersByTimeAsync(600);
    expect(fetchImpl).toHaveBeenCalledTimes(3);
    off();
    await vi.advanceTimersByTimeAsync(20000);
    expect(fetchImpl).toHaveBeenCalledTimes(3);
  });

  it("restart API (503, brak odpowiedzi): pierwsze trzy próby bez błędu na ekranie, potem przyczyna i numer próby", async () => {
    vi.useFakeTimers();
    let n = 0;
    const fetchImpl = vi.fn(() => (n++ % 2 === 0 ? Promise.resolve(new Response("", { status: 503 })) : Promise.reject(new TypeError("Failed to fetch")))) as unknown as typeof fetch;
    const client = new LiveClient({ fetchImpl, backoff: [1000] });
    const off = client.subscribe(() => undefined);
    await vi.advanceTimersByTimeAsync(0);
    expect(client.getState()).toMatchObject({ status: "connecting", error: null, attempt: 1 });
    await vi.advanceTimersByTimeAsync(2000);
    expect(client.getState()).toMatchObject({ status: "connecting", error: null, attempt: 3 });
    await vi.advanceTimersByTimeAsync(1000);
    expect(client.getState()).toMatchObject({ status: "offline", error: "network", attempt: 4 });
    await vi.advanceTimersByTimeAsync(1000);
    expect(client.getState()).toMatchObject({ status: "offline", error: "http 503", attempt: 5 });
    off();
  });

  it("ukryta karta po chwili zwalnia strumień, a po powrocie łączy się od razu", async () => {
    const { fetchImpl, opened } = fakeStream();
    let visibility = "visible";
    Object.defineProperty(document, "visibilityState", { configurable: true, get: () => visibility });
    const client = new LiveClient({ fetchImpl, backoff: [10], hiddenCloseMs: 30 });
    const off = client.subscribe(() => undefined);
    await tick();
    visibility = "hidden";
    document.dispatchEvent(new Event("visibilitychange"));
    await new Promise((r) => setTimeout(r, 80));
    expect(opened[0]!.signal.aborted).toBe(true);
    expect(opened.length).toBe(1);
    visibility = "visible";
    document.dispatchEvent(new Event("visibilitychange"));
    await tick();
    expect(opened.length).toBe(2);
    off();
    Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "visible" });
  });

  it("ramka replaced w widocznej karcie: bez komunikatu, ponowne łączenie po najdłuższym odstępie", async () => {
    const { fetchImpl, opened } = fakeStream();
    const client = new LiveClient({ fetchImpl, backoff: [10, 60] });
    const off = client.subscribe(() => undefined);
    await tick();
    opened[0]!.push({ kind: "replaced" });
    opened[0]!.end();
    await tick();
    expect(client.getState()).toMatchObject({ status: "connecting", error: null });
    expect(opened.length).toBe(1);
    await new Promise((r) => setTimeout(r, 80));
    expect(opened.length).toBe(2);
    off();
  });

  it("ramka replaced w ukrytej karcie: bez ponowień, łączy się po powrocie na kartę", async () => {
    const { fetchImpl, opened } = fakeStream();
    let visibility = "visible";
    Object.defineProperty(document, "visibilityState", { configurable: true, get: () => visibility });
    const client = new LiveClient({ fetchImpl, backoff: [10], hiddenCloseMs: 60_000 });
    const off = client.subscribe(() => undefined);
    await tick();
    visibility = "hidden";
    document.dispatchEvent(new Event("visibilitychange"));
    opened[0]!.push({ kind: "replaced" });
    opened[0]!.end();
    await new Promise((r) => setTimeout(r, 80));
    expect(opened.length).toBe(1);
    expect(client.getState()).toMatchObject({ status: "connecting", error: null });
    visibility = "visible";
    document.dispatchEvent(new Event("visibilitychange"));
    await tick();
    expect(opened.length).toBe(2);
    off();
    Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "visible" });
  });

  it("401 auth.required wysyła zdarzenie wylogowania i nie ponawia połączenia", async () => {
    vi.useFakeTimers();
    const onUnauthorized = vi.fn();
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    const fetchImpl = vi.fn(() => Promise.resolve(new Response(JSON.stringify({ error: { code: "auth.required" } }), { status: 401 }))) as unknown as typeof fetch;
    const client = new LiveClient({ fetchImpl, backoff: [1000] });
    const off = client.subscribe(() => undefined);
    await vi.advanceTimersByTimeAsync(0);
    expect(client.getState()).toMatchObject({ status: "offline", error: "auth.required" });
    expect(onUnauthorized).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(20000);
    expect(fetchImpl).toHaveBeenCalledTimes(1);
    window.dispatchEvent(new Event("online"));
    await vi.advanceTimersByTimeAsync(0);
    expect(fetchImpl).toHaveBeenCalledTimes(1);
    off();
    window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  });

  it("reconnect i powrót sieci łączą od razu, bez czekania na kolejną próbę", async () => {
    vi.useFakeTimers();
    const fetchImpl = vi.fn(() => Promise.reject(new TypeError("Failed to fetch"))) as unknown as typeof fetch;
    const client = new LiveClient({ fetchImpl, backoff: [60000] });
    const off = client.subscribe(() => undefined);
    await vi.advanceTimersByTimeAsync(0);
    expect(fetchImpl).toHaveBeenCalledTimes(1);
    client.reconnect();
    await vi.advanceTimersByTimeAsync(0);
    expect(fetchImpl).toHaveBeenCalledTimes(2);
    window.dispatchEvent(new Event("online"));
    await vi.advanceTimersByTimeAsync(0);
    expect(fetchImpl).toHaveBeenCalledTimes(3);
    off();
    window.dispatchEvent(new Event("online"));
    await vi.advanceTimersByTimeAsync(0);
    expect(fetchImpl).toHaveBeenCalledTimes(3);
  });
});

/** Atrapa `navigator.locks` i `BroadcastChannel`: kilka klientów z jednym `fakeTabs` to kilka kart jednej przeglądarki. */
function fakeTabs(): SharedTabs {
  const channels = new Set<TabChannel>();
  const queue: { cb: () => Promise<void>; resolve: (v: unknown) => void; reject: (e: unknown) => void }[] = [];
  let held = false;
  const pump = () => {
    if (held || queue.length === 0) return;
    const entry = queue.shift()!;
    held = true;
    void Promise.resolve()
      .then(() => entry.cb())
      .then(
        (v) => entry.resolve(v),
        (e) => entry.reject(e),
      )
      .finally(() => {
        held = false;
        pump();
      });
  };
  const locks: TabLocks = {
    request: (_name, options, cb) =>
      new Promise((resolve, reject) => {
        const entry = { cb, resolve, reject };
        options.signal?.addEventListener("abort", () => {
          const i = queue.indexOf(entry);
          if (i >= 0) {
            queue.splice(i, 1);
            reject(new DOMException("abort", "AbortError"));
          }
        });
        queue.push(entry);
        pump();
      }),
  };
  const channel = (): TabChannel => {
    const ch: TabChannel = {
      onmessage: null,
      postMessage: (message) => {
        const copy = structuredClone(message);
        for (const other of channels) if (other !== ch) setTimeout(() => other.onmessage?.({ data: copy } as MessageEvent), 0);
      },
      close: () => void channels.delete(ch),
    };
    channels.add(ch);
    return ch;
  };
  return { locks, channel };
}

describe("jeden strumień na przeglądarkę", () => {
  it("dwie karty: jedno połączenie, druga karta dostaje migawkę i zdarzenia od lidera", async () => {
    const { fetchImpl, opened } = fakeStream();
    const tabs = fakeTabs();
    const a = new LiveClient({ fetchImpl, backoff: [10], tabs });
    const b = new LiveClient({ fetchImpl, backoff: [10], tabs });
    const gotB: LiveMessage[] = [];
    const offA = a.subscribe(() => undefined);
    await tick();
    const offB = b.subscribe((m) => gotB.push(m));
    await tick();
    expect(fetchImpl).toHaveBeenCalledTimes(1);
    expect([a.role, b.role]).toEqual(["leader", "follower"]);
    opened[0]!.push({ kind: "snapshot", ...SNAP });
    opened[0]!.push(ev("run.queued", { status: "queued" }));
    await vi.waitFor(() => expect(gotB.map((m) => m.type)).toEqual(["snapshot", "event"]));
    expect(b.getState().status).toBe("live");
    expect(Object.keys(b.getState().runs).sort()).toEqual(["r1", "r2"]);
    offA();
    offB();
  });

  it("karta otwarta później dostaje bieżący stan bez nowego połączenia", async () => {
    const { fetchImpl, opened } = fakeStream();
    const tabs = fakeTabs();
    const a = new LiveClient({ fetchImpl, backoff: [10], tabs });
    const offA = a.subscribe(() => undefined);
    await tick();
    opened[0]!.push({ kind: "snapshot", ...SNAP });
    await tick();
    const b = new LiveClient({ fetchImpl, backoff: [10], tabs });
    const offB = b.subscribe(() => undefined);
    await vi.waitFor(() => expect(b.getState()).toMatchObject({ status: "live", loaded: true }));
    expect(fetchImpl).toHaveBeenCalledTimes(1);
    expect(Object.keys(b.getState().runs)).toEqual(["r1"]);
    offA();
    offB();
  });

  it("zamknięcie karty lidera przekazuje połączenie następnej, bez komunikatu o błędzie", async () => {
    const { fetchImpl, opened } = fakeStream();
    const tabs = fakeTabs();
    const a = new LiveClient({ fetchImpl, backoff: [10], tabs });
    const b = new LiveClient({ fetchImpl, backoff: [10], tabs });
    const offA = a.subscribe(() => undefined);
    await tick();
    const offB = b.subscribe(() => undefined);
    await tick();
    opened[0]!.push({ kind: "snapshot", ...SNAP });
    await tick();
    offA(); // karta lidera zamknięta
    expect(opened[0]!.signal.aborted).toBe(true);
    await vi.waitFor(() => expect(fetchImpl).toHaveBeenCalledTimes(2));
    expect(b.role).toBe("leader");
    expect(b.getState().error).toBeNull();
    opened[1]!.push({ kind: "snapshot", ...SNAP, runs: [] });
    await vi.waitFor(() => expect(b.getState()).toMatchObject({ status: "live", runs: {} }));
    offB();
  });

  it("karta bez połączenia: przycisk ponownego łączenia i przyczyna błędu idą przez lidera", async () => {
    vi.useFakeTimers();
    const fetchImpl = vi.fn(() => Promise.resolve(new Response("", { status: 403 }))) as unknown as typeof fetch;
    const tabs = fakeTabs();
    const a = new LiveClient({ fetchImpl, backoff: [60_000], tabs });
    const b = new LiveClient({ fetchImpl, backoff: [60_000], tabs });
    const offA = a.subscribe(() => undefined);
    await vi.advanceTimersByTimeAsync(5);
    const offB = b.subscribe(() => undefined);
    await vi.advanceTimersByTimeAsync(5);
    expect(b.getState()).toMatchObject({ status: "offline", error: "http 403" });
    b.reconnect();
    await vi.advanceTimersByTimeAsync(5);
    expect(fetchImpl).toHaveBeenCalledTimes(2);
    offA();
    offB();
  });

  it("karta, która zrezygnowała przed przyznaniem zamka, nie łączy się później", async () => {
    const { fetchImpl } = fakeStream();
    const tabs = fakeTabs();
    const a = new LiveClient({ fetchImpl, backoff: [10], tabs });
    const b = new LiveClient({ fetchImpl, backoff: [10], tabs });
    const offA = a.subscribe(() => undefined);
    await tick();
    const offB = b.subscribe(() => undefined);
    await tick();
    offB();
    offA();
    await tick();
    expect(fetchImpl).toHaveBeenCalledTimes(1);
    expect([a.active, b.active]).toEqual([false, false]);
  });

  it("15 kart: nadal jedno połączenie", async () => {
    const { fetchImpl } = fakeStream();
    const tabs = fakeTabs();
    const clients = Array.from({ length: 15 }, () => new LiveClient({ fetchImpl, backoff: [10], tabs }));
    const offs = clients.map((c) => c.subscribe(() => undefined));
    await tick();
    expect(fetchImpl).toHaveBeenCalledTimes(1);
    expect(clients.filter((c) => c.role === "leader")).toHaveLength(1);
    for (const off of offs) off();
  });
});
