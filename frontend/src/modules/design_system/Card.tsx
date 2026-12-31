// SPDX-License-Identifier: LicenseRef-ABPM
import { ChevronDown, ChevronRight, type LucideIcon } from "lucide-react";
import { createContext, useContext, useState, type KeyboardEvent, type ReactNode } from "react";
import { cn } from "@/shared/cn";
import { useCardCollapsed } from "@/shared/cardState";
import { useT } from "@/shared/i18n";
import { InfoTip } from "./InfoTip";
import { useReadOnly } from "./readOnly";

/** karta w karcie to podsekcja: delikatniejsza ramka i lekkie tło */
const InCard = createContext(false);

/**
 * Sekcja ekranu jako karta: nagłówek (ikona, tytuł, akcje sekcji po prawej) i treść.
 * Region nazwany tytułem — czytnik ekranu i testy odnajdują sekcję po nazwie.
 */
export function Card({
  title,
  icon: Icon,
  actions,
  children,
  className,
  flush,
  collapseKey,
  initialCollapsed,
  summary,
  info,
  invalid,
}: {
  title?: string;
  icon?: LucideIcon;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  /** treść bez wewnętrznego odstępu (np. lista z separatorami od krawędzi do krawędzi) */
  flush?: boolean;
  /** karta zwijana; stan (zwinięta/rozwinięta) pamiętany w ciasteczku pod tym kluczem */
  collapseKey?: string;
  /** karta zwijana bez pamiętania stanu: początkowo zwinięta albo rozwinięta (np. zwinięta przy edycji istniejącego elementu) */
  initialCollapsed?: boolean;
  /** podgląd treści w nagłówku zwiniętej karty (np. pierwsza linia tekstu) */
  summary?: string;
  /** podpowiedź przy tytule (ikona informacji zamiast przypisu pod polami) */
  info?: string;
  /** błędy walidacji tej sekcji: karta rozwija się sama, dostaje czerwoną ramkę i listę błędów nad treścią */
  invalid?: string[];
}) {
  const t = useT();
  const nested = useContext(InCard);
  const readOnly = useReadOnly();
  const [remembered, toggleRemembered] = useCardCollapsed(collapseKey);
  const [local, setLocal] = useState(initialCollapsed ?? false);
  const own = initialCollapsed !== undefined;
  /** karta z błędem walidacji zawsze jest rozwinięta, żeby błąd było widać */
  const collapsed = invalid?.length ? false : own ? local : remembered;
  const toggle = own ? () => setLocal((c) => !c) : toggleRemembered;
  const collapsible = own || !!collapseKey;
  const Toggle = (readOnly ? "span" : "button") as "button";
  /** kliknięcie w ikonę, tytuł albo podgląd działa jak przycisk ze strzałką (z klawiatury służy przycisk) */
  const onTitle = collapsible ? toggle : undefined;
  return (
    <section aria-label={title} className={cn("flex min-w-0 flex-col border", nested ? "rounded-md bg-raised/30" : "rounded-lg bg-surface", invalid?.length ? "border-danger" : nested ? "border-border/50" : "border-border", className)}>
      {title && (
        <header className={cn("flex items-center justify-between gap-2 py-1.5", nested ? "min-h-9 px-3" : "min-h-11 px-4", !collapsed && !nested && "border-b border-border")}>
          <h2 className={cn("flex min-w-0 items-center gap-2 text-sm", nested ? "font-medium" : "font-semibold")}>
            {collapsible && (
              // przy samym podglądzie formularz jest zablokowany (`fieldset disabled`), a zwijanie ma nadal działać
              <Toggle
                {...(readOnly ? { role: "button", tabIndex: 0, onKeyDown: (e: KeyboardEvent) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), toggle()) } : { type: "button" as const })}
                aria-expanded={!collapsed}
                aria-label={`${t(collapsed ? "card.expand" : "card.collapse")}: ${title}`}
                onClick={toggle}
                className="grid h-6 w-6 shrink-0 cursor-pointer place-items-center rounded text-muted hover:bg-raised hover:text-text"
              >
                {collapsed ? <ChevronRight size={14} aria-hidden /> : <ChevronDown size={14} aria-hidden />}
              </Toggle>
            )}
            {Icon && <Icon size={16} onClick={onTitle} className={cn("shrink-0 text-accent", collapsible && "cursor-pointer")} aria-hidden />}
            {/* eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-static-element-interactions -- klawiaturę obsługuje przycisk ze strzałką */}
            <span onClick={onTitle} className={cn("truncate", collapsible && "cursor-pointer select-none")}>
              {title}
            </span>
            {info && <InfoTip text={info} label={`${t("info.more")}: ${title}`} />}
            {collapsed && summary && (
              // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-static-element-interactions
              <span onClick={onTitle} className="min-w-0 cursor-pointer truncate font-normal text-muted">
                {summary}
              </span>
            )}
          </h2>
          {actions && <div className="flex shrink-0 items-center gap-1">{actions}</div>}
        </header>
      )}
      <div hidden={collapsed} className={cn("flex-1", !flush && (nested ? "space-y-4 px-3 pb-3 pt-1" : "space-y-4 p-4"))}>
        {invalid?.map((m, i) => (
          <p key={i} className="text-sm text-danger">
            {m}
          </p>
        ))}
        <InCard.Provider value>{children}</InCard.Provider>
      </div>
    </section>
  );
}
