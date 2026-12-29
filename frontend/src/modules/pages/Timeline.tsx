// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useMemo, useRef, useState, type CSSProperties, type RefObject } from "react";
import { Link } from "react-router-dom";
import { ChevronLeft, ChevronRight, ZoomIn, ZoomOut } from "lucide-react";
import { Alert, Button } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useLocale, useT } from "@/shared/i18n";
import { paletteColor } from "./charts";
import { show } from "./RecordSections";
import { CHART_DEFAULTS, pagePath, RECORD_PARAM, TIMELINE_DEFAULTS, type Component } from "./pagesApi";

/** zakresy widoku od najkrótszego (przybliżanie idzie w lewo tej listy) */
export const SCALES = ["day", "week", "month", "quarter", "year"] as const;
export type Scale = (typeof SCALES)[number];
type TickUnit = "hour" | "day" | "month" | "year";

export interface Range {
  lo: Date;
  hi: Date;
  /** zakres z listy albo `null` = dopasowany do rekordów */
  scale: Scale | null;
}
export interface TimelineColumn {
  key: string;
  label: string;
  type: string;
  show_label: boolean;
}
export interface TimelineItem {
  id: string;
  start: string;
  end: string | null;
  color: string | null;
  values: Record<string, unknown>;
}
interface TimelineData {
  columns: TimelineColumn[];
  items: TimelineItem[];
  total: number;
  truncated: boolean;
}

const HOUR = 3_600_000;
const DAY = 24 * HOUR;

/** Data z pola rekordu: sama data to północ czasu lokalnego (nie UTC, jak w `new Date("2026-01-10")`). */
export function parseMoment(text: string): Date | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text.trim());
  const d = m ? new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])) : new Date(text);
  return Number.isNaN(d.getTime()) ? null : d;
}

const pad = (n: number) => String(n).padStart(2, "0");
/** Czas lokalny w ISO bez strefy (tak serwer porównuje daty rekordów). */
export const isoLocal = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;

export function startOf(d: Date, unit: Scale | TickUnit): Date {
  const y = d.getFullYear();
  const m = d.getMonth();
  switch (unit) {
    case "hour":
      return new Date(y, m, d.getDate(), d.getHours());
    case "day":
      return new Date(y, m, d.getDate());
    case "week": {
      const day = (d.getDay() + 6) % 7; // poniedziałek = 0
      return new Date(y, m, d.getDate() - day);
    }
    case "month":
      return new Date(y, m, 1);
    case "quarter":
      return new Date(y, m - (m % 3), 1);
    case "year":
      return new Date(y, 0, 1);
  }
}

export function addUnits(d: Date, unit: Scale | TickUnit, n: number): Date {
  const x = new Date(d);
  if (unit === "hour") x.setHours(x.getHours() + n);
  else if (unit === "day") x.setDate(x.getDate() + n);
  else if (unit === "week") x.setDate(x.getDate() + 7 * n);
  else if (unit === "month") x.setMonth(x.getMonth() + n);
  else if (unit === "quarter") x.setMonth(x.getMonth() + 3 * n);
  else x.setFullYear(x.getFullYear() + n);
  return x;
}

/** Okno widoku z zakresu, które zawiera wskazaną chwilę (np. tydzień od poniedziałku). */
export function rangeOf(scale: Scale, anchor: Date): Range {
  const lo = startOf(anchor, scale);
  return { lo, hi: addUnits(lo, scale, 1), scale };
}

/** Okno obejmujące wszystkie rekordy z małym marginesem, bez rekordów bieżący miesiąc. */
export function fitRange(items: TimelineItem[], now: Date): Range {
  const times = items.flatMap((i) => [parseMoment(i.start), i.end ? parseMoment(i.end) : null]).filter((d): d is Date => d !== null);
  if (times.length === 0) return rangeOf("month", now);
  const min = Math.min(...times.map((d) => d.getTime()));
  const max = Math.max(...times.map((d) => d.getTime()));
  const margin = Math.max((max - min) * 0.05, 12 * HOUR);
  return { lo: new Date(min - margin), hi: new Date(max + margin), scale: null };
}

/** Zakres z listy najbliższy długości okna (do przybliżania okna dopasowanego do rekordów). */
export function nearestScale(span: number): Scale {
  if (span <= 2 * DAY) return "day";
  if (span <= 12 * DAY) return "week";
  if (span <= 50 * DAY) return "month";
  if (span <= 140 * DAY) return "quarter";
  return "year";
}

export function shiftRange(r: Range, dir: number): Range {
  if (r.scale) return rangeOf(r.scale, addUnits(r.lo, r.scale, dir));
  const span = r.hi.getTime() - r.lo.getTime();
  return { lo: new Date(r.lo.getTime() + dir * span), hi: new Date(r.hi.getTime() + dir * span), scale: null };
}

/** Przybliżenie (dir = -1) albo oddalenie (dir = 1) wokół środka okna. */
export function zoomRange(r: Range, dir: number): Range {
  const current = r.scale ?? nearestScale(r.hi.getTime() - r.lo.getTime());
  const i = Math.max(0, Math.min(SCALES.length - 1, SCALES.indexOf(current) + (r.scale ? dir : dir > 0 ? 1 : 0)));
  const mid = new Date((r.lo.getTime() + r.hi.getTime()) / 2);
  return rangeOf(SCALES[i] ?? current, mid);
}

/** Podziałki osi: jednostka i krok dobrane do długości okna. */
export function ticksOf(r: Range): { at: Date; unit: TickUnit; step: number }[] {
  const span = r.hi.getTime() - r.lo.getTime();
  const [unit, step]: [TickUnit, number] = span <= 2 * DAY ? ["hour", span <= DAY ? 3 : 6] : span <= 12 * DAY ? ["day", 1] : span <= 50 * DAY ? ["day", 7] : span <= 140 * DAY ? ["month", 1] : span <= 800 * DAY ? ["month", span <= 400 * DAY ? 1 : 3] : ["year", 1];
  const out: { at: Date; unit: TickUnit; step: number }[] = [];
  let at = startOf(r.lo, unit === "day" && step === 7 ? "day" : unit);
  if (unit === "hour") at = new Date(at.getFullYear(), at.getMonth(), at.getDate(), at.getHours() - (at.getHours() % step));
  if (unit === "month" && step === 3) at = startOf(at, "quarter");
  while (at < r.lo) at = addUnits(at, unit, step);
  for (let n = 0; at <= r.hi && n < 200; n += 1) {
    out.push({ at, unit, step });
    at = addUnits(at, unit, step);
  }
  return out;
}

function tickLabel(d: Date, unit: TickUnit, locale: string): string {
  const o: Intl.DateTimeFormatOptions = unit === "hour" ? { hour: "2-digit", minute: "2-digit" } : unit === "day" ? { weekday: "short", day: "numeric", month: "short" } : unit === "month" ? { month: "short", ...(d.getMonth() === 0 ? { year: "numeric" } : {}) } : { year: "numeric" };
  return new Intl.DateTimeFormat(locale, o).format(d);
}

export function rangeLabel(r: Range, locale: string): string {
  const fmt = new Intl.DateTimeFormat(locale, r.scale === "year" ? { year: "numeric" } : r.scale === "quarter" || r.scale === "month" ? { month: "long", year: "numeric" } : { day: "numeric", month: "short", year: "numeric" });
  if (r.scale === "day") return new Intl.DateTimeFormat(locale, { weekday: "long", day: "numeric", month: "long", year: "numeric" }).format(r.lo);
  if (r.scale === "month" || r.scale === "year") return fmt.format(r.lo);
  const last = new Date(r.hi.getTime() - 1);
  return fmt.formatRange ? fmt.formatRange(r.lo, last) : `${fmt.format(r.lo)} – ${fmt.format(last)}`;
}

export interface Placed {
  item: TimelineItem;
  /** początek i długość jako ułamek okna (0 do 1) */
  from: number;
  size: number;
  lane: number;
  point: boolean;
}

/**
 * Ułożenie boxów w torach: rekord trafia do pierwszego toru, w którym poprzedni box już się skończył. `minSize` to
 * najmniejsza długość boxa jako ułamek okna (rekord bez końca i krótki odcinek też muszą zmieścić tekst).
 */
export function layoutItems(items: TimelineItem[], r: Range, minSize: number): { placed: Placed[]; lanes: number } {
  const lo = r.lo.getTime();
  const span = Math.max(1, r.hi.getTime() - lo);
  const lanes: number[] = [];
  const placed: Placed[] = [];
  const sorted = items
    .map((item) => ({ item, s: parseMoment(item.start), e: item.end ? parseMoment(item.end) : null }))
    .filter((x): x is { item: TimelineItem; s: Date; e: Date | null } => x.s !== null)
    .sort((a, b) => a.s.getTime() - b.s.getTime());
  for (const { item, s, e } of sorted) {
    const end = e && e > s ? e : null;
    if (s.getTime() > r.hi.getTime() || (end ?? s).getTime() < lo) continue;
    const from = Math.max(0, (s.getTime() - lo) / span);
    const to = Math.min(1, ((end ?? s).getTime() - lo) / span);
    const size = Math.max(to - from, minSize);
    const start = Math.min(from, 1 - minSize);
    let lane = lanes.findIndex((x) => x <= start);
    if (lane === -1) {
      lane = lanes.length;
      lanes.push(0);
    }
    lanes[lane] = start + size + minSize * 0.05;
    placed.push({ item, from: start, size, lane, point: end === null });
  }
  return { placed, lanes: lanes.length };
}

/** Bieżąca chwila odświeżana co minutę (wskaźnik „teraz”). */
function useNow(): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), 60_000);
    return () => window.clearInterval(id);
  }, []);
  return now;
}

function useWidth(): [RefObject<HTMLDivElement>, number] {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(800);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(([entry]) => entry && entry.contentRect.width > 0 && setWidth(entry.contentRect.width));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, width];
}

const BOX_PX = 150;
const LANE_PX = 64;
const VERTICAL_PX = 640;
const VERTICAL_BOX_PX = 60;

/** Adres podglądu rekordu (tylko odczyt) z filtrami strony, żeby serwer sprawdził filtr komponentu tak samo. */
export function recordPath(pageId: string, componentId: string, recordId: string, params: Record<string, string>): string {
  const q = Object.keys(params).length ? `?params=${encodeURIComponent(JSON.stringify(params))}` : "";
  return `/pages/${pageId}/records/${componentId}/${recordId}${q}`;
}

function BoxContent({ item, columns }: { item: TimelineItem; columns: TimelineColumn[] }) {
  return (
    <>
      {columns.map((col, i) => {
        const text = show(item.values[col.key]);
        if (!text) return null;
        return (
          <span key={col.key} className={cn("block truncate", i === 0 ? "font-medium" : "text-xs text-muted")}>
            {col.show_label && <span className="text-muted">{`${col.label}: `}</span>}
            {text}
          </span>
        );
      })}
    </>
  );
}

/**
 * Oś czasu strony: rekordy jako boxy na osi (poziomej albo pionowej), wskaźnik bieżącej chwili, przewijanie
 * i przybliżanie okna. Kliknięcie boxa otwiera pełny rekord tylko do odczytu.
 */
export function Timeline({ pageId, c, params, target }: { pageId: string; c: Component; params: Record<string, string>; /** podstrona otwierana zamiast podglądu rekordu */ target?: string }) {
  const t = useT();
  const locale = useLocale();
  const cfg = { ...CHART_DEFAULTS, ...TIMELINE_DEFAULTS, ...c };
  const now = useNow();
  const [range, setRange] = useState<Range | null>(() => (cfg.scale === "auto" ? null : rangeOf(cfg.scale, new Date())));
  const [data, setData] = useState<TimelineData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [ref, width] = useWidth();
  const paramsKey = JSON.stringify(params);
  const lo = range ? isoLocal(range.lo) : "";
  const hi = range ? isoLocal(range.hi) : "";
  useEffect(() => {
    const ctrl = new AbortController();
    const parts = [paramsKey === "{}" ? "" : `params=${encodeURIComponent(paramsKey)}`, lo ? `window_from=${encodeURIComponent(lo)}` : "", hi ? `window_to=${encodeURIComponent(hi)}` : ""].filter(Boolean);
    api<TimelineData>(`/pages/${pageId}/components/${c.id}/data${parts.length ? `?${parts.join("&")}` : ""}`, { signal: ctrl.signal }).then(
      (d) => {
        setData(d);
        setError(null);
      },
      (e: unknown) => {
        if ((e as Error).name !== "AbortError") setError(humanMessage(e));
      },
    );
    return () => ctrl.abort();
  }, [pageId, c.id, paramsKey, lo, hi]);

  const view = useMemo(() => range ?? fitRange(data?.items ?? [], new Date()), [range, data]);
  const vertical = cfg.orientation === "vertical";
  const minSize = vertical ? VERTICAL_BOX_PX / VERTICAL_PX : Math.min(0.5, BOX_PX / Math.max(200, width));
  const { placed, lanes } = useMemo(() => layoutItems(data?.items ?? [], view, minSize), [data, view, minSize]);
  const colors = useMemo(() => [...new Set((data?.items ?? []).map((i) => i.color).filter((x): x is string => !!x))].sort((a, b) => a.localeCompare(b, locale)), [data, locale]);
  const colorOf = (item: TimelineItem) => (item.color ? paletteColor(cfg.palette, colors.indexOf(item.color)) : "rgb(var(--accent))");
  const ticks = ticksOf(view);
  const pos = (d: Date) => (d.getTime() - view.lo.getTime()) / Math.max(1, view.hi.getTime() - view.lo.getTime());
  const nowAt = pos(now);
  const showNow = cfg.show_now && nowAt >= 0 && nowAt <= 1;
  const label = c.title || t("pages.type.timeline");
  const go = (r: Range) => setRange(r);

  const toolbar = (
    <div className="flex flex-wrap items-center gap-2">
      <Button variant="ghost" aria-label={t("pages.timeline.prev")} onClick={() => go(shiftRange(view, -1))}>
        <ChevronLeft size={14} aria-hidden />
      </Button>
      <Button variant="ghost" onClick={() => go(rangeOf(view.scale ?? nearestScale(view.hi.getTime() - view.lo.getTime()), new Date()))}>
        {t("pages.timeline.today")}
      </Button>
      <Button variant="ghost" aria-label={t("pages.timeline.next")} onClick={() => go(shiftRange(view, 1))}>
        <ChevronRight size={14} aria-hidden />
      </Button>
      <span className="min-w-0 flex-1 truncate text-sm font-medium first-letter:uppercase" aria-live="polite">
        {rangeLabel(view, locale)}
      </span>
      <Button variant="ghost" aria-label={t("pages.timeline.zoom_in")} disabled={view.scale === "day"} onClick={() => go(zoomRange(view, -1))}>
        <ZoomIn size={14} aria-hidden />
      </Button>
      <Button variant="ghost" aria-label={t("pages.timeline.zoom_out")} disabled={view.scale === "year"} onClick={() => go(zoomRange(view, 1))}>
        <ZoomOut size={14} aria-hidden />
      </Button>
      {cfg.scale === "auto" && range && (
        <Button variant="ghost" onClick={() => setRange(null)}>
          {t("pages.timeline.fit")}
        </Button>
      )}
    </div>
  );

  const box = (p: Placed) => {
    const color = colorOf(p.item);
    const names = data?.columns.map((col) => show(p.item.values[col.key])).filter(Boolean).join(", ") || p.item.id;
    const style: CSSProperties = vertical
      ? { top: `${p.from * 100}%`, height: `${p.size * 100}%`, left: `${(p.lane / Math.max(1, lanes)) * 100}%`, width: `calc(${100 / Math.max(1, lanes)}% - 4px)`, borderLeftColor: color, backgroundColor: `color-mix(in srgb, ${color} 14%, rgb(var(--surface)))` }
      : { left: `${p.from * 100}%`, width: `${p.size * 100}%`, top: p.lane * LANE_PX, height: LANE_PX - 6, borderLeftColor: color, backgroundColor: `color-mix(in srgb, ${color} 14%, rgb(var(--surface)))` };
    return (
      <Link key={p.item.id} to={target ? pagePath(target, { ...params, [RECORD_PARAM]: p.item.id }) : recordPath(pageId, c.id, p.item.id, params)} aria-label={names} title={names} style={style} className={cn("absolute overflow-hidden rounded-md border border-l-4 border-border px-2 py-1 text-left text-sm shadow-sm hover:z-10 hover:shadow-md focus-visible:z-10", p.point && "border-dashed")}>
        <BoxContent item={p.item} columns={data?.columns ?? []} />
      </Link>
    );
  };

  return (
    <div className="space-y-2">
      {toolbar}
      {error && <Alert>{error}</Alert>}
      {!data && !error && <p className="text-sm text-muted">{t("pages.loading")}</p>}
      {data && (
        <figure aria-label={label} className="space-y-2">
          {vertical ? (
            <div className="relative flex" style={{ height: VERTICAL_PX }}>
              <div className="relative w-28 shrink-0 border-r border-border text-xs text-muted">
                {ticks.map((tk) => (
                  <span key={tk.at.getTime()} className="absolute right-2 -translate-y-1/2 whitespace-nowrap" style={{ top: `${pos(tk.at) * 100}%` }}>
                    {tickLabel(tk.at, tk.unit, locale)}
                  </span>
                ))}
              </div>
              <div ref={ref} className="relative min-w-0 flex-1">
                {ticks.map((tk) => (
                  <span key={tk.at.getTime()} aria-hidden className="absolute inset-x-0 border-t border-dashed border-border/70" style={{ top: `${pos(tk.at) * 100}%` }} />
                ))}
                <div className="absolute inset-y-0 left-1 right-1">{placed.map(box)}</div>
                {showNow && (
                  <span role="img" aria-label={t("pages.timeline.now")} className="pointer-events-none absolute inset-x-0 z-20 border-t-2 border-danger" style={{ top: `${nowAt * 100}%` }}>
                    <span className="absolute -top-2.5 right-0 rounded bg-danger px-1 text-[10px] font-semibold text-white">{t("pages.timeline.now")}</span>
                  </span>
                )}
              </div>
            </div>
          ) : (
            <div ref={ref} className="relative">
              <div className="relative h-6 border-b border-border text-xs text-muted">
                {ticks.map((tk) => (
                  <span key={tk.at.getTime()} className={cn("absolute bottom-1 whitespace-nowrap pl-1 first-letter:uppercase", pos(tk.at) > 0.93 && "hidden")} style={{ left: `${pos(tk.at) * 100}%` }}>
                    {tickLabel(tk.at, tk.unit, locale)}
                  </span>
                ))}
              </div>
              <div className="relative" style={{ height: Math.max(1, lanes) * LANE_PX + 8 }}>
                {ticks.map((tk) => (
                  <span key={tk.at.getTime()} aria-hidden className="absolute inset-y-0 border-l border-dashed border-border/70" style={{ left: `${pos(tk.at) * 100}%` }} />
                ))}
                <div className="absolute inset-x-0 top-1 bottom-0">{placed.map(box)}</div>
                {showNow && (
                  <span role="img" aria-label={t("pages.timeline.now")} className="pointer-events-none absolute -top-6 bottom-0 z-20 border-l-2 border-danger" style={{ left: `${nowAt * 100}%` }}>
                    <span className="absolute bottom-0 left-1 rounded bg-danger px-1 text-[10px] font-semibold text-white">{t("pages.timeline.now")}</span>
                  </span>
                )}
              </div>
            </div>
          )}
          {placed.length === 0 && <p className="text-sm text-muted">{t("pages.timeline.empty")}</p>}
          {colors.length > 0 && (
            <ul aria-label={t("pages.c.legend")} className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
              {colors.map((name, i) => (
                <li key={name} className="flex items-center gap-1.5">
                  <span aria-hidden className="h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: paletteColor(cfg.palette, i) }} />
                  {name}
                </li>
              ))}
            </ul>
          )}
          {data.truncated && <p className="text-xs text-muted">{t("pages.shown", { shown: data.items.length, total: data.total })}</p>}
        </figure>
      )}
    </div>
  );
}
