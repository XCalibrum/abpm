// SPDX-License-Identifier: LicenseRef-ABPM
import { Eye, History, RotateCcw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Alert, Button, Card, ConfirmDialog, EmptyState, FormPage, LinkButton, Page, TextArea } from "@/modules/design_system";
import { api, ApiError, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { ProcessCanvas } from "./ProcessCanvas";
import type { ProcessDetail, ProcessSpec } from "./processApi";

interface VersionRow {
  version: number;
  note: string;
  created_at: string;
  created_by: { id: string; name: string } | null;
}

interface DiffRow {
  id: string;
  title?: string;
  label?: string;
  change: "added" | "removed" | "changed";
  fields?: string[];
}

interface Diff {
  changed: boolean;
  fields: string[];
  steps: DiffRow[];
  pools: DiffRow[];
  edges: DiffRow[];
}

const when = (iso: string) => new Date(iso).toLocaleString("pl-PL", { dateStyle: "short", timeStyle: "short" });

/** „Opublikuj” jako podwidok: notatka do wersji i lista uwag grafu, które blokują publikację. */
export function ProcessPublishPage() {
  const t = useT();
  const navigate = useNavigate();
  const { processId = "" } = useParams();
  const base = `/processes/${processId}`;
  const [process, setProcess] = useState<ProcessDetail | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  useEffect(() => {
    api<ProcessDetail>(base).then(setProcess, (e: unknown) => setErrors([humanMessage(e)]));
  }, [base]);
  if (!process) return errors.length ? <Alert>{errors.join(" ")}</Alert> : null;
  const submit = async () => {
    setBusy(true);
    try {
      await api(`${base}/publish`, { method: "POST", body: { note } });
      navigate(base, { replace: true });
    } catch (e) {
      setErrors(e instanceof ApiError && e.issues.length ? [e.message, ...e.issues.map((i) => i.message)] : [humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };
  const next = (process.version ?? 0) + 1;
  return (
    <FormPage
      title={t("process.publish.title", { version: next })}
      crumbs={[
        { label: t("nav.processes"), to: "/processes" },
        { label: process.name, to: base },
      ]}
      cancelTo={base}
      onSubmit={submit}
      submitLabel={t("process.publish")}
      busy={busy}
      errors={errors}
    >
      {process.issues.length > 0 && (
        <ul aria-label={t("process.publish.issues")} className="list-disc space-y-1 pl-5 text-sm text-warning">
          {process.issues.map((i, n) => (
            <li key={n}>{i.message}</li>
          ))}
        </ul>
      )}
      {!process.has_unpublished_changes && <p className="text-sm text-muted">{t("process.publish.nothing")}</p>}
      <TextArea label={t("process.publish.note")} value={note} onChange={setNote} rows={3} />
    </FormPage>
  );
}

function DiffList({ diff }: { diff: Diff }) {
  const t = useT();
  if (!diff.changed) return <p className="text-sm text-muted">{t("process.history.no_diff")}</p>;
  const rows = [
    ...diff.fields.map((f) => ({ key: `f-${f}`, text: t("process.history.diff.field", { field: f }) })),
    ...diff.steps.map((s) => ({ key: `s-${s.id}`, text: `${t("process.history.diff.step")}: ${s.title} (${t(`process.history.change.${s.change}`)}${s.fields?.length ? `: ${s.fields.join(", ")}` : ""})` })),
    ...diff.pools.map((p) => ({ key: `p-${p.id}`, text: `${t("process.history.diff.pool")}: ${p.title} (${t(`process.history.change.${p.change}`)})` })),
    ...diff.edges.map((e) => ({ key: `e-${e.id}`, text: `${t("process.history.diff.edge")}: ${e.label} (${t(`process.history.change.${e.change}`)})` })),
  ];
  return (
    <ul aria-label={t("process.history.diff")} className="list-disc space-y-0.5 pl-5 text-sm">
      {rows.map((r) => (
        <li key={r.key}>{r.text}</li>
      ))}
    </ul>
  );
}

/** Historia wersji: pionowa lista (numer, kto, kiedy, notatka), podgląd zmian względem szkicu i przywrócenie do szkicu. */
export function ProcessHistoryPage() {
  const t = useT();
  const navigate = useNavigate();
  const { processId = "" } = useParams();
  const base = `/processes/${processId}`;
  const [name, setName] = useState("");
  const [published, setPublished] = useState<number | null>(null);
  const [rows, setRows] = useState<VersionRow[] | null>(null);
  const [diffs, setDiffs] = useState<Record<number, Diff>>({});
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(async () => {
    try {
      const [p, v] = await Promise.all([api<ProcessDetail>(base), api<{ items: VersionRow[]; published_version: number | null }>(`${base}/versions`)]);
      setName(p.name);
      setPublished(v.published_version);
      setRows(v.items);
    } catch (e) {
      setError(humanMessage(e));
    }
  }, [base]);
  useEffect(() => {
    void load();
  }, [load]);
  const compare = async (version: number) => {
    try {
      const d = await api<Diff>(`${base}/diff?from=${version}`);
      setDiffs((prev) => ({ ...prev, [version]: d }));
    } catch (e) {
      setError(humanMessage(e));
    }
  };
  const restore = async (version: number) => {
    try {
      await api(`${base}/versions/${version}/restore`, { method: "POST" });
      navigate(base);
    } catch (e) {
      setError(humanMessage(e));
    }
  };
  return (
    <Page
      title={t("process.history")}
      crumbs={[
        { label: t("nav.processes"), to: "/processes" },
        { label: name, to: base },
      ]}
    >
      {error && <Alert>{error}</Alert>}
      {rows && rows.length === 0 && <EmptyState icon={History} text={t("process.history.empty")} />}
      {rows && rows.length > 0 && (
        <Card flush>
          <ul aria-label={t("process.history")} className="divide-y divide-border">
            {rows.map((v) => (
              <li key={v.version} className="space-y-2 px-4 py-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium">v{v.version}</span>
                  {v.version === published && <span className="rounded bg-success/15 px-1.5 py-0.5 text-xs text-success">{t("process.history.live")}</span>}
                  <span className="text-xs text-muted">{[v.created_by?.name, when(v.created_at)].filter(Boolean).join(", ")}</span>
                  <span className="ml-auto flex gap-1">
                    <LinkButton to={`${base}/versions/${v.version}`} variant="ghost" aria-label={`${t("process.history.preview")}: v${v.version}`}>
                      {t("process.history.preview")}
                    </LinkButton>
                    <Button variant="ghost" aria-label={`${t("process.history.compare")}: v${v.version}`} onClick={() => void compare(v.version)}>
                      {t("process.history.compare")}
                    </Button>
                    <Button variant="ghost" aria-label={`${t("process.history.restore")}: v${v.version}`} onClick={() => void restore(v.version)}>
                      {t("process.history.restore")}
                    </Button>
                  </span>
                </div>
                {v.note && <p className="break-words text-sm">{v.note}</p>}
                {diffs[v.version] ? <DiffList diff={diffs[v.version] as Diff} /> : null}
              </li>
            ))}
          </ul>
        </Card>
      )}
    </Page>
  );
}

/** Podgląd jednej wersji: kanwa tylko do odczytu, różnice względem szkicu i przywrócenie do szkicu. */
export function ProcessVersionPreviewPage() {
  const t = useT();
  const navigate = useNavigate();
  const { processId = "", version = "" } = useParams();
  const base = `/processes/${processId}`;
  const [process, setProcess] = useState<ProcessDetail | null>(null);
  const [row, setRow] = useState<(VersionRow & { spec: ProcessSpec }) | null>(null);
  const [diff, setDiff] = useState<Diff | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  useEffect(() => {
    Promise.all([api<ProcessDetail>(base), api<VersionRow & { spec: ProcessSpec }>(`${base}/versions/${version}`), api<Diff>(`${base}/diff?from=${version}`)]).then(
      ([p, r, d]) => {
        setProcess(p);
        setRow(r);
        setDiff(d);
      },
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [base, version]);
  const restore = async () => {
    try {
      await api(`${base}/versions/${version}/restore`, { method: "POST" });
      navigate(base);
    } catch (e) {
      setError(humanMessage(e));
      setConfirming(false);
    }
  };
  if (!process || !row) return error ? <Alert>{error}</Alert> : null;
  return (
    <Page
      className="max-w-none"
      title={t("process.version.title", { version: row.version })}
      crumbs={[
        { label: t("nav.processes"), to: "/processes" },
        { label: process.name, to: base },
        { label: t("process.history"), to: `${base}/history` },
      ]}
      actions={
        <Button variant="primary" onClick={() => setConfirming(true)}>
          <RotateCcw size={14} aria-hidden />
          {t("process.history.restore")}
        </Button>
      }
    >
      {error && <Alert>{error}</Alert>}
      <p className="flex flex-wrap items-center gap-2 text-sm text-muted" data-testid="version-readonly">
        <Eye size={14} aria-hidden />
        {[t("process.version.readonly"), row.created_by?.name, when(row.created_at)].filter(Boolean).join(", ")}
      </p>
      {row.note && <p className="break-words text-sm">{row.note}</p>}
      {diff && (
        <Card title={t("process.history.diff")}>
          <DiffList diff={diff} />
        </Card>
      )}
      <ProcessCanvas readOnly processId={process.id} spec={row.spec} pools={process.pools} issues={[]} onChange={() => undefined} onOpenStep={() => undefined} onOpenPool={() => undefined} onOpenStart={() => undefined} />
      <ConfirmDialog open={confirming} onOpenChange={setConfirming} title={t("process.version.restore_title", { version: row.version })} message={t("process.version.restore_confirm")} confirmLabel={t("process.history.restore")} onConfirm={restore} />
    </Page>
  );
}
