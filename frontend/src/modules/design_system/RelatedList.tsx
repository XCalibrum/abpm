// SPDX-License-Identifier: LicenseRef-ABPM
import { ArrowUpRight, ChevronLeft, ChevronRight, X } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useT } from "@/shared/i18n";
import { Button } from "./Button";
import { Card } from "./Card";
import { useReadOnly } from "./readOnly";

export const RELATED_PAGE = 10;

export interface RelatedItem {
  id: string;
  name: string;
  /** Bez adresu nazwa jest zwykłym tekstem (np. miejsce użycia bez własnego widoku). */
  to?: string;
  /** Rodzaj powiązanego obiektu (np. Agent, Skill, Proces), osobna kolumna. */
  kind?: string;
  /** Dodatkowa informacja (np. nazwa zdarzenia, droga dziedziczenia, stan), osobna kolumna. */
  detail?: ReactNode;
  /** Gdy podane, w ostatniej kolumnie pojawia się przycisk odpięcia powiązania. */
  onRemove?: () => void;
  removeLabel?: string;
}

/**
 * Powiązane obiekty w jednym układzie wszędzie: zwijana karta z licznikiem i tabelą (nazwa jako odnośnik, opcjonalnie
 * rodzaj i opis, odpięcie). Pusta lista bez `empty` i `actions` nic nie renderuje.
 */
export function RelatedList({ label, items, collapseKey, detailLabel, actions, empty }: { label: string; items: RelatedItem[]; collapseKey?: string; detailLabel?: string; actions?: ReactNode; empty?: string }) {
  const t = useT();
  const [offset, setOffset] = useState(0);
  const readOnly = useReadOnly();
  if (items.length === 0 && !actions && !empty) return null;
  if (items.length === 0)
    return (
      <Card title={label} collapseKey={collapseKey ?? `related.${label}`} actions={actions}>
        {empty && <p className="text-sm text-muted">{empty}</p>}
      </Card>
    );
  // lista mogła się skrócić (np. po odpięciu), więc przytnij przesunięcie do ostatniej strony
  const start = Math.min(offset, Math.floor((items.length - 1) / RELATED_PAGE) * RELATED_PAGE);
  const visible = items.slice(start, start + RELATED_PAGE);
  const hasKind = items.some((i) => i.kind);
  const hasDetail = items.some((i) => i.detail);
  const hasActions = items.some((i) => i.to || (i.onRemove && !readOnly));
  return (
    <Card title={label} collapseKey={collapseKey ?? `related.${label}`} actions={actions} flush>
      <div className="overflow-hidden">
        <table aria-label={label} className="w-full text-left text-sm">
          <thead className="border-b border-border text-xs text-muted">
            <tr>
              <th scope="col" className="px-4 py-2 font-medium">
                {t("related.name")}
              </th>
              {hasKind && (
                <th scope="col" className="px-3 py-2 font-medium">
                  {t("related.kind")}
                </th>
              )}
              {hasDetail && (
                <th scope="col" className="px-3 py-2 font-medium">
                  {detailLabel ?? t("related.detail")}
                </th>
              )}
              {hasActions && <th scope="col" className="w-20 px-3 py-2" aria-label={t("related.actions")} />}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {visible.map((item) => (
              <tr key={item.id}>
                <td className="px-4 py-2">
                  {item.to ? (
                    <Link to={item.to} className="break-words link">
                      {item.name}
                    </Link>
                  ) : (
                    <span className="break-words">{item.name}</span>
                  )}
                </td>
                {hasKind && <td className="px-3 py-2 text-muted">{item.kind}</td>}
                {hasDetail && <td className="break-words px-3 py-2 text-muted">{item.detail}</td>}
                {hasActions && (
                  <td className="whitespace-nowrap px-3 py-2 text-right">
                    {item.to && (
                      <Link to={item.to} aria-label={t("related.open", { name: item.name })} title={t("related.open", { name: item.name })} className="inline-block rounded p-0.5 text-muted hover:bg-raised hover:text-text">
                        <ArrowUpRight size={14} aria-hidden />
                      </Link>
                    )}
                    {item.onRemove && !readOnly && (
                      <button
                        type="button"
                        onClick={item.onRemove}
                        aria-label={item.removeLabel ?? `Usuń ${item.name}`}
                        title={item.removeLabel}
                        className="rounded p-0.5 text-muted hover:bg-raised hover:text-danger"
                      >
                        <X size={14} />
                      </button>
                    )}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {items.length > RELATED_PAGE && (
        <div className="flex items-center justify-between gap-2 border-t border-border px-4 py-2 text-xs text-muted">
          <span>{t("related.range", { from: start + 1, to: start + visible.length, total: items.length })}</span>
          <span className="flex gap-1">
            <Button variant="ghost" disabled={start === 0} onClick={() => setOffset(Math.max(0, start - RELATED_PAGE))} aria-label={t("related.prev")}>
              <ChevronLeft size={14} aria-hidden />
            </Button>
            <Button variant="ghost" disabled={start + RELATED_PAGE >= items.length} onClick={() => setOffset(start + RELATED_PAGE)} aria-label={t("related.next")}>
              <ChevronRight size={14} aria-hidden />
            </Button>
          </span>
        </div>
      )}
    </Card>
  );
}
