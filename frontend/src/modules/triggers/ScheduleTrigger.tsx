// SPDX-License-Identifier: LicenseRef-ABPM
import { CalendarClock, Play, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Button, ChoiceField, InputField } from "@/modules/design_system";
import { allFields, FormFill, initialValues, type Values } from "@/modules/forms";
import type { ProcessDetail, ProcessSummary } from "@/modules/process_editor/processApi";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { cn } from "@/shared/cn";

/** Stan harmonogramu z API: następne i poprzednie uruchomienie (do paska odliczania), ostatnie uruchomienie, procesy. */
export interface ScheduleInfo {
  next_at: string | null;
  prev_at: string | null;
  last_at: string | null;
  processes: { id: string; name: string }[];
}

/** Proces uruchamiany przez harmonogram i wartości jego parametrów wejściowych. */
export interface ScheduleTarget {
  process_id: string;
  params: Values;
}

export const CRON_PRESETS = [
  ["hourly", "0 * * * *"],
  ["daily", "0 8 * * *"],
  ["workdays", "0 8 * * 1-5"],
  ["weekly", "0 8 * * 1"],
] as const;

const formatWhen = (iso: string) => new Date(iso).toLocaleString("pl-PL", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

/** Pozostały czas słowami: „2 d 3 h”, „4 h 12 min”, „12 min 5 s”, „42 s”. */
export function remaining(ms: number): string {
  const s = Math.max(0, Math.round(ms / 1000));
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  if (d > 0) return `${d} d ${h} h`;
  if (h > 0) return `${h} h ${m} min`;
  if (m > 0) return `${m} min ${sec} s`;
  return `${sec} s`;
}

function useNow(ms = 1000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), ms);
    return () => clearInterval(timer);
  }, [ms]);
  return now;
}

/**
 * Odliczanie do następnego uruchomienia: pierścień zapełnia się od poprzedniego terminu do następnego, w środku
 * pozostały czas. Po terminie pierścień pulsuje („Uruchamia”), aż lista odświeży termin. `large` na ekranie usługi.
 */
export function ScheduleCountdown({ info, large = false }: { info: ScheduleInfo | null | undefined; large?: boolean }) {
  const t = useT();
  const now = useNow();
  const next = info?.next_at ? Date.parse(info.next_at) : null;
  const prev = info?.prev_at ? Date.parse(info.prev_at) : null;
  const size = large ? 112 : 22;
  const stroke = large ? 8 : 3;
  const r = (size - stroke) / 2;
  const circle = 2 * Math.PI * r;
  if (next === null) {
    return (
      <span className="inline-flex items-center gap-1.5 text-warning">
        <CalendarClock size={large ? 16 : 12} aria-hidden />
        {t("trigger.schedule.paused")}
      </span>
    );
  }
  const left = next - now;
  const due = left <= 0;
  const span = prev !== null && next > prev ? next - prev : Math.max(left, 1);
  const progress = due ? 1 : Math.min(1, Math.max(0, 1 - left / span));
  const label = due ? t("trigger.schedule.due") : t("trigger.schedule.in", { time: remaining(left) });
  const ring = (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden className={cn("shrink-0 -rotate-90", due && "animate-pulse motion-reduce:animate-none")}>
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth={stroke} className="stroke-border" />
      <circle
        cx={size / 2}
        cy={size / 2}
        r={r}
        fill="none"
        strokeWidth={stroke}
        strokeLinecap="round"
        strokeDasharray={circle}
        strokeDashoffset={circle * (1 - progress)}
        className={cn("transition-[stroke-dashoffset] duration-1000 ease-linear motion-reduce:transition-none", due ? "stroke-success" : "stroke-accent")}
      />
      {/* punkt na końcu łuku: „wskazówka”, która obiega tarczę */}
      <circle
        cx={size / 2 + r * Math.cos(2 * Math.PI * progress)}
        cy={size / 2 + r * Math.sin(2 * Math.PI * progress)}
        r={stroke / (large ? 1.2 : 1.6)}
        className={cn("transition-all duration-1000 ease-linear motion-reduce:transition-none", due ? "fill-success" : "fill-accent")}
      />
    </svg>
  );
  if (!large) {
    return (
      <span className="inline-flex items-center gap-1.5" title={t("trigger.schedule.next", { time: formatWhen(info!.next_at!) })}>
        {ring}
        <span className={cn("tabular-nums", due ? "text-success" : "text-text")}>{label}</span>
      </span>
    );
  }
  return (
    <div className="flex items-center gap-4">
      <div className="relative grid place-items-center" style={{ width: size, height: size }}>
        {ring}
        <CalendarClock size={22} aria-hidden className={cn("absolute", due ? "text-success" : "text-accent")} />
      </div>
      <div className="min-w-0 space-y-0.5">
        <div role="timer" aria-live="off" className={cn("text-2xl font-semibold tabular-nums", due && "text-success")}>
          {due ? t("trigger.schedule.due") : remaining(left)}
        </div>
        <div className="text-sm text-muted">{t("trigger.schedule.next", { time: formatWhen(info!.next_at!) })}</div>
        <div className="text-xs text-muted">{info?.last_at ? t("trigger.schedule.last", { time: formatWhen(info.last_at) }) : t("trigger.schedule.never")}</div>
      </div>
    </div>
  );
}

/** Panel na ekranie harmonogramu: odliczanie (odświeżane z serwera) i „Uruchom teraz” z wynikiem. */
export function SchedulePanel({ serviceId }: { serviceId: string }) {
  const t = useT();
  const [info, setInfo] = useState<ScheduleInfo | null | undefined>(undefined);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<{ status: string | null; error: string | null; runs: string[] } | null>(null);
  useEffect(() => {
    const load = () => api<{ schedule?: ScheduleInfo | null }>(`/trigger-services/${serviceId}`).then((s) => setInfo(s.schedule ?? null), () => undefined);
    void load();
    const timer = setInterval(() => void load(), 10000);
    return () => clearInterval(timer);
  }, [serviceId]);
  const runNow = async () => {
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      setDone(await api<{ status: string | null; error: string | null; runs: string[] }>(`/trigger-services/${serviceId}/run-now`, { method: "POST" }));
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  if (info === undefined) return null;
  return (
    <section aria-label={t("trigger.schedule.countdown")} className="space-y-3 rounded-lg border border-border bg-surface p-4">
      <div className="flex flex-wrap items-center gap-4">
        <ScheduleCountdown info={info} large />
        <Button className="ml-auto" onClick={() => void runNow()} busy={busy}>
          <Play size={14} aria-hidden />
          {t("trigger.schedule.run_now")}
        </Button>
      </div>
      {error && <Alert>{error}</Alert>}
      {done && (
        <p role="status" className="flex flex-wrap items-center gap-x-3 text-sm">
          <span className={done.status === "done" ? "text-success" : "text-danger"}>{t(`trigger.status.${done.status ?? "pending"}`)}</span>
          {done.runs.map((id) => (
            <Link key={id} to={`/runs/${id}`} className="link">
              {t("trigger.run")}
            </Link>
          ))}
          {done.error && <span className="text-danger">{done.error}</span>}
        </p>
      )}
    </section>
  );
}

/** Wyrażenie cron z gotowymi wzorami i podglądem trzech najbliższych terminów (strefa serwera). */
export function CronField({ value, onChange, error }: { value: string; onChange: (v: string) => void; error?: string }) {
  const t = useT();
  const [preview, setPreview] = useState<{ timezone: string; runs: string[] } | null>(null);
  useEffect(() => {
    const expr = value.trim();
    if (!expr) return setPreview(null);
    const timer = setTimeout(() => {
      api<{ timezone: string; runs: string[] }>(`/trigger-services/cron-preview?expr=${encodeURIComponent(expr)}`).then(setPreview, () => setPreview(null));
    }, 300);
    return () => clearTimeout(timer);
  }, [value]);
  const bad = preview !== null && preview.runs.length === 0;
  return (
    <div className="space-y-2">
      <InputField className="max-w-xs" label={t("trigger.schedule.cron")} value={value} required placeholder="0 8 * * 1-5" onChange={onChange} error={error ?? (bad ? t("trigger.schedule.cron_bad") : undefined)} />
      <div className="flex flex-wrap gap-1.5">
        {CRON_PRESETS.map(([key, cron]) => (
          <button
            key={key}
            type="button"
            aria-pressed={value.trim() === cron}
            onClick={() => onChange(cron)}
            className="rounded-full border border-field px-2.5 py-0.5 text-xs text-muted hover:border-accent hover:text-accent aria-pressed:border-accent aria-pressed:bg-accent/10 aria-pressed:text-accent"
          >
            {t(`trigger.schedule.preset.${key}`)}
          </button>
        ))}
      </div>
      {preview && preview.runs.length > 0 && (
        <p className="text-xs text-muted">
          {t("trigger.schedule.upcoming", { timezone: preview.timezone })} {preview.runs.map(formatWhen).join(", ")}
        </p>
      )}
    </div>
  );
}

/** Procesy do uruchomienia, każdy z wartościami swoich parametrów (formularz z definicji parametrów procesu). */
export function ScheduleProcesses({ targets, onChange }: { targets: ScheduleTarget[]; onChange: (v: ScheduleTarget[]) => void }) {
  const t = useT();
  const [processes, setProcesses] = useState<ProcessSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<{ items: ProcessSummary[] }>("/processes").then(
      (r) => setProcesses(r.items.filter((p) => p.trigger_kind !== "process")),
      (e: unknown) => setError(humanMessage(e)),
    );
  }, []);
  const free = (processes ?? []).filter((p) => !targets.some((x) => x.process_id === p.id));
  return (
    <div className="space-y-3">
      <div className="text-sm font-medium">{t("trigger.schedule.processes")}</div>
      {error && <Alert>{error}</Alert>}
      {targets.map((target) => (
        <TargetCard
          key={target.process_id}
          target={target}
          name={processes?.find((p) => p.id === target.process_id)?.name}
          onParams={(params) => onChange(targets.map((x) => (x.process_id === target.process_id ? { ...x, params } : x)))}
          onRemove={() => onChange(targets.filter((x) => x.process_id !== target.process_id))}
        />
      ))}
      {processes && free.length > 0 && (
        <ChoiceField
          modal
          label={t("trigger.schedule.process")}
          buttonLabel={t("trigger.schedule.add_process")}
          value={null}
          onChange={(id) => onChange([...targets, { process_id: id, params: {} }])}
          choices={free.map((p) => ({ value: p.id, label: p.name, detail: p.published_version === null ? t("trigger.schedule.unpublished") : p.description || undefined }))}
        />
      )}
    </div>
  );
}

function TargetCard({ target, name, onParams, onRemove }: { target: ScheduleTarget; name?: string; onParams: (v: Values) => void; onRemove: () => void }) {
  const t = useT();
  const [chosen, setChosen] = useState<ProcessDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<ProcessDetail>(`/processes/${target.process_id}`).then(setChosen, (e: unknown) => setError(humanMessage(e)));
  }, [target.process_id]);
  const form = chosen?.spec.inputs;
  const hasInputs = !!form && allFields(form).length > 0;
  // wartości startowe: puste pola formularza, nadpisane zapisanymi parametrami harmonogramu
  const values = hasInputs && form ? { ...initialValues(form), ...target.params } : target.params;
  const title = chosen?.name ?? name ?? "…";
  return (
    <section aria-label={title} className="space-y-3 rounded-lg border border-border bg-surface p-3">
      <div className="flex items-center gap-2">
        <Link to={`/processes/${target.process_id}`} className="min-w-0 flex-1 break-words text-sm link">
          {title}
        </Link>
        <Button variant="ghost" aria-label={t("trigger.schedule.remove_process", { name: title })} onClick={onRemove}>
          <X size={14} aria-hidden />
        </Button>
      </div>
      {error && <Alert>{error}</Alert>}
      {hasInputs && form && <FormFill form={form} values={values} onChange={onParams} label={t("trigger.schedule.params")} />}
      {chosen && !hasInputs && <p className="text-sm text-muted">{t("trigger.schedule.no_params")}</p>}
    </section>
  );
}

/** Parametry do zapisu: tylko wypełnione (puste pola nie nadpisują wartości domyślnych procesu). */
export function cleanParams(values: Values): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(values)) {
    if (v === "" || v === null || v === undefined || (Array.isArray(v) && v.length === 0)) continue;
    out[k] = v;
  }
  return out;
}
