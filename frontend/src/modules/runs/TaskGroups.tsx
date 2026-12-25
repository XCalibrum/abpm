// SPDX-License-Identifier: LicenseRef-ABPM
import { Check, ChevronRight, Layers, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Alert, Button, Card, EmptyState, Page, pageSlice, Pagination, TextArea, usePageSize } from "@/modules/design_system";
import { FormFill, type Form, type Values } from "@/modules/forms";
import { api, ApiError, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { Markdown } from "@/shared/markdown";
import { formatTime } from "./runsFormat";
import { useTaskScope } from "./taskScope";

const TOGETHER = "/tasks/together";
const GROUPS_POLL_MS = 15_000;
/** ile grup widać na ekranie Zadań przed rozwinięciem */
const SHORT = 3;

export interface TaskGroup {
  key: string;
  process_name: string;
  /** pusty, gdy tytuły spraw się różnią */
  title: string;
  kind: "approval" | "review" | "ack";
  final: boolean;
  allow_reject: boolean;
  count: number;
  oldest_at: string;
}

interface GroupItem {
  id: string;
  title: string;
  body: string;
  /** wiersze treści, których nie mają wszystkie sprawy */
  text: string;
  /** wartości pól, którymi sprawy się różnią */
  values: Values;
  created_at: string;
}

interface GroupDetail extends TaskGroup {
  run_id: string;
  step_id: string;
  form: Form | null;
  varying: string[];
  common_text: string;
  common_values: Values;
  max_batch: number;
  total: number;
  items: GroupItem[];
}

interface Skipped {
  id: string;
  title: string;
  message: string;
}
interface AnswerResult {
  done: string[];
  skipped: Skipped[];
  stalled: Skipped[];
}

/** Grupy zadań, które rozstrzyga jedna decyzja. Błąd pobrania nie przeszkadza w pracy z pojedynczymi zadaniami. */
export function useTaskGroups(): [TaskGroup[], () => void] {
  const [groups, setGroups] = useState<TaskGroup[]>([]);
  const load = useCallback(() => {
    void api<{ items: TaskGroup[] }>("/attention/groups").then((r) => setGroups(r.items), () => setGroups([]));
  }, []);
  useEffect(() => {
    load();
    const timer = setInterval(load, GROUPS_POLL_MS);
    return () => clearInterval(timer);
  }, [load]);
  return [groups, load];
}

/** Karta na górze Zadań: grupy z liczbą spraw, każda prowadzi do podglądu. */
export function TaskGroupsCard({ groups }: { groups: TaskGroup[] }) {
  const t = useT();
  const [all, setAll] = useState(false);
  const [page, setPage] = useState(1);
  const [size, setSize] = usePageSize("rows");
  if (groups.length === 0) return null;
  const shown = all ? pageSlice(groups, page, size) : groups.slice(0, SHORT);
  return (
    <Card
      title={t("attention.title")}
      icon={Layers}
      flush
      actions={
        groups.length > SHORT && (
          <Button variant="ghost" aria-expanded={all} onClick={() => (setAll(!all), setPage(1))}>
            {all ? t("attention.show_less") : t("attention.show_all", { count: groups.length })}
          </Button>
        )
      }
    >
      <ul aria-label={t("attention.title")} className="divide-y divide-border">
        {shown.map((g) => (
          <li key={g.key}>
            <Link to={`${TOGETHER}/${g.key}`} className="flex flex-wrap items-center gap-x-3 gap-y-0.5 px-4 py-2.5 text-sm hover:bg-raised">
              <span className="min-w-0 basis-full break-words font-medium sm:flex-1 sm:basis-0">{g.title || g.process_name}</span>
              {g.title && <span className="text-xs text-muted">{g.process_name}</span>}
              <span className="rounded-full bg-accent/20 px-2 py-0.5 text-xs font-medium text-accent">{t("attention.count", { count: g.count })}</span>
              <ChevronRight size={14} className="text-muted" aria-hidden />
            </Link>
          </li>
        ))}
      </ul>
      {all && groups.length > size && (
        <div className="border-t border-border px-4 py-2">
          <Pagination kind="rows" page={page} size={size} total={groups.length} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} />
        </div>
      )}
    </Card>
  );
}

/** Formularz tylko z wybranymi polami (część wspólna albo różnice jednej sprawy). */
function pick(form: Form, keep: (key: string) => boolean): Form {
  return { ...form, sections: form.sections.map((s) => ({ ...s, fields: s.fields.filter((f) => f.type !== "spacer" && keep(f.key)) })).filter((s) => s.fields.length > 0) };
}

/** Jedna sprawa: czym różni się od pozostałych, a na żądanie cała treść. */
function CaseRow({ group, item, n, scope, checked, onCheck }: { group: GroupDetail; item: GroupItem; n: number; scope?: string; checked: boolean; onCheck: (on: boolean) => void }) {
  const t = useT();
  const [full, setFull] = useState(false);
  const form = group.form;
  const fields = form && group.varying.length > 0 ? pick(form, (k) => group.varying.includes(k)) : null;
  return (
    <li className="flex gap-3 px-4 py-3">
      <input type="checkbox" className="mt-0.5 h-4 w-4 shrink-0" aria-label={t("attention.select", { n, title: item.title })} checked={checked} onChange={(e) => onCheck(e.target.checked)} />
      <div className="min-w-0 flex-1 space-y-2">
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5 text-sm">
          <span className="min-w-0 basis-full break-words font-medium sm:flex-1 sm:basis-0">{`${n}. ${item.title}`}</span>
          <span className="text-xs text-muted">{formatTime(item.created_at)}</span>
          <button type="button" className="link text-xs" aria-expanded={full} onClick={() => setFull(!full)}>
            {t(full ? "attention.hide_full" : "attention.show_full")}
          </button>
          <Link to={`/tasks?task=${item.id}`} className="link text-xs">
            {t("attention.open_single")}
          </Link>
        </div>
        {full ? (
          <>
            {item.body && <Markdown text={item.body} />}
            {form && <FormFill form={form} translateScope={scope} values={{ ...group.common_values, ...item.values }} onChange={() => undefined} label={t("task.form")} readOnly />}
          </>
        ) : (
          <>
            {item.text && <p className="line-clamp-6 whitespace-pre-wrap break-words text-sm">{item.text}</p>}
            {fields && <FormFill form={fields} translateScope={scope} values={item.values} onChange={() => undefined} label={t("attention.differences", { n })} readOnly />}
            {!item.text && !fields && <p className="text-sm text-muted">{t("attention.no_differences")}</p>}
          </>
        )}
      </div>
    </li>
  );
}

function ResultCard({ result }: { result: AnswerResult }) {
  const t = useT();
  const problems = [...result.skipped, ...result.stalled];
  return (
    <Card title={t("attention.result")}>
      <p role="status" className="text-sm">
        {[t("attention.done", { count: result.done.length }), ...(result.skipped.length > 0 ? [t("attention.skipped", { count: result.skipped.length })] : [])].join(" · ")}
      </p>
      {problems.length > 0 && (
        <ul aria-label={t("attention.result")} className="space-y-1 text-sm">
          {problems.map((x) => (
            <li key={`${x.id}:${x.message}`} className="break-words">
              <span className="font-medium">{x.title || t("attention.case")}</span>
              <span className="text-muted">{`: ${x.message}`}</span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

/**
 * Podgląd grupy: część wspólna, różnice między sprawami i jedna decyzja dla zaznaczonych. Na serwer idzie jawna lista
 * zaznaczonych spraw, a lista nie odświeża się sama, więc sprawy, które doszły później, zostają nietknięte.
 */
export function TaskGroupPage() {
  const t = useT();
  const { groupKey = "" } = useParams();
  const navigate = useNavigate();
  const [group, setGroup] = useState<GroupDetail | null>(null);
  const [gone, setGone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AnswerResult | null>(null);
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const [page, setPage] = useState(1);
  const [size, setSize] = usePageSize("rows");
  const [version, setVersion] = useState(0);
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const [reasonError, setReasonError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let alive = true;
    api<GroupDetail>(`/attention/groups/${groupKey}?limit=${size}&offset=${(page - 1) * size}`).then(
      (g) => {
        if (!alive) return;
        // strona mogła zniknąć, gdy część spraw rozstrzygnął ktoś inny
        if (g.items.length === 0 && page > 1) setPage(1);
        else setGroup(g);
      },
      (e: unknown) => {
        if (!alive) return;
        if (e instanceof ApiError && e.status === 404) {
          setGroup(null);
          setGone(true);
        } else setError(humanMessage(e));
      },
    );
    return () => {
      alive = false;
    };
  }, [groupKey, page, size, version]);

  const clean = result !== null && result.skipped.length + result.stalled.length === 0;
  useEffect(() => {
    if (gone && clean) navigate("/tasks", { replace: true });
  }, [gone, clean, navigate]);

  const check = (ids: string[], on: boolean) =>
    setSelected((prev) => {
      const next = new Set(prev);
      for (const id of ids) {
        if (on) next.add(id);
        else next.delete(id);
      }
      return next;
    });

  const send = async (decision: "approve" | "reject") => {
    if (decision === "reject" && !group?.final && !reason.trim()) {
      setReasonError(t("attention.reason_required"));
      return;
    }
    setBusy(true);
    setError(null);
    setReasonError(null);
    try {
      const body = { task_ids: [...selected], decision, text: decision === "reject" ? reason : "" };
      setResult(await api<AnswerResult>(`/attention/groups/${groupKey}/answer`, { method: "POST", body, note: "save.attention" }));
      setSelected(new Set());
      setRejecting(false);
      setReason("");
      setPage(1);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
      setVersion((v) => v + 1); // także po błędzie: część spraw mogła już zostać rozstrzygnięta
    }
  };

  const scope = useTaskScope(group);
  const crumbs = [{ label: t("nav.tasks"), to: "/tasks" }];
  if (!group) {
    return (
      <Page title={t("attention.title")} crumbs={crumbs}>
        {error && <Alert>{error}</Alert>}
        {result && <ResultCard result={result} />}
        {gone && <EmptyState icon={Layers} text={t("attention.gone")} />}
      </Page>
    );
  }

  const count = selected.size;
  const tooMany = count > group.max_batch;
  const blocked = count === 0 || tooMany;
  const acceptKey = group.kind === "ack" ? "task.ack_done" : group.kind === "review" && !group.allow_reject ? "task.next" : group.final ? "task.accept_last" : "task.accept";
  const rejectLabel = t("attention.decide", { action: t(group.kind === "approval" && group.final ? "task.stop" : "task.reject"), count });
  const pageIds = group.items.map((i) => i.id);
  const pageOn = pageIds.length > 0 && pageIds.every((id) => selected.has(id));
  const common = group.form ? pick(group.form, (k) => !group.varying.includes(k)) : null;
  const hasCommon = !!group.common_text || !!common?.sections.length;

  return (
    <Page
      title={group.title || group.process_name}
      crumbs={crumbs}
      actions={
        <>
          {group.allow_reject && (
            <Button disabled={blocked || rejecting} busy={busy} onClick={() => setRejecting(true)}>
              <X size={14} aria-hidden />
              {rejectLabel}
            </Button>
          )}
          <Button variant="primary" disabled={blocked || rejecting} busy={busy} onClick={() => void send("approve")}>
            <Check size={14} aria-hidden />
            {t("attention.decide", { action: t(acceptKey), count })}
          </Button>
        </>
      }
    >
      {error && <Alert>{error}</Alert>}
      {tooMany && <Alert>{t("attention.too_many", { max: group.max_batch })}</Alert>}
      {result && <ResultCard result={result} />}
      {rejecting && (
        <Card>
          <TextArea label={t(group.final ? "attention.reason_optional" : "attention.reason")} value={reason} onChange={setReason} rows={3} error={reasonError} />
          <div className="flex flex-wrap gap-2">
            <Button variant="danger" disabled={blocked} busy={busy} onClick={() => void send("reject")}>
              <X size={14} aria-hidden />
              {rejectLabel}
            </Button>
            <Button variant="ghost" disabled={busy} onClick={() => (setRejecting(false), setReasonError(null))}>
              {t("common.cancel")}
            </Button>
          </div>
        </Card>
      )}
      {hasCommon && (
        <Card title={t("attention.common")}>
          {group.common_text && <Markdown text={group.common_text} />}
          {common && <FormFill form={common} translateScope={scope} values={group.common_values} onChange={() => undefined} label={t("attention.common")} readOnly />}
        </Card>
      )}
      <Card
        title={t("attention.cases")}
        flush
        actions={
          <>
            <span className="text-xs text-muted" aria-live="polite">
              {t("attention.selected", { count, total: group.total })}
            </span>
            <label className="ml-2 flex items-center gap-2 text-sm">
              <input type="checkbox" className="h-4 w-4" checked={pageOn} onChange={(e) => check(pageIds, e.target.checked)} />
              {t("attention.select_page")}
            </label>
          </>
        }
      >
        <ul aria-label={t("attention.cases")} className="divide-y divide-border">
          {group.items.map((item, i) => (
            <CaseRow key={item.id} group={group} item={item} n={(page - 1) * size + i + 1} scope={scope} checked={selected.has(item.id)} onCheck={(on) => check([item.id], on)} />
          ))}
        </ul>
      </Card>
      <Pagination kind="rows" page={page} size={size} total={group.total} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} />
    </Page>
  );
}
