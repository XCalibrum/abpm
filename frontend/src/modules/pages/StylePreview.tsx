// SPDX-License-Identifier: LicenseRef-ABPM
/** Podgląd stylów w edytorze: prawdziwy układ strony i te same klasy co na gotowej stronie, z przykładowymi danymi. */
import { Button } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { Markdown } from "@/shared/markdown";
import { PageBody } from "./PageView";
import { StyledFrame } from "./PageStyle";
import { SITE_TYPES, type Component } from "./pagesApi";

function Sample({ c }: { c: Component }) {
  const t = useT();
  const word = (n: number) => t("pages.style.sample", { n });
  if (c.type === "markdown") return <Markdown text={c.text} />;
  if (c.type === "button")
    return <span className="xp-button inline-block rounded-md bg-accent px-4 py-2 text-sm font-semibold text-bg">{c.title || t("pages.type.button")}</span>;
  if (c.type === "kpi") return <p className="xp-kpi-value text-3xl font-semibold tabular-nums">128</p>;
  if (c.type === "table")
    return (
      <div className="xp-table overflow-hidden rounded-md border border-border">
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
                <td className="truncate px-3 py-2">{word(n)}</td>
                <td className="px-3 py-2 tabular-nums">{n * 100}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  if (c.type === "form" || c.type === "filter" || c.type === "chat" || c.type === "addon")
    return (
      <div className="xp-form space-y-2">
        <input aria-label={word(1)} readOnly value={word(1)} className="w-full min-w-0 rounded-md border border-field bg-surface px-2.5 py-1.5 text-sm text-text" />
        <Button variant="primary">{c.submit_label || t("pages.style.sample_button")}</Button>
      </div>
    );
  if (c.type === "calendar")
    return (
      <div className="grid grid-cols-3 gap-1">
        {["9:00", "9:30", "10:00"].map((h) => (
          <span key={h} className="xp-slot rounded border border-border px-2 py-1 text-center text-xs">
            {h}
          </span>
        ))}
      </div>
    );
  if (c.type === "gallery" || c.type === "kanban")
    return (
      <div className="grid grid-cols-2 gap-2">
        {[1, 2].map((n) => (
          <div key={n} className="xp-tile rounded-md border border-border bg-raised p-3 text-sm">
            {word(n)}
          </div>
        ))}
      </div>
    );
  return (
    <div aria-hidden className="space-y-1.5">
      <span className="block h-2.5 w-full rounded bg-accent/25" />
      <span className="block h-2.5 w-2/3 rounded bg-accent/25" />
    </div>
  );
}

/** Elementy z danymi dostają przykład, reszta (teksty, klocki wizytówki) wygląda jak naprawdę. */
export const sampleOf = (c: Component) => (c.type === "markdown" || c.type === "image" || c.type === "clock" || SITE_TYPES.includes(c.type) ? undefined : <Sample c={c} />);

const nothing = () => undefined;
/** Parametry `PageBody` w podglądzie: bez danych i bez zapisów. */
export const PREVIEW = { params: {}, setParam: nothing, setParams: nothing, targets: {}, version: 0, changed: nothing, sample: sampleOf };

export function StylePreview({ css, look, components }: { css: string; look?: string; components: Component[] }) {
  const t = useT();
  return (
    <div role="group" aria-label={t("pages.style.preview")} className="min-w-0 rounded-lg border border-dashed border-border p-2">
      <StyledFrame scope="preview" css={css} look={look}>
        {components.every((c) => c.type === "style") && <p className="text-sm text-muted">{t("pages.canvas_empty")}</p>}
        <PageBody components={components} pageId="preview" {...PREVIEW} />
      </StyledFrame>
    </div>
  );
}
