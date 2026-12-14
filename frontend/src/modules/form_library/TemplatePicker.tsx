// SPDX-License-Identifier: LicenseRef-ABPM
import { ChevronDown, ChevronUp, FileText, Globe, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { Button, Modal } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { TemplateSummary } from "./model";

const PAGE = 8;

/**
 * Okno wyboru szablonu: szukanie po nazwie i strony. Z `fits` pokazuje tylko szablony, które coś wypełnią,
 * najlepiej pasujące na górze.
 */
export function TemplatePicker({ open, onOpenChange, fits, onPick }: { open: boolean; onOpenChange: (o: boolean) => void; fits?: string; onPick: (template: TemplateSummary) => void }) {
  const t = useT();
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<{ items: TemplateSummary[]; total: number } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    const ctrl = new AbortController();
    const params = new URLSearchParams({ limit: String(PAGE), offset: String(offset) });
    if (q.trim()) params.set("q", q.trim());
    if (fits !== undefined) params.set("fits", fits);
    const timer = setTimeout(() => {
      api<{ items: TemplateSummary[]; total: number }>(`/form-templates?${params}`, { signal: ctrl.signal }).then(
        (r) => {
          setPage(r);
          setError(null);
        },
        (e: unknown) => {
          if ((e as Error).name !== "AbortError") setError(humanMessage(e));
        },
      );
    }, q ? 250 : 0);
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
  }, [open, q, offset, fits]);

  return (
    <Modal open={open} onOpenChange={onOpenChange} title={t("forms_lib.pick")} icon={FileText}>
      <div className="space-y-3">
        <label className="flex items-center gap-2 rounded-md border border-border px-2 py-1.5">
          <Search size={14} aria-hidden className="text-muted" />
          <input
            aria-label={t("forms_lib.search")}
            placeholder={t("forms_lib.search")}
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setOffset(0);
            }}
            className="min-w-0 flex-1 bg-transparent text-sm outline-none"
          />
        </label>
        {error && <p className="text-sm text-danger">{error}</p>}
        {page && page.total === 0 && <p className="text-sm text-muted">{t(q ? "picker.no_results" : fits !== undefined ? "forms_lib.none_fit" : "forms_lib.empty")}</p>}
        {page && page.items.length > 0 && (
          <ul aria-label={t("forms_lib.pick")} className="space-y-1.5">
            {page.items.map((item) => (
              <li key={item.id}>
                <button type="button" onClick={() => onPick(item)} className="flex w-full items-center gap-3 rounded-lg border border-border px-3 py-2 text-left transition-colors hover:border-accent/60 hover:bg-raised">
                  <FileText size={16} aria-hidden className="shrink-0 text-accent" />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-medium">{item.name}</span>
                    {item.description && <span className="block truncate text-xs text-muted">{item.description}</span>}
                  </span>
                  {item.visibility === "public" && <Globe size={14} aria-label={t("visibility.public")} className="shrink-0 text-muted" />}
                  <span className="shrink-0 rounded-full bg-raised px-2 py-0.5 text-xs text-muted">{item.matches !== undefined ? t("forms_lib.fills", { count: item.matches }) : t("forms_lib.fields", { count: item.field_count })}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
        {page && page.total > PAGE && (
          <div className="flex items-center justify-between text-xs text-muted">
            <Button variant="ghost" aria-label={t("picker.prev", { count: PAGE })} disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
              <ChevronUp size={14} aria-hidden />
            </Button>
            <span>{t("picker.range", { from: offset + 1, to: offset + page.items.length, total: page.total })}</span>
            <Button variant="ghost" aria-label={t("picker.next", { count: PAGE })} disabled={offset + page.items.length >= page.total} onClick={() => setOffset(offset + PAGE)}>
              <ChevronDown size={14} aria-hidden />
            </Button>
          </div>
        )}
      </div>
    </Modal>
  );
}
