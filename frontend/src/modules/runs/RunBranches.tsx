// SPDX-License-Identifier: LicenseRef-ABPM
import { Link } from "react-router-dom";
import { Card } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { Markdown } from "@/shared/markdown";
import { formatDuration } from "./RunPlayer";
import { StatusMark } from "./RunsPage";
import { statusKey, type RunBranch } from "./runsApi";

const lasted = (from: string, to: string | null) => (to ? formatDuration(Date.parse(to) - Date.parse(from)) : null);

/** Dane przejścia i kroki jednej gałęzi (zwijane). */
function BranchPath({ branch }: { branch: RunBranch }) {
  const t = useT();
  const data = (label: string, items: RunBranch["input_data"]) =>
    !!items?.length && (
      <section aria-label={label} className="space-y-1">
        <h4 className="text-xs font-semibold text-muted">{label}</h4>
        {items.map((x, i) => (
          <div key={i}>
            <p className="text-xs font-medium">{x.title}</p>
            <Markdown text={x.text} />
          </div>
        ))}
      </section>
    );
  return (
    <details className="px-3 pb-1 text-sm">
      <summary className="cursor-pointer text-xs text-muted hover:text-text">{t("run.branch_details", { name: branch.branch_name ?? "" })}</summary>
      <div className="mt-2 space-y-3">
        <ol aria-label={t("run.player.path")} className="space-y-0.5 text-xs">
          {branch.steps?.map((s) => (
            <li key={s.id} className="flex gap-3">
              <span className="min-w-0 flex-1 truncate">{s.title}</span>
              <span className="text-muted">{t(`run.player.status.${s.status}`)}</span>
              <span className="tabular-nums text-muted">{lasted(s.started_at, s.finished_at)}</span>
            </li>
          ))}
        </ol>
        {data(t("run.branch_input"), branch.input_data)}
        {data(t("run.branch_output"), branch.output_data)}
      </div>
    </details>
  );
}

/** Gałęzie przebiegu pogrupowane po kroku „Rozdziel”: stan każdej i przejście do niej. */
export function RunBranches({ branches }: { branches: RunBranch[] }) {
  const t = useT();
  if (!branches.length) return null;
  const groups = new Map<string, RunBranch[]>();
  for (const b of branches) {
    const key = `${b.parent_run_id}:${b.fork_step}`;
    groups.set(key, [...(groups.get(key) ?? []), b]);
  }
  return (
    <Card title={t("run.branches")} collapseKey="run.branches">
      {[...groups.entries()].map(([key, items]) => (
        <section key={key} aria-label={items[0]!.fork_title}>
          <h3 className="mb-1 text-xs font-semibold text-muted">{items[0]!.fork_title}</h3>
          <ul className="space-y-1">
            {items.map((b) => (
              <li key={b.id}>
                <Link to={`/runs/${b.id}`} className="flex items-center gap-3 rounded-lg border border-border px-3 py-2 text-sm hover:border-accent/60">
                  <StatusMark status={b.status} />
                  <span className="shrink-0 font-medium">{b.branch_name}</span>
                  <span className="min-w-0 flex-1 truncate text-xs text-muted">
                    {b.waiting_lock ? t("run.waiting_lock", { holder: b.waiting_lock }) : b.waiting_effect || b.waiting_checkpoint ? t(statusKey(b)) : b.status === "failed" || b.status === "cancelled" ? b.error : b.status === "succeeded" ? "" : b.current_title}
                  </span>
                  <span className="shrink-0 text-xs tabular-nums text-muted">{lasted(b.created_at, b.finished_at)}</span>
                </Link>
                <BranchPath branch={b} />
              </li>
            ))}
          </ul>
        </section>
      ))}
    </Card>
  );
}
