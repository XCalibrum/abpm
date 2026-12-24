// SPDX-License-Identifier: LicenseRef-ABPM
import { Stethoscope } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Octopus } from "@/modules/agents/Octopus";
import { Alert, Button, Card, LinkButton, Page, ProgressIndicator } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

interface DoctorStep {
  step: string;
  title: string;
  entries: number;
  tokens_avg: number;
  rejected: number;
  failed: number;
  tools: string[];
  same_path_percent: number;
}

interface DoctorCheck {
  status: "working" | "done" | "failed";
  total?: number;
  same?: number;
  cases?: { title: string; same: boolean; note: string; was: string; now: string }[];
}

interface DoctorCase {
  id: string;
  status: "analysing" | "awaiting" | "resolved" | "discarded";
  proposal: {
    ai?: boolean;
    verdict?: "code" | "improve" | "system_steps" | "not_enough";
    scripts?: { step: string; title: string; script: string; inputs: Record<string, string> }[];
    summary?: string;
    findings?: string[];
    plan?: string[];
    changes?: { title: string; before: string; after: string }[];
    check?: DoctorCheck;
    stats?: { runs: number; tokens: number; steps: DoctorStep[] };
  };
  resolution: { decision?: string; agent?: "working" | "done" | "failed"; agent_text?: string };
}

interface DoctorView {
  process_name: string;
  runs: number;
  threshold: number;
  case: DoctorCase | null;
}

/** Procesy, przy których lista pokazuje Doktora. */
export function useDoctorReady(enabled: boolean): Set<string> {
  const [ids, setIds] = useState<Set<string>>(new Set());
  useEffect(() => {
    if (!enabled) return;
    api<{ items: string[] }>("/repair/doctor").then(
      (r) => setIds(new Set(r.items)),
      () => setIds(new Set()),
    );
  }, [enabled]);
  return ids;
}

/** Ośmiornica na łóżku, nad nią dwie leczące (ruch wyłącza „ogranicz ruch” w systemie). */
function Ward() {
  return (
    <div aria-hidden className="relative mx-auto h-28 w-64">
      <Octopus color="green" skills={0} tools={0} knowledge={0} className="absolute bottom-6 left-1/2 h-16 -translate-x-1/2 -rotate-90" eyes="sleepy" />
      <div className="absolute inset-x-12 bottom-5 h-2 rounded-full bg-border" />
      <div className="absolute bottom-0 left-14 h-5 w-1.5 rounded bg-border" />
      <div className="absolute bottom-0 right-14 h-5 w-1.5 rounded bg-border" />
      <div className="absolute bottom-3 left-0 motion-safe:animate-[octo-bob_1.6s_ease-in-out_infinite]">
        <Octopus color="blue" skills={0} tools={0} knowledge={0} className="h-16" accessory="glasses" />
      </div>
      <div className="absolute bottom-3 right-0 motion-safe:animate-[octo-bob_1.6s_ease-in-out_0.8s_infinite]">
        <Octopus color="violet" skills={0} tools={0} knowledge={0} className="h-16" accessory="hat" />
      </div>
    </div>
  );
}

export function DoctorPage() {
  const t = useT();
  const { processId = "" } = useParams();
  const [view, setView] = useState<DoctorView | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const base = `/repair/doctor/${processId}`;

  const load = useCallback(
    () =>
      api<DoctorView>(base).then(setView, (e: unknown) => setError(humanMessage(e))),
    [base],
  );
  useEffect(() => {
    void load();
  }, [load]);

  const found = view?.case;
  const checking = found?.proposal.check?.status === "working";
  const working = found?.status === "analysing" || found?.resolution.agent === "working" || checking;
  useEffect(() => {
    if (!working) return;
    const timer = window.setInterval(() => void load(), 2000);
    return () => window.clearInterval(timer);
  }, [working, load]);

  const act = async (action: "analyse" | "apply" | "dismiss" | "verify") => {
    setBusy(true);
    setError("");
    try {
      setView(await api<DoctorView>(`${base}/${action}`, { method: "POST" }));
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const proposal = found?.proposal;
  const verdict = proposal?.verdict;
  const canApply = found?.status === "awaiting" && !!verdict && verdict !== "not_enough";
  const enough = !!view && view.threshold > 0 && view.runs >= view.threshold;

  return (
    <Page
      title={t("doctor.title")}
      crumbs={[
        { label: t("nav.processes"), to: "/processes" },
        { label: view?.process_name ?? "", to: `/processes/${processId}` },
      ]}
      actions={
        <>
          {found?.status === "awaiting" && (
            <Button variant="ghost" disabled={busy} onClick={() => void act("dismiss")}>
              {t("doctor.dismiss")}
            </Button>
          )}
          {found?.status === "awaiting" && !!(proposal?.changes?.length || proposal?.scripts?.length) && (
            <Button variant="secondary" busy={checking} disabled={busy || checking} onClick={() => void act("verify")}>
              {t("doctor.check")}
            </Button>
          )}
          {canApply && (
            <Button variant="primary" busy={busy} onClick={() => void act("apply")}>
              {t("doctor.apply")}
            </Button>
          )}
          {view && found?.status !== "analysing" && (
            <Button variant={canApply ? "secondary" : "primary"} busy={busy} disabled={!enough} onClick={() => void act("analyse")}>
              <Stethoscope size={14} aria-hidden />
              {t(found ? "doctor.again" : "doctor.analyse")}
            </Button>
          )}
        </>
      }
    >
      {error && <Alert>{error}</Alert>}
      {!view && !error && <ProgressIndicator active step={t("common.loading")} />}
      {view && (
        <Card>
          <div className="space-y-3">
            {(working || !found) && <Ward />}
            <p className="text-sm text-muted">{t("doctor.runs", { runs: view.runs, threshold: view.threshold })}</p>
            {found?.status === "analysing" && <ProgressIndicator active step={t("doctor.analysing")} />}
            {verdict && (
              <>
                <h2 className="text-base font-semibold">{t(`doctor.verdict.${verdict}`)}</h2>
                {proposal?.ai === false && <p className="text-sm text-warning">{t("doctor.no_answer")}</p>}
                {proposal?.summary && <p className="text-sm">{proposal.summary}</p>}
                {!!proposal?.findings?.length && (
                  <ul className="list-disc space-y-1 pl-5 text-sm">
                    {proposal.findings.map((line) => (
                      <li key={line}>{line}</li>
                    ))}
                  </ul>
                )}
              </>
            )}
            {found?.status === "resolved" && <p className="text-sm text-success">{t("doctor.applied")}</p>}
            {found?.resolution.agent && <p className="text-sm">{t(`doctor.agent.${found.resolution.agent}`)}</p>}
            {found?.resolution.agent_text && <p className="text-sm text-muted">{found.resolution.agent_text}</p>}
            {found?.status === "resolved" && (
              <LinkButton to={`/processes/${processId}`}>{t("doctor.open_draft")}</LinkButton>
            )}
          </div>
        </Card>
      )}
      {!!proposal?.plan?.length && (
        <Card title={t("doctor.plan")}>
          <ol className="list-decimal space-y-1 pl-5 text-sm">
            {proposal.plan.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ol>
        </Card>
      )}
      {proposal?.scripts?.map((item) => (
        <Card key={item.step} title={t("doctor.script_for", { step: item.title })}>
          <div className="space-y-2 text-sm">
            <pre className="whitespace-pre-wrap break-words rounded-md bg-raised p-3 text-xs">{item.script}</pre>
            {Object.entries(item.inputs).map(([name, source]) => (
              <p key={name} className="break-words text-muted">
                {name} ← {source}
              </p>
            ))}
          </div>
        </Card>
      ))}
      {proposal?.changes?.map((change) => (
        <Card key={change.title} title={change.title}>
          <div className="space-y-2 text-sm">
            <p className="whitespace-pre-wrap text-muted line-through">{change.before}</p>
            <p className="whitespace-pre-wrap">{change.after}</p>
          </div>
        </Card>
      ))}
      {proposal?.check && (
        <Card title={t("doctor.check_title")}>
          <div className="space-y-3 text-sm">
            {checking && <ProgressIndicator active step={t("doctor.checking")} />}
            {proposal.check.status === "failed" && <p className="text-warning">{t("doctor.check_failed")}</p>}
            {proposal.check.status === "done" && (
              <>
                <p className="font-medium">
                  {proposal.check.total
                    ? t("doctor.check_result", { same: proposal.check.same ?? 0, total: proposal.check.total })
                    : t("doctor.check_empty")}
                </p>
                <p className="text-muted">{t(proposal.scripts?.length ? "doctor.check_note_script" : "doctor.check_note")}</p>
                {proposal.check.cases
                  ?.filter((c) => !c.same || c.note)
                  .map((c, i) => (
                    <div key={i} className="space-y-1 border-t border-border pt-2">
                      <p className="font-medium">{c.title}</p>
                      {c.note && <p>{c.note}</p>}
                      <p className="whitespace-pre-wrap break-words text-muted">
                        {t("doctor.check_was")} {c.was}
                      </p>
                      <p className="whitespace-pre-wrap break-words">
                        {t("doctor.check_now")} {c.now}
                      </p>
                    </div>
                  ))}
              </>
            )}
          </div>
        </Card>
      )}
      {!!proposal?.stats?.steps.length && (
        <Card title={t("doctor.stats")}>
          <ul className="divide-y divide-border">
            {proposal.stats.steps.map((s) => (
              <li key={s.step} className="py-2 text-sm">
                <p className="font-medium">{s.title}</p>
                <p className="text-muted">
                  {t("doctor.step_line", { entries: s.entries, tokens: s.tokens_avg, same: s.same_path_percent, bad: s.rejected + s.failed })}
                </p>
                {!!s.tools.length && <p className="break-words text-xs text-muted">{s.tools.join(" → ")}</p>}
              </li>
            ))}
          </ul>
        </Card>
      )}
    </Page>
  );
}
