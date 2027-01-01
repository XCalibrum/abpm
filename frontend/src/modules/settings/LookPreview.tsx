// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Przykład wyglądu obok ustawień: ekran z tłem i postaciami wybranego motywu oraz przykładowa strona w wybranym
 * stylu graficznym. Motyw jasny albo ciemny to domyślny organizacji, także gdy patrzący ma ustawiony własny.
 */
import { Chart, type ChartLook } from "@/modules/pages/charts";
import { StyledFrame } from "@/modules/pages/PageStyle";
import { StyledBackdrop } from "@/modules/shell";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { useLogo } from "@/shared/look";
import type { PageLook } from "@/shared/pageLooks";
import { resolveTheme, type ThemePreference } from "@/shared/theme";

const CHART: ChartLook = { kind: "column", stack: "none", palette: "default", legend: "none", show_values: false, grid: true, x_title: "", y_title: "", target: null, target_label: "" };
const VALUES = [42, 68, 55, 90, 74];

export function LookPreview({ theme, pageLook }: { theme: ThemePreference; pageLook: PageLook }) {
  const t = useT();
  const logo = useLogo();
  const sample = (n: number) => t("pages.style.sample", { n });
  return (
    <div
      role="group"
      aria-label={t("pages.style.preview")}
      className={cn("pointer-events-none min-w-0 select-none self-start overflow-hidden rounded-lg border border-border bg-bg text-text", resolveTheme(theme) === "dark" ? "preview-dark" : "preview-light")}
    >
      <div className="relative isolate grid h-56 place-items-center overflow-hidden">
        <StyledBackdrop />
        <div className="relative w-44 space-y-2 rounded-lg border border-border bg-surface/95 p-3 shadow-lg">
          {logo && <img src={`/api/images/${encodeURIComponent(logo)}/file?v=1`} alt="" className="mx-auto h-7 w-auto max-w-full object-contain" />}
          <span className="block h-6 rounded-md border border-field" />
          <span className="block h-6 rounded-md border border-field" />
          <span className="block rounded-md bg-accent py-1 text-center text-xs font-semibold text-bg">{t("auth.login")}</span>
        </div>
      </div>
      <div className="border-t border-border p-3">
        <StyledFrame scope="look-preview" css="" look={pageLook}>
          <div className="xp-tile rounded-md border border-border bg-surface p-3">
            <p className="xp-kpi-value text-3xl font-semibold tabular-nums">128</p>
            <Chart points={VALUES.map((value, i) => ({ label: String(i + 1), value }))} look={CHART} fmt={String} label={sample(1)} />
          </div>
          <div className="xp-table overflow-hidden rounded-md border border-border bg-surface">
            <table className="w-full table-fixed text-left text-sm">
              <thead className="bg-raised text-xs text-muted">
                <tr>
                  <th className="px-3 py-2 font-medium">{t("pages.style.sample_name")}</th>
                  <th className="px-3 py-2 font-medium">{t("pages.style.sample_value")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {[1, 2].map((n) => (
                  <tr key={n}>
                    <td className="truncate px-3 py-2">{sample(n)}</td>
                    <td className="px-3 py-2 tabular-nums">{n * 100}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </StyledFrame>
      </div>
    </div>
  );
}
