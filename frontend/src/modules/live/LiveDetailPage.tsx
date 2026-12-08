// SPDX-License-Identifier: LicenseRef-ABPM
import { Link, useParams } from "react-router-dom";
import { EmptyState, Page } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { useLive } from "@/shared/live";
import { Waves } from "lucide-react";

/** Podwidok szczegółów statku (uruchomienia) albo ośmiornicy (agenta), bez okna modalnego. Tylko metadane. */
export function LiveDetailPage({ kind }: { kind: "run" | "agent" }) {
  const t = useT();
  const { runId = "", agentId = "" } = useParams();
  const state = useLive();
  const crumbs = [{ to: "/log?view=sea", label: t("nav.live") }];
  if (kind === "run") {
    const run = state.runs[runId];
    return (
      <Page title={run?.agent_name || t("live.detail.run")} crumbs={crumbs}>
        {!run ? (
          <EmptyState icon={Waves} text={t("live.detail.gone")} />
        ) : (
          <div className="space-y-3 rounded-lg border border-border bg-surface p-4 text-sm">
            <p>
              {t("live.detail.status")}: {t(`live.status.${run.status}`)}
            </p>
            {run.model && (
              <p>
                {t("live.detail.model")}: {run.model}
              </p>
            )}
            <p className="flex flex-wrap gap-4">
              <Link className="link" to={`/runs/${run.run_id}`}>
                {t("live.detail.open_run")}
              </Link>
              <Link className="link" to={`/agents/${run.agent_id}`}>
                {t("live.detail.open_agent")}
              </Link>
            </p>
          </div>
        )}
      </Page>
    );
  }
  const mine = Object.values(state.runs).filter((r) => r.agent_id === agentId);
  const name = mine[0]?.agent_name ?? t("live.detail.agent");
  return (
    <Page title={name} crumbs={crumbs}>
      <div className="space-y-3 rounded-lg border border-border bg-surface p-4 text-sm">
        <p>{t("live.detail.active", { n: mine.length })}</p>
        <Link className="link" to={`/agents/${agentId}`}>
          {t("live.detail.open_agent")}
        </Link>
      </div>
    </Page>
  );
}
