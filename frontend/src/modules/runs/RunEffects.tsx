// SPDX-License-Identifier: LicenseRef-ABPM
import { useCallback, useEffect, useRef, useState } from "react";
import { Alert, Card, Pagination, usePageSize } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { EffectRow } from "./EffectRow";
import { POLL_MS, type RunEffect, type RunEffectsPage } from "./runsApi";

const moving = (items?: RunEffect[]) => !!items?.some((e) => e.outcome === "waiting" || e.outcome === "sending");

/** Wczytuje adres teraz i na żądanie. Starsza odpowiedź nie nadpisuje nowszej ani innej strony listy. */
function useFresh<T>(path: string, onData: (data: T) => void, onError: (message: string | null) => void) {
  const last = useRef(0);
  const load = useCallback(() => {
    const mine = ++last.current;
    api<T>(path).then(
      (r) => mine === last.current && (onData(r), onError(null)),
      (e: unknown) => mine === last.current && onError(humanMessage(e)),
    );
  }, [path, onData, onError]);
  useEffect(() => {
    const counter = last;
    load();
    return () => {
      counter.current++;
    };
  }, [load]);
  return load;
}

function usePolling(load: () => void, on: boolean) {
  useEffect(() => {
    if (!on) return;
    const timer = setInterval(load, POLL_MS);
    return () => clearInterval(timer);
  }, [load, on]);
}

/** Poczekalnia osoby na liście przebiegów: także skutki z rozmów, które nie mają własnego ekranu. Pusta znika. */
export function WaitingEffects() {
  const t = useT();
  const [page, setPage] = useState(1);
  const [size, setSize] = usePageSize("rows");
  const [data, setData] = useState<{ items: RunEffect[]; total: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useFresh<{ items: RunEffect[]; total: number }>(`/effects/waiting?limit=${size}&offset=${(page - 1) * size}`, setData, setError);
  usePolling(load, true);
  if (!data) return error ? <Alert>{t("effects.error", { message: error })}</Alert> : null;
  if (!data.total) return null;
  return (
    <Card title={t("effects.waiting.title")} info={t("effects.waiting.info")} summary={String(data.total)} collapseKey="runs.waiting">
      <ul aria-label={t("effects.waiting.title")} className="space-y-1">
        {data.items.map((e) => (
          <EffectRow key={e.id} effect={e} canDecide onChange={load} runLink />
        ))}
      </ul>
      <Pagination kind="rows" label={t("effects.pages")} page={page} size={size} total={data.total} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} />
    </Card>
  );
}

/** Karta „Co ten przebieg zrobił na zewnątrz”: wywołania operacji zapisu usług. Bez skutków nie ma karty. */
export function RunEffects({ runId, open }: { runId: string; open: boolean }) {
  const t = useT();
  const [page, setPage] = useState(1);
  const [size, setSize] = usePageSize("rows");
  const [data, setData] = useState<RunEffectsPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useFresh<RunEffectsPage>(`/process-runs/${runId}/effects?limit=${size}&offset=${(page - 1) * size}`, setData, setError);
  // skutek odłożony przez agenta czeka także po zakończeniu przebiegu
  usePolling(load, open || moving(data?.items));

  // brak karty znaczy „nic nie zrobił”, więc nieudane wczytanie trzeba pokazać
  if (!data) return error ? <Alert>{t("effects.error", { message: error })}</Alert> : null;
  if (!data.total) return null;
  return (
    <Card title={t("effects.title")} info={t("effects.info")} collapseKey="run.effects">
      {data.uncertain > 0 && <p className="rounded-md border border-warning/50 bg-warning/10 px-3 py-2 text-sm">{t("effects.uncertain", { count: data.uncertain })}</p>}
      <ul aria-label={t("effects.title")} className="space-y-1">
        {data.items.map((e) => (
          <EffectRow key={e.id} effect={e} canDecide={data.can_decide} onChange={load} />
        ))}
      </ul>
      <Pagination kind="rows" label={t("effects.pages")} page={page} size={size} total={data.total} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} />
      <p className="text-xs text-muted">{t("effects.scope")}</p>
    </Card>
  );
}
