// SPDX-License-Identifier: LicenseRef-ABPM
/** Lista powiązana rekordu: procesy uruchomione z jego kontekstem, ze stanem przebiegu i stanem rekordu przy starcie. */
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { formatTime, StatusMark } from "@/modules/runs";
import { Alert } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

interface LinkedRun {
  run_id: string;
  process: string;
  status: "running" | "waiting_human" | "waiting_time" | "succeeded" | "failed" | "cancelled";
  current_step: string | null;
  summary: string;
  error: string | null;
  role: "input" | "attached" | "created" | "updated";
  linked_at: string;
  snapshot: Record<string, unknown>;
}

export function RecordRuns({ objectId, recordId }: { objectId: string; recordId: string }) {
  const t = useT();
  const [items, setItems] = useState<LinkedRun[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<{ items: LinkedRun[] }>(`/process-runs/by-record?object_id=${objectId}&record_id=${recordId}`).then(
      (r) => setItems(r.items),
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [objectId, recordId]);
  if (items && items.length === 0 && !error) return null;
  return (
    <section aria-labelledby="record-runs" className="mt-6 space-y-2">
      <h2 id="record-runs" className="text-sm font-semibold">
        {t("record.runs")}
      </h2>
      {error && <Alert>{error}</Alert>}
      <ul className="divide-y divide-border rounded-lg border border-border bg-surface">
        {items?.map((r) => (
          <li key={`${r.run_id}-${r.role}`} className="space-y-1 px-3 py-2">
            <div className="flex items-center gap-3">
              <StatusMark status={r.status} size={16} />
              <Link to={`/runs/${r.run_id}`} className="min-w-0 flex-1 truncate text-sm font-medium hover:underline">
                {r.process}
              </Link>
              <span className="shrink-0 text-xs text-muted">{t(`record.runs.role.${r.role}`)}</span>
              <span className="shrink-0 text-xs text-muted">{formatTime(r.linked_at)}</span>
            </div>
            {(r.current_step || r.summary || r.error) && (
              <p className="truncate pl-7 text-xs text-muted">
                {[r.current_step && !["succeeded", "failed", "cancelled"].includes(r.status) ? r.current_step : "", r.error ?? "", r.summary].filter(Boolean).join(" · ")}
              </p>
            )}
            {Object.keys(r.snapshot).length > 0 && (
              <details className="pl-7 text-xs">
                <summary className="cursor-pointer text-muted">{t("record.runs.snapshot")}</summary>
                <dl className="mt-1 grid grid-cols-[max-content_1fr] gap-x-3 gap-y-0.5">
                  {Object.entries(r.snapshot).map(([k, v]) => (
                    <div key={k} className="contents">
                      <dt className="text-muted">{k}</dt>
                      <dd className="min-w-0 break-words">{String(v)}</dd>
                    </div>
                  ))}
                </dl>
              </details>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
