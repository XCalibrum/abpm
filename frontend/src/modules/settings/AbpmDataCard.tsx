// SPDX-License-Identifier: LicenseRef-ABPM
import { Database, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Button, Card, TextField } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

interface IndexStatus {
  records: number;
  indexed: number;
  with_vectors: number;
  updated_at: string | null;
  error: string | null;
}

/**
 * „Dane z XBPM”: model osadzeń z serwera API zgodnego z OpenAI (puste = wyszukiwanie po słowach) i stan indeksu
 * rekordów obiektów (liczba rekordów, wpisów z wektorem, ostatnia zmiana, przebudowa).
 */
export function AbpmDataCard({ model, error, onModel }: { model: string; error?: string | null; onModel: (v: string) => void }) {
  const t = useT();
  const [status, setStatus] = useState<IndexStatus | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => {
    api<IndexStatus>("/objects/vector-index").then(setStatus, (e: unknown) => setProblem(humanMessage(e)));
  }, []);
  useEffect(load, [load]);
  const rebuild = async () => {
    setBusy(true);
    setProblem(null);
    try {
      setStatus(await api<IndexStatus>("/objects/vector-index/rebuild", { method: "POST" }));
    } catch (e) {
      setProblem(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card title={t("settings.abpm_data")} icon={Database} collapseKey="settings-abpm-data">
      <TextField label={t("settings.embedding_model")} value={model} placeholder="nomic-embed-text" onCommit={(v) => onModel(v.trim())} error={error} />
      <p className="text-xs text-muted">{t(model ? "settings.embedding_on" : "settings.embedding_off")}</p>
      {status && (
        <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm sm:grid-cols-4">
          <div>
            <dt className="text-xs text-muted">{t("settings.index.records")}</dt>
            <dd>{status.records}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">{t("settings.index.indexed")}</dt>
            <dd>{status.indexed}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">{t("settings.index.vectors")}</dt>
            <dd>{status.with_vectors}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">{t("settings.index.updated")}</dt>
            <dd>{status.updated_at ? new Date(status.updated_at).toLocaleString() : t("settings.index.never")}</dd>
          </div>
        </dl>
      )}
      {(status?.error || problem) && <p role="alert" className="text-xs text-danger">{problem ?? t("settings.index.error", { error: status?.error ?? "" })}</p>}
      <Button busy={busy} onClick={() => void rebuild()}>
        <RefreshCw size={14} aria-hidden />
        {t("settings.index.rebuild")}
      </Button>
    </Card>
  );
}
