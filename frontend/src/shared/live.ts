// SPDX-License-Identifier: LicenseRef-ABPM
/// <reference types="vite/client" />
/**
 * Klient strumienia na żywo (`GET /api/live/stream`): jedno połączenie SSE na całą przeglądarkę.
 * Karty, które chcą widoku na żywo, stają w kolejce do zamka `navigator.locks`. Posiadacz zamka (lider) trzyma
 * połączenie i rozsyła ramki przez `BroadcastChannel`, a zamknięcie jego karty przekazuje zamek następnej.
 * Bez tych interfejsów każda karta ma własne połączenie. Połączenie otwiera się przy pierwszym subskrybencie,
 * zamyka przy ostatnim, po zerwaniu łączy się ponownie (1 s, 2 s, 5 s, max 10 s) i dostaje nową migawkę.
 * Stan uzgadnia się po `run_id`, więc bez duplikatów. Strumień niesie tylko metadane (nigdy treść rozmów i wyników).
 */

import { useEffect, useRef, useSyncExternalStore } from "react";
import { UNAUTHORIZED_EVENT } from "./api";

/** Kod błędu domeny z odpowiedzi (`{error: {code}}`), `null` gdy treść nie jest JSON-em. */
async function errorCode(res: Response): Promise<string | null> {
  try {
    const body = (await res.json()) as { error?: { code?: string } } | null;
    return body?.error?.code ?? null;
  } catch {
    return null;
  }
}

export type LiveKind =
  | "run.queued"
  | "run.started"
  | "run.speak"
  | "run.thinking"
  | "run.tool_use"
  | "run.tool_result"
  | "run.delegated"
  | "run.finished";

export interface LiveAvatar {
  color?: string;
  variant?: number;
  [key: string]: unknown;
}

export interface LiveEvent {
  t: string;
  kind: LiveKind;
  run_id: string;
  agent_id: string;
  agent_name: string;
  avatar?: LiveAvatar;
  parent_run_id?: string | null;
  conversation_id?: string | null;
  status?: string;
  tool?: string;
  ok?: boolean;
  chars?: number;
  model?: string;
  runtime?: string;
  duration_ms?: number;
  cost_usd?: number;
}

export interface LiveRunSummary {
  run_id: string;
  agent_id: string;
  agent_name: string;
  avatar: LiveAvatar;
  parent_run_id: string | null;
  conversation_id: string | null;
  status: string;
  model?: string | null;
  t: string;
}

export interface LiveStats {
  runs: number;
  failed: number;
  avg_ms: number | null;
  cost_usd: number;
}

export interface LiveSnapshot {
  t: string;
  runs: LiveRunSummary[];
  slots: { used: number; limit: number };
  queued: number;
  last_hour: LiveStats;
}

export type LiveStatus = "connecting" | "live" | "offline";

export interface LiveState {
  status: LiveStatus;
  /** Aktywne uruchomienia po `run_id`. */
  runs: Record<string, LiveRunSummary>;
  slots: { used: number; limit: number };
  queued: number;
  lastHour: LiveStats;
  /** Czy przyszła choć jedna migawka (przed nią liczniki są puste, nie zerowe). */
  loaded: boolean;
  /**
   * Przyczyna braku połączenia: `auth.required` (brak sesji, bez ponowień), `network` (serwer nieosiągalny)
   * `replaced` (miejsce przejęła nowsza karta) albo `http <kod>` (serwer odmówił). `null`, gdy połączenie działa albo dopiero się łączy.
   */
  error: string | null;
  /** Numer kolejnej próby połączenia po zerwaniu (0 = pierwsza). */
  attempt: number;
}

/** Zdarzenie dla subskrybentów różnicowych: migawka (po połączeniu) albo zdarzenie `run.*`. */
export type LiveMessage =
  | { type: "snapshot"; snapshot: LiveSnapshot }
  | { type: "event"; event: LiveEvent }
  /** ktoś zmienił element (tylko rodzaj i identyfikator, treść pobiera się z API) */
  | { type: "element"; element: string; id: string };

export const EMPTY_STATE: LiveState = {
  status: "connecting",
  runs: {},
  slots: { used: 0, limit: 1 },
  queued: 0,
  lastHour: { runs: 0, failed: 0, avg_ms: null, cost_usd: 0 },
  loaded: false,
  error: null,
  attempt: 0,
};

const NOTIFY_MS = 250;
export const BACKOFF_MS = [1000, 2000, 5000, 10000];

function fromEvent(e: LiveEvent, old?: LiveRunSummary): LiveRunSummary {
  return {
    run_id: e.run_id,
    agent_id: e.agent_id,
    agent_name: e.agent_name || old?.agent_name || "",
    avatar: e.avatar && Object.keys(e.avatar).length ? e.avatar : (old?.avatar ?? {}),
    parent_run_id: e.parent_run_id ?? old?.parent_run_id ?? null,
    conversation_id: e.conversation_id ?? old?.conversation_id ?? null,
    status: e.status ?? old?.status ?? "queued",
    model: e.model ?? old?.model,
    t: e.t,
  };
}

/** Czysty reduktor stanu: migawka zastępuje wszystko, zdarzenia różnicowe uzgadniają po `run_id`. */
export function reduce(state: LiveState, msg: LiveMessage): LiveState {
  if (msg.type === "snapshot") {
    const s = msg.snapshot;
    const runs: Record<string, LiveRunSummary> = {};
    for (const r of s.runs) runs[r.run_id] = r;
    return { ...state, status: "live", runs, slots: s.slots, queued: s.queued, lastHour: s.last_hour, loaded: true, error: null, attempt: 0 };
  }
  if (msg.type === "element") return state;
  const e = msg.event;
  const runs = { ...state.runs };
  const old = runs[e.run_id];
  let { slots, queued, lastHour } = state;
  if (e.kind === "run.finished") {
    delete runs[e.run_id];
    lastHour = {
      runs: lastHour.runs,
      failed: lastHour.failed + (e.status === "failed" || e.status === "timeout" ? 1 : 0),
      avg_ms: lastHour.avg_ms,
      cost_usd: Math.round((lastHour.cost_usd + (e.cost_usd ?? 0)) * 10000) / 10000,
    };
  } else if (e.kind === "run.queued") {
    if (!old) lastHour = { ...lastHour, runs: lastHour.runs + 1 };
    runs[e.run_id] = fromEvent(e, old);
  } else if (e.kind === "run.started") {
    runs[e.run_id] = fromEvent({ ...e, status: "running" }, old);
  } else if (old) {
    runs[e.run_id] = fromEvent({ ...e, status: old.status }, old);
  } else {
    // zdarzenie przebiegu spoza migawki (np. wyścig przy łączeniu): przyjmujemy go jako trwający
    runs[e.run_id] = fromEvent({ ...e, status: "running" });
  }
  const list = Object.values(runs);
  queued = list.filter((r) => r.status === "queued").length;
  const running = list.filter((r) => r.status === "running" && !r.parent_run_id).length;
  slots = { used: Math.min(running, slots.limit), limit: slots.limit };
  return { ...state, runs, slots, queued, lastHour };
}

/** Zamek między kartami (podzbiór `navigator.locks`). */
export interface TabLocks {
  request(name: string, options: { signal?: AbortSignal }, callback: () => Promise<void>): Promise<unknown>;
}

/** Kanał między kartami (podzbiór `BroadcastChannel`). */
export interface TabChannel {
  postMessage(message: unknown): void;
  onmessage: ((event: MessageEvent) => void) | null;
  close(): void;
}

/** Współdzielenie jednego strumienia przez karty tej samej przeglądarki. */
export interface SharedTabs {
  locks: TabLocks;
  channel: () => TabChannel;
}

const LOCK_NAME = "abpm-live-leader";
const CHANNEL_NAME = "abpm-live";

/** Zamek i kanał przeglądarki albo `null`, gdy któregoś brakuje (wtedy każda karta łączy się sama). */
export function browserTabs(): SharedTabs | null {
  if (typeof BroadcastChannel === "undefined" || typeof navigator === "undefined" || !("locks" in navigator) || !navigator.locks) return null;
  const locks = navigator.locks as unknown as TabLocks;
  return { locks, channel: () => new BroadcastChannel(CHANNEL_NAME) as unknown as TabChannel };
}

/** Wiadomości między kartami. `hello` i `poke` wysyła karta bez połączenia, resztę lider. */
type TabMessage =
  | { t: "hello"; from: string }
  | { t: "msg"; msg: LiveMessage; to?: string }
  | { t: "status"; status: LiveStatus; error: string | null; attempt: number }
  | { t: "reconnect" }
  | { t: "wake" }
  | { t: "poke" };

export interface LiveClientOptions {
  fetchImpl?: typeof fetch;
  /** Opóźnienia ponownego łączenia (testy skracają). */
  backoff?: number[];
  /** po tylu ms ukryta karta zwalnia strumień (tylko bez współdzielenia, lider trzyma jedno połączenie) */
  hiddenCloseMs?: number;
  /** po tylu ms bez żadnej ramki (także ping) połączenie uznajemy za martwe */
  silenceMs?: number;
  /** jeden strumień na przeglądarkę (`browserTabs()`), `null` = połączenie w każdej karcie */
  tabs?: SharedTabs | null;
}

const HIDDEN_CLOSE_MS = 30_000;
const SILENCE_MS = 45_000;

type Handler = (msg: LiveMessage) => void;

/** Rola karty: samodzielna (bez współdzielenia), lider (trzyma połączenie) albo odbiorca ramek od lidera. */
export type LiveRole = "solo" | "leader" | "follower";

function isHidden(): boolean {
  return typeof document !== "undefined" && document.visibilityState === "hidden";
}

/** Migawka odtworzona ze stanu lidera (dla karty, która dołączyła później). */
function toSnapshot(s: LiveState): LiveSnapshot {
  return { t: new Date().toISOString(), runs: Object.values(s.runs), slots: s.slots, queued: s.queued, last_hour: s.lastHour };
}

/** tyle pierwszych prób przy restarcie API (brak odpowiedzi, 502/503/504) mija bez komunikatu o błędzie */
const QUIET_ATTEMPTS = 3;

export class LiveClient {
  private state: LiveState = EMPTY_STATE;
  private handlers = new Set<Handler>();
  private listeners = new Set<() => void>();
  private abort: AbortController | null = null;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private attempt = 0;
  private lastNotify = 0;
  private notifyTimer: ReturnType<typeof setTimeout> | null = null;
  private readonly fetchImpl: () => typeof fetch;
  private readonly backoff: number[];
  private readonly hiddenCloseMs: number;
  private readonly silenceMs: number;
  private hideTimer: ReturnType<typeof setTimeout> | null = null;
  /** strumień zwolniony przez ukrytą kartę, wraca po jej pokazaniu */
  private paused = false;
  /** miejsce przejęła inna przeglądarka, a karta była ukryta: łączymy się dopiero po jej pokazaniu */
  private waitVisible = false;
  private readonly tabs: SharedTabs | null;
  private roleNow: LiveRole = "solo";
  private channel: TabChannel | null = null;
  private lockAbort: AbortController | null = null;
  private releaseLock: (() => void) | null = null;
  private readonly tabId = Math.random().toString(36).slice(2);

  constructor(opts: LiveClientOptions = {}) {
    this.fetchImpl = () => opts.fetchImpl ?? fetch;
    this.backoff = opts.backoff ?? BACKOFF_MS;
    this.hiddenCloseMs = opts.hiddenCloseMs ?? HIDDEN_CLOSE_MS;
    this.silenceMs = opts.silenceMs ?? SILENCE_MS;
    this.tabs = opts.tabs ?? null;
  }

  /** Rola tej karty we współdzielonym strumieniu. */
  get role(): LiveRole {
    return this.roleNow;
  }

  /** Migawka stanu dla `useSyncExternalStore`. */
  getState = (): LiveState => this.state;

  /** Zmiana stanu (do przerysowań Reacta). Liczy się jako subskrybent połączenia. */
  subscribeState = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    this.sync();
    return () => {
      this.listeners.delete(listener);
      this.sync();
    };
  };

  /** Zdarzenia różnicowe (scena, listy), bez przerysowań Reacta na każde zdarzenie. */
  subscribe(handler: Handler): () => void {
    this.handlers.add(handler);
    this.sync();
    return () => {
      this.handlers.delete(handler);
      this.sync();
    };
  }

  /** Czy połączenie jest otwarte albo się łączy. */
  get active(): boolean {
    return this.channel !== null || this.abort !== null || this.timer !== null || this.paused || this.waitVisible;
  }

  private get wanted(): boolean {
    return this.handlers.size + this.listeners.size > 0;
  }

  private sync() {
    const wanted = this.handlers.size + this.listeners.size > 0;
    if (wanted && !this.active) this.open();
    else if (!wanted && this.active) this.close();
  }

  private set(next: LiveState) {
    if (next === this.state) return;
    const prev = this.state;
    this.state = next;
    if (this.roleNow === "leader" && (prev.status !== next.status || prev.error !== next.error || prev.attempt !== next.attempt)) {
      this.post({ t: "status", status: next.status, error: next.error, attempt: next.attempt });
    }
    this.notify();
  }

  private post(message: TabMessage) {
    try {
      this.channel?.postMessage(message);
    } catch {
      /* kanał zamknięty razem z kartą */
    }
  }

  /** Przy dużym ruchu React dostaje najwyżej kilka powiadomień na sekundę (stan jest zawsze aktualny w `getState`). */
  private notify() {
    const now = Date.now();
    const wait = NOTIFY_MS - (now - this.lastNotify);
    if (wait <= 0) {
      this.flush();
    } else if (this.notifyTimer === null) {
      this.notifyTimer = setTimeout(() => this.flush(), wait);
    }
  }

  private flush() {
    if (this.notifyTimer !== null) clearTimeout(this.notifyTimer);
    this.notifyTimer = null;
    this.lastNotify = Date.now();
    for (const l of [...this.listeners]) l();
  }

  private setStatus(status: LiveStatus) {
    if (this.state.status !== status) this.set({ ...this.state, status });
  }

  private open() {
    this.attempt = 0;
    this.setStatus("connecting");
    if (typeof window !== "undefined") {
      window.addEventListener("online", this.wake);
      document.addEventListener("visibilitychange", this.wake);
    }
    if (!this.tabs) {
      this.roleNow = "solo";
      void this.connect();
      return;
    }
    // karta czeka w kolejce do zamka i do tego czasu dostaje ramki od lidera
    this.roleNow = "follower";
    const channel = this.tabs.channel();
    this.channel = channel;
    channel.onmessage = (e) => this.onTab(e.data as TabMessage);
    this.post({ t: "hello", from: this.tabId });
    const ctrl = new AbortController();
    this.lockAbort = ctrl;
    this.tabs.locks
      .request(LOCK_NAME, { signal: ctrl.signal }, () => {
        if (this.lockAbort !== ctrl) return Promise.resolve(); // karta zrezygnowała w międzyczasie
        return new Promise<void>((release) => {
          this.releaseLock = release;
          this.lead();
        });
      })
      .catch(() => undefined); // rezygnacja przed przyznaniem zamka
  }

  /** Zamek przyznany: ta karta trzyma połączenie dla całej przeglądarki. */
  private lead() {
    this.roleNow = "leader";
    this.attempt = 0;
    this.post({ t: "status", status: this.state.status, error: this.state.error, attempt: 0 });
    void this.connect();
  }

  private onTab(m: TabMessage) {
    if (this.roleNow === "leader") {
      if (m.t === "hello") {
        this.post({ t: "status", status: this.state.status, error: this.state.error, attempt: this.state.attempt });
        if (this.state.loaded) this.post({ t: "msg", msg: { type: "snapshot", snapshot: toSnapshot(this.state) }, to: m.from });
      } else if (m.t === "reconnect") {
        this.reconnect();
      } else if (m.t === "wake") {
        this.wakeUp();
      }
      return;
    }
    if (this.roleNow !== "follower") return;
    if (m.t === "msg") {
      if (!m.to || m.to === this.tabId) this.deliver(m.msg);
    } else if (m.t === "status") {
      const lostSession = m.error === "auth.required" && this.state.error !== "auth.required";
      this.set({ ...this.state, status: m.status, error: m.error, attempt: m.attempt });
      if (lostSession && typeof window !== "undefined") window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    } else if (m.t === "poke") {
      if (!isHidden()) this.post({ t: "wake" });
    }
  }

  /**
   * Sieć wróciła albo karta znów jest widoczna: przy braku połączenia łączymy od razu (bez czekania na kolejną próbę).
   * Bez współdzielenia karta ukryta dłużej niż `hiddenCloseMs` zwalnia strumień (przeglądarka ma tylko 6 połączeń
   * na serwer), po powrocie łączy się z migawką. Karta bez połączenia budzi lidera.
   */
  private wake = () => {
    const hidden = isHidden();
    if (this.roleNow === "follower") {
      if (!hidden) this.post({ t: "wake" });
      return;
    }
    if (hidden) {
      if (this.roleNow === "solo" && this.hideTimer === null && !this.paused && !this.waitVisible) this.hideTimer = setTimeout(this.pause, this.hiddenCloseMs);
      return;
    }
    if (this.hideTimer !== null) clearTimeout(this.hideTimer);
    this.hideTimer = null;
    if (this.paused) {
      this.paused = false;
      this.reconnect();
      return;
    }
    this.wakeUp();
  };

  /** Któraś karta jest widoczna albo sieć wróciła: łączymy od razu, jeśli połączenia nie ma. */
  private wakeUp() {
    if (this.waitVisible) {
      this.reconnect();
      return;
    }
    const waiting = this.state.status === "offline" || this.timer !== null;
    if (waiting && this.state.error !== "auth.required") this.reconnect();
  }

  /** Połącz ponownie teraz (przycisk na ekranie, powrót sieci). Liczenie prób zaczyna się od nowa. */
  reconnect() {
    if (!this.wanted) return;
    if (this.roleNow === "follower") {
      this.post({ t: "reconnect" });
      return;
    }
    this.waitVisible = false;
    this.abort?.abort();
    this.abort = null;
    if (this.timer !== null) clearTimeout(this.timer);
    this.timer = null;
    this.attempt = 0;
    this.set({ ...this.state, status: "connecting", error: null, attempt: 0 });
    void this.connect();
  }

  private pause = () => {
    this.hideTimer = null;
    this.paused = true;
    this.abort?.abort();
    this.abort = null;
    if (this.timer !== null) clearTimeout(this.timer);
    this.timer = null;
    this.set({ ...this.state, status: "connecting", error: null, attempt: 0 });
  };

  /** Zamknięcie połączenia niezależnie od subskrybentów (podmiana modułu). */
  shutdown() {
    this.handlers.clear();
    this.listeners.clear();
    this.close();
  }

  private close() {
    if (typeof window !== "undefined") {
      window.removeEventListener("online", this.wake);
      document.removeEventListener("visibilitychange", this.wake);
    }
    this.abort?.abort();
    this.abort = null;
    if (this.timer !== null) clearTimeout(this.timer);
    this.timer = null;
    if (this.hideTimer !== null) clearTimeout(this.hideTimer);
    this.hideTimer = null;
    this.paused = false;
    this.waitVisible = false;
    if (this.notifyTimer !== null) clearTimeout(this.notifyTimer);
    this.notifyTimer = null;
    // zamek wraca do kolejki: połączenie przejmuje następna karta z widokiem na żywo
    this.lockAbort?.abort();
    this.lockAbort = null;
    this.releaseLock?.();
    this.releaseLock = null;
    if (this.channel) {
      this.channel.onmessage = null;
      this.channel.close();
    }
    this.channel = null;
    this.roleNow = "solo";
    this.state = EMPTY_STATE;
  }

  private deliver(msg: LiveMessage) {
    this.set(reduce(this.state, msg));
    if (this.roleNow === "leader") this.post({ t: "msg", msg });
    for (const h of [...this.handlers]) h(msg);
  }

  private async connect() {
    const ctrl = new AbortController();
    this.abort = ctrl;
    let bye = false;
    let replaced = false;
    let error = "network";
    // cisza dłuższa niż silenceMs (serwer pinguje co 15 s) to martwe połączenie: zrywamy je i łączymy od nowa
    let silent = false;
    let silence: ReturnType<typeof setTimeout> | null = null;
    const arm = () => {
      if (silence !== null) clearTimeout(silence);
      silence = setTimeout(() => {
        silent = true;
        ctrl.abort();
      }, this.silenceMs);
    };
    try {
      const res = await this.fetchImpl()("/api/live/stream", { headers: { Accept: "text/event-stream" }, signal: ctrl.signal });
      if (!res.ok || !res.body) {
        const code = res.status === 401 ? await errorCode(res) : null;
        if (code === "auth.required") {
          // brak sesji: jak w całej aplikacji powrót do logowania, ponawianie nic tu nie da
          if (typeof window !== "undefined") window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
          this.abort = null;
          this.set({ ...this.state, status: "offline", error: "auth.required" });
          return;
        }
        error = `http ${res.status}`;
        throw new Error(error);
      }
      error = "network";
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      arm();
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        arm();
        buffer += decoder.decode(value, { stream: true });
        let cut = buffer.indexOf("\n\n");
        while (cut >= 0) {
          const frame = buffer.slice(0, cut);
          buffer = buffer.slice(cut + 2);
          cut = buffer.indexOf("\n\n");
          const data = frame
            .split("\n")
            .filter((l) => l.startsWith("data: "))
            .map((l) => l.slice(6))
            .join("\n");
          if (!data) continue;
          let item: { kind?: string } & Record<string, unknown>;
          try {
            item = JSON.parse(data) as typeof item;
          } catch {
            continue; // uszkodzona ramka
          }
          if (item.kind === "snapshot") {
            this.attempt = 0;
            this.deliver({ type: "snapshot", snapshot: item as unknown as LiveSnapshot });
          } else if (item.kind === "bye") {
            bye = true;
          } else if (item.kind === "replaced") {
            replaced = true;
          } else if (item.kind === "element.changed") {
            this.deliver({ type: "element", element: String(item.element), id: String(item.id) });
          } else if (typeof item.kind === "string" && item.kind.startsWith("run.")) {
            this.deliver({ type: "event", event: item as unknown as LiveEvent });
          }
        }
      }
    } catch (err) {
      if (!silent && ((err as Error).name === "AbortError" || ctrl.signal.aborted)) return;
    } finally {
      if (silence !== null) clearTimeout(silence);
    }
    if (ctrl.signal.aborted && !silent) return;
    this.abort = null;
    if (replaced) {
      // miejsce przejęła inna przeglądarka (limit strumieni na użytkownika): bez komunikatu o błędzie.
      // Ukryta karta czeka na pokazanie (lider pyta też pozostałe karty), widoczna łączy się po najdłuższym odstępie.
      this.set({ ...this.state, status: "connecting", error: null, attempt: 0 });
      if (isHidden()) {
        this.waitVisible = true;
        this.post({ t: "poke" });
      } else {
        this.timer = setTimeout(() => {
          this.timer = null;
          if (this.wanted) void this.connect();
        }, this.backoff[this.backoff.length - 1]);
      }
      return;
    }
    // zamknięcie przez serwer (bye, restart węzła) to nie błąd: wraca się od razu, bez przyczyny na ekranie.
    // Przełączanie węzłów API (brak odpowiedzi, 502/503/504) przez pierwsze próby też nie jest błędem na ekranie.
    const restarting = error === "network" || /^http 50[234]$/.test(error);
    const quiet = bye || (restarting && this.attempt < QUIET_ATTEMPTS);
    this.set({ ...this.state, status: quiet ? "connecting" : "offline", error: quiet ? null : error, attempt: this.attempt + 1 });
    this.schedule(bye);
  }

  private schedule(immediate: boolean) {
    const delay = immediate ? this.backoff[0] : this.backoff[Math.min(this.attempt, this.backoff.length - 1)];
    this.attempt += 1;
    this.timer = setTimeout(() => {
      this.timer = null;
      if (this.handlers.size + this.listeners.size === 0) return;
      this.setStatus("connecting");
      void this.connect();
    }, delay);
  }
}

/** Jeden klient na kartę przeglądarki, jedno połączenie na całą przeglądarkę (lider wśród kart). */
export const liveClient = new LiveClient({ tabs: browserTabs() });

// podmiana modułu w trybie deweloperskim nie zostawia starego połączenia (każde zajmuje miejsce w limicie strumieni)
if (import.meta.hot) import.meta.hot.dispose(() => liveClient.shutdown());

/** Stan na żywo (aktywne uruchomienia, sloty, statystyki, stan połączenia). */
export function useLive(client: LiveClient = liveClient): LiveState {
  return useSyncExternalStore(client.subscribeState, client.getState, client.getState);
}

/** Zdarzenia różnicowe bez przerysowań Reacta (np. dla sceny). Zwraca funkcję odsubskrybowania. */
export function subscribeLive(handler: Handler, client: LiveClient = liveClient): () => void {
  return client.subscribe(handler);
}

/** Wybrany fragment stanu na żywo. Selektor musi zwracać wartość prosta (liczba, napis, bool), by nie przerysowywać bez potrzeby. */
export function useLiveSelector<T extends string | number | boolean | null>(selector: (s: LiveState) => T, client: LiveClient = liveClient): T {
  const read = () => selector(client.getState());
  return useSyncExternalStore(client.subscribeState, read, read);
}

/** Zdarzenia zakończenia i startu uruchomienia: typowy powód odświeżenia listy. */
export const isRunBoundary = (e: LiveEvent): boolean => e.kind === "run.started" || e.kind === "run.finished" || e.kind === "run.queued";

/**
 * Odświeżanie listy zdarzeniami: pasujące zdarzenie wywołuje `reload` (po 400 ms, zdarzenia zlewają się w jedno).
 * Zwraca `true`, gdy strumień działa. Wtedy lista może rzadziej odpytywać serwer, a przy `false` wraca do odpytywania.
 */
export function useLiveReload(match: (e: LiveEvent) => boolean, reload: () => void, client: LiveClient = liveClient): boolean {
  const live = useLiveSelector((s) => s.status === "live", client);
  const matchRef = useRef(match);
  matchRef.current = match;
  const reloadRef = useRef(reload);
  reloadRef.current = reload;
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | null = null;
    const off = client.subscribe((msg) => {
      if (msg.type !== "event" || !matchRef.current(msg.event)) return;
      if (timer !== null) clearTimeout(timer);
      timer = setTimeout(() => {
        timer = null;
        reloadRef.current();
      }, 400);
    });
    return () => {
      off();
      if (timer !== null) clearTimeout(timer);
    };
  }, [client]);
  return live;
}

/**
 * Element (np. proces albo zadanie) zmienił się u kogoś innego: woła `reload` (po 300 ms, zmiany się zlewają).
 * `id` `null` = każdy element tego rodzaju. Po ponownym połączeniu też odświeża, bo zmiany mogły przepaść.
 */
export function useElementLive(element: string, id: string | null, reload: () => void, client: LiveClient = liveClient): void {
  const reloadRef = useRef(reload);
  reloadRef.current = reload;
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | null = null;
    const off = client.subscribe((msg) => {
      const hit = msg.type === "snapshot" || (msg.type === "element" && msg.element === element && (id === null || msg.id === id));
      if (!hit) return;
      if (timer !== null) clearTimeout(timer);
      timer = setTimeout(() => {
        timer = null;
        reloadRef.current();
      }, 300);
    });
    return () => {
      off();
      if (timer !== null) clearTimeout(timer);
    };
  }, [client, element, id]);
}
