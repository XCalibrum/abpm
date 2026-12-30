// SPDX-License-Identifier: LicenseRef-ABPM
import type { PickerSource } from "@/modules/design_system";
import type { AuditInfo, FilterGroup } from "@/modules/design_system";
import type { AvatarColor } from "@/modules/agents/agentsApi";
import { emptyForm, type Form } from "@/modules/forms";
import { liftLines } from "./checkpoints";
import { joinOf } from "./forks";

/** Reguła zaawansowanego odszukania rekordu: warunek wyszukania i co zrobić z wynikiem. */
export interface MatchRule {
  filters: FilterGroup;
  on_one: "update" | "skip" | "fail";
  on_many: "update_first" | "fail" | "next";
}

export type StepKind = "task" | "manual" | "review" | "gate" | "wait" | "subprocess" | "object_save" | "object_read" | "service_call" | "script" | "publish" | "loop" | "loop_end" | "fork" | "join" | "end";
export type EdgeKind = "next" | "rework" | "error";

/**
 * Pool = tor jednego agenta; człowiek wchodzi do procesu przez opcje zadania (`ask_human`, `approval`).
 * Pool systemowy (`system`, bez agenta) mieści oczekiwania i zadania manualne — edytor tworzy go i usuwa sam.
 * `error` = ścieżka błędu: tu trafia proces, gdy krok się nie uda.
 */
export interface Pool {
  id: string;
  name: string;
  agent_id: string | null;
  system?: boolean;
  error?: boolean;
}

/** Komu przydzielić zadanie człowieka z kroku (`only` = tylko wskazanym, bez reszty osób z dostępem do procesu). */
export interface Assignees {
  user_ids: string[];
  group_ids: string[];
  only: boolean;
  /** osoby i grupy z danych przebiegu, np. `input:odbiorcy` (parametr typu „Użytkownik” albo „Grupa”) */
  sources?: string[];
  /** każda osoba (także każdy członek grupy) dostaje własne zadanie, krok czeka na wszystkie */
  split?: boolean;
}

export const NO_ASSIGNEES: Assignees = { user_ids: [], group_ids: [], only: false };

export interface ToolScope {
  tools: { service_id: string; operation: string }[];
  /** `tools: null` = wszystkie narzędzia serwera, które agent ma */
  servers: { server_id: string; tools: string[] | null }[];
}

export interface Step {
  id: string;
  pool: string;
  kind: StepKind;
  title: string;
  instructions: string;
  /** zadanie: agent może dopytać człowieka o doprecyzowanie */
  ask_human?: boolean;
  /** zadanie: człowiek akceptuje wynik przed dalszym krokiem (odrzucenie = poprawka w tym kroku) */
  approval?: boolean;
  /** zadanie: najwięcej powrotów do poprawki; oczekiwanie z ponowieniem: najwięcej ponowień */
  max_rounds: number;
  /** zadanie: zawężenie narzędzi agenta w tym kroku (brak = wszystkie) */
  scope?: ToolScope | null;
  /** zadanie z zakresem: przy braku narzędzi użyj pełnego zakresu */
  scope_fallback?: boolean;
  /** oczekiwanie: ile minut proces stoi */
  wait_minutes?: number;
  /** podgląd i akceptacja: czy można odrzucić (domyślnie tak; nie = jeden przycisk „Dalej”) */
  allow_reject?: boolean;
  /** zadanie manualne i podgląd: komu przydzielić zadanie poza osobami z dostępem do procesu */
  assignees?: Assignees;
  /** zadanie manualne do odhaczenia: tytuł, treść i przycisk „Zrobione”, bez formularza */
  ack?: boolean;
  /** zadanie manualne i podgląd: aplikacje pokazują nowe zadanie jako powiadomienie systemowe */
  notify?: boolean;
  /** zadanie manualne: formularz, który wypełnia człowiek (`instructions` = jego polecenie) */
  form?: Form;
  /** podproces: uruchamiany proces (`instructions` = opis wejścia dla niego) */
  process_id?: string | null;
  /** podproces: polecenie, według którego AI buduje parametry */
  param_prompt?: string;
  /** podproces: klucz parametru → źródło albo `ask:opis dla AI` */
  param_map?: Record<string, string>;
  /** podproces: najwyżej tyle minut czekania na wynik */
  timeout_minutes?: number | null;
  /** zapis/odczyt obiektu: obiekt, na którym pracuje krok */
  object_id?: string | null;
  /** zapis: `create` dodaje rekord, `upsert` aktualizuje rekord o tej samej wartości pola `record_key` */
  record_mode?: "create" | "upsert";
  record_key?: string;
  /** zapis: klucz pola obiektu → źródło wartości (`input:`, `step:`, `field:`, `row:`, `const:`) */
  record_map?: Record<string, string>;
  /** zapis: źródło wielu wierszy (tabela z kroku albo z formularza) */
  record_rows?: string;
  /** odczyt: filtry (`field`, `op`, `value`) i największa liczba wierszy */
  /** wyrażenie filtra (drzewo grup I/LUB), dawna lista z `group` też się wczytuje */
  record_filters?: FilterGroup | { field: string; op: string; value: string; group?: number }[];
  record_limit?: number;
  /** zapis (upsert): kolejne pola dopasowania po `record_key` (np. telefon, potem e-mail) */
  record_keys?: string[];
  /** zapis upsert, tryb zaawansowany: reguły dopasowania po kolei i co zrobić, gdy żadna nie trafi */
  record_match?: MatchRule[];
  record_match_fallback?: "create" | "skip" | "fail";
  /** wywołanie usługi: usługa, nazwa operacji i skąd brać argumenty (`param`, `body`, `body.pole.podpole` → źródło) */
  service_id?: string | null;
  service_operation?: string;
  call_params?: Record<string, string>;
  /** wywołania z tego kroku pomijają poczekalnię */
  skip_hold?: boolean;
  script?: string;
  script_inputs?: Record<string, string>;
  /** publikacja wyniku: wartość klucza rekordu (`object_id` + `record_key`), status i teksty do wyszukiwania (źródła jak w `record_map`) */
  result_subject?: string;
  result_status?: string;
  /** publikacja: aktualizuj wcześniejszy wynik tego kroku dla tego samego rekordu (domyślnie nowy wynik) */
  result_update?: boolean;
  /** aktualizacja bez znalezionego wyniku: utwórz nowy albo zatrzymaj krok z błędem */
  result_missing?: "create" | "error";
  result_search?: string[];
  /** odczyt: `random` = losowe rekordy spośród pasujących */
  record_order?: "default" | "random";
  /** pętla: po elementach listy (`loop_items`) albo zadaną liczbę razy (`loop_count` albo źródło `loop_count_from`), najwyżej `loop_max` */
  loop_mode?: "list" | "count";
  loop_items?: string;
  loop_count?: number;
  loop_count_from?: string;
  loop_max?: number;
  /** koniec pętli: id kroku „Pętla”, który ją otwiera */
  loop_of?: string;
  /** rozdziel: nazwy gałęzi w kolejności wyjść, transakcja na rekordach i limit czekania na blokadę */
  branch_names?: string[];
  transaction?: boolean;
  lock_timeout_seconds?: number;
  /** połącz: czekaj na wszystkie gałęzie albo idź dalej po pierwszej */
  join_mode?: "all" | "first";
}

export const RULE_OPS = ["eq", "ne", "gt", "gte", "lt", "lte", "contains"] as const;

/** Warunek gałęzi liczony z danych przebiegu (bez AI): źródło wartości, porównanie i oczekiwana wartość. */
export interface Rule {
  source: string;
  op: (typeof RULE_OPS)[number];
  value: string;
  /** wartość do porównania z danych przebiegu zamiast stałej (źródło jak `source`) */
  value_from?: string;
}

export interface Edge {
  id: string;
  source: string;
  target: string;
  kind: EdgeKind;
  /** tylko z bramki: warunek słowami; pusty = „w pozostałych przypadkach” */
  condition: string;
  /** tylko z bramki: warunek z danych zamiast słownego */
  when?: Rule | null;
}

export const CHANNEL_KINDS = ["desktop", "mobile", "mail", "salesforce"] as const;
export type ChannelKind = (typeof CHANNEL_KINDS)[number];
export const MAIL_PARTS = ["subject", "body", "sender", "attachments"] as const;
export type MailPart = (typeof MAIL_PARTS)[number];

/** Proces dostępny w aplikacji zewnętrznej: gdzie trafia tekst albo części wiadomości i czy wynik wraca od razu. */
export interface Channel {
  kind: ChannelKind;
  input_key: string;
  mail: Record<MailPart, string>;
  show_result: boolean;
}

export const newChannel = (kind: ChannelKind): Channel => ({ kind, input_key: "", mail: { subject: "", body: "", sender: "", attachments: "" }, show_result: false });

export interface ProcessSpec {
  name: string;
  description: string;
  pools: Pool[];
  steps: Step[];
  edges: Edge[];
  /** pierwszy krok — po bloczku startowym */
  start: string | null;
  /** bloczek startowy: co uruchamia proces (brak = człowiek z czatu) */
  trigger?: Trigger;
  /** parametry wejściowe procesu — wartości podaje się przy uruchomieniu i trafiają do agentów */
  inputs?: Form;
  /** obsługa błędu przebiegu: proces z Ustawień, własny proces albo nic */
  error_handling?: ErrorHandling;
  error_process_id?: string | null;
  /** powłoka i komendy lokalne także po przeczytaniu danych spoza firmy (włącza tylko człowiek) */
  foreign_shell?: boolean;
  /** „Dostępny w”: aplikacje zewnętrzne, z których można uruchomić proces */
  channels?: Channel[];
  /** punkty kontrolne: linie poziome na procesie */
  checkpoints?: Checkpoint[];
}

/** Punkt kontrolny: w tym miejscu agent sprawdza przebieg, a poprawki zatwierdza człowiek. */
export interface Checkpoint {
  id: string;
  title: string;
  /** kroki tuż nad linią (zob. `checkpoints.ts`) */
  after: string[];
  instructions: string;
  /** agent sprawdzający, pusty = agent pierwszego toru */
  agent_id: string | null;
  /** model tylko dla tego punktu, pusty = model agenta */
  model: string;
  assignees: Assignees;
  notify: boolean;
}

export const newCheckpoint = (spec: ProcessSpec, title: string, after: string[]): Checkpoint => ({
  id: newId("punkt", [...(spec.checkpoints ?? []).map((c) => c.id), ...spec.steps.map((s) => s.id)]),
  title,
  after,
  instructions: "",
  agent_id: null,
  model: "",
  assignees: NO_ASSIGNEES,
  notify: false,
});

export type ErrorHandling = "default" | "process" | "none";

/** Zadanie manualne: dane obiektu do sprawdzenia i poprawy przez człowieka */
/** Harmonogram to zwykłe zdarzenie. `object`: proces dla rekordu obiektu. */
export type TriggerKind = "manual" | "form" | "event" | "object" | "process";
export interface Trigger {
  kind: TriggerKind;
  /** nazwa zdarzenia (`event`) */
  event: string;
  /** obiekt, którego rekord dostaje proces (`object`) */
  object_id?: string;
  /** wartości parametrów wejściowych przekazywane przy uruchomieniu ze zdarzenia */
  params?: Record<string, unknown>;
}
export const TRIGGER_KINDS: TriggerKind[] = ["manual", "form", "event", "object", "process"];
export const triggerOf = (spec: ProcessSpec): Trigger => spec.trigger ?? { kind: "manual", event: "" };

export interface PoolOut {
  id: string;
  name: string;
  agent_id: string | null;
  system?: boolean;
  error?: boolean;
  agent_name: string | null;
  /** opis agenta toru (pusty, gdy agenta nie ma) — podpowiedź po najechaniu na pool na kanwie */
  description?: string;
  avatar: { color: AvatarColor; variant: number } | null;
  missing: boolean;
}

export interface Issue {
  code: string;
  message: string;
  path: string;
  params: { step?: string; pool?: string };
}

export interface ProcessSummary extends AuditInfo {
  id: string;
  owner_id?: string;
  /** private — widzi tylko właściciel; public — wszyscy (tylko do odczytu i uruchamiania) */
  visibility?: "private" | "public";
  folder_id?: string | null;
  tags?: string[];
  name: string;
  description: string;
  pools: PoolOut[];
  step_count: number;
  ready: boolean;
  issue_count: number;
  /** numer ostatniej opublikowanej wersji (0 = nic nie opublikowano) */
  version: number;
  /** wersja, według której działają przebiegi; `null` = proces nieopublikowany */
  published_version: number | null;
  has_unpublished_changes: boolean;
  updated_at: string;
  /** skrót szkicu, do wykrycia zapisu z nieaktualnej wersji */
  revision?: string;
  /** rodzaj startu (`process` = proces pomocniczy, uruchamia go tylko inny proces) */
  trigger_kind?: TriggerKind;
  /** ktoś z ludzi dostaje zadanie (krok manualny, podgląd, akceptacja) */
  human_tasks?: boolean;
}

export interface ProcessDetail extends ProcessSummary {
  spec: ProcessSpec;
  issues: Issue[];
}

/** Rodzaje w palecie. „Koniec pętli” powstaje razem z „Pętlą”, „Połącz” i bramkę równoległą ustawia system (`joins.ts`). */
export const STEP_KINDS: StepKind[] = ["task", "manual", "review", "gate", "wait", "subprocess", "object_save", "object_read", "service_call", "script", "publish", "loop", "end"];
/** Rodzaje kroków stojące wyłącznie w poolu systemowym (bez agenta). */
export const SYSTEM_KINDS: StepKind[] = ["wait", "manual", "review", "subprocess", "object_save", "object_read", "service_call", "script", "publish", "loop", "loop_end", "fork", "join"];
export const isLoopKind = (kind: StepKind) => kind === "loop" || kind === "loop_end";
/** Kroki, z których można wyprowadzić kilka przejść „dalej”. */
export const branches = (kind: StepKind | undefined) => kind === "gate" || kind === "fork";
/** Para kroków pętli: dla „Pętli” jej koniec, dla „Końca pętli” jej początek. */
export function loopPartner(spec: ProcessSpec, step: Step): Step | undefined {
  if (step.kind === "loop") return spec.steps.find((s) => s.kind === "loop_end" && s.loop_of === step.id);
  if (step.kind === "loop_end") return spec.steps.find((s) => s.id === step.loop_of && s.kind === "loop");
  return undefined;
}
export const isSystemKind = (kind: StepKind) => SYSTEM_KINDS.includes(kind);
/**
 * Rodzaje, które mogą stać też w torze agenta. „Uruchom proces” obok agenta, który zaczyna podproces: tylko układ.
 * Zadanie manualne nadal wykonuje człowiek, a agent toru jest jego asystentem.
 */
export const ANY_POOL_KINDS: StepKind[] = ["subprocess", "manual", "gate", "fork"];
/** Kroki z drogą `rework`: zadanie — „gdy odrzucone”, oczekiwanie — ponowienie. */
export const REWORK_SOURCES: StepKind[] = ["task", "wait", "review"];
export const SYSTEM_POOL = "system";
const systemPool: Pool = { id: SYSTEM_POOL, name: "", agent_id: null, system: true };
export const isSystem = (pool: { system?: boolean } | undefined) => !!pool?.system;

/** Pool systemowy istnieje dokładnie wtedy, gdy są w nim kroki bez agenta (oczekiwania, zadania manualne) — zawsze ostatni. */
export function tidySystemPool(spec: ProcessSpec): ProcessSpec {
  const pools = spec.pools.filter((p) => !p.system);
  const system = spec.pools.find((p) => p.system) ?? systemPool;
  const needed = spec.steps.some((s) => (isSystemKind(s.kind) || s.pool === system.id) && (s.pool === system.id || !spec.pools.some((p) => p.id === s.pool && !p.system)));
  return needed ? { ...spec, pools: [...pools, system] } : { ...spec, pools };
}

/** Czas oczekiwania słowami: „15 min”, „2 godz.”, „1 dzień”. */
export function formatMinutes(min: number): string {
  if (min % 1440 === 0) return `${min / 1440} ${min === 1440 ? "dzień" : "dni"}`;
  if (min % 60 === 0) return `${min / 60} godz.`;
  return `${min} min`;
}

/** Nowy identyfikator `<prefiks><n>` niekolidujący z istniejącymi. */
export function newId(prefix: string, taken: Iterable<string>): string {
  const used = new Set(taken);
  let n = 1;
  while (used.has(`${prefix}${n}`)) n += 1;
  return `${prefix}${n}`;
}

export const nextOf = (spec: ProcessSpec, stepId: string) => spec.edges.filter((e) => e.source === stepId && e.kind === "next");
export const reworkOf = (spec: ProcessSpec, stepId: string) => spec.edges.find((e) => e.source === stepId && e.kind === "rework");

/**
 * Zapis kroku z formularza: treść kroku, a dla bramki (obu trybów) warunki jej gałęzi (słowne i z danych, w kolejności wyjść).
 * Przejścia, pool, rodzaj i start zmienia się na kanwie — formularz ich nie dotyka.
 */
export function updateStep(spec: ProcessSpec, step: Step, conditions: string[] = [], rules?: (Rule | null)[]): ProcessSpec {
  let n = 0;
  const edges = spec.edges.map((e) => {
    if (!branches(step.kind) || e.source !== step.id || e.kind !== "next") return e;
    const at = n++;
    const condition = conditions[at];
    if (condition === undefined) return e;
    return { ...e, condition: condition.trim(), ...(rules ? { when: rules[at] ?? null } : {}) };
  });
  return { ...spec, steps: spec.steps.map((s) => (s.id === step.id ? step : s)), edges };
}

/** Miejsce wstawienia (z układu kanwy): przejście, krok przed nowym, krok po nowym (nad startem). */
export interface Slot {
  edge?: string;
  after?: string;
  before?: string;
  /** pool, w którym leży punkt */
  pool?: string;
  /** pool wybrany wprost (menu „+”): zadanie manualne staje w torze agenta, który zostaje asystentem */
  assistant?: boolean;
}

/** Koniec nie przecina przejścia i nie staje przed startem — tylko dopisuje się na końcu drogi. */
export const fits = (kind: StepKind, slot: Slot) => kind !== "end" || (!slot.edge && !slot.before);

/**
 * Pool dla nowego kroku: oczekiwanie i zadanie manualne — zawsze pool systemowy; inne — pool punktu, potem poole sąsiednich kroków,
 * potem pierwszy pool agenta (nigdy systemowy).
 */
export function poolFor(spec: ProcessSpec, slot: Slot, kind: StepKind): string | null {
  const edge = spec.edges.find((e) => e.id === slot.edge);
  // „Uruchom proces” zostaje w torze agenta, gdy tam go upuszczono
  // zadanie manualne dostaje asystenta tylko świadomie: menu „+” albo upuszczenie na pusty tor agenta. Punkty po
  // kroku i na przejściu leżą w torze agenta przypadkiem, więc tam zostaje w poolu systemowym
  const explicit = kind !== "manual" || slot.assistant || !(slot.edge || slot.after || slot.before);
  if (explicit && ANY_POOL_KINDS.includes(kind) && slot.pool && spec.pools.some((p) => p.id === slot.pool && !p.system)) return slot.pool;
  if (isSystemKind(kind)) return SYSTEM_POOL;
  // bramka z danych nie potrzebuje agenta: zostaje w ścieżce systemowej, gdy tam ją upuszczono albo gdy proces nie ma agentów
  if (kind === "gate" && (slot.pool === SYSTEM_POOL || !spec.pools.some((p) => !p.system))) return SYSTEM_POOL;
  const near = [slot.pool, ...[edge?.source, edge?.target, slot.after, slot.before].map((id) => spec.steps.find((s) => s.id === id)?.pool)];
  const agents = spec.pools.filter((p) => !p.system);
  return near.find((id) => agents.some((p) => p.id === id)) ?? agents[0]?.id ?? null;
}

/**
 * Wstawienie kroku w miejsce z kanwy (przeciągnięcie z palety albo „+”). Na przejściu krok wchodzi pomiędzy
 * (warunek gałęzi bramki zostaje na wejściu), pod krokiem — dopisuje się po nim, nad startem — staje się startem.
 * Zwraca `null`, gdy żaden pool nie przyjmuje rodzaju.
 */
export function insertStep(spec: ProcessSpec, slot: Slot, kind: StepKind, title: string, existing?: Step, endTitle = "Koniec pętli"): { spec: ProcessSpec; id: string } | null {
  // przestawione zadanie z asystentem zachowuje go, chyba że wraca do poola systemowego
  const keeps = existing?.kind === "manual" && slot.pool !== SYSTEM_POOL && spec.pools.some((p) => p.id === existing.pool && !p.system);
  const pool = keeps ? existing.pool : poolFor(spec, slot, kind);
  if (!pool || !fits(kind, slot)) return null;
  const id = existing?.id ?? newId("s", spec.steps.map((s) => s.id));
  let edges = [...spec.edges];
  const link = (source: string, target: string, kind: EdgeKind = "next", condition = "", when?: Rule | null) => edges.push({ id: newId("e", edges.map((e) => e.id)), source, target, kind, condition, ...(when ? { when } : {}) });
  let pred: string | null = null;
  let start = spec.start;
  const cut = edges.find((e) => e.id === slot.edge);
  if (cut) {
    edges = edges.filter((e) => e !== cut);
    link(cut.source, id, "next", cut.condition, cut.when);
    link(id, cut.target);
    pred = cut.source;
  } else if (slot.before) {
    link(id, slot.before);
    if (start === slot.before) start = id;
  } else {
    pred = slot.after ?? suggestAfter(spec);
    if (pred) link(pred, id);
  }
  if (start === null && kind !== "end") start = id;
  const step: Step = existing ? { ...existing, pool } : { id, pool, kind, title, instructions: "", max_rounds: 3, ...(kind === "loop" ? { loop_mode: "list" as const, loop_items: "", loop_count: 3, loop_count_from: "", loop_max: 100 } : {}), ...(kind === "wait" ? { wait_minutes: 5 } : {}), ...(kind === "subprocess" ? { process_id: null, timeout_minutes: null } : {}), ...(kind === "object_save" ? { object_id: null, record_mode: "create" as const, record_key: "", record_map: {}, record_rows: "" } : {}), ...(kind === "object_read" ? { object_id: null, record_filters: { op: "and" as const, items: [] }, record_limit: 50 } : {}), ...(kind === "service_call" ? { service_id: null, service_operation: "", call_params: {} } : {}), ...(kind === "script" ? { script: "", script_inputs: {} } : {}), ...(kind === "manual" || kind === "review" || kind === "publish" ? { form: emptyForm() } : {}), ...(kind === "publish" ? { object_id: null, record_key: "", result_subject: "", result_status: "", result_search: [], result_update: false, result_missing: "create" as const } : {}) };
  let made = tidySystemPool({ ...spec, steps: [...spec.steps, step], edges, start });
  // nowy krok pod „Rozdziel” to kolejna gałąź: od razu dochodzi do „Połącz”, a pusta droga na skróty znika
  if (!existing && kind !== "join" && slot.after && spec.steps.find((s) => s.id === slot.after)?.kind === "fork") {
    const join = joinOf(spec, slot.after);
    if (join) {
      const rest = made.edges.filter((e) => !(e.source === slot.after && e.target === join.id && e.kind === "next"));
      made = { ...made, edges: [...rest, { id: newId("e", made.edges.map((e) => e.id)), source: id, target: join.id, kind: "next", condition: "" }] };
    }
  }
  if (existing || (kind !== "loop" && kind !== "fork")) return { spec: made, id };
  // nowa pętla przychodzi od razu ze swoim końcem: między nimi wstawia się kroki powtarzane
  const after = made.edges.find((e) => e.source === id && e.kind === "next");
  const closed = insertStep(made, after ? { edge: after.id } : { after: id }, kind === "loop" ? "loop_end" : "join", endTitle);
  if (!closed) return { spec: made, id };
  if (kind === "fork") return { spec: closed.spec, id };
  return { spec: { ...closed.spec, steps: closed.spec.steps.map((s) => (s.id === closed.id ? { ...s, loop_of: id } : s)) }, id };
}

/**
 * Odłączenie kroku bez rwania procesu: przejścia do niego prowadzą dalej tam, dokąd on prowadził (gdy miał jedną
 * drogę dalej), jego wyjścia i zwroty do poprawki wskazujące na niego znikają; start przechodzi na następnika.
 */
export function detachStep(spec: ProcessSpec, stepId: string): ProcessSpec {
  const step = spec.steps.find((s) => s.id === stepId);
  // pętla znika w całości (początek i koniec), kroki z jej środka zostają na swoim miejscu
  const partner = step ? loopPartner(spec, step) : undefined;
  if (partner) return detachStep(detachStep({ ...spec, steps: spec.steps.map((s) => (s.id === partner.id ? { ...s, kind: "task" as const, loop_of: "" } : s)) }, stepId), partner.id);
  // „Rozdziel” i „Połącz” z najwyżej jedną gałęzią znikają razem, gałąź zostaje w procesie
  const other = thinPair(spec, stepId);
  if (other) return detachStep(detachStep({ ...spec, steps: spec.steps.map((s) => (s.id === other || s.id === stepId ? { ...s, kind: "task" as const } : s)) }, stepId), other);
  const out = nextOf(spec, stepId);
  const cont = step && !branches(step.kind) && out.length === 1 ? (out[0]?.target ?? null) : null;
  const edges: Edge[] = [];
  const seen = new Set<string>();
  for (const e of spec.edges) {
    if (e.source === stepId) continue;
    const moved = e.target === stepId ? (e.kind === "next" && cont && e.source !== cont ? { ...e, target: cont } : null) : e;
    if (!moved || seen.has(`${moved.source}>${moved.target}:${moved.kind}`)) continue;
    // gałąź bez kroków nie zostaje: gdy „Rozdziel” ma inne drogi, droga wprost do „Połącz” znika razem z krokiem
    const kindOf = (id: string) => spec.steps.find((s) => s.id === id)?.kind;
    if (moved !== e && kindOf(moved.source) === "fork" && kindOf(moved.target) === "join" && nextOf(spec, moved.source).length > 1) continue;
    seen.add(`${moved.source}>${moved.target}:${moved.kind}`);
    edges.push(moved);
  }
  return liftLines(spec, tidySystemPool({ ...spec, steps: spec.steps.filter((s) => s.id !== stepId), edges, start: spec.start === stepId ? cont : spec.start }));
}

/** Dla „Rozdziel” lub „Połącz” pary z najwyżej jedną gałęzią: id partnera. */
function thinPair(spec: ProcessSpec, stepId: string): string | undefined {
  const step = spec.steps.find((s) => s.id === stepId);
  const thin = (forkId: string) => nextOf(spec, forkId).length <= 1;
  if (step?.kind === "fork") return thin(stepId) ? joinOf(spec, stepId)?.id : undefined;
  if (step?.kind !== "join") return undefined;
  return spec.steps.find((s) => s.kind === "fork" && thin(s.id) && joinOf(spec, s.id)?.id === stepId)?.id;
}

/** Przeniesienie kroku do innego poola agenta bez zmiany kolejności (przejścia zostają). */
export function moveToPool(spec: ProcessSpec, stepId: string, poolId: string): ProcessSpec | null {
  const step = spec.steps.find((s) => s.id === stepId);
  const pool = spec.pools.find((p) => p.id === poolId);
  if (!step || !pool || step.pool === poolId) return null;
  if (!ANY_POOL_KINDS.includes(step.kind) && (pool.system || isSystemKind(step.kind))) return null;
  return tidySystemPool({ ...spec, steps: spec.steps.map((s) => (s.id === stepId ? { ...s, pool: poolId } : s)) });
}

/** Czy punkt to obecne miejsce kroku (przejście do niego / z niego, punkt nad nim jako startem). */
export function sameSpot(spec: ProcessSpec, stepId: string, slot: Slot): boolean {
  const edge = spec.edges.find((e) => e.id === slot.edge);
  return !!edge && (edge.source === stepId || edge.target === stepId) ? true : slot.after === stepId || slot.before === stepId;
}

/**
 * Przeniesienie bramki razem z gałęziami: jej wyjścia (cele i warunki) zostają, zmienia się tylko wejście.
 * Przejścia do bramki znikają (poprzednik zostaje bez drogi dalej — widać „+” i uwagę), w nowym miejscu:
 * na przejściu A→B — A prowadzi do bramki, a B dochodzi jako kolejna gałąź; pod krokiem — krok prowadzi do bramki;
 * nad startem — bramka staje się startem, a dotychczasowy start jej gałęzią.
 */
function moveGate(spec: ProcessSpec, gate: Step, slot: Slot): ProcessSpec | null {
  const pool = poolFor(spec, slot, "gate");
  if (!pool) return null;
  const branches = nextOf(spec, gate.id);
  let edges = spec.edges.filter((e) => e.target !== gate.id);
  const link = (source: string, target: string, condition = "", when?: Rule | null) => {
    if (source === target || edges.some((e) => e.source === source && e.target === target && e.kind === "next")) return;
    edges.push({ id: newId("e", edges.map((e) => e.id)), source, target, kind: "next", condition, ...(when ? { when } : {}) });
  };
  let start = spec.start;
  if (start === gate.id) start = branches.map((b) => spec.steps.find((s) => s.id === b.target)).find((s) => s && s.kind !== "end")?.id ?? null;
  const cut = edges.find((e) => e.id === slot.edge);
  if (slot.edge && !cut) return null;
  if (cut) {
    edges = edges.filter((e) => e !== cut);
    link(cut.source, gate.id, cut.condition, cut.when);
    link(gate.id, cut.target);
  } else if (slot.before) {
    link(gate.id, slot.before);
    if (start === slot.before || start === null) start = gate.id;
  } else if (slot.after) {
    link(slot.after, gate.id);
  }
  return { ...spec, steps: spec.steps.map((s) => (s.id === gate.id ? { ...s, pool } : s)), edges, start };
}

/**
 * Przeniesienie kroku (przeciągnięcie na „+”): odłączenie i wstawienie w nowe miejsce z zachowaniem id,
 * nazwy i instrukcji; bramka przenosi się razem z gałęziami (`moveGate`). `null` = przeniesienie niemożliwe.
 */
export function moveStep(spec: ProcessSpec, stepId: string, slot: Slot): ProcessSpec | null {
  const step = spec.steps.find((s) => s.id === stepId);
  // początek i koniec pętli stoją w parze: przesuwa się kroki w jej środku, a pętlę usuwa i wstawia na nowo
  if (!step || isLoopKind(step.kind) || step.kind === "fork" || step.kind === "join" || sameSpot(spec, stepId, slot) || !fits(step.kind, slot)) return null;
  if (step.kind === "gate") return moveGate(spec, step, slot);
  const detached = detachStep(spec, stepId);
  if (slot.edge && !detached.edges.some((e) => e.id === slot.edge)) return null;
  return insertStep({ ...detached, steps: detached.steps }, slot, step.kind, step.title, step)?.spec ?? null;
}

/** Usunięcie kroku razem z przejściami do niego i z niego; usunięty pierwszy krok oddaje start jedynemu następnikowi (nie końcowi). */
export function removeStep(spec: ProcessSpec, stepId: string): ProcessSpec {
  const own = spec.steps.find((s) => s.id === stepId);
  // usunięcie pętli w formularzu kroku: znika para, środek zostaje podłączony
  if (own && (isLoopKind(own.kind) || thinPair(spec, stepId))) return detachStep(spec, stepId);
  const out = nextOf(spec, stepId);
  const steps = spec.steps.filter((s) => s.id !== stepId);
  return liftLines(
    spec,
    tidySystemPool({
      ...spec,
      steps,
      edges: spec.edges.filter((e) => e.source !== stepId && e.target !== stepId),
      start: spec.start === stepId ? (steps.find((s) => out.length === 1 && s.id === out[0]?.target && s.kind !== "end")?.id ?? null) : spec.start,
    }),
  );
}

/** Usunięcie poola razem z jego krokami. */
export function removePool(spec: ProcessSpec, poolId: string): ProcessSpec {
  const gone = spec.steps.filter((s) => s.pool === poolId).map((s) => s.id);
  const cleared = gone.reduce(removeStep, spec);
  return { ...cleared, pools: cleared.pools.filter((p) => p.id !== poolId) };
}

/** Asystent zadania manualnego: krok staje w torze agenta (nowym, gdy go brak) albo wraca do poola systemowego. */
export function setAssistant(spec: ProcessSpec, stepId: string, agentId: string | null): ProcessSpec {
  const own = spec.pools.find((p) => !p.system && !p.error && p.agent_id === agentId) ?? spec.pools.find((p) => !p.system && p.agent_id === agentId);
  const added: Pool | null = agentId && !own ? { id: newId("p", spec.pools.map((p) => p.id)), agent_id: agentId, name: "" } : null;
  const pool = agentId ? (own ?? added)!.id : SYSTEM_POOL;
  const pools = added ? [...spec.pools.filter((p) => !p.system), added, ...spec.pools.filter((p) => p.system)] : spec.pools;
  return tidySystemPool({ ...spec, pools, steps: spec.steps.map((s) => (s.id === stepId ? { ...s, pool } : s)) });
}

/** Czy z kroku `from` da się dojść do `to` przejściami „dalej”. */
export function reaches(spec: ProcessSpec, from: string, to: string): boolean {
  const seen = new Set([from]);
  const queue = [from];
  while (queue.length) {
    const id = queue.shift() as string;
    if (id === to) return true;
    for (const e of nextOf(spec, id)) {
      if (seen.has(e.target)) continue;
      seen.add(e.target);
      queue.push(e.target);
    }
  }
  return false;
}

export type LinkMode = "next" | "rework" | "error";

/**
 * Połączenie przeciągnięte z kotwicy kroku na inny krok. Kotwica „dalej”: z bramki — kolejna gałąź; z zadania
 * i oczekiwania — strzałka do wcześniejszego kroku to powrót (`rework`: do poprawki / ponowienie), do dalszego
 * — droga dalej (zastępuje dotychczasową). Kotwica „gdy odrzucone” (zadanie z akceptacją) — `rework` w dowolne
 * miejsce. `null` = połączenie bez sensu (do siebie, z końca, już istnieje).
 */
export function connectSteps(spec: ProcessSpec, sourceId: string, targetId: string, mode: LinkMode = "next"): ProcessSpec | null {
  const source = spec.steps.find((s) => s.id === sourceId);
  if (!source || sourceId === targetId || source.kind === "end" || !spec.steps.some((s) => s.id === targetId)) return null;
  const has = (kind: EdgeKind) => spec.edges.some((e) => e.source === sourceId && e.target === targetId && e.kind === kind);
  const add = (edges: Edge[], kind: EdgeKind) => [...edges, { id: newId("e", edges.map((e) => e.id)), source: sourceId, target: targetId, kind, condition: "" }];
  if (mode === "error") {
    if (has("error")) return null;
    return { ...spec, edges: add(spec.edges.filter((e) => !(e.source === sourceId && e.kind === "error")), "error") };
  }
  const rework = mode === "rework" || (!branches(source.kind) && REWORK_SOURCES.includes(source.kind) && reaches(spec, targetId, sourceId));
  if (rework) {
    if (!REWORK_SOURCES.includes(source.kind) || has("rework")) return null;
    return { ...spec, edges: add(spec.edges.filter((e) => !(e.source === sourceId && e.kind === "rework")), "rework") };
  }
  if (has("next")) return null;
  if (branches(source.kind)) return { ...spec, edges: add(spec.edges, "next") };
  return { ...spec, edges: add(spec.edges.filter((e) => !(e.source === sourceId && e.kind === "next")), "next") };
}

/** Usunięcie jednego przejścia (klik w strzałkę i kosz). */
export const removeEdge = (spec: ProcessSpec, edgeId: string): ProcessSpec => ({ ...spec, edges: spec.edges.filter((e) => e.id !== edgeId) });

/** Domyślne miejsce nowego kroku: ostatni dodany krok, z którego nie wychodzi jeszcze droga dalej. */
export function suggestAfter(spec: ProcessSpec): string | null {
  const open = spec.steps.filter((s) => s.kind !== "end" && !branches(s.kind) && nextOf(spec, s.id).length === 0);
  return open.at(-1)?.id ?? null;
}

const query = (params: string[]) => (params.some(Boolean) ? `?${params.filter(Boolean).join("&")}` : "");

/** Źródło okna wyboru procesu (szukanie i strony na serwerze). `exclude`: id, których nie ma na liście,
 * `detail`: dopisek przy nazwie, `helpersFirst`: procesy pomocnicze na początku. */
export const processSource = (exclude: string[] = [], detail?: (p: ProcessSummary) => string | undefined, helpersFirst = false): PickerSource<ProcessSummary> => ({
  path: `/processes${query([exclude.length ? `exclude=${exclude.map(encodeURIComponent).join(",")}` : "", helpersFirst ? "first_trigger=process" : ""])}`,
  folderScope: "processes",
  toItem: (p) => ({ id: p.id, label: p.name, detail: detail?.(p), folder_id: p.folder_id }),
});

/** Wybór procesu do ręcznego uruchomienia: serwer oddaje tylko opublikowane, bez uwag i ze startem dla człowieka. */
export const startableProcessSource: PickerSource<ProcessSummary> = {
  path: "/processes?startable=true",
  folderScope: "processes",
  toItem: (p) => ({ id: p.id, label: p.name, detail: p.description || undefined, folder_id: p.folder_id }),
};
