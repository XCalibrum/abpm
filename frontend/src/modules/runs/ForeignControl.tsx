// SPDX-License-Identifier: LicenseRef-ABPM
import { ShieldQuestion } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Card, EmptyState, InfoTip, Page, Pagination, Segmented, usePageSize } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { POLL_MS, type ForeignFinding, type ForeignGroup } from "./runsApi";
import { formatTime } from "./runsFormat";

const SOURCES = ["event", "web_form", "app", "mail", "file", "record", "service", "web", "mcp", "knowledge", "error"];

/** Jedna obserwacja: narzędzie, argument sterujący z wartością i skąd ona przyszła. */
function Finding({ item, facts }: { item: ForeignFinding; facts: (string | null)[] }) {
  const t = useT();
  const sources = item.sources.map((s) => [t(`foreign.source.${SOURCES.includes(s.kind) ? s.kind : "other"}`), s.name].filter(Boolean).join(" ")).join(", ");
  return (
    <>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="min-w-0 flex-1 break-words">
          <span className="font-medium">{item.title}</span> {item.service_name && <span className="text-muted">({item.service_name})</span>}
        </span>
        {item.confirmed && <span className="rounded bg-raised px-1.5 py-0.5 text-[10px] text-muted">{t("foreign.confirmed")}</span>}
        <span className="rounded bg-warning/10 px-1.5 py-0.5 text-[10px] text-warning">{t(`foreign.kind.${item.kind}`)}</span>
      </div>
      <p className="break-all">{t("foreign.value", { argument: item.argument, value: item.value })}</p>
      {sources && <p className="break-words text-xs">{t("foreign.from", { sources })}</p>}
      <p className="break-words text-xs text-muted">{[...facts, t(`foreign.via.${item.via}`)].filter(Boolean).join(" · ")}</p>
    </>
  );
}

const ROW = "space-y-1 rounded-lg border border-border px-3 py-2 text-sm";

/** Karta przebiegu: obce wartości, które sterowały narzędziem. Bez obserwacji nie ma karty. */
export function RunForeign({ runId, open }: { runId: string; open: boolean }) {
  const t = useT();
  const [page, setPage] = useState(1);
  const [size, setSize] = usePageSize("rows");
  const [data, setData] = useState<{ items: ForeignFinding[]; total: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    const load = () =>
      api<{ items: ForeignFinding[]; total: number }>(`/process-runs/${runId}/taint?limit=${size}&offset=${(page - 1) * size}`).then(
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

  // brak karty znaczy „nic takiego nie było”, więc nieudane wczytanie trzeba pokazać
  if (!data) return error ? <Alert>{t("foreign.error", { message: error })}</Alert> : null;
  if (!data.total) return null;
  return (
    <Card title={t("foreign.title")} info={t("foreign.info")} collapseKey="run.foreign">
      <ul aria-label={t("foreign.title")} className="space-y-1">
        {data.items.map((f) => (
          <li key={f.id} className={ROW}>
            <Finding item={f} facts={[formatTime(f.created_at), f.step_title]} />
          </li>
        ))}
      </ul>
      <Pagination kind="rows" label={t("foreign.pages")} page={page} size={size} total={data.total} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} />
    </Card>
  );
}

const PERIODS = ["7", "30", "90"] as const;
type Period = (typeof PERIODS)[number];

/** Raport `/runs/foreign`: w których procesach obca wartość steruje narzędziem, od najczęstszych. */
export function ForeignControlPage() {
  const t = useT();
  const [days, setDays] = useState<Period>("30");
  const [page, setPage] = useState(1);
  const [size, setSize] = usePageSize("rows");
  const [data, setData] = useState<{ items: ForeignGroup[]; total: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    api<{ items: ForeignGroup[]; total: number }>(`/immunity/report?days=${days}&limit=${size}&offset=${(page - 1) * size}`).then(
      (r) => alive && (setData(r), setError(null)),
      (e: unknown) => alive && (setData(null), setError(humanMessage(e))),
    );
    return () => void (alive = false);
  }, [days, page, size]);
  return (
    <Page title={t("foreign.title")} crumbs={[{ label: t("nav.runs"), to: "/runs" }]}>
      {error && <Alert>{t("foreign.error", { message: error })}</Alert>}
      <div className="flex items-center gap-2">
        <Segmented label={t("foreign.period")} value={days} onChange={(d) => (setDays(d), setPage(1))} options={PERIODS.map((d) => ({ value: d, label: t("foreign.period.days", { days: d }) }))} />
        <InfoTip text={t("foreign.info")} />
      </div>
      {data && data.total === 0 && <EmptyState icon={ShieldQuestion} text={t("foreign.empty")} />}
      {data && data.total > 0 && (
        <>
          <ul aria-label={t("foreign.title")} className="space-y-1">
            {data.items.map((g) => (
              <li key={g.id} className={`${ROW} bg-surface`}>
                <p className="flex flex-wrap items-center gap-x-3 text-xs">
                  <span className="min-w-0 flex-1 break-words font-medium">{[g.process_name ?? t("foreign.outside"), g.step_title].filter(Boolean).join(" · ")}</span>
                  {g.process_run_id && (
                    <Link to={`/runs/${g.process_run_id}`} className="link">
                      {t("foreign.last_run")}
                    </Link>
                  )}
                </p>
                <Finding item={g} facts={[t("foreign.calls", { calls: g.calls, runs: g.runs }), formatTime(g.created_at)]} />
              </li>
            ))}
          </ul>
          <Pagination kind="rows" label={t("foreign.pages")} page={page} size={size} total={data.total} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} />
        </>
      )}
    </Page>
  );
}
