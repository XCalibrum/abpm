// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Procesy uruchomione z kontekstem rekordu, tylko w widoku zaawansowanym. Sekcja jest zwinięta i nic nie ładuje,
 * dopóki jej nie rozwiniesz. Po rozwinięciu widać zbiorcze wiersze per proces (liczba przebiegów, rozkład stanów),
 * a przebiegi jednego procesu (stronami) dopiero po jego rozwinięciu. Stan rekordu przy starcie ładuje się po kliknięciu.
 */
import { ChevronDown, ChevronLeft, ChevronRight } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { formatTime, StatusMark } from "@/modules/runs";
import { Alert, Button } from "@/modules/design_system";
import { AdvancedOnly } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

type Status = "running" | "waiting_human" | "waiting_time" | "succeeded" | "failed" | "cancelled";

interface LinkedRun {
  id: string;
  run_id: string;
  process: string;
  status: Status;
  current_step: string | null;
  summary: string;
  error: string | null;
  role: "input" | "attached" | "created" | "updated";
  linked_at: string;
}

interface ProcessGroup {
  process_id: string | null;
  process: string;
  total: number;
  statuses: Partial<Record<Status, number>>;
  last_at: string;
  last_status: Status;
}

const PAGE = 10;
const DONE = ["succeeded", "failed", "cancelled"];

function Snapshot({ link, objectId, recordId }: { link: string; objectId: string; recordId: string }) {
  const t = useT();
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const toggle = () => {
    setOpen((o) => !o);
    if (data || error) return;
    api<{ snapshot: Record<string, unknown> }>(`/process-runs/by-record/${link}/snapshot?${new URLSearchParams({ object_id: objectId, record_id: recordId })}`).then(
      (r) => setData(r.snapshot),
      (e: unknown) => setError(humanMessage(e)),
    );
  };
  return (
    <div className="pl-7 text-xs">
      <button type="button" aria-expanded={open} onClick={toggle} className="text-muted hover:text-text">
        {t("record.runs.snapshot")}
      </button>
      {open && error && <Alert>{error}</Alert>}
      {open && data && Object.keys(data).length === 0 && <p className="mt-1 text-muted">{t("record.none")}</p>}
      {open && data && Object.keys(data).length > 0 && (
        <dl className="mt-1 grid grid-cols-[max-content_1fr] gap-x-3 gap-y-0.5">
          {Object.entries(data).map(([k, v]) => (
            <div key={k} className="contents">
              <dt className="text-muted">{k}</dt>
              <dd className="min-w-0 break-words">{String(v)}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}

function GroupRuns({ group, objectId, recordId }: { group: ProcessGroup; objectId: string; recordId: string }) {
  const t = useT();
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<{ items: LinkedRun[]; total: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const q = new URLSearchParams({ object_id: objectId, record_id: recordId, limit: String(PAGE), offset: String(offset), process_id: group.process_id ?? "" });
    api<{ items: LinkedRun[]; total: number }>(`/process-runs/by-record?${q}`).then(setData, (e: unknown) => setError(humanMessage(e)));
  }, [objectId, recordId, group.process_id, offset]);
  const total = data?.total ?? group.total;
  return (
    <div className="space-y-1 border-t border-border bg-bg/40">
      {error && <Alert>{error}</Alert>}
      <ul className="divide-y divide-border">
        {data?.items.map((r) => (
          <li key={r.id} className="space-y-1 px-3 py-2">
            <div className="flex items-center gap-3">
              <StatusMark status={r.status} size={16} />
              <Link to={`/runs/${r.run_id}`} className="min-w-0 flex-1 truncate text-sm font-medium hover:underline">
                {r.process}
              </Link>
              <span className="shrink-0 text-xs text-muted">{t(`record.runs.role.${r.role}`)}</span>
              <span className="shrink-0 text-xs text-muted">{formatTime(r.linked_at)}</span>
            </div>
            {(r.current_step || r.summary || r.error) && (
              <p className="truncate pl-7 text-xs text-muted">{[r.current_step && !DONE.includes(r.status) ? r.current_step : "", r.error ?? "", r.summary].filter(Boolean).join(" · ")}</p>
            )}
            <Snapshot link={r.id} objectId={objectId} recordId={recordId} />
          </li>
        ))}
      </ul>
      {total > PAGE && (
        <nav aria-label={`${t("obj.page.label")}: ${group.process}`} className="flex items-center justify-end gap-2 px-3 pb-2 text-sm">
          <span className="text-muted">{t("obj.page.range", { from: offset + 1, to: Math.min(offset + PAGE, total), total })}</span>
          <Button aria-label={t("obj.page.prev")} disabled={offset === 0} onClick={() => setOffset(offset - PAGE)}>
            <ChevronLeft size={14} aria-hidden />
          </Button>
          <Button aria-label={t("obj.page.next")} disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>
            <ChevronRight size={14} aria-hidden />
          </Button>
        </nav>
      )}
    </div>
  );
}

function Group({ group, objectId, recordId }: { group: ProcessGroup; objectId: string; recordId: string }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const counts = (Object.entries(group.statuses) as [Status, number][]).map(([s, n]) => `${n} ${t(`run.status.${s}`).toLowerCase()}`).join(", ");
  return (
    <li>
      <button type="button" aria-expanded={open} onClick={() => setOpen((o) => !o)} className="flex w-full items-center gap-3 px-3 py-2 text-left hover:bg-raised">
        {open ? <ChevronDown size={14} aria-hidden /> : <ChevronRight size={14} aria-hidden />}
        <StatusMark status={group.last_status} size={16} />
        <span className="min-w-0 flex-1 truncate text-sm font-medium">{group.process}</span>
        <span className="shrink-0 text-xs text-muted">{counts}</span>
        <span className="shrink-0 text-xs text-muted">{t("record.runs.last", { time: formatTime(group.last_at) })}</span>
      </button>
      {open && <GroupRuns group={group} objectId={objectId} recordId={recordId} />}
    </li>
  );
}

function Body({ objectId, recordId }: { objectId: string; recordId: string }) {
  const t = useT();
  const [groups, setGroups] = useState<ProcessGroup[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<{ items: ProcessGroup[] }>(`/process-runs/by-record/summary?${new URLSearchParams({ object_id: objectId, record_id: recordId })}`).then(
      (r) => setGroups(r.items),
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [objectId, recordId]);
  return (
    <>
      {error && <Alert>{error}</Alert>}
      {groups && groups.length === 0 && <p className="text-sm text-muted">{t("record.none")}</p>}
      {groups && groups.length > 0 && (
        <ul className="divide-y divide-border rounded-lg border border-border bg-surface">
          {groups.map((g) => (
            <Group key={g.process_id ?? g.process} group={g} objectId={objectId} recordId={recordId} />
          ))}
        </ul>
      )}
    </>
  );
}

export function RecordRuns({ objectId, recordId }: { objectId: string; recordId: string }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  return (
    <AdvancedOnly>
      <section aria-label={t("record.runs")} className="space-y-2">
        <h2 className="text-sm font-semibold">
          <button type="button" aria-expanded={open} aria-label={`${t(open ? "card.collapse" : "card.expand")}: ${t("record.runs")}`} onClick={() => setOpen((o) => !o)} className="flex items-center gap-2">
            {open ? <ChevronDown size={14} aria-hidden /> : <ChevronRight size={14} aria-hidden />}
            {t("record.runs")}
          </button>
        </h2>
        {open && <Body objectId={objectId} recordId={recordId} />}
      </section>
    </AdvancedOnly>
  );
}
