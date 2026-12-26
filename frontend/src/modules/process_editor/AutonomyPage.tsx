// SPDX-License-Identifier: LicenseRef-ABPM
import { Gauge } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { Alert, Card, EmptyState, InfoTip, Page, ProgressIndicator, Segmented, Switch } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

interface Condition {
  key: string;
  label: string;
  op: "le" | "gt" | "is" | "not";
  value: number | string | boolean;
  text: string;
}

interface Measure {
  measured: number;
  agreed: number | null;
  agreement: number | null;
  lower: number | null;
  baseline: number | null;
}

interface DecisionClass extends Measure {
  rule: Condition[];
  predicted: "approve" | "changed" | "reject";
  status: "predictable" | "below" | "few" | "human";
}

interface Counts extends Measure {
  decisions: number;
  cases: number;
  batches: number;
  few: number;
}

interface StepStats extends Counts {
  step_id: string;
  title: string;
  required: boolean;
  cut: number;
  older: number;
  classes: DecisionClass[];
}

interface Summary extends Counts {
  share: number | null;
  verdict: "few" | "worth" | "abandon";
  required: number;
  steps: StepStats[];
}

export interface AutonomyReport {
  process_id: string;
  process_name: string;
  target: number;
  targets: number[];
  worth: number;
  min_sample: number;
  needed: number;
  live: Summary;
  replay: Summary;
}

type Translate = ReturnType<typeof useT>;
type Mode = "live" | "replay";

/** Procent zawsze w dół: 99,6% to nie 100%, a dolna granica nie może wyglądać lepiej, niż jest. */
const percent = (value: number | null) => Math.floor((value ?? 0) * 100 + 1e-9);

function featureName(t: Translate, c: Condition): string {
  if (c.key.startsWith("sys.")) return t(`autonomy.feature.${c.key.slice(4)}`);
  const label = c.key.endsWith(".rows") ? t("autonomy.feature.rows", { label: c.label }) : c.label;
  return c.key.startsWith("start.") ? t("autonomy.feature.start", { label }) : label;
}

function ruleText(t: Translate, rule: Condition[]): string {
  if (!rule.length) return t("autonomy.rule.all");
  return rule
    .map((c) => {
      const label = featureName(t, c);
      if (typeof c.value === "boolean") return t(c.op === "is" ? "autonomy.rule.yes" : c.key.startsWith("sys.") ? "autonomy.rule.no" : "autonomy.rule.no_or_empty", { label });
      return t(`autonomy.rule.${c.op}`, { label, value: typeof c.value === "number" ? c.value.toLocaleString() : c.text || c.value });
    })
    .join(", ");
}

/** Zgodność z punktem odniesienia albo wprost „za mało danych”. */
function Agreement({ of, min, bare }: { of: Measure; min: number; bare?: boolean }) {
  const t = useT();
  if (of.agreement === null) return <p className="text-muted">{t("autonomy.too_few", { measured: of.measured, min })}</p>;
  return (
    <>
      <p>{t("autonomy.agreement", { agreed: of.agreed ?? 0, measured: of.measured, agreement: percent(of.agreement), lower: percent(of.lower) })}</p>
      {!bare && <p className="text-muted">{t("autonomy.baseline", { baseline: percent(of.baseline) })}</p>}
    </>
  );
}

function CountLine({ of }: { of: Counts }) {
  const t = useT();
  const text = [t("autonomy.decisions", { count: of.decisions }), of.batches > 0 && t("autonomy.batches", { batches: of.batches, cases: of.cases })].filter(Boolean).join(", ");
  return <p>{text}</p>;
}

const STATUS: Record<DecisionClass["status"], string> = {
  predictable: "bg-success/10 text-success",
  below: "bg-warning/10 text-warning",
  few: "bg-raised text-muted",
  human: "bg-raised text-muted",
};

function StepCard({ step, report, onRequired }: { step: StepStats; report: AutonomyReport; onRequired: (required: boolean) => void }) {
  const t = useT();
  return (
    <Card
      title={step.title}
      actions={<Switch checked={step.required} onChange={onRequired} label={t("autonomy.required")} ariaLabel={t("autonomy.required_for", { step: step.title })} info={t("autonomy.required.info")} />}
    >
      <div className="space-y-1 text-sm">
        <CountLine of={step} />
        <Agreement of={step} min={report.min_sample} />
        {step.cut > 0 && <p className="text-muted">{t("autonomy.cut", { count: step.cut })}</p>}
        {step.older > 0 && <p className="text-muted">{t("autonomy.older", { count: step.older })}</p>}
        {step.classes.length > 0 && step.few > 0 && <p className="text-muted">{t("autonomy.few_count", { count: step.few })}</p>}
      </div>
      {step.classes.length > 0 && (
        <ul aria-label={t("autonomy.classes", { step: step.title })} className="space-y-1">
          {step.classes.map((c) => (
            <li key={`${c.predicted}:${ruleText(t, c.rule)}`} className="space-y-1 rounded-lg border border-border px-3 py-2 text-sm">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <span className="min-w-0 flex-1 basis-48 break-words font-medium">
                  {ruleText(t, c.rule)} → {t(`autonomy.outcome.${c.predicted}`)}
                </span>
                <span className={`rounded px-1.5 py-0.5 text-xs ${STATUS[c.status]}`}>{t(`autonomy.status.${c.status}`, { needed: report.needed })}</span>
              </div>
              <Agreement of={c} min={report.min_sample} bare />
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

/** Raport `/processes/:id/autonomy`: ile akceptacji w procesie da się przewidzieć. Tylko zamknięte zadania. */
export function AutonomyPage() {
  const t = useT();
  const { processId = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const [target, setTarget] = useState("0.9");
  const [report, setReport] = useState<AutonomyReport | null>(null);
  const [error, setError] = useState("");
  const path = `/autonomy/processes/${processId}`;

  const load = useCallback(() => api<AutonomyReport>(`${path}?target=${target}`), [path, target]);
  useEffect(() => {
    let alive = true;
    load().then(
      (r) => alive && (setReport(r), setError("")),
      (e: unknown) => alive && setError(humanMessage(e)),
    );
    return () => void (alive = false);
  }, [load]);

  const mark = async (stepId: string, required: boolean) => {
    try {
      await api(`${path}/steps/${stepId}`, { method: "PUT", body: { required } });
      setReport(await load());
      setError("");
    } catch (e) {
      setError(humanMessage(e));
    }
  };

  const asked = params.get("mode");
  const mode: Mode = asked === "live" || asked === "replay" ? asked : report?.live.decisions ? "live" : "replay";
  const shown = report?.[mode];
  return (
    <Page
      title={t("autonomy.title")}
      crumbs={[
        { label: t("nav.processes"), to: "/processes" },
        { label: report?.process_name ?? "", to: `/processes/${processId}` },
      ]}
    >
      {error && <Alert>{error}</Alert>}
      {!report && !error && <ProgressIndicator active step={t("common.loading")} />}
      {report && shown && !report.replay.steps.length && <EmptyState icon={Gauge} text={t("autonomy.empty")} />}
      {report && shown && report.replay.steps.length > 0 && (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <Segmented<Mode>
              label={t("autonomy.mode")}
              value={mode}
              onChange={(m) => setParams({ mode: m }, { replace: true })}
              options={[
                { value: "live", label: t("autonomy.mode.live") },
                { value: "replay", label: t("autonomy.mode.replay") },
              ]}
            />
            <Segmented label={t("autonomy.target")} value={target} onChange={setTarget} options={report.targets.map((x) => ({ value: String(x), label: `${Math.round(x * 100)}%` }))} />
            <InfoTip text={t("autonomy.target.info")} label={t("autonomy.target")} />
          </div>
          <Card title={t("autonomy.result")} info={t("autonomy.info")}>
            <div className="space-y-1 text-sm">
              <p className={mode === "replay" ? "rounded-md bg-warning/10 px-3 py-2" : "text-muted"}>{t(`autonomy.${mode}_note`)}</p>
              <h3 className="pt-2 text-base font-semibold">{t(`autonomy.verdict.${shown.verdict}`, { share: percent(shown.share) })}</h3>
              {shown.verdict === "abandon" && <p className="text-muted">{t("autonomy.worth_note", { worth: percent(report.worth) })}</p>}
              <CountLine of={shown} />
              <Agreement of={shown} min={report.min_sample} />
              {shown.few > 0 && <p className="text-muted">{t("autonomy.few_count", { count: shown.few })}</p>}
              {shown.required > 0 && <p className="text-muted">{t("autonomy.required_count", { count: shown.required })}</p>}
            </div>
          </Card>
          {shown.steps.map((step) => (
            <StepCard key={step.step_id} step={step} report={report} onRequired={(required) => void mark(step.step_id, required)} />
          ))}
        </>
      )}
    </Page>
  );
}
