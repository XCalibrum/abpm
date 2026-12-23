// SPDX-License-Identifier: LicenseRef-ABPM
import { FastForward, Search, StepForward } from "lucide-react";
import { useEffect, useState } from "react";
import { Alert, Button, Modal, Pagination, usePageSize } from "@/modules/design_system";
import type { ProcessSpec } from "@/modules/process_editor/processApi";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import type { RunDetail } from "./runsApi";

export interface StepOption {
  id: string;
  title: string;
}

/** Lista kroków z szukaniem i stronami; `empty` to pozycja „nie zatrzymuj”. */
function StepList({ label, items, value, onChange, empty }: { label: string; items: StepOption[]; value: string; onChange: (id: string) => void; empty?: string }) {
  const t = useT();
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [size, setSize] = usePageSize("rows");
  const found = items.filter((s) => s.title.toLowerCase().includes(q.trim().toLowerCase()));
  const all = empty && !q.trim() ? [{ id: "", title: empty }, ...found] : found;
  return (
    <fieldset className="space-y-2">
      <legend className="mb-1 text-sm text-muted">{label}</legend>
      <label className="flex items-center gap-2 rounded-md border border-border px-2 py-1.5">
        <Search size={14} aria-hidden className="text-muted" />
        <input aria-label={`${label}: ${t("picker.search")}`} placeholder={t("picker.search")} value={q} onChange={(e) => (setQ(e.target.value), setPage(1))} className="min-w-0 flex-1 bg-transparent text-sm outline-none" />
      </label>
      <div role="radiogroup" aria-label={label} className="space-y-1">
        {all.slice((page - 1) * size, page * size).map((s) => (
          <button key={s.id} type="button" role="radio" aria-checked={value === s.id} onClick={() => onChange(s.id)} className={cn("block w-full rounded-md border px-3 py-1.5 text-left text-sm", value === s.id ? "border-accent bg-accent/10" : "border-border hover:border-accent/60")}>
            {s.title}
          </button>
        ))}
        {all.length === 0 && <p className="text-sm text-muted">{t("picker.no_results")}</p>}
      </div>
      <Pagination page={page} size={size} total={all.length} onPage={setPage} onSize={setSize} kind="rows" />
    </fieldset>
  );
}

/** Kroki, które przebieg sam wykonał (bez unieważnionych i „Połącz”), każdy raz. */
export const resumable = (run: RunDetail): StepOption[] => [...new Map(run.steps.filter((s) => !s.voided && s.kind !== "join").map((s) => [s.step_id, { id: s.step_id, title: s.title }])).values()];

/** „Wznów od kroku” (`resume`) albo dalsza praca z punktu zatrzymania (`continue`), z nowym punktem zatrzymania. */
export function RewindDialog({ run, mode, onClose, onDone }: { run: RunDetail; mode: "resume" | "continue" | null; onClose: () => void; onDone: (r: RunDetail) => void }) {
  const t = useT();
  const [from, setFrom] = useState("");
  const [stop, setStop] = useState("");
  const [steps, setSteps] = useState<StepOption[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!mode) return;
    setFrom("");
    setStop("");
    setError(null);
    api<{ spec: ProcessSpec }>(`/process-runs/${run.id}/timeline`).then(
      (r) => setSteps(r.spec.steps.filter((s) => s.id !== r.spec.start).map((s) => ({ id: s.id, title: s.title }))),
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [mode, run.id]);
  const go = async () => {
    setBusy(true);
    try {
      const body = mode === "resume" ? { from_step: from, stop_at: stop || null } : { stop_at: stop || null };
      onDone(await api<RunDetail>(`/process-runs/${run.id}/${mode}`, { method: "POST", body }));
      onClose();
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const title = mode === "continue" ? t("run.stop_before") : t("run.resume_from");
  return (
    <Modal
      open={!!mode}
      onOpenChange={(o) => !o && onClose()}
      title={title}
      actions={
        <Button variant="primary" busy={busy} disabled={mode === "resume" ? !from : !stop} onClick={() => void go()}>
          {mode === "continue" ? <FastForward size={14} aria-hidden /> : <StepForward size={14} aria-hidden />}
          {t(mode === "continue" ? "run.go_on" : "run.resume")}
        </Button>
      }
    >
      <div className="space-y-4">
        {error && <Alert>{error}</Alert>}
        {mode === "resume" && <StepList label={t("run.resume_step")} items={resumable(run)} value={from} onChange={setFrom} />}
        <StepList label={t("run.stop_before")} items={steps} value={stop} onChange={setStop} empty={t("run.stop_never")} />
      </div>
    </Modal>
  );
}
