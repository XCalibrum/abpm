// SPDX-License-Identifier: LicenseRef-ABPM
import { Cpu, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Alert, Button, Card, EmptyState, Page, ProgressIndicator } from "@/modules/design_system";
import { AdvancedOnly } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

interface Group {
  version: number;
  step_id: string;
  title: string;
  shape: string;
  traces: number;
  tokens_avg: number;
  match: number;
  mismatch: number;
  guard: number;
  error: number;
  program: { id: string; state: "writing" | "shadow" | "broken" | "rejected"; script: string; reason: string } | null;
}

interface Report {
  process_name: string;
  enabled: boolean;
  needed: number;
  groups: Group[];
}

/** `/processes/:id/compiler`: programy, które liczą w cieniu obok agenta. */
export function CompilerPage() {
  const t = useT();
  const { processId = "" } = useParams();
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => api<Report>(`/compiler/processes/${processId}`), [processId]);
  useEffect(() => {
    let alive = true;
    load().then(
      (r) => alive && (setReport(r), setError("")),
      (e: unknown) => alive && setError(humanMessage(e)),
    );
    return () => void (alive = false);
  }, [load]);

  const remove = async (id: string) => {
    try {
      await api(`/compiler/programs/${id}`, { method: "DELETE" });
      setReport(await load());
      setError("");
    } catch (e) {
      setError(humanMessage(e));
    }
  };

  return (
    <Page
      title={t("compiler.title")}
      crumbs={[
        { label: t("nav.processes"), to: "/processes" },
        { label: report?.process_name ?? "", to: `/processes/${processId}` },
      ]}
    >
      {error && <Alert>{error}</Alert>}
      {!report && !error && <ProgressIndicator active step={t("common.loading")} />}
      {report && !report.enabled && <Alert>{t("compiler.off")}</Alert>}
      {report && !report.groups.length && <EmptyState icon={Cpu} text={t("compiler.empty")} />}
      {report?.groups.map((g) => (
        <Card
          key={`${g.version}-${g.step_id}-${g.shape}`}
          title={t("compiler.group", { step: g.title, version: g.version })}
          collapseKey={`compiler-${g.step_id}`}
          actions={
            g.program && (
              <Button variant="ghost" aria-label={t("compiler.remove", { step: g.title })} title={t("compiler.remove", { step: g.title })} onClick={() => void remove(g.program!.id)}>
                <Trash2 size={14} aria-hidden />
              </Button>
            )
          }
        >
          <div className="space-y-1 text-sm">
            <p>{g.program ? t(`compiler.state.${g.program.state}`) : t("compiler.state.collecting", { traces: g.traces, needed: report.needed })}</p>
            <p className="text-muted">{t("compiler.traces", { traces: g.traces, tokens: g.tokens_avg.toLocaleString() })}</p>
            {g.match + g.mismatch + g.guard + g.error > 0 && (
              <p>{t("compiler.shadow", { match: g.match, mismatch: g.mismatch, guard: g.guard, error: g.error })}</p>
            )}
            {g.program?.reason && <p className="text-muted">{t("compiler.reason", { reason: g.program.reason })}</p>}
            {g.program?.script && (
              <AdvancedOnly>
                <pre className="whitespace-pre-wrap break-words rounded-md bg-raised p-2 text-xs">{g.program.script}</pre>
              </AdvancedOnly>
            )}
          </div>
        </Card>
      ))}
    </Page>
  );
}
