// SPDX-License-Identifier: LicenseRef-ABPM
import type { AvatarColor } from "@/modules/agents/agentsApi";
import type { Form } from "@/modules/forms";
import type { StepKind } from "@/modules/process_editor/processApi";
import type { EffectClass } from "@/modules/services/servicesApi";

/** Wynik kroku „Podgląd i akceptacja” (lista; szczegóły mają jeszcze formularz, wartości i źródła pól). */
export interface ResultItem {
  id: string;
  run_id: string;
  step_id: string;
  process_name: string;
  title: string;
  /** opis od AI: tytuł rozpoznawczy, krótki opis i najważniejsze informacje (puste, gdy AI jeszcze nie skończyła) */
  headline?: string;
  /** nazwa i opis nadane przez człowieka (mają pierwszeństwo przed opisem od AI) */
  custom_name?: string;
  custom_note?: string;
  summary?: string;
  highlights?: { label: string; value: string }[];
  created_at: string;
  read: boolean;
  /** status do filtrowania (np. Zaakceptowane) i rekord, do którego należy wynik */
  status?: string;
  /** własny folder albo folder innego procesu, do którego przeniesiono wynik */
  folder_id?: string | null;
  shelf?: string | null;
  subject?: { object: string; key: string; value: string } | null;
}

export interface ResultSource {
  key: string;
  label: string;
  source: "manual" | "step" | "const" | "system" | "input";
  part: string;
  step_id: string;
  step_title: string;
}

export interface ResultDetail extends ResultItem {
  form: Form;
  values: Record<string, unknown>;
  sources: ResultSource[];
}

export type RunStatus = "running" | "waiting_human" | "waiting_time" | "paused" | "succeeded" | "failed" | "cancelled";
export const OPEN: RunStatus[] = ["running", "waiting_human", "waiting_time", "paused"];

export interface RunSummary {
  id: string;
  process_id: string | null;
  process_version: number;
  name: string;
  status: RunStatus;
  current_step: string | null;
  /** gałąź stoi przed punktem kontrolnym i czeka na pozostałe */
  waiting_checkpoint?: boolean;
  current_title: string | null;
  input: string;
  summary: string;
  /** skąd start: ręcznie, z rozmowy, zdarzenie, harmonogram, formularz zewnętrzny, podproces */
  source?: { kind: string; label: string };
  error: string | null;
  /** sprawa asystenta napraw czeka na decyzję człowieka */
  repair?: { case: string } | null;
  wake_at: string | null;
  created_at: string;
  finished_at: string | null;
  /** gałąź rozgałęzienia: przebieg nadrzędny i nazwa gałęzi */
  parent_run_id?: string | null;
  branch_name?: string | null;
  /** kto trzyma rekord, na który przebieg czeka */
  waiting_lock?: string | null;
  /** krok czeka na skutek w poczekalni */
  waiting_effect?: boolean;
}

/** Nazwa stanu: co naprawdę wstrzymuje przebieg. */
export const statusKey = (r: Pick<RunSummary, "status" | "waiting_lock" | "waiting_effect" | "waiting_checkpoint">): string => `run.status.${r.waiting_lock ? "waiting_lock" : r.waiting_checkpoint && r.status === "waiting_time" ? "waiting_checkpoint" : r.waiting_effect && r.status === "waiting_time" ? "waiting_effect" : r.waiting_effect && r.status === "waiting_human" ? "waiting_result" : r.status}`;

export interface RunBranch extends RunSummary {
  fork_step: string;
  fork_title: string;
  /** wyniki, z którymi gałąź weszła na „Rozdziel”, i to, co niesie na „Połącz” */
  input_data?: { title: string; text: string }[];
  output_data?: { title: string; text: string }[];
  steps?: { id: string; title: string; status: string; started_at: string; finished_at: string | null }[];
}

/** Zdarzenie z uruchomienia agenta (`GET /runs/:id`). */
export interface AgentEvent {
  seq: number;
  kind: string;
  data: Record<string, unknown>;
}

export interface RunArtifact {
  id: string;
  kind: "file" | "link";
  name: string;
  location: string;
  size: number | null;
}

/** Skutek przebiegu: jedno wywołanie operacji zapisu usługi (`GET /process-runs/:id/effects`). */
export interface RunEffect {
  id: string;
  agent_run_id: string | null;
  process_run_id: string | null;
  step_id: string | null;
  step_title: string | null;
  service_id: string;
  service_name: string;
  operation: string;
  /** środowisko usługi, do którego poszło wywołanie (puste przy poczcie i starych wpisach) */
  environment?: string;
  title: string;
  effect_class: EffectClass;
  /** `uncertain`: próba nieudana albo bez odpowiedzi, zapis mógł dojść do skutku. `waiting`: jeszcze da się zatrzymać */
  outcome: "waiting" | "sending" | "done" | "uncertain" | "stopped" | "unsent";
  /** wiadomość agenta albo operacja usługi */
  kind: "service" | "mail";
  /** kiedy skutek wyjdzie z poczekalni */
  send_at: string | null;
  /** wynik musi rozstrzygnąć człowiek */
  undecided: boolean;
  status: number | null;
  error: string | null;
  /** JSON argumentów po redakcji sekretów, długi jest ucięty */
  args: string;
  args_truncated: boolean;
  started_at: string;
  duration_ms: number;
}

export interface RunEffectsPage {
  items: RunEffect[];
  total: number;
  uncertain: number;
  waiting: number;
  /** czy osoba może zatrzymać i rozstrzygnąć skutki tego przebiegu */
  can_decide: boolean;
}

/** Obca wartość w argumencie sterującym narzędzia (`GET /process-runs/:id/taint`). */
export interface ForeignFinding {
  id: string;
  agent_run_id: string | null;
  process_run_id: string | null;
  step_id: string | null;
  step_title: string | null;
  via: "step" | "gateway" | "cli" | "mcp";
  service_id: string | null;
  service_name: string;
  tool: string;
  title: string;
  /** ścieżka argumentu, np. `body.to` */
  argument: string;
  kind: "recipient" | "account" | "url" | "command" | "path" | "target";
  /** wartość po redakcji sekretów, długa jest ucięta */
  value: string;
  sources: { kind: string; name: string }[];
  /** bariera: warned, held, released; brak = sama obserwacja */
  verdict?: "warned" | "held" | "released" | null;
  /** wartość widział i przyjął człowiek w kroku procesu */
  confirmed: boolean;
  created_at: string;
}

/** Grupa raportu (`GET /immunity/report`): ostatnia obserwacja i liczba podobnych. */
/** Wywołanie wstrzymane przez barierę, czeka na człowieka. */
export interface TaintHold {
  id: string;
  process_run_id: string | null;
  task_id: string | null;
  service_name: string;
  tool: string;
  title: string;
  arguments: { argument: string; value: string; sources: { kind: string; name: string }[] }[];
  /** `delete`: prośba o usunięcie z przebiegu, który czytał dane spoza firmy */
  kind?: "value" | "delete";
  status?: "pending" | "approved" | "rejected" | "done";
  /** co się stało z zatwierdzonym usunięciem */
  outcome?: string;
  created_at: string;
}

export interface ForeignGroup extends ForeignFinding {
  process_id: string | null;
  process_name: string | null;
  calls: number;
  runs: number;
}

export type StepStatus = "running" | "waiting" | "done" | "rejected" | "failed";
/** Metryki wykonania; `null` = dostawca nie podał (to nie zero). Widoczne tylko w widoku zaawansowanym. */
export interface RunMetrics {
  duration_ms?: number | null;
  wait_ms?: number | null;
  num_turns?: number | null;
  input_tokens?: number | null;
  output_tokens?: number | null;
  cache_read_tokens?: number | null;
  cache_write_tokens?: number | null;
  cost_usd?: number | null;
  tool_calls?: number | null;
  tool_errors?: number | null;
  model?: string | null;
  runtime?: string | null;
}

export interface RunStep {
  id: string;
  step_id: string;
  title: string;
  kind: StepKind;
  status: StepStatus;
  output: string;
  note: string;
  agent_run_id: string | null;
  voided?: boolean;
  metrics?: RunMetrics;
  agent: { id: string; name: string; avatar: { color: AvatarColor; variant: number } } | null;
  artifacts: RunArtifact[];
  started_at: string;
  finished_at: string | null;
}

export type TaskKind = "question" | "approval" | "manual" | "review" | "repair" | "repair_process" | "ack" | "checkpoint";
/** Zmiana zaproponowana przez asystenta zadania; wchodzi dopiero po zgodzie człowieka. */
export interface TaskProposal {
  id: string;
  status: "pending" | "accepted" | "rejected" | "replaced";
  changes: { field: string; before: string; after: string }[];
}

export interface TaskDraft {
  rev?: number;
  values?: Record<string, unknown>;
  records?: Record<string, Record<string, Record<string, unknown>>>;
  /** w której wersji dane pole zmieniła przyjęta propozycja asystenta */
  agent?: { values?: Record<string, number>; records?: Record<string, Record<string, Record<string, number>>> };
}

export interface HumanTask {
  id: string;
  run_id: string;
  step_id: string;
  kind: TaskKind;
  title: string;
  body: string;
  form: Form | null;
  /** podgląd i akceptacja: wartości wypełnione z procesu i pola wymagające decyzji człowieka */
  prefill?: Record<string, unknown> | null;
  undecided?: string[] | null;
  final: boolean;
  /** decyzja „usuń” albo „anuluj” (przebieg czytał dane spoza firmy) */
  deletion?: boolean;
  /** aplikacje pokazują nowe zadanie jako powiadomienie systemowe */
  notify?: boolean;
  /** podgląd: czy można odrzucić (brak = tak) */
  allow_reject?: boolean;
  /** zadanie manualne w torze agenta: agent pomaga w wykonaniu */
  assistant?: { agent_id: string; name: string; color: AvatarColor } | null;
  draft?: TaskDraft;
  proposals?: TaskProposal[];
  status: "open" | "done" | "cancelled";
  created_at: string;
  /** nazwa procesu (tylko lista zadań), pusta dla zadania bez przebiegu */
  /** inne otwarte zadania tego przebiegu: ile ich czeka i jedno z nich */
  /** zadanie manualne, którego krok stoi w pętli procesu (tylko lista zadań) */
  in_loop?: boolean;
  same_run?: { count: number; id: string } | null;
  process_name?: string;
  /** false: zadanie rozstrzygają osoby wskazane w kroku, ta osoba tylko je widzi */
  can_decide?: boolean;
  /** kto przyjął zadanie (lista zadań), `null` gdy wolne */
  claim?: TaskClaim | null;
}

export interface RunDetail extends RunSummary {
  branches?: RunBranch[];
  /** ile rekordów przywrócono po zapisach przebiegu i jego gałęzi */
  rolled_back?: number;
  /** gałąź, która przegrała: wznowienie nie zmienia przebiegu nadrzędnego */
  lost_race?: boolean;
  steps: RunStep[];
  tasks: HumanTask[];
  result: string;
  metrics?: RunMetrics;
  handled_error: { step: string; title: string; message: string } | null;
}

export interface CompleteBody {
  decision?: "approve" | "reject";
  text?: string;
  values?: Record<string, unknown>;
}

/** Ile milisekund odświeżać widok trwającego przebiegu. */
export const POLL_MS = 2500;

export interface TaskClaim {
  user_id: string;
  name: string;
  since: string;
  mine: boolean;
}

/** `GET /api/tasks/{id}/claim`: przyjęcie zadania i czy w ogóle ma sens (`shared` = więcej niż jedna osoba). */
export interface ClaimView {
  status: "open" | "done" | "cancelled";
  claim: TaskClaim | null;
  shared: boolean;
  can_decide: boolean;
}
