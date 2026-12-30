// SPDX-License-Identifier: LicenseRef-ABPM
import { ShieldQuestion } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Button, Card, EmptyState, InfoTip, Page, PAGE_SIZES, Pagination, Segmented, usePageSize } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { pageParams, useAssistantList } from "@/shared/assistantList";
import { useT } from "@/shared/i18n";
import { POLL_MS, type ForeignFinding, type ForeignGroup, type TaintHold } from "./runsApi";
import { formatTime } from "./runsFormat";
import { useFilterState } from "@/shared/filterState";

const SOURCES = ["event", "web_form", "app", "mail", "file", "record", "service", "web", "mcp", "knowledge", "error"];

/** Jedna obserwacja: narzędzie, argument sterujący z wartością i skąd ona przyszła. */
function sourceText(t: ReturnType<typeof useT>, sources: { kind: string; name: string }[]) {
  return sources.map((s) => [t(`foreign.source.${SOURCES.includes(s.kind) ? s.kind : "other"}`), s.name].filter(Boolean).join(" ")).join(", ");
}

/** Wywołania, które bariera wstrzymała. Te z zadaniem rozstrzyga się w przebiegu, resztę tutaj. */
function Holds() {
  const t = useT();
  const [page, setPage] = useState(1);
  const [size, setSize] = usePageSize("rows");
  const [data, setData] = useState<{ items: TaintHold[]; total: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [round, setRound] = useState(0);
  const [outcome, setOutcome] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    api<{ items: TaintHold[]; total: number }>(`/immunity/holds?limit=${size}&offset=${(page - 1) * size}`).then(
      (r) => alive && setData(r),
      (e: unknown) => alive && setError(humanMessage(e)),
    );
    return () => void (alive = false);
  }, [page, size, round]);
  const decide = async (id: string, approve: boolean) => {
    try {
      const done = await api<TaintHold>(`/immunity/holds/${id}`, { method: "POST", body: { approve } });
      setOutcome(done.outcome ? `${done.title}: ${done.outcome}` : null);
      setError(null);
    } catch (e) {
      setError(humanMessage(e));
    }
    setRound((x) => x + 1);
  };
  const report = outcome && (
    <p role="status" className="break-words text-sm">
      {outcome}
    </p>
  );
  if (!data?.total) return error ? <Alert>{t("foreign.error", { message: error })}</Alert> : report;
  return (
    <Card title={t("foreign.holds")} collapseKey="foreign.holds">
      {error && <Alert>{t("foreign.error", { message: error })}</Alert>}
      {report}
      <ul aria-label={t("foreign.holds")} className="space-y-1">
        {data.items.map((h) => (
          <li key={h.id} className={ROW}>
            <p className="break-words font-medium">{h.service_name ? `${h.title} (${h.service_name})` : h.title}</p>
            {h.arguments.map((a, index) => (
              <p key={index} className="break-all">
                {t("foreign.value", { argument: a.argument, value: a.value })}
                {a.sources.length > 0 && <span className="block text-xs">{t("foreign.from", { sources: sourceText(t, a.sources) })}</span>}
              </p>
            ))}
            <div className="flex flex-wrap items-center gap-2">
              <span className="min-w-0 flex-1 text-xs text-muted">{formatTime(h.created_at)}</span>
              {h.process_run_id && (h.task_id || h.kind === "delete") ? (
                <Link to={`/runs/${h.process_run_id}`} className="link text-xs">
                  {t("foreign.holds.task")}
                </Link>
              ) : (
                <>
                  <Button variant="primary" onClick={() => void decide(h.id, true)}>
                    {t(h.kind === "delete" ? "foreign.holds.delete" : "foreign.holds.approve")}
                  </Button>
                  <Button onClick={() => void decide(h.id, false)}>{t(h.kind === "delete" ? "foreign.holds.cancel" : "foreign.holds.reject")}</Button>
                </>
              )}
            </div>
          </li>
        ))}
      </ul>
      <Pagination kind="rows" label={t("foreign.holds.pages")} page={page} size={size} total={data.total} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} />
    </Card>
  );
}

function Finding({ item, facts }: { item: ForeignFinding; facts: (string | null)[] }) {
  const t = useT();
  const sources = sourceText(t, item.sources);
  return (
    <>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="min-w-0 flex-1 break-words">
          <span className="font-medium">{item.title}</span> {item.service_name && <span className="text-muted">({item.service_name})</span>}
        </span>
        {item.verdict && <span className="rounded bg-raised px-1.5 py-0.5 text-[10px]">{t(`foreign.verdict.${item.verdict}`)}</span>}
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
  const [days, setDays] = useFilterState<Period>("days", "30");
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
  useAssistantList({
    params: [
      { key: "period", label: t("foreign.period"), value: days, set: (d: Period) => (setDays(d), setPage(1)), options: PERIODS.map((d) => ({ value: d, label: t("foreign.period.days", { days: d }) })) },
      ...pageParams(t, page, setPage, size, (s) => (setSize(s), setPage(1)), PAGE_SIZES.rows),
    ],
    total: data?.total,
    ready: data !== null,
  });
  return (
    <Page title={t("foreign.title")} crumbs={[{ label: t("nav.runs"), to: "/runs" }]}>
      {error && <Alert>{t("foreign.error", { message: error })}</Alert>}
      <Holds />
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
