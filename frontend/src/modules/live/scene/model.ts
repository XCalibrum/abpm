// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Silnik sceny Zatoki: czysty (bez Reacta i bez przeglądarki), napędzany zdarzeniami strumienia na żywo.
 * Współrzędne to ułamki szerokości i wysokości kontenera (0..1). `apply` przyjmuje migawkę i zdarzenia,
 * `step(dt)` posuwa świat ze stałym krokiem. Pierwszy plan (do 12 ośmiornic, do 80 statków) jest symulowany
 * w pełni, nadmiar trafia na horyzont jako odległe bitwy, bez pojedynczych pocisków (tylko natężenie).
 */

import { isCritterLook } from "@/shared/look";
import type { LiveAvatar, LiveEvent, LiveMessage, LiveRunSummary } from "@/shared/live";

export interface SeaConfig {
  /** ośmiornic w rzędzie (4 na szerokim ekranie, 2 na wąskim) */
  cols: number;
  maxOctopi: number;
  maxShips: number;
  maxProjectiles: number;
  /** po ilu sekundach bez aktywnych statków ośmiornica znika */
  idleFadeSec: number;
  /** `prefers-reduced-motion`: statyczne ikony bez ruchu i pocisków */
  reduced: boolean;
  /** pociski, dym i błyski (wyłączone: zostają statki i macki, dla słabszych komputerów) */
  effects: boolean;
  /** tryb kompaktowy czatu: tylko ta rozmowa, jedna ośmiornica, bez horyzontu */
  conversationId?: string;
  /** styl graficzny (Ustawienia, System): `neuro` to siatka zamiast morza, `drones` to wieże i drony */
  look?: "sea" | "neuro" | "drones" | "penguins" | "egypt";
}

export const DEFAULT_CONFIG: SeaConfig = {
  cols: 4,
  maxOctopi: 12,
  maxShips: 80,
  maxProjectiles: 300,
  idleFadeSec: 60,
  reduced: false,
  effects: true,
};

export type ShipPhase = "queued" | "sail" | "hold" | "strike" | "sink" | "burn" | "leave" | "toss" | "victor" | "eaten";
export type OctoState = "idle" | "aiming" | "hit";

export interface Ship {
  runId: string;
  agentId: string;
  parentRunId: string | null;
  conversationId: string | null;
  small: boolean;
  phase: ShipPhase;
  x: number;
  y: number;
  tilt: number;
  alpha: number;
  /** czas w bieżącej fazie (s) */
  t: number;
  bornAt: number;
  /** pierwszoplanowy (symulowany i rysowany jako statek), inaczej tylko licznik na horyzoncie */
  near: boolean;
  /** napięcie łuku do tej chwili (s) */
  aimUntil: number;
  /** identyfikatory kul czekających na `tool_result` (FIFO) */
  balls: number[];
  /** kolor ognia i zakończenie, gdy wynik był błędem */
  status?: string;
}

export interface Octo {
  agentId: string;
  name: string;
  avatar: LiveAvatar;
  slot: number;
  x: number;
  y: number;
  alpha: number;
  leaving: boolean;
  state: OctoState;
  stateUntil: number;
  /** wektor do statku w ułamkach sceny, `key` rośnie przy każdym uderzeniu */
  strike: { x: number; y: number; key: number } | null;
  idleFor: number;
  /** sekundy od przegranej walki (agent skończył ostatnie zadanie), `null` gdy walczy dalej */
  dying: number | null;
  /** sekundy do końca trwającego walenia mackami w wodę (0 = macki spokojne) */
  slap: number;
  slapIn: number;
  /** styl `drones`: wektor od wieży do drona, w który celuje lufa (ułamki sceny) */
  aim?: { x: number; y: number };
}

/** Krąg na wodzie: `t` ujemne to opóźnienie (macka dopiero leci), `power` skaluje zasięg i siłę. */
export interface Ripple {
  x: number;
  y: number;
  t: number;
  dur: number;
  power: number;
}

export interface Projectile {
  id: number;
  kind: "arrow" | "ball";
  sx: number;
  sy: number;
  ex: number;
  ey: number;
  t: number;
  dur: number;
  arc: number;
  /** kula: lot, oczekiwanie na wynik, trafienie lub pudło */
  state: "flying" | "pending" | "done";
  fate: "ok" | "err" | null;
  agentId: string;
  runId: string;
  /** styl `drones`: pocisk z wieży, cel (`ex`, `ey`) podąża za dronem */
  homing?: boolean;
}

export interface Particle {
  kind: "flash" | "smoke" | "splash" | "bubble" | "fire" | "fountain" | "foam";
  x: number;
  y: number;
  vx: number;
  vy: number;
  life: number;
  max: number;
  size: number;
  color: string;
}

export interface Boat {
  id: number;
  agentId: string;
  sx: number;
  sy: number;
  ex: number;
  ey: number;
  t: number;
  dur: number;
}

interface Agent {
  id: string;
  name: string;
  avatar: LiveAvatar;
  runs: Set<string>;
  firstActive: number;
  lastActive: number;
  /** znaczniki czasu tool_use i speak z ostatnich 10 s (natężenie) */
  tools: number[];
  speaks: number[];
  errors: number;
  horizonSlot: number;
  flashAcc: number;
  shown: number;
  bumpAt: number;
}

export interface HorizonAgent {
  agentId: string;
  name: string;
  avatar: LiveAvatar;
  x: number;
  y: number;
  scale: number;
  ships: number;
  queued: number;
  errors: number;
  shown: number;
  bumpAt: number;
  intensity: number;
}

export interface SeaCounts {
  foregroundAgents: number;
  horizonAgents: number;
  foregroundShips: number;
  horizonShips: number;
  queued: number;
  runs: number;
}

const WINDOW_S = 10;
const STEP = 1 / 30;
const SAIL_SPEED = 0.2;
const HORIZON_COLS = 14;
const HORIZON_ROWS = 4;
const QUEUE_PER_ROW = 24;
const SPEAK_GAP = 0.4;
const STRIKE_S = 0.37;
/** Style `penguins` i `egypt`: pingwin dopada rybę (wielbłąd skarabeusza) (`EAT_GRAB_S`), wraca z nią na krę i połyka. Te same proporcje ma `peng-lunge` w CSS. */
export const EAT_S = 0.75;
const EAT_GRAB_S = 0.4;
const SINK_S = 1.8;
const BURN_S = 2.4;
/** asystent tekstu: ośmiornica łapie łódkę i wyrzuca ją za horyzont */
const TOSS_S = 1.6;
export const ASSISTANT_ID = "assistant";
/** przegrana ośmiornicy: obrywa i tonie (tyle samo trwa animacja `sea-sink`) */
export const OCTO_SINK_S = 2.8;
/** tyle trwa walenie mackami (animacja `sea-slap`: dwa uderzenia) */
const SLAP_S = 0.9;
const MAX_RIPPLES = 60;
/** zwycięski statek strzela i patrzy, potem odpływa */
const VICTOR_S = 2.4;
/** linia horyzontu (ułamek wysokości), nic nie pływa powyżej */
export const HORIZON_Y = 0.215;
const FOREGROUND_RANK_EVENTS = 0.2;

/** Pomieszane stanowiska ośmiornic na szerokim ekranie (bez równych rzędów, nie nachodzą na siebie). */
const SPOTS: readonly (readonly [number, number])[] = [
  [0.37, 0.84], [0.58, 0.6], [0.09, 0.61], [0.88, 0.83], [0.43, 0.47], [0.63, 0.87],
  [0.82, 0.64], [0.12, 0.86], [0.68, 0.43], [0.33, 0.67], [0.19, 0.44], [0.91, 0.47],
];
/** Stanowiska statków wokół ośmiornicy: za nią (wyżej) i przed nią (niżej) na przemian. */
const RING: readonly (readonly [number, number])[] = [
  [0, -0.15], [0.085, 0.05], [-0.085, -0.08], [-0.09, 0.06], [0.085, -0.09],
  [0.05, 0.09], [-0.045, -0.17], [0.045, -0.18], [-0.05, 0.095], [0.005, 0.11],
];

/** Uruchomienie się skończyło: statek tylko dogrywa animację. */
const over = (phase: ShipPhase) => phase === "sink" || phase === "burn" || phase === "leave" || phase === "toss" || phase === "strike" || phase === "victor" || phase === "eaten";

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

export function horizonSpot(slot: number): { x: number; y: number; scale: number } {
  const i = ((slot % (HORIZON_COLS * HORIZON_ROWS)) + HORIZON_COLS * HORIZON_ROWS) % (HORIZON_COLS * HORIZON_ROWS);
  const row = i % HORIZON_ROWS;
  const col = Math.floor(i / HORIZON_ROWS);
  return {
    x: 0.05 + (col + (row % 2) * 0.5) * (0.9 / HORIZON_COLS),
    y: HORIZON_Y + 0.018 + row * 0.022,
    scale: 0.42 + row * 0.14,
  };
}

export function queueSpot(index: number): { x: number; y: number } {
  return { x: 0.05 + (index % QUEUE_PER_ROW) * 0.039, y: 0.325 + Math.floor(index / QUEUE_PER_ROW) * 0.03 };
}

export class SeaModel {
  readonly cfg: SeaConfig;
  now = 0;
  octopi = new Map<string, Octo>();
  ships = new Map<string, Ship>();
  projectiles: Projectile[] = [];
  particles: Particle[] = [];
  boats: Boat[] = [];
  ripples: Ripple[] = [];
  private agents = new Map<string, Agent>();
  private nextId = 1;
  private strikeKey = 0;
  private acc = 0;
  private rebalanceIn = 0;
  private lastSpeak = new Map<string, number>();
  private lastBeat = 0;
  /** styl `drones`: to wieża strzela do drona, nie statek do ośmiornicy */
  private get critters(): boolean {
    return isCritterLook(this.cfg.look);
  }

  /** `drones`, `penguins` i `egypt`: atakuje wykonawca (wieża, pingwin, wielbłąd), a nie zadanie. */
  private get attacks(): boolean {
    return this.drones || this.critters;
  }

  private get drones(): boolean {
    return this.cfg.look === "drones";
  }
  /** liczniki zbiorcze z płynnym przejściem */
  shown = { agents: 0, ships: 0, queued: 0 };
  bump = { agents: -10, ships: -10, queued: -10 };
  private target = { agents: 0, ships: 0, queued: 0 };

  constructor(cfg: Partial<SeaConfig> = {}) {
    this.cfg = { ...DEFAULT_CONFIG, ...cfg };
  }

  // ------------------------------------------------------------ wejście

  apply(msg: LiveMessage): void {
    if (msg.type === "snapshot") this.applySnapshot(msg.snapshot.runs);
    else if (msg.type === "event") this.applyEvent(msg.event);
  }

  private accepts(conversationId: string | null | undefined): boolean {
    return !this.cfg.conversationId || conversationId === this.cfg.conversationId;
  }

  private applySnapshot(runs: LiveRunSummary[]): void {
    const seen = new Set<string>();
    for (const r of runs) {
      if (!this.accepts(r.conversation_id)) continue;
      seen.add(r.run_id);
      this.agent(r.agent_id, r.agent_name, r.avatar);
      let ship = this.ships.get(r.run_id);
      if (!ship) ship = this.addShip(r.run_id, r.agent_id, r.parent_run_id, r.conversation_id, true);
      if (r.status === "running" && ship.phase === "queued") this.startShip(ship, true);
    }
    for (const ship of [...this.ships.values()]) if (!seen.has(ship.runId) && !over(ship.phase)) this.forget(ship);
    this.rebalance();
    // po połączeniu statki trwających zadań od razu stoją na stanowiskach (bez rejsu z horyzontu)
    this.refreshStations();
    for (const ship of this.ships.values()) {
      const spot = this.stations.get(ship.runId);
      if (spot && seen.has(ship.runId) && ship.t === 0) {
        ship.x = spot.x;
        ship.y = spot.y;
      }
    }
  }

  private applyEvent(e: LiveEvent): void {
    if (!this.accepts(e.conversation_id) && !this.ships.has(e.run_id)) return;
    const a = this.agent(e.agent_id, e.agent_name, e.avatar);
    let ship = this.ships.get(e.run_id);
    if (e.kind === "run.finished") {
      if (ship) this.finish(ship, e.status ?? "succeeded");
      return;
    }
    if (!ship) {
      if (e.kind === "run.queued" || e.kind === "run.delegated" || e.kind === "run.started") {
        ship = this.addShip(e.run_id, e.agent_id, e.parent_run_id ?? null, e.conversation_id ?? null, false);
      } else return;
    }
    a.lastActive = this.now;
    switch (e.kind) {
      case "run.started":
        if (ship.phase === "queued") this.startShip(ship, false);
        break;
      case "run.delegated":
        this.launchBoat(ship);
        break;
      case "run.thinking":
        ship.aimUntil = this.now + 1.2;
        this.octoState(e.agent_id, "aiming", 1.2);
        break;
      case "run.speak":
        this.speak(ship, a, e.chars ?? 0);
        break;
      case "run.tool_use":
        this.cannon(ship, a);
        break;
      case "run.tool_result":
        this.resolveBall(ship, e.ok !== false);
        if (e.ok === false) a.errors += 1;
        break;
      default:
        break;
    }
    // wzrost aktywności uwzględnia cykliczne `rebalance` w `tick`, struktura (kolejka, start) od razu
    if (e.kind === "run.queued" || e.kind === "run.started" || e.kind === "run.delegated") this.rebalance();
  }

  // ------------------------------------------------------------ agenci i ośmiornice

  private agent(id: string, name: string, avatar?: LiveAvatar): Agent {
    let a = this.agents.get(id);
    if (!a) {
      a = { id, name, avatar: avatar ?? {}, runs: new Set(), firstActive: this.now, lastActive: this.now, tools: [], speaks: [], errors: 0, horizonSlot: this.freeHorizonSlot(), flashAcc: 0, shown: 0, bumpAt: -10 };
      this.agents.set(id, a);
    } else {
      if (name) a.name = name;
      if (avatar && Object.keys(avatar).length) a.avatar = avatar;
    }
    const o = this.octopi.get(id);
    if (o) {
      o.name = a.name;
      o.avatar = a.avatar;
    }
    return a;
  }

  private freeHorizonSlot(): number {
    const used = new Set([...this.agents.values()].map((a) => a.horizonSlot));
    let i = 0;
    while (used.has(i)) i += 1;
    return i;
  }

  private score(a: Agent): number {
    const recent = a.tools.filter((t) => this.now - t <= WINDOW_S).length + a.speaks.filter((t) => this.now - t <= WINDOW_S).length;
    return a.runs.size + FOREGROUND_RANK_EVENTS * recent;
  }

  octoPos(slot: number): { x: number; y: number } {
    if (this.cfg.maxOctopi === 1) return { x: 0.5, y: 0.66 };
    const cols = this.cfg.cols;
    const spot = cols === 4 ? SPOTS[slot] : undefined;
    if (spot) return { x: spot[0], y: spot[1] };
    const rows = Math.ceil(this.cfg.maxOctopi / cols);
    const row = Math.floor(slot / cols);
    const col = slot % cols;
    return { x: (col + 0.5) / cols + ((slot * 5) % 3 - 1) * 0.06, y: rows === 1 ? 0.8 : 0.84 - row * (0.38 / (rows - 1)) };
  }

  private freeSlot(): number {
    const used = new Set([...this.octopi.values()].map((o) => o.slot));
    let i = 0;
    while (used.has(i)) i += 1;
    return i;
  }

  private promote(a: Agent, slot?: number): void {
    const s = slot ?? this.freeSlot();
    const pos = this.octoPos(s);
    this.octopi.set(a.id, { agentId: a.id, name: a.name, avatar: a.avatar, slot: s, x: pos.x, y: pos.y, alpha: this.cfg.reduced ? 1 : 0, leaving: false, state: "idle", stateUntil: 0, strike: null, idleFor: 0, dying: null, slap: 0, slapIn: 0.5 + Math.random() * 3 });
    const spot = horizonSpot(a.horizonSlot);
    for (const ship of this.ships.values()) {
      if (ship.agentId !== a.id) continue;
      if (ship.phase !== "sail" && ship.phase !== "hold") continue;
      ship.x = spot.x;
      ship.y = spot.y;
    }
  }

  private foreground(): Octo[] {
    return [...this.octopi.values()].filter((o) => !o.leaving);
  }

  private rankedHorizon(): Agent[] {
    return [...this.agents.values()]
      .filter((a) => a.runs.size > 0 && !this.octopi.has(a.id))
      .sort((p, q) => this.score(q) - this.score(p) || p.firstActive - q.firstActive);
  }

  /** Pierwszy plan zawsze pokazuje najbardziej aktywnych agentów; przy remisie nikogo nie wypychamy. */
  private rebalance(): void {
    for (;;) {
      const fg = this.foreground();
      const best = this.rankedHorizon()[0];
      if (!best) break;
      if (fg.length < this.cfg.maxOctopi) {
        this.promote(best);
        continue;
      }
      const weakest = fg.filter((o) => o.dying === null).map((o) => ({ o, s: this.score(this.agents.get(o.agentId)!) })).sort((p, q) => p.s - q.s || q.o.idleFor - p.o.idleFor)[0];
      if (weakest && this.score(best) > weakest.s) {
        this.demote(weakest.o);
        this.promote(best, weakest.o.slot);
        continue;
      }
      break;
    }
    this.markNear();
  }

  /** Awans odległej bitwy na pierwszy plan (kliknięcie): zamiana z najmniej aktywną ośmiornicą. */
  promoteAgent(agentId: string): void {
    const a = this.agents.get(agentId);
    if (!a || this.octopi.get(agentId)) return;
    const fg = this.foreground();
    if (fg.length < this.cfg.maxOctopi) this.promote(a);
    else {
      const weakest = fg.filter((o) => o.dying === null).map((o) => ({ o, s: this.score(this.agents.get(o.agentId)!) })).sort((p, q) => p.s - q.s)[0];
      if (!weakest) return;
      this.demote(weakest.o);
      this.promote(a, weakest.o.slot);
    }
    this.markNear();
  }

  private demote(o: Octo): void {
    o.leaving = true;
    // statki wypchniętego agenta wracają na horyzont (stają się licznikiem)
    this.octopi.delete(o.agentId);
    this.fading = this.fading.filter((f) => f.agentId !== o.agentId);
    this.fading.push({ ...o, alpha: o.alpha });
  }

  /** ośmiornice w trakcie znikania (rysowane, ale poza pierwszym planem) */
  fading: Octo[] = [];

  private markNear(): void {
    const near: Ship[] = [];
    for (const s of this.ships.values()) {
      s.near = s.phase === "queued" ? true : this.octopi.has(s.agentId);
      if (s.near) near.push(s);
    }
    near.sort((p, q) => p.bornAt - q.bornAt);
    near.forEach((s, i) => {
      if (i >= this.cfg.maxShips) s.near = false;
    });
  }

  private octoState(agentId: string, state: OctoState, secs: number): void {
    const o = this.octopi.get(agentId);
    if (!o) return;
    o.state = state;
    o.stateUntil = this.now + secs;
  }

  // ------------------------------------------------------------ statki

  private addShip(runId: string, agentId: string, parent: string | null, conv: string | null, atStation: boolean): Ship {
    const a = this.agents.get(agentId)!;
    a.runs.add(runId);
    a.lastActive = this.now;
    const idx = this.queuedCount();
    const q = queueSpot(idx);
    const ship: Ship = { runId, agentId, parentRunId: parent, conversationId: conv, small: parent !== null, phase: "queued", x: q.x, y: q.y, tilt: 0, alpha: this.cfg.reduced ? 1 : 0, t: 0, bornAt: this.now + this.ships.size * 1e-6, near: true, aimUntil: 0, balls: [] };
    this.ships.set(runId, ship);
    if (atStation) ship.alpha = 1;
    return ship;
  }

  private queuedCount(): number {
    let n = 0;
    for (const s of this.ships.values()) if (s.phase === "queued") n += 1;
    return n;
  }

  private startShip(ship: Ship, immediate: boolean): void {
    ship.phase = "sail";
    ship.t = 0;
    this.markNear();
    this.refreshStations();
    if (immediate || this.cfg.reduced) {
      const spot = this.station(ship);
      if (spot) {
        ship.x = spot.x;
        ship.y = spot.y;
      }
      ship.phase = "hold";
      ship.alpha = 1;
    }
  }

  /** Miejsce ostrzału: nad ośmiornicą agenta, statki rozstawione w torach (bez nakładania). */
  station(ship: Ship): { x: number; y: number } | null {
    return this.stations.get(ship.runId) ?? null;
  }

  private stations = new Map<string, { x: number; y: number }>();

  private refreshStations(): void {
    this.stations.clear();
    const byAgent = new Map<string, Ship[]>();
    for (const s of this.ships.values()) {
      if ((s.phase !== "sail" && s.phase !== "hold") || !s.near) continue;
      const list = byAgent.get(s.agentId);
      if (list) list.push(s);
      else byAgent.set(s.agentId, [s]);
    }
    const single = this.cfg.maxOctopi === 1;
    for (const [agentId, mates] of byAgent) {
      const o = this.octopi.get(agentId);
      if (!o) continue;
      mates.sort((p, q) => p.bornAt - q.bornAt);
      if (single) {
        // scena czatu jest niska: statki w torach nad ośmiornicą
        const gap = Math.min(0.06, 0.5 / mates.length);
        mates.forEach((s, k) => this.stations.set(s.runId, { x: clamp(o.x + (k - (mates.length - 1) / 2) * gap, 0.04, 0.96), y: o.y - 0.3 - (k % 2) * 0.03 }));
        continue;
      }
      const spread = this.cfg.cols === 4 ? 1 : 1.6;
      mates.forEach((s, k) => {
        const [dx, dy] = RING[k % RING.length]!;
        const lap = Math.floor(k / RING.length);
        // drony wiszą nad swoją wieżą, także ponad linią horyzontu
        const y = this.drones ? clamp(o.y + dy * 0.6 - 0.21 - lap * 0.015, 0.09, 0.9) : clamp(o.y + dy - lap * 0.015, HORIZON_Y + 0.07, 0.95);
        this.stations.set(s.runId, { x: clamp(o.x + dx * spread * (this.drones ? 1.3 : 1) + lap * 0.015, 0.04, 0.96), y });
      });
    }
  }

  private finish(ship: Ship, status: string): void {
    const a = this.agents.get(ship.agentId);
    ship.status = status;
    if (status === "failed" || status === "timeout") if (a) a.errors += 1;
    if (a && this.loses(ship, a, status)) {
      this.defeat(ship, a);
      return;
    }
    const visible = ship.near && this.octopi.has(ship.agentId) && !this.cfg.reduced && ship.phase !== "queued";
    if (!visible) {
      if (a && !this.octopi.has(ship.agentId) && !this.cfg.reduced) {
        const spot = horizonSpot(a.horizonSlot);
        this.spawn("fountain", spot.x, spot.y + 0.01, 0, -0.05, 0.9, 0.012 * spot.scale * 2, status === "succeeded" ? "#ffffff" : "#ff6a4d");
      }
      this.forget(ship);
      return;
    }
    ship.t = 0;
    if (this.critters && status !== "cancelled") {
      const o = this.octopi.get(ship.agentId)!;
      if (status === "succeeded") {
        ship.phase = "eaten";
        o.strike = { x: ship.x - o.x, y: ship.y - o.y, key: (this.strikeKey += 1) };
        this.octoState(ship.agentId, "aiming", EAT_S);
      } else {
        // nieudane zadanie: ryba ucieka
        ship.phase = "leave";
        this.spawn("splash", ship.x, ship.y, 0, -0.06, 0.7, 0.018, "#e5484d");
        this.ripple(ship.x, ship.y + 0.02, 1);
      }
    } else if (status === "succeeded") {
      ship.phase = "strike";
      const o = this.octopi.get(ship.agentId)!;
      o.strike = { x: ship.x - o.x, y: ship.y - o.y, key: (this.strikeKey += 1) };
      o.aim = { x: ship.x - o.x, y: ship.y - o.y };
    } else if (status === "cancelled") ship.phase = "leave";
    else ship.phase = "burn";
    // ośmiornica nie czeka na zakończenie animacji, żeby uwolnić aktywność agenta
    a?.runs.delete(ship.runId);
  }

  /** Czy to koniec ostatniego zadania agenta: wtedy walkę przegrywa ośmiornica, a nie statek. */
  private loses(ship: Ship, a: Agent, status: string): boolean {
    if (this.critters || this.cfg.reduced || this.cfg.conversationId || a.id === ASSISTANT_ID) return false;
    if (status === "cancelled" || ship.phase === "queued") return false;
    const o = this.octopi.get(a.id);
    return !!o && o.dying === null && a.runs.size === 1 && a.runs.has(ship.runId);
  }

  /** Ostatnia salwa zwycięskiego statku i ośmiornica idzie pod wodę. */
  private defeat(ship: Ship, a: Agent): void {
    const o = this.octopi.get(a.id)!;
    a.runs.delete(ship.runId);
    ship.phase = "victor";
    ship.t = 0;
    ship.balls = [];
    o.dying = 0;
    o.strike = null;
    o.state = "hit";
    o.stateUntil = this.now + OCTO_SINK_S;
    this.projectiles = this.projectiles.filter((p) => p.runId !== ship.runId);
    for (const [i, dur] of [0.3, 0.55, 0.8].entries()) {
      this.spawn("flash", ship.x + (i - 1) * 0.015, ship.y - 0.02, 0, 0, 0.2, 0.022, "#ffd166");
      const ball = this.shoot({ kind: "ball", sx: ship.x, sy: ship.y - 0.01, ex: o.x + (i - 1) * 0.025, ey: o.y - 0.03, dur, arc: 0.1, runId: ship.runId, agentId: a.id });
      if (ball) ball.fate = "ok";
    }
  }

  /** Usunięcie bez animacji (migawka uzgadnia stan, brak widocznego statku, tryb ograniczonego ruchu). */
  private forget(ship: Ship): void {
    this.ships.delete(ship.runId);
    this.agents.get(ship.agentId)?.runs.delete(ship.runId);
    this.projectiles = this.projectiles.filter((p) => p.runId !== ship.runId || p.kind === "arrow");
    this.rebalance();
  }

  // ------------------------------------------------------------ strzały i armaty

  private speak(ship: Ship, a: Agent, chars: number): void {
    a.speaks.push(this.now);
    const last = this.lastSpeak.get(ship.runId) ?? -1;
    if (!ship.near || this.cfg.reduced || this.now - last < SPEAK_GAP * 0.5) return;
    this.lastSpeak.set(ship.runId, this.now);
    const o = this.octopi.get(ship.agentId);
    if (!o) return;
    const n = clamp(1 + Math.floor(chars / 80), 1, 5);
    for (let i = 0; i < n; i += 1) {
      const spread = (i - (n - 1) / 2) * 0.008;
      if (this.attacks) this.fire(o, ship, "arrow", 0.3 + i * 0.07, 0);
      else this.shoot({ kind: "arrow", sx: ship.x + spread, sy: ship.y - 0.03, ex: o.x + (Math.random() - 0.5) * 0.03, ey: o.y - 0.05 + (Math.random() - 0.5) * 0.02, dur: 0.5 + i * 0.05, arc: 0.05, runId: ship.runId, agentId: ship.agentId });
    }
  }

  private cannon(ship: Ship, a: Agent): void {
    a.tools.push(this.now);
    const o = this.octopi.get(ship.agentId);
    if (!ship.near || this.cfg.reduced || !o) return;
    if (this.attacks) {
      if (this.drones) this.spawn("flash", o.x, o.y - 0.08, 0, 0, 0.18, 0.02, "#ffd166");
      const missile = this.fire(o, ship, "ball", 0.7, 0.05);
      if (missile) ship.balls.push(missile.id);
      return;
    }
    this.spawn("flash", ship.x, ship.y - 0.01, 0, 0, 0.18, 0.022, "#ffd166");
    this.spawn("smoke", ship.x, ship.y - 0.015, 0.01, -0.03, 0.9, 0.02, "#aab0b8");
    const p = this.shoot({ kind: "ball", sx: ship.x, sy: ship.y - 0.01, ex: o.x, ey: o.y - 0.04, dur: 0.8, arc: 0.12, runId: ship.runId, agentId: ship.agentId });
    if (p) ship.balls.push(p.id);
  }

  /** Strzał z wieży w drona (styl `drones`). */
  private fire(o: Octo, ship: Ship, kind: Projectile["kind"], dur: number, arc: number): Projectile | null {
    o.aim = { x: ship.x - o.x, y: ship.y - o.y };
    const p = this.shoot({ kind, sx: o.x, sy: o.y - (this.drones ? 0.08 : 0.03), ex: ship.x, ey: ship.y, dur, arc, runId: ship.runId, agentId: ship.agentId });
    if (p) p.homing = true;
    return p;
  }

  private resolveBall(ship: Ship, ok: boolean): void {
    const id = ship.balls.shift();
    const p = this.projectiles.find((q) => q.id === id);
    if (!p) return;
    p.fate = ok ? "ok" : "err";
    if (p.state === "pending") this.landBall(p);
  }

  private shoot(p: Pick<Projectile, "kind" | "sx" | "sy" | "ex" | "ey" | "dur" | "arc" | "runId" | "agentId">): Projectile | null {
    if (!this.cfg.effects || this.cfg.reduced || this.projectiles.length >= this.cfg.maxProjectiles) return null;
    const proj: Projectile = { ...p, id: this.nextId++, t: 0, state: "flying", fate: null };
    this.projectiles.push(proj);
    return proj;
  }

  private landBall(p: Projectile): void {
    p.state = "done";
    const o = this.octopi.get(p.agentId);
    if (p.fate === "ok") {
      this.spawn("splash", p.ex, p.ey, 0, -0.05, 0.6, 0.014, "agent:" + p.agentId);
      // w stylu `drones` trafiony jest dron, wieża nie obrywa (poza przegraną salwą drona)
      if (o && !p.homing) {
        o.state = "hit";
        o.stateUntil = this.now + 0.4;
      }
    } else {
      // pudło: kula wpada do wody obok, czerwony plusk
      this.spawn("splash", p.ex + 0.04, p.ey + 0.05, 0, -0.04, 0.6, 0.014, "#e5484d");
      this.ripple(p.ex + 0.04, p.ey + 0.06, 0.7);
    }
  }

  private spawn(kind: Particle["kind"], x: number, y: number, vx: number, vy: number, life: number, size: number, color: string): void {
    if (this.cfg.reduced || !this.cfg.effects || this.particles.length > 600) return;
    this.particles.push({ kind, x, y, vx, vy, life, max: life, size, color });
  }

  private launchBoat(child: Ship): void {
    if (this.cfg.reduced || !child.parentRunId) return;
    const parent = this.ships.get(child.parentRunId);
    if (!parent || !parent.near) return;
    const o = this.octopi.get(child.agentId);
    const a = this.agents.get(child.agentId);
    const to = o ? { x: o.x, y: o.y - 0.06 } : a ? horizonSpot(a.horizonSlot) : null;
    if (!to) return;
    this.boats.push({ id: this.nextId++, agentId: child.agentId, sx: parent.x, sy: parent.y + 0.02, ex: to.x, ey: to.y, t: 0, dur: 1.4 });
  }

  // ------------------------------------------------------------ krok symulacji

  step(dtRaw: number): void {
    this.acc += clamp(dtRaw, 0, 0.1);
    while (this.acc >= STEP) {
      this.acc -= STEP;
      this.tick(STEP);
    }
  }

  private tick(h: number): void {
    this.now += h;
    this.tickShips(h);
    this.tickOctopi(h);
    this.tickProjectiles(h);
    this.tickEffects(h);
    this.tickHorizon(h);
    this.rebalanceIn -= h;
    if (this.rebalanceIn <= 0) {
      this.rebalanceIn = 0.5;
      this.rebalance();
    }
  }

  private tickShips(h: number): void {
    this.refreshStations();
    let queueIdx = 0;
    const order = [...this.ships.values()].sort((p, q) => p.bornAt - q.bornAt);
    for (const s of order) {
      s.t += h;
      if (s.phase === "victor") {
        s.tilt = Math.sin(this.now * 2) * 0.05;
        if (s.t >= VICTOR_S) {
          s.phase = "leave";
          s.t = 0;
        }
        continue;
      }
      if (s.alpha < 1 && s.phase !== "sink" && s.phase !== "burn") s.alpha = Math.min(1, s.alpha + h * 3);
      if (s.phase === "queued") {
        const q = queueSpot(queueIdx++);
        const k = this.cfg.reduced ? 1 : Math.min(1, h * 6);
        s.x += (q.x - s.x) * k;
        s.y += (q.y - s.y) * k;
        s.tilt = Math.sin(this.now * 1.6 + s.bornAt * 7) * 0.06;
      } else if (s.phase === "sail" || s.phase === "hold") {
        const spot = s.near ? this.station(s) : null;
        if (spot) this.moveShip(s, spot, h);
        s.tilt = Math.sin(this.now * 1.4 + s.bornAt * 5) * 0.05;
      } else if (s.phase === "eaten") {
        const o = this.octopi.get(s.agentId);
        if (!o || s.t >= EAT_S) {
          this.ships.delete(s.runId);
          continue;
        }
        if (s.t > EAT_GRAB_S) {
          const k = Math.min(1, h / (EAT_S - s.t + h));
          s.x += (o.x - s.x) * k;
          s.y += (o.y - s.y) * k;
        }
      } else if (s.phase === "strike") {
        s.tilt = Math.min(0.5, s.tilt + h * 1.2);
        if (s.t >= STRIKE_S) {
          if (s.agentId === ASSISTANT_ID) {
            s.phase = "toss";
            s.t = 0;
            this.spawn("splash", s.x, s.y + 0.02, 0, -0.05, 0.5, 0.014, "#ffffff");
          } else this.sinkShip(s);
        }
      } else if (s.phase === "sink") {
        s.tilt = Math.min(1.1, s.tilt + h * 0.5);
        s.y += h * 0.07;
        s.alpha = Math.max(0, 1 - s.t / SINK_S);
        if (Math.random() < h * 14) this.spawn("bubble", s.x + (Math.random() - 0.5) * 0.03, s.y, 0, -0.05, 0.8, 0.005, "#ffffff");
        if (s.t >= SINK_S) this.ships.delete(s.runId);
      } else if (s.phase === "burn") {
        s.tilt = Math.min(0.9, s.tilt + h * 0.35);
        if (s.t > 0.8) s.y += h * 0.05;
        s.alpha = s.t < 1 ? 1 : Math.max(0, 1 - (s.t - 1) / (BURN_S - 1));
        if (Math.random() < h * 20) this.spawn("fire", s.x + (Math.random() - 0.5) * 0.02, s.y - 0.03, 0, -0.07, 0.5, 0.012, "#ff7a29");
        if (Math.random() < h * 8) this.spawn("smoke", s.x, s.y - 0.04, 0.01, -0.04, 1, 0.018, "#555b63");
        if (s.t >= BURN_S) this.ships.delete(s.runId);
      } else if (s.phase === "toss") {
        // rzut łukiem w prawo aż na horyzont (maleje z odległością), z obrotem, nigdy po niebie
        s.x += h * 0.3;
        s.y = Math.max(HORIZON_Y + 0.015, s.y + h * ((HORIZON_Y + 0.015 - s.y) * 2 - Math.max(0, 0.35 - s.t * 0.7)));
        s.tilt += h * 7;
        s.alpha = Math.max(0, 1 - Math.max(0, s.t - TOSS_S * 0.6) / (TOSS_S * 0.4));
        if (s.t >= TOSS_S) this.ships.delete(s.runId);
      } else if (s.phase === "leave") {
        s.x += h * 0.22;
        s.tilt = 0.05;
        s.alpha = Math.max(0, 1 - Math.max(0, s.x - 0.95) * 8);
        if (s.x > 1.08 || s.t > 8) this.ships.delete(s.runId);
      }
    }
  }

  private moveShip(s: Ship, spot: { x: number; y: number }, h: number): void {
    const dx = spot.x - s.x;
    const dy = spot.y - s.y;
    const dist = Math.hypot(dx, dy);
    if (this.cfg.reduced) {
      s.x = spot.x;
      s.y = spot.y;
      s.phase = "hold";
      return;
    }
    if (dist > 0.008) {
      const step = Math.min(dist, SAIL_SPEED * h);
      s.x += (dx / dist) * step;
      s.y += (dy / dist) * step;
      s.phase = "sail";
    } else {
      s.phase = "hold";
      s.x = spot.x + Math.sin(this.now * 0.9 + s.bornAt * 3) * 0.003;
      s.y = spot.y + Math.cos(this.now * 1.1 + s.bornAt * 3) * 0.002;
    }
  }

  private sinkShip(s: Ship): void {
    s.phase = "sink";
    s.t = 0;
    if (this.drones) {
      // zestrzelony: błysk, odłamki w barwie agenta i dym
      this.spawn("flash", s.x, s.y, 0, 0, 0.35, 0.035, "#ffd166");
      for (let i = 0; i < 14; i += 1) {
        const a = (i / 14) * Math.PI * 2;
        this.spawn("splash", s.x, s.y, Math.cos(a) * 0.09, Math.sin(a) * 0.12, 0.7, 0.006, i % 2 ? "#ff9f43" : "agent:" + s.agentId);
      }
      this.spawn("smoke", s.x, s.y, 0.005, -0.02, 1.2, 0.025, "#64748b");
      return;
    }
    this.spawn("splash", s.x, s.y + 0.03, 0, -0.06, 0.7, 0.02, "agent:" + s.agentId);
    this.ripple(s.x, s.y + 0.02, 1.2);
  }

  private tickOctopi(h: number): void {
    for (const o of [...this.octopi.values()]) {
      o.alpha = this.cfg.reduced ? 1 : Math.min(1, o.alpha + h * 2);
      if (o.dying !== null) {
        this.tickDying(o, h);
        continue;
      }
      if (o.state !== "idle" && this.now >= o.stateUntil) o.state = "idle";
      this.tickSlap(o, h);
      const a = this.agents.get(o.agentId);
      const busy = a ? a.runs.size > 0 || [...this.ships.values()].some((s) => s.agentId === o.agentId) : false;
      o.idleFor = busy ? 0 : o.idleFor + h;
      if (o.idleFor > this.cfg.idleFadeSec) {
        this.octopi.delete(o.agentId);
        this.fading = this.fading.filter((f) => f.agentId !== o.agentId);
        this.fading.push(o);
        o.leaving = true;
        if (a && a.runs.size === 0) this.agents.delete(a.id);
      }
    }
    for (const o of this.fading) o.alpha -= h * 1.6;
    this.fading = this.fading.filter((o) => o.alpha > 0);
    // agenci bez uruchomień i bez ośmiornicy nie zajmują pamięci
    for (const a of this.agents.values()) if (a.runs.size === 0 && !this.octopi.has(a.id) && !this.fading.some((o) => o.agentId === a.id)) this.agents.delete(a.id);
  }

  private ripple(x: number, y: number, power: number, delay = 0): void {
    if (this.cfg.reduced || !this.cfg.effects || this.ripples.length >= MAX_RIPPLES) return;
    this.ripples.push({ x, y, t: -delay, dur: 1.6 + power * 0.8, power });
  }

  /** Co kilka sekund (w ogniu walki częściej) ośmiornica wali mackami: dwa uderzenia po bokach, fale i bryzgi. */
  private tickSlap(o: Octo, h: number): void {
    if (this.cfg.reduced || !this.cfg.effects || this.drones) return;
    o.slap = Math.max(0, o.slap - h);
    o.slapIn -= o.state === "idle" ? h : h * 2.5;
    if (o.slapIn > 0) return;
    o.slap = SLAP_S;
    o.slapIn = 4 + Math.random() * 6;
    const reach = 0.24 / Math.max(2, this.cfg.cols);
    for (const [i, side] of [-1, 1].entries()) {
      const x = o.x + side * reach;
      this.ripple(x, o.y + 0.045, 1, 0.2 + i * 0.12);
      for (let k = 0; k < 7; k += 1) this.spawn("foam", x + (Math.random() - 0.5) * 0.025, o.y + 0.04, (Math.random() - 0.3) * 0.05 * side, -0.05 - Math.random() * 0.08, 0.55 + Math.random() * 0.3, 0.0025 + Math.random() * 0.003, "#e8f7ff");
    }
  }

  private tickDying(o: Octo, h: number): void {
    const before = o.dying ?? 0;
    o.dying = before + h;
    o.slap = 0;
    // wielka fala, gdy idzie pod wodę
    if (before < 1.2 && o.dying >= 1.2) for (const delay of [0, 0.35, 0.7]) this.ripple(o.x, o.y + 0.04, 1.7, delay);
    if (o.dying > 0.9) {
      if (Math.random() < h * 16) this.spawn("bubble", o.x + (Math.random() - 0.5) * 0.09, o.y + 0.04, 0, -0.04, 0.8, 0.006, "#ffffff");
      if (Math.random() < h * 6) this.spawn("splash", o.x + (Math.random() - 0.5) * 0.1, o.y + 0.05, 0, -0.05, 0.6, 0.012, "#ffffff");
    }
    if (o.dying < OCTO_SINK_S) return;
    this.octopi.delete(o.agentId);
    const a = this.agents.get(o.agentId);
    if (a && a.runs.size === 0) this.agents.delete(a.id);
    // agent mógł w międzyczasie dostać nowe zadanie: wynurza się ponownie
    this.rebalance();
  }

  private tickProjectiles(h: number): void {
    for (const p of this.projectiles) {
      p.t += h; // czekająca kula też: z t - dur liczy się jej orbita
      if (p.homing) {
        const target = this.ships.get(p.runId);
        if (target) {
          p.ex = target.x;
          p.ey = target.y;
        } else p.state = "done"; // cel zniknął, pocisk razem z nim
      }
      if (p.state === "done" && p.kind === "ball") continue;
      if (p.state === "pending") continue;
      if (p.t < p.dur) continue;
      if (p.kind === "arrow") {
        p.state = "done";
        const o = this.octopi.get(p.agentId);
        if (o && !p.homing && o.state === "idle") {
          o.state = "hit";
          o.stateUntil = this.now + 0.15;
        }
      } else if (p.fate) this.landBall(p);
      else p.state = "pending";
    }
    this.projectiles = this.projectiles.filter((p) => p.state !== "done" || (p.kind === "arrow" && p.t < p.dur + 0.5));
    for (const b of this.boats) b.t += h;
    this.boats = this.boats.filter((b) => b.t < b.dur);
  }

  private tickEffects(h: number): void {
    for (const p of this.particles) {
      p.life -= h;
      p.x += p.vx * h;
      p.y += p.vy * h;
      if (p.kind === "splash" || p.kind === "fountain") p.vy += 0.12 * h;
      if (p.kind === "foam") p.vy += 0.3 * h;
    }
    for (const r of this.ripples) r.t += h;
    this.ripples = this.ripples.filter((r) => r.t < r.dur);
    this.particles = this.particles.filter((p) => p.life > 0);
  }

  private tickHorizon(h: number): void {
    for (const a of this.agents.values()) {
      a.tools = a.tools.filter((t) => this.now - t <= WINDOW_S);
      a.speaks = a.speaks.filter((t) => this.now - t <= WINDOW_S);
      if (this.octopi.has(a.id) || a.runs.size === 0 || this.cfg.reduced || this.cfg.conversationId) continue;
      // natężenie walki w tle: błyski z częstością tool_use, smugi z częstością speak
      a.flashAcc += (a.tools.length / WINDOW_S) * h;
      const spot = horizonSpot(a.horizonSlot);
      if (a.flashAcc >= 1) {
        a.flashAcc -= 1;
        this.spawn("flash", spot.x + (Math.random() - 0.5) * 0.03, spot.y, 0, 0, 0.2, 0.008 * spot.scale * 2, "#ffd166");
        this.spawn("smoke", spot.x, spot.y - 0.005, 0.004, -0.015, 0.8, 0.008 * spot.scale * 2, "#aab0b8");
      }
      if (a.speaks.length && this.now - this.lastBeat > 0.6 && Math.random() < (a.speaks.length / WINDOW_S) * h * 2) {
        this.spawn("flash", spot.x + (Math.random() - 0.5) * 0.04, spot.y - 0.005, 0.03, -0.01, 0.25, 0.004, "#ffffff");
      }
    }
    this.lastBeat = this.now;
    const c = this.counts();
    const nextTarget = { agents: c.horizonAgents, ships: c.horizonShips, queued: c.queued };
    for (const key of ["agents", "ships", "queued"] as const) {
      if (nextTarget[key] > this.target[key]) this.bump[key] = this.now;
      this.target[key] = nextTarget[key];
      this.shown[key] += (this.target[key] - this.shown[key]) * Math.min(1, h * 6);
      if (Math.abs(this.target[key] - this.shown[key]) < 0.02) this.shown[key] = this.target[key];
    }
    for (const a of this.agents.values()) {
      const total = this.horizonShipsOf(a.id);
      if (total > Math.round(a.shown)) a.bumpAt = this.now;
      a.shown += (total - a.shown) * Math.min(1, h * 6);
      if (Math.abs(total - a.shown) < 0.02) a.shown = total;
    }
  }

  // ------------------------------------------------------------ odczyt dla rysowania i testów

  private horizonShipsOf(agentId: string): number {
    let n = 0;
    for (const s of this.ships.values()) if (s.agentId === agentId && !s.near && !over(s.phase)) n += 1;
    return n;
  }

  horizon(): HorizonAgent[] {
    if (this.cfg.conversationId) return [];
    const out: HorizonAgent[] = [];
    for (const a of this.agents.values()) {
      if (this.octopi.has(a.id) || a.runs.size === 0) continue;
      const spot = horizonSpot(a.horizonSlot);
      let ships = 0;
      let queued = 0;
      for (const s of this.ships.values()) {
        if (s.agentId !== a.id) continue;
        if (s.phase === "queued") queued += 1;
        else if (s.phase === "sail" || s.phase === "hold") ships += 1;
      }
      out.push({ agentId: a.id, name: a.name, avatar: a.avatar, x: spot.x, y: spot.y, scale: spot.scale, ships: ships + queued, queued, errors: a.errors, shown: a.shown, bumpAt: a.bumpAt, intensity: a.tools.length + a.speaks.length });
    }
    return out.sort((p, q) => p.y - q.y);
  }

  counts(): SeaCounts {
    let foregroundShips = 0;
    let horizonShips = 0;
    let queued = 0;
    let runs = 0;
    for (const s of this.ships.values()) {
      if (over(s.phase)) continue;
      runs += 1;
      if (s.phase === "queued") queued += 1;
      if (s.near) foregroundShips += 1;
      else horizonShips += 1;
    }
    const horizonAgents = [...this.agents.values()].filter((a) => !this.octopi.has(a.id) && a.runs.size > 0).length;
    return { foregroundAgents: this.octopi.size, horizonAgents, foregroundShips, horizonShips, queued, runs };
  }

  /** Kto czeka w kolejce (licznik w rogu sceny): od najdłuższej kolejki. */
  queueByAgent(): { name: string; queued: number }[] {
    const out = new Map<string, number>();
    for (const s of this.ships.values()) if (s.phase === "queued") out.set(s.agentId, (out.get(s.agentId) ?? 0) + 1);
    return [...out].map(([id, queued]) => ({ name: this.agents.get(id)?.name ?? id, queued })).sort((p, q) => q.queued - p.queued || p.name.localeCompare(q.name));
  }

  /** Dane ośmiornicy do tooltipu i listy: bez treści. */
  agentInfo(agentId: string): { name: string; runs: number; queued: number; errors: number } | null {
    const a = this.agents.get(agentId);
    if (!a) return null;
    let queued = 0;
    for (const s of this.ships.values()) if (s.agentId === agentId && s.phase === "queued") queued += 1;
    return { name: a.name, runs: a.runs.size, queued, errors: a.errors };
  }

  /** Czy cokolwiek wymaga animacji (pętla rysowania może zasnąć, gdy zatoka jest pusta). */
  get idle(): boolean {
    return this.ships.size === 0 && this.projectiles.length === 0 && this.particles.length === 0 && this.boats.length === 0 && this.ripples.length === 0 && this.fading.length === 0;
  }
}
