// SPDX-License-Identifier: LicenseRef-ABPM
/** Przycisk play przy rekordzie: procesy przyjmujące rekordy tego obiektu, wybór od razu uruchamia. */
import { Play } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Alert, Button, Modal } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

interface Accepting {
  id: string;
  name: string;
  description: string;
  input_key: string;
  /** poza rekordem proces nie wymaga innych danych */
  direct: boolean;
}

function Picker({ objectId, recordId, onClose }: { objectId: string; recordId: string; onClose: () => void }) {
  const t = useT();
  const navigate = useNavigate();
  const [items, setItems] = useState<Accepting[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api<{ items: Accepting[] }>(`/processes/accepting-record/${objectId}`).then(
      (r) => setItems(r.items),
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [objectId]);
  const run = async (p: Accepting) => {
    // proces z dodatkowymi wymaganymi polami: formularz startu z już wybranym rekordem
    if (!p.direct) return navigate(`/runs/new?process=${p.id}&input_key=${p.input_key}&record=${recordId}`);
    setBusy(true);
    setError(null);
    try {
      const started = await api<{ id: string }>("/process-runs", { method: "POST", body: { process_id: p.id, values: { [p.input_key]: recordId } } });
      navigate(`/runs/${started.id}`);
    } catch (e) {
      setError(humanMessage(e));
      setBusy(false);
    }
  };
  return (
    <Modal open onOpenChange={(open) => !open && onClose()} title={t("record.run")} icon={Play}>
      <div className="space-y-2">
        {error && <Alert>{error}</Alert>}
        {items && items.length === 0 && <p className="text-sm text-muted">{t("record.run.empty")}</p>}
        <ul className="space-y-1.5">
          {items?.map((p) => (
            <li key={p.id}>
              <button type="button" disabled={busy} onClick={() => void run(p)} className="flex w-full items-center gap-3 rounded-lg border border-border bg-surface px-3 py-2 text-left hover:border-accent disabled:opacity-50">
                <Play size={16} aria-hidden className="shrink-0 text-accent" />
                <span className="min-w-0">
                  <span className="block truncate text-sm font-medium">{p.name}</span>
                  {p.description && <span className="block truncate text-xs text-muted">{p.description}</span>}
                </span>
              </button>
            </li>
          ))}
        </ul>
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
      {open && <Picker objectId={objectId} recordId={recordId} onClose={() => setOpen(false)} />}
    </>
  );
}
