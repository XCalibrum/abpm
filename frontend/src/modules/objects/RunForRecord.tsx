// SPDX-License-Identifier: LicenseRef-ABPM
/** Procesy przyjmujące rekordy obiektu: wybór od razu uruchamia, dla jednego rekordu albo dla wielu naraz. */
import { Play } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Alert, Button, Modal } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

/** Najwięcej rekordów w jednym uruchomieniu zbiorczym (ten sam limit ma API). */
export const MAX_BULK = 100;

interface Accepting {
  id: string;
  name: string;
  description: string;
  input_key: string;
  /** poza rekordem proces nie wymaga innych danych */
  direct: boolean;
}

interface BulkResult {
  started: { record_id: string; run_id: string }[];
  failed: { record_id: string; message: string }[];
}

/** `records`: id rekordu i jego nazwa (do komunikatów o błędach uruchomienia zbiorczego). */
function Picker({ objectId, records, onClose }: { objectId: string; records: Map<string, string>; onClose: (started: boolean) => void }) {
  const t = useT();
  const navigate = useNavigate();
  const [items, setItems] = useState<Accepting[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<BulkResult | null>(null);
  const bulk = records.size > 1;
  useEffect(() => {
    api<{ items: Accepting[] }>(`/processes/accepting-record/${objectId}`).then(
      (r) => setItems(r.items),
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [objectId]);
  const run = async (p: Accepting) => {
    const [first] = records.keys();
    // proces z dodatkowymi wymaganymi polami: formularz startu z już wybranym rekordem
    if (!bulk && !p.direct) return navigate(`/runs/new?process=${p.id}&input_key=${p.input_key}&record=${first}`);
    setBusy(true);
    setError(null);
    try {
      if (bulk) {
        setResult(await api<BulkResult>("/process-runs/bulk", { method: "POST", body: { process_id: p.id, object_id: objectId, record_ids: [...records.keys()] } }));
        return;
      }
      const started = await api<{ id: string }>("/process-runs", { method: "POST", body: { process_id: p.id, values: { [p.input_key]: first } } });
      navigate(`/runs/${started.id}`);
    } catch (e) {
      setError(humanMessage(e));
      setBusy(false);
    }
  };
  return (
    <Modal open onOpenChange={(open) => !open && onClose(!!result?.started.length)} title={bulk ? t("record.run.bulk_title", { count: records.size }) : t("record.run")} icon={Play}>
      <div className="space-y-2">
        {error && <Alert>{error}</Alert>}
        {result ? (
          <div className="space-y-2 text-sm">
            <p role="status">{t("record.run.bulk_started", { count: result.started.length })}</p>
            {result.failed.length > 0 && (
              <>
                <Alert>{t("record.run.bulk_failed", { count: result.failed.length })}</Alert>
                <ul className="space-y-1 text-muted">
                  {result.failed.map((f) => (
                    <li key={f.record_id}>
                      {records.get(f.record_id) || f.record_id}: {f.message}
                    </li>
                  ))}
                </ul>
              </>
            )}
            <Link to="/runs" className="link">
              {t("record.run.bulk_open")}
            </Link>
          </div>
        ) : (
          <>
            {items && items.length === 0 && <p className="text-sm text-muted">{t("record.run.empty")}</p>}
            <ul className="space-y-1.5">
              {items?.map((p) => (
                <li key={p.id}>
                  <button type="button" disabled={busy || (bulk && !p.direct)} onClick={() => void run(p)} className="flex w-full items-center gap-3 rounded-lg border border-border bg-surface px-3 py-2 text-left hover:border-accent disabled:opacity-50">
                    <Play size={16} aria-hidden className="shrink-0 text-accent" />
                    <span className="min-w-0">
                      <span className="block truncate text-sm font-medium">{p.name}</span>
                      {bulk && !p.direct ? <span className="block text-xs text-muted">{t("record.run.bulk_needs_data")}</span> : p.description && <span className="block truncate text-xs text-muted">{p.description}</span>}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </Modal>
  );
}

/** `compact`: sama ikona w wierszu listy, `name` rozróżnia przyciski dla czytników ekranu. */
export function RunForRecord({ objectId, recordId, compact = false, name = "" }: { objectId: string; recordId: string; compact?: boolean; name?: string }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button
        variant={compact ? "ghost" : undefined}
        className={compact ? "h-7 w-7 shrink-0 p-0" : undefined}
        aria-label={compact ? `${t("record.run")}: ${name}` : undefined}
        title={compact ? t("record.run") : undefined}
        onClick={() => setOpen(true)}
      >
        <Play size={14} aria-hidden />
        {!compact && t("record.run")}
      </Button>
      {open && <Picker objectId={objectId} records={new Map([[recordId, name]])} onClose={() => setOpen(false)} />}
    </>
  );
}

/** Pasek akcji zbiorczych nad tabelą, widoczny przy zaznaczonych rekordach. */
export function BulkBar({ objectId, selected, onClear }: { objectId: string; selected: Map<string, string>; onClear: () => void }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  if (!selected.size) return null;
  const over = selected.size > MAX_BULK;
  return (
    <div role="group" aria-label={t("record.bulk")} className="flex flex-wrap items-center gap-2 rounded-lg border border-accent/60 bg-raised px-3 py-1.5 text-sm">
      <span className="font-medium">{t("record.selected", { count: selected.size })}</span>
      {over && <span className="text-danger">{t("record.run.bulk_limit", { max: MAX_BULK })}</span>}
      <span className="ml-auto flex flex-wrap gap-2">
        <Button variant="ghost" onClick={onClear}>
          {t("record.selection_clear")}
        </Button>
        <Button variant="primary" disabled={over} onClick={() => setOpen(true)}>
          <Play size={14} aria-hidden />
          {t("record.run")}
        </Button>
      </span>
      {open && (
        <Picker
          objectId={objectId}
          records={selected}
          onClose={(started) => {
            setOpen(false);
            if (started) onClear();
          }}
        />
      )}
    </div>
  );
}
