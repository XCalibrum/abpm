// SPDX-License-Identifier: LicenseRef-ABPM
/** Podgląd stylów w edytorze: prawdziwy układ strony i te same klasy co na gotowej stronie, z przykładowymi danymi. */
import type { ReactNode } from "react";
import { Button, Card } from "@/modules/design_system";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { Markdown } from "@/shared/markdown";
import { COLUMNS_CLASS, groupsOf } from "./layout";
import { StyledFrame } from "./PageStyle";
import type { Component } from "./pagesApi";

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
  if (c.type === "form" || c.type === "filter" || c.type === "chat")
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

/** Jeden element w tej samej budowie co na gotowej stronie. */
function Block({ c }: { c: Component }) {
  const t = useT();
  const bare = c.type === "button" || (["markdown", "image", "clock"].includes(c.type) && !c.title);
  const body: ReactNode = <Sample c={c} />;
  return (
    <div className="xp-block" data-type={c.type} data-id={c.id}>
      {bare ? (
        body
      ) : (
        <Card className="xp-card" title={c.title || t(`pages.type.${c.type}`)}>
          {body}
        </Card>
      )}
    </div>
  );
}

export function StylePreview({ css, components }: { css: string; components: Component[] }) {
  const t = useT();
  const groups = groupsOf(components.filter((c) => c.type !== "style"));
  return (
    <div role="group" aria-label={t("pages.style.preview")} className="min-w-0 rounded-lg border border-dashed border-border p-2">
      <StyledFrame scope="preview" css={css}>
        {groups.length === 0 && <p className="text-sm text-muted">{t("pages.canvas_empty")}</p>}
        {groups.map((g) => (
          <section key={g.headerIndex} className="xp-section space-y-3">
            {g.header && <h2 className="xp-section-title border-b border-border pb-1 text-base font-semibold">{g.header.title}</h2>}
            <div className={cn("grid gap-3", COLUMNS_CLASS[g.cols])}>
              {g.columns.map((column, k) => (
                <div key={k} className={cn("xp-column min-w-0 space-y-3", column.length === 0 && "hidden md:block")}>
                  {column.map(({ c }) => (
                    <Block key={c.id} c={c} />
                  ))}
                </div>
              ))}
            </div>
          </section>
        ))}
      </StyledFrame>
    </div>
  );
}
