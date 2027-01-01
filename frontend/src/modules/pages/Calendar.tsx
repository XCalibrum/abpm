// SPDX-License-Identifier: LicenseRef-ABPM
/** Kalendarz wolnych terminów: tydzień albo dzień. Wybrany termin trafia do parametrów strony (formularz na tej
 *  samej stronie) albo otwiera wskazaną stronę. */
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Alert, Button, LoadingOver, ProgressIndicator, Segmented } from "@/modules/design_system";
import { cn } from "@/shared/cn";
import { useLocale, useT } from "@/shared/i18n";
import type { AppProps } from "./Gallery";
import { END_PARAM, START_PARAM, type CalendarViewKind } from "./pagesApi";
import { addDays, busyDay, busyIn, dayKey, daySlots, pick, stamp, viewDays, type Busy, type Slot } from "./slots";
import { useData } from "./useData";
import { usePageApi } from "./pageApi";

interface CalendarData {
  timed: boolean;
  items: Busy[];
  need?: string;
  truncated: boolean;
}

const lineText = (b: Busy) =>
  b.lines
    .map((l) => String(l.value ?? ""))
    .filter(Boolean)
    .join(", ");

export function Calendar({ pageId, c, params, target, version, label, onPick }: AppProps & { label: string; onPick: (params: Record<string, string>) => void }) {
  const t = useT();
  const locale = useLocale();
  const navigate = useNavigate();
  const pages = usePageApi();
  const [view, setView] = useState<CalendarViewKind>(c.calendar_view ?? "week");
  const [anchor, setAnchor] = useState(() => {
    const chosen = params[START_PARAM];
    return chosen ? new Date(`${chosen.slice(0, 10)}T00:00`) : addDays(new Date(), 0);
  });
  const days = viewDays(anchor, view, c.weekdays ?? "workdays");
  const first = days[0] ?? anchor;
  const last = days[days.length - 1] ?? anchor;
  // wybrany termin nie zmienia tego, co zajęte, więc nie czytamy danych od nowa po każdym kliknięciu
  const { [START_PARAM]: chosenStart, [END_PARAM]: chosenEnd, ...shared } = params;
  const window_ = `window_from=${dayKey(first)}&window_to=${dayKey(addDays(last, 1))}`;
  const { data, error, refreshing } = useData<CalendarData>(pageId, c.id, shared, true, 0, window_, version);
  const selected: Slot | null = chosenStart ? { start: chosenStart, end: chosenEnd ?? chosenStart } : null;
  const bookable = c.bookable ?? true;
  const now = stamp(new Date());
  const today = dayKey(new Date());

  const choose = (next: Slot | null) => {
    const values = { [START_PARAM]: next?.start ?? "", [END_PARAM]: next?.end ?? "" };
    if (target && target !== pageId) navigate(pages.link(target, { ...shared, ...values }));
    else onPick(values);
  };
  const step = (dir: number) => setAnchor(addDays(anchor, dir * (view === "week" ? 7 : 1)));
  const format = (d: Date, options: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat(locale, options).format(d);
  const range = view === "day" ? format(first, { weekday: "long", day: "numeric", month: "long", year: "numeric" }) : `${format(first, { day: "numeric", month: "short" })} – ${format(last, { day: "numeric", month: "short", year: "numeric" })}`;

  const slotButton = (slot: Slot, all: Slot[], items: Busy[]) => {
    const taken = busyIn(items, slot);
    const past = slot.start < now;
    const free = (s: Slot) => !busyIn(items, s) && s.start >= now;
    const chosen = selected !== null && slot.start >= selected.start && slot.start < selected.end;
    const time = slot.start.slice(11);
    const info = taken ? lineText(taken) : "";
    const state = taken ? t("pages.calendar.busy") : past ? t("pages.calendar.past") : chosen ? t("pages.calendar.chosen") : t("pages.calendar.free");
    return (
      <li key={slot.start}>
        <button
          type="button"
          disabled={!bookable || !!taken || past}
          aria-pressed={chosen}
          aria-label={`${slot.start.replace("T", " ")}: ${state}${info ? `, ${info}` : ""}`}
          onClick={() => choose(target && target !== pageId ? slot : pick(all, free, selected, slot))}
          className={cn(
            "xp-slot flex min-h-9 w-full items-center gap-2 rounded-md border px-2 py-1 text-left text-sm",
            taken ? "border-border bg-raised text-muted" : past ? "border-transparent text-muted/50" : chosen ? "border-accent bg-accent text-bg font-semibold" : "border-success/50 bg-success/5",
            bookable && !taken && !past && !chosen && "hover:border-accent hover:bg-accent/10",
          )}
        >
          <span className="tabular-nums">{time}</span>
          {taken && <span className={cn("min-w-0 flex-1 text-xs", view === "day" ? "break-words" : "truncate")}>{info || t("pages.calendar.busy")}</span>}
        </button>
      </li>
    );
  };

  return (
    <div role="group" aria-label={label} className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <Segmented<CalendarViewKind> label={t("pages.calendar.view")} value={view} onChange={setView} options={[{ value: "week", label: t("pages.calendar.week") }, { value: "day", label: t("pages.calendar.day") }]} />
        <div className="flex items-center gap-1">
          <Button variant="ghost" aria-label={t(view === "week" ? "pages.calendar.prev_week" : "pages.calendar.prev_day")} onClick={() => step(-1)}>
            <ChevronLeft size={16} aria-hidden />
          </Button>
          <Button variant="ghost" onClick={() => setAnchor(addDays(new Date(), 0))}>
            {t("pages.calendar.today")}
          </Button>
          <Button variant="ghost" aria-label={t(view === "week" ? "pages.calendar.next_week" : "pages.calendar.next_day")} onClick={() => step(1)}>
            <ChevronRight size={16} aria-hidden />
          </Button>
        </div>
        <span className="min-w-0 text-sm font-semibold" aria-live="polite">{range}</span>
      </div>
      {error && <Alert>{error}</Alert>}
      {!data && !error && <ProgressIndicator active step={t("pages.loading")} />}
      {data?.need && <p className="text-sm text-muted">{t("pages.calendar.need")}</p>}
      {data && !data.need && (
        <LoadingOver active={refreshing} step={t("pages.loading")}>
          <div className={cn("grid gap-2", view === "week" ? "grid-cols-[repeat(auto-fill,minmax(6.5rem,1fr))]" : "grid-cols-1")}>
            {days.map((day) => {
              const key = dayKey(day);
              const slots = daySlots(day, c.day_from ?? 8, c.day_to ?? 18, c.slot_minutes ?? 30);
              const whole = busyDay(data.items, key);
              const chosen = selected?.start === key;
              return (
                <section key={key} aria-label={format(day, { weekday: "long", day: "numeric", month: "long" })} className="min-w-0 space-y-1">
                  <h3 className={cn("truncate border-b border-border pb-1 text-center text-xs font-semibold uppercase", key === today ? "text-accent" : "text-muted")}>{format(day, { weekday: "short", day: "numeric", month: "numeric" })}</h3>
                  {data.timed ? (
                    <ul className="space-y-1">{slots.map((s) => slotButton(s, slots, data.items))}</ul>
                  ) : (
                    <button
                      type="button"
                      disabled={!bookable || !!whole || key < today}
                      aria-pressed={chosen}
                      onClick={() => choose(chosen ? null : { start: key, end: key })}
                      className={cn("xp-slot min-h-16 w-full rounded-md border px-2 py-1 text-xs", whole ? "border-border bg-raised text-muted" : chosen ? "border-accent bg-accent font-semibold text-bg" : "border-success/50 bg-success/5 hover:border-accent")}
                    >
                      {whole ? lineText(whole) || t("pages.calendar.busy") : chosen ? t("pages.calendar.chosen") : t("pages.calendar.free")}
                    </button>
                  )}
                </section>
              );
            })}
          </div>
          {data.truncated && <p className="text-xs text-muted">{t("pages.calendar.truncated")}</p>}
        </LoadingOver>
      )}
    </div>
  );
}
