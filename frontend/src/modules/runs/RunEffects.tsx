// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { Alert, Card, Pagination, usePageSize } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { formatTime } from "./runsFormat";
import { POLL_MS, type RunEffect, type RunEffectsPage } from "./runsApi";

function EffectRow({ effect }: { effect: RunEffect }) {
  const t = useT();
  const uncertain = effect.outcome === "uncertain";
  return (
    <li className="space-y-1 rounded-lg border border-border px-3 py-2 text-sm">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="min-w-0 flex-1 break-words">
          <span className="font-medium">{effect.title}</span> <span className="text-muted">({effect.service_name})</span>
        </span>
        <span className="rounded bg-raised px-1.5 py-0.5 text-[10px] text-muted">{t(`effects.class.${effect.effect_class}`)}</span>
        <span className={uncertain ? "rounded bg-warning/10 px-1.5 py-0.5 text-[10px] text-warning" : "rounded bg-success/10 px-1.5 py-0.5 text-[10px] text-success"}>{t(`effects.outcome.${effect.outcome}`)}</span>
      </div>
      <p className="break-words text-xs text-muted">{[formatTime(effect.started_at), effect.step_title, effect.status != null && t("effects.http", { status: effect.status })].filter(Boolean).join(" · ")}</p>
      {effect.error && <p className="break-words text-xs">{effect.error}</p>}
      {effect.args && effect.args !== "{}" && (
        <details>
          <summary className="cursor-pointer text-xs text-muted hover:text-text">{t("effects.args")}</summary>
          <pre className="mt-1 whitespace-pre-wrap break-all text-xs">{effect.args}</pre>
          {effect.args_truncated && <p className="text-xs text-muted">{t("effects.args_truncated")}</p>}
        </details>
      )}
    </li>
  );
}

/** Karta „Co ten przebieg zrobił na zewnątrz”: wywołania operacji zapisu usług. Bez skutków nie ma karty. */
export function RunEffects({ runId, open }: { runId: string; open: boolean }) {
  const t = useT();
  const [page, setPage] = useState(1);
  const [size, setSize] = usePageSize("rows");
  const [data, setData] = useState<RunEffectsPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    const load = () =>
      api<RunEffectsPage>(`/process-runs/${runId}/effects?limit=${size}&offset=${(page - 1) * size}`).then(
        (r) => alive && (setData(r), setError(null)),
        (e: unknown) => alive && setError(humanMessage(e)),
      );
    void load();
    const timer = open ? setInterval(() => void load(), POLL_MS) : undefined;
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [runId, open, page, size]);

  // brak karty znaczy „nic nie zrobił”, więc nieudane wczytanie trzeba pokazać
  if (!data) return error ? <Alert>{t("effects.error", { message: error })}</Alert> : null;
  if (!data.total) return null;
  return (
    <Card title={t("effects.title")} info={t("effects.info")} collapseKey="run.effects">
      {data.uncertain > 0 && <p className="rounded-md border border-warning/50 bg-warning/10 px-3 py-2 text-sm">{t("effects.uncertain", { count: data.uncertain })}</p>}
      <ul aria-label={t("effects.title")} className="space-y-1">
        {data.items.map((e) => (
          <EffectRow key={e.id} effect={e} />
        ))}
      </ul>
      <Pagination kind="rows" label={t("effects.pages")} page={page} size={size} total={data.total} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} />
      <p className="text-xs text-muted">{t("effects.scope")}</p>
    </Card>
  );
}
