// SPDX-License-Identifier: LicenseRef-ABPM
import { Card } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import type { RunMetrics } from "./runsApi";

const DASH = "—";

export function formatDuration(ms: number | null | undefined): string {
  if (ms == null) return DASH;
  if (ms < 1000) return `${ms} ms`;
  const s = ms / 1000;
  if (s < 60) return `${s.toFixed(s < 10 ? 1 : 0)} s`;
  const m = Math.floor(s / 60);
  return `${m} min ${Math.round(s - m * 60)} s`;
}

const num = (n: number | null | undefined) => (n == null ? DASH : n.toLocaleString("pl-PL"));
const cost = (n: number | null | undefined) => (n == null ? DASH : `$${n.toFixed(n < 0.01 ? 4 : 2)}`);

/** Pola metryk w kolejności wyświetlania; brak pomiaru (`null`) to „—”, nigdy 0. */
function rows(m: RunMetrics, t: (key: string) => string): [string, string][] {
  return [
    [t("run.metrics.duration"), formatDuration(m.duration_ms)],
    [t("run.metrics.wait"), formatDuration(m.wait_ms)],
    [t("run.metrics.turns"), num(m.num_turns)],
    [t("run.metrics.input_tokens"), num(m.input_tokens)],
    [t("run.metrics.output_tokens"), num(m.output_tokens)],
    [t("run.metrics.cache_tokens"), num(m.cache_read_tokens)],
    [t("run.metrics.cost"), cost(m.cost_usd)],
    [t("run.metrics.tools"), m.tool_calls == null ? DASH : `${m.tool_calls}${m.tool_errors ? ` (${t("run.metrics.errors")}: ${m.tool_errors})` : ""}`],
    [t("run.metrics.model"), m.model ?? DASH],
  ];
}

/** Sumy przebiegu — karta „Dane wykonania” (tylko widok zaawansowany). */
export function RunMetricsCard({ metrics }: { metrics: RunMetrics | undefined }) {
  const t = useT();
  if (!metrics) return null;
  return (
    <Card title={t("run.metrics.title")} collapseKey="run.metrics">
      <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-3">
        {rows(metrics, t)
          .filter(([k]) => k !== t("run.metrics.model") && k !== t("run.metrics.wait"))
          .map(([k, v]) => (
            <div key={k}>
              <dt className="text-xs text-muted">{k}</dt>
              <dd className="font-medium">{v}</dd>
            </div>
          ))}
      </dl>
    </Card>
  );
}
