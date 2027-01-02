// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Przykład wyglądu obok ustawień: walka agenta jak w czacie, gdy agent pracuje, mały ekran logowania w wybranym
 * motywie i wykres w wybranym stylu graficznym stron. Motyw jasny albo ciemny to domyślny organizacji, także gdy patrzący ma ustawiony własny.
 */
import { useMemo } from "react";
import { createDemoClient, SeaScene } from "@/modules/live";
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
/** jeden zmyślony agent z kilkoma zadaniami naraz: bez serwera i bez prawdziwych uruchomień */
const BATTLE = { agents: 1, ships: 5, slots: 3, conversationId: "look-preview" };

export function LookPreview({ theme, pageLook }: { theme: ThemePreference; pageLook: PageLook }) {
  const t = useT();
  const logo = useLogo();
  const client = useMemo(() => createDemoClient(BATTLE), []);
  const sample = (n: number) => t("pages.style.sample", { n });
  return (
    <div
      role="group"
      aria-label={t("pages.style.preview")}
      className={cn("pointer-events-none min-w-0 select-none self-start overflow-hidden rounded-lg border border-border bg-bg text-text", resolveTheme(theme) === "dark" ? "preview-dark" : "preview-light")}
    >
      <SeaScene client={client} conversationId={BATTLE.conversationId} className="h-[7.5rem]" />
      <div className="grid grid-cols-2 gap-2 border-t border-border p-2">
        <div className="relative isolate grid min-h-44 place-items-center overflow-hidden rounded-md">
          <StyledBackdrop />
          <div className="relative w-36 space-y-1.5 rounded-lg border border-border bg-surface/95 p-2 text-xs shadow-lg">
            {logo && <img src={`/api/images/${encodeURIComponent(logo)}/file?v=1`} alt="" className="mx-auto h-5 w-auto max-w-full object-contain" />}
            <span className="block truncate rounded-md border border-field bg-surface px-2 py-1">anna.nowak</span>
            <span className="block rounded-md border border-field bg-surface px-2 py-1">••••••••</span>
            <span className="block rounded-md bg-accent py-1 text-center font-semibold text-bg">{t("auth.login")}</span>
          </div>
        </div>
        <div className="min-w-0 [&_[data-testid=page-photo]]:h-14">
          <StyledFrame scope="look-preview" css="" look={pageLook}>
            <div className="xp-tile rounded-md border border-border bg-surface p-2">
              <p className="xp-kpi-value text-xl font-semibold tabular-nums">128</p>
              <Chart points={VALUES.map((value, i) => ({ label: String(i + 1), value }))} look={CHART} fmt={String} label={sample(1)} />
            </div>
          </StyledFrame>
        </div>
      </div>
    </div>
  );
}
