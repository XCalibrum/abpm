// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useId, useRef, useState } from "react";
import { useT } from "@/shared/i18n";
import { cn } from "@/shared/cn";
import { usePageLook } from "@/shared/pageLooks";
import { COLUMN_SHARE, LookColumn, LookLine, LookPie, MarkDefs, MAX_COLUMN } from "./chartLooks";
import type { ChartKind, ChartLegend, ChartStack, NumberFormat, Palette } from "./pagesApi";

export interface Point {
  label: string;
  value: number;
}
/** seria wykresu: wartości w kolejności punktów (grup) */
export interface Series {
  label: string;
  values: number[];
}
export type Fmt = (n: number) => string;

/** Wygląd wykresu z konfiguracji komponentu (brakujące pola starych stron mają wartości domyślne). */
export interface ChartLook {
  kind: ChartKind;
  stack: ChartStack;
  palette: Palette;
  legend: ChartLegend;
  show_values: boolean;
  grid: boolean;
  x_title: string;
  y_title: string;
  target: number | null;
  target_label: string;
}

/** etykieta grupy i serii „reszta” z serwera */
export const OTHER = "__other__";

/** Palety z tokenów motywu, w stałej kolejności (kolor idzie za serią, nie za miejscem w rankingu). */
const PALETTE_VARS: Record<Palette, string[]> = {
  default: ["--lvl1", "--lvl2", "--lvl3", "--kind-publish", "--kind-event", "--kind-gate", "--kind-form", "--kind-wait"],
  cool: ["--lvl1", "--kind-form", "--kind-sub", "--lvl3", "--kind-wait"],
  warm: ["--kind-event", "--kind-publish", "--kind-gate", "--kind-end", "--advanced", "--kind-wait"],
  mono: ["--accent"],
};
const MONO_ALPHA = [1, 0.78, 0.6, 0.45, 0.33, 0.24, 0.17, 0.12];

export function paletteColor(palette: Palette, i: number, label?: string): string {
  if (label === OTHER) return "rgb(var(--field))";
  if (palette === "mono") return `rgb(var(--accent) / ${MONO_ALPHA[i % MONO_ALPHA.length] ?? 1})`;
  const vars = PALETTE_VARS[palette] ?? PALETTE_VARS.default;
  return `rgb(var(${vars[i % vars.length] ?? "--lvl1"}))`;
}

/** Format liczb komponentu: automatyczny, całkowity, dwa miejsca, skrócony (1,2 tys.) albo procent (0,25 = 25%). */
export function makeFormat(opts: { number_format?: NumberFormat; prefix?: string; suffix?: string }, locale: string): Fmt {
  const lang = locale === "pl" ? "pl-PL" : locale;
  const kind = opts.number_format ?? "auto";
  const o: Intl.NumberFormatOptions =
    kind === "integer"
      ? { maximumFractionDigits: 0 }
      : kind === "decimal"
        ? { minimumFractionDigits: 2, maximumFractionDigits: 2 }
        : kind === "compact"
          ? { notation: "compact", maximumFractionDigits: 1 }
          : kind === "percent"
            ? { style: "percent", maximumFractionDigits: 1 }
            : { maximumFractionDigits: 2 };
  let nf: Intl.NumberFormat;
  try {
    nf = new Intl.NumberFormat(lang, o);
  } catch {
    nf = new Intl.NumberFormat("pl-PL", o);
  }
  // serwer obcina spacje z brzegów, więc odstęp przed jednostką (zł, PLN, h) i po słownym przedrostku dodajemy tu
  const pre = opts.prefix ? (/\p{L}$/u.test(opts.prefix) ? `${opts.prefix}\u00a0` : opts.prefix) : "";
  const suf = opts.suffix ? (/^[\p{L}\p{Sc}]/u.test(opts.suffix) ? `\u00a0${opts.suffix}` : opts.suffix) : "";
  return (n: number) => `${pre}${nf.format(n)}${suf}`;
}

function useLabel() {
  const t = useT();
  return (label: string) => (label === OTHER ? t("pages.chart.other") : label);
}

/** Legenda: kolorowy znacznik i nazwa (tekst w kolorze tekstu, nie serii). */
function Legend({ items, vertical }: { items: { label: string; color: string; extra?: string }[]; vertical?: boolean }) {
  return (
    <ul className={cn("text-sm", vertical ? "min-w-0 flex-1 space-y-1" : "flex flex-wrap gap-x-4 gap-y-1")}>
      {items.map((it) => (
        <li key={it.label} className="flex min-w-0 items-center gap-2">
          <span aria-hidden className="h-3 w-3 shrink-0 rounded-sm" style={{ backgroundColor: it.color }} />
          <span className="min-w-0 truncate">{it.label}</span>
          {it.extra && <span className="ml-auto tabular-nums text-muted">{it.extra}</span>}
        </li>
      ))}
    </ul>
  );
}

/** Ładne podziałki osi wartości (1, 2, 2,5, 5 × 10^n). */
export function niceTicks(min: number, max: number, count = 5): number[] {
  if (max <= min) max = min + 1;
  const raw = (max - min) / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = ([1, 2, 2.5, 5, 10].find((m) => m * mag >= raw) ?? 10) * mag;
  const start = Math.floor(min / step) * step;
  const out: number[] = [];
  for (let v = start; v <= max + step * 0.001; v += step) out.push(Math.round(v * 1e6) / 1e6);
  if ((out[out.length - 1] ?? 0) < max) out.push((out[out.length - 1] ?? 0) + step);
  return out;
}

interface Prepared {
  /** serie do narysowania (bez serii z serwera jedna seria z punktów) */
  series: Series[];
  /** wartości do rysowania po stosie i procentach: [seria][punkt] = [od, do] */
  spans: [number, number][][];
  min: number;
  max: number;
  percent: boolean;
}

/** Wartości serii po ułożeniu: obok siebie, w stosie albo w procentach sumy grupy. */
export function prepare(points: Point[], series: Series[], stack: ChartStack, target: number | null): Prepared {
  const list = series.length > 0 ? series : [{ label: "", values: points.map((p) => p.value) }];
  const stacked = stack !== "none" && list.length > 1;
  const percent = stack === "percent" && list.length > 1;
  const totals = points.map((_, i) => list.reduce((s, x) => s + Math.max(0, x.values[i] ?? 0), 0));
  const spans = list.map(() => [] as [number, number][]);
  points.forEach((_, i) => {
    let base = 0;
    list.forEach((s, k) => {
      let v = s.values[i] ?? 0;
      if (percent) v = totals[i] ? (Math.max(0, v) / (totals[i] ?? 1)) * 100 : 0;
      if (stacked) {
        spans[k]?.push([base, base + Math.max(0, v)]);
        base += Math.max(0, v);
      } else spans[k]?.push([0, v]);
    });
  });
  const flat = spans.flat().flat();
  const min = Math.min(0, ...flat);
  const max = percent ? 100 : Math.max(1e-9, ...flat, target ?? 0);
  return { series: list, spans, min, max, percent };
}

/** Słupki poziome: etykieta, pasek (albo segmenty serii) i liczba. Czytelne i bez przewijania. */
function BarChart({ points, series, look, fmt, label }: { points: Point[]; series: Series[]; look: ChartLook; fmt: Fmt; label: string }) {
  const name = useLabel();
  const styled = usePageLook() !== "plain";
  const p = prepare(points, series, look.stack, look.target);
  const multi = p.series.length > 1;
  const grouped = multi && look.stack === "none";
  const span = p.max - p.min || 1;
  const x = (v: number) => ((v - p.min) / span) * 100;
  const total = (i: number) => p.series.reduce((s, x) => s + (x.values[i] ?? 0), 0);
  const best = Math.max(...points.map((pt) => pt.value));
  return (
    <ul aria-label={label} className="space-y-1.5">
      {points.map((pt, i) => {
        const text = fmt(multi ? total(i) : pt.value);
        const rows = grouped ? p.series.length : 1;
        return (
          <li key={pt.label} className="grid grid-cols-[minmax(4rem,9rem)_1fr_auto] items-center gap-2 text-sm">
            <span className="truncate" title={name(pt.label)}>
              {name(pt.label)}
            </span>
            {styled ? (
              <div role="img" aria-label={`${name(pt.label)}: ${multi ? p.series.map((s) => `${name(s.label)} ${fmt(s.values[i] ?? 0)}`).join(", ") : fmt(pt.value)}`} className="min-w-0 space-y-1">
                {(grouped ? p.series.map((_, k) => [k]) : [p.series.map((_, k) => k)]).map((row, r) => (
                  <div key={r} className="xc-track">
                    {row.map((k) => {
                      const s = p.series[k];
                      const [a, b] = p.spans[k]?.[i] ?? [0, 0];
                      const lo = Math.min(a, b);
                      const width = Math.max(multi ? 0 : 0.5, x(Math.max(a, b)) - x(lo));
                      return width > 0 ? <span key={k} className="xc-bar" data-rest={!multi && pt.value < best ? "" : undefined} title={`${multi ? `${name(s?.label ?? "")}, ` : ""}${name(pt.label)}: ${fmt(s?.values[i] ?? 0)}`} style={{ left: `${x(lo)}%`, width: `${width}%`, color: paletteColor(look.palette, multi ? k : 0, multi ? s?.label : pt.label) }} /> : null;
                    })}
                    {look.target !== null && !p.percent && <span aria-hidden className="xc-target" style={{ left: `${x(look.target)}%` }} />}
                  </div>
                ))}
              </div>
            ) : (
            <svg role="img" aria-label={`${name(pt.label)}: ${multi ? p.series.map((s) => `${name(s.label)} ${fmt(s.values[i] ?? 0)}`).join(", ") : fmt(pt.value)}`} viewBox={`0 0 100 ${rows * 8}`} preserveAspectRatio="none" className="w-full" style={{ height: `${rows * 0.75}rem` }}>
              {look.grid && <rect x="0" y="0" width="100" height={rows * 8} rx="1" fill="rgb(var(--raised))" />}
              {p.series.map((s, k) => {
                const [a, b] = p.spans[k]?.[i] ?? [0, 0];
                const lo = Math.min(a, b);
                const hi = Math.max(a, b);
                const y = grouped ? k * 8 : 0;
                return (
                  <rect key={s.label || k} x={x(lo)} y={y + 0.5} width={Math.max(multi ? 0 : 0.5, x(hi) - x(lo))} height="7" rx="1" fill={paletteColor(look.palette, multi ? k : 0, multi ? s.label : pt.label)} stroke={multi && !grouped ? "rgb(var(--surface))" : undefined} strokeWidth="0.4" vectorEffect="non-scaling-stroke">
                    <title>{`${multi ? `${name(s.label)}, ` : ""}${name(pt.label)}: ${fmt(s.values[i] ?? 0)}`}</title>
                  </rect>
                );
              })}
              {look.target !== null && !p.percent && <line x1={x(look.target)} x2={x(look.target)} y1="0" y2={rows * 8} stroke="rgb(var(--text))" strokeDasharray="2 1.5" vectorEffect="non-scaling-stroke" />}
            </svg>
            )}
            <span className="xc-num tabular-nums text-muted">{text}</span>
          </li>
        );
      })}
    </ul>
  );
}

const MIN_W = 320;
const DEFAULT_W = 480;

/** Szerokość miejsca na wykres w pikselach. Rysunek w tej skali ma na szerokiej stronie te same litery co na wąskiej. */
function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(DEFAULT_W);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const measure = () => {
      if (el.clientWidth > 0) setWidth(Math.max(MIN_W, Math.round(el.clientWidth)));
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, width] as const;
}

/** Kolumny, linia i obszar na wspólnej osi: podziałki, siatka, etykiety grup, linia celu i tytuły osi. */
function XYChart({ points, series, look, fmt, label }: { points: Point[]; series: Series[]; look: ChartLook; fmt: Fmt; label: string }) {
  const name = useLabel();
  const [box, W] = useWidth();
  const pageLook = usePageLook();
  const styled = pageLook === "plain" ? null : pageLook;
  const uid = useId().replace(/:/g, "");
  const H = W > 700 ? 280 : 220;
  const p = prepare(points, series, look.kind === "line" ? "none" : look.stack, look.target);
  const ticks = niceTicks(p.min, p.max);
  const lo = ticks[0] ?? 0;
  const hi = ticks[ticks.length - 1] ?? 1;
  const axisFmt: Fmt = p.percent ? (n) => `${Math.round(n)}%` : fmt;
  const left = (look.y_title ? 18 : 0) + Math.min(90, 8 + Math.max(...ticks.map((v) => axisFmt(v).length)) * 6);
  const bottom = 22 + (look.x_title ? 16 : 0);
  const top = 12;
  const right = 10;
  const plotW = W - left - right;
  const plotH = H - top - bottom;
  const y = (v: number) => top + plotH - ((v - lo) / (hi - lo || 1)) * plotH;
  const n = Math.max(1, points.length);
  const band = plotW / n;
  const cx = (i: number) => left + band * i + band / 2;
  const multi = p.series.length > 1;
  const grouped = look.kind === "column" && multi && look.stack === "none";
  const colorOf = (k: number, i: number) => paletteColor(look.palette, multi ? k : 0, multi ? p.series[k]?.label : look.kind === "column" ? points[i]?.label : undefined);
  const colors = [...new Set(p.series.flatMap((_, k) => points.map((_, i) => colorOf(k, i))))];
  const best = Math.max(...points.map((pt) => pt.value));
  // etykieta pod osią: litera ma około 6 px, dłuższe są skracane do 12 znaków
  const labelW = Math.min(12, Math.max(...points.map((pt) => name(pt.label).length), 1)) * 6 + 10;
  const every = Math.max(1, Math.ceil(n / Math.max(1, Math.floor(plotW / labelW))));
  const showValues = look.show_values && n * (grouped ? p.series.length : 1) <= 40;
  const short = (s: string) => (s.length > 12 ? `${s.slice(0, 11)}…` : s);
  const valueOf = (k: number, i: number) => (p.percent ? `${Math.round((p.spans[k]?.[i]?.[1] ?? 0) - (p.spans[k]?.[i]?.[0] ?? 0))}%` : fmt(p.series[k]?.values[i] ?? 0));
  return (
    <div ref={box}>
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${label}: ${points.map((pt, i) => `${name(pt.label)} ${multi ? p.series.map((s) => `${name(s.label)} ${fmt(s.values[i] ?? 0)}`).join(", ") : fmt(pt.value)}`).join("; ")}`} className={cn("h-auto w-full", styled && "overflow-visible")}>
      {styled && <MarkDefs look={styled} uid={uid} colors={colors} width={W} height={H} />}
      {ticks.map((v) => (
        <g key={v}>
          {look.grid && <line x1={left} x2={W - right} y1={y(v)} y2={y(v)} stroke="rgb(var(--border))" strokeWidth="1" strokeOpacity={styled ? 0.7 : undefined} strokeDasharray={styled && styled !== "gazette" ? "2 5" : undefined} />}
          <text x={left - 6} y={y(v) + 3.5} textAnchor="end" fontSize="10" fill="rgb(var(--muted))">
            {axisFmt(v)}
          </text>
        </g>
      ))}
      <line x1={left} x2={W - right} y1={y(Math.max(lo, 0))} y2={y(Math.max(lo, 0))} stroke="rgb(var(--field))" strokeWidth="1" />
      {points.map((pt, i) =>
        i % every === 0 ? (
          <text key={pt.label} x={cx(i)} y={top + plotH + 14} textAnchor="middle" fontSize="10" fill="rgb(var(--muted))">
            <title>{name(pt.label)}</title>
            {short(name(pt.label))}
          </text>
        ) : null,
      )}
      {look.kind === "column" &&
        p.series.map((s, k) =>
          points.map((pt, i) => {
            const [a, b] = p.spans[k]?.[i] ?? [0, 0];
            const inner = styled ? Math.min(band * (grouped ? 0.72 : COLUMN_SHARE[styled]), MAX_COLUMN * (grouped ? p.series.length : 1)) : band * 0.72;
            const w = grouped ? inner / p.series.length : inner;
            const x0 = left + band * i + (band - inner) / 2 + (grouped ? w * k : 0);
            const yTop = y(Math.max(a, b));
            const h = Math.max(0, y(Math.min(a, b)) - yTop);
            return (
              <g key={`${k}-${pt.label}`}>
                {styled ? (
                  h > 0 && <LookColumn look={styled} uid={uid} index={colors.indexOf(colorOf(k, i))} color={colorOf(k, i)} x={x0 + 1} y={yTop} w={Math.max(1, w - 2)} h={h} top={b > 0 && (!multi || grouped || k === p.series.length - 1)} rest={!multi && pt.value < best} title={`${multi ? `${name(s.label)}, ` : ""}${name(pt.label)}: ${fmt(s.values[i] ?? 0)}`} delay={Math.min(i * 50, 600)} />
                ) : (
                <rect x={x0 + 1} y={yTop} width={Math.max(1, w - 2)} height={h} rx="2" fill={paletteColor(look.palette, multi ? k : 0, multi ? s.label : pt.label)} stroke={multi && !grouped ? "rgb(var(--surface))" : undefined} strokeWidth="1">
                  <title>{`${multi ? `${name(s.label)}, ` : ""}${name(pt.label)}: ${fmt(s.values[i] ?? 0)}`}</title>
                </rect>
                )}
                {showValues && h > 0 && (!multi || grouped || k === p.series.length - 1) && (
                  <text x={x0 + w / 2} y={yTop - (styled ? 6 : 3)} textAnchor="middle" fontSize={styled ? 11 : 9} fontWeight={styled && !multi && pt.value === best ? 700 : undefined} fill="rgb(var(--text))">
                    {multi && !grouped ? (p.percent ? "" : fmt(p.series.reduce((sum, x) => sum + (x.values[i] ?? 0), 0))) : valueOf(k, i)}
                  </text>
                )}
              </g>
            );
          }),
        )}
      {(look.kind === "line" || look.kind === "area") &&
        p.series.map((s, k) => {
          const color = paletteColor(look.palette, k, multi ? s.label : undefined);
          const pts = points.map((_, i) => [cx(i), y(p.spans[k]?.[i]?.[1] ?? 0)] as const);
          const line = pts.map(([px, py], i) => `${i === 0 ? "M" : "L"} ${px} ${py}`).join(" ");
          const base = points.map((_, i) => [cx(i), y(p.spans[k]?.[i]?.[0] ?? 0)] as const).reverse();
          const area = `${line} ${base.map(([px, py]) => `L ${px} ${py}`).join(" ")} Z`;
          if (styled)
            return (
              <g key={s.label || k}>
                <LookLine look={styled} uid={uid} index={colors.indexOf(color)} color={color} pts={pts} base={[...base].reverse()} area={look.kind === "area"} titles={points.map((pt, i) => `${multi ? `${name(s.label)}, ` : ""}${name(pt.label)}: ${valueOf(k, i)}`)} />
                {showValues &&
                  pts.map(([px, py], i) => (
                    <text key={i} x={px} y={py - 11} textAnchor="middle" fontSize="11" fontWeight={i === n - 1 ? 700 : undefined} fill="rgb(var(--text))">
                      {valueOf(k, i)}
                    </text>
                  ))}
              </g>
            );
          return (
            <g key={s.label || k}>
              {look.kind === "area" && <path d={area} fill={color} fillOpacity={multi && look.stack === "none" ? 0.15 : 0.3} />}
              <path d={line} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" />
              {pts.map(([px, py], i) => (
                <g key={i}>
                  <circle cx={px} cy={py} r={n > 30 ? 2 : 3.5} fill={color} stroke="rgb(var(--surface))" strokeWidth="1.5">
                    <title>{`${multi ? `${name(s.label)}, ` : ""}${name(points[i]?.label ?? "")}: ${valueOf(k, i)}`}</title>
                  </circle>
                  {showValues && (
                    <text x={px} y={py - 7} textAnchor="middle" fontSize="9" fill="rgb(var(--text))">
                      {valueOf(k, i)}
                    </text>
                  )}
                </g>
              ))}
            </g>
          );
        })}
      {look.target !== null && !p.percent && look.target >= lo && look.target <= hi && (
        <g>
          <line x1={left} x2={W - right} y1={y(look.target)} y2={y(look.target)} stroke="rgb(var(--text))" strokeWidth="1.2" strokeDasharray="5 4" />
          <text x={W - right} y={y(look.target) - 4} textAnchor="end" fontSize="10" fill="rgb(var(--text))">
            {look.target_label || fmt(look.target)}
          </text>
        </g>
      )}
      {look.x_title && (
        <text x={left + plotW / 2} y={H - 4} textAnchor="middle" fontSize="11" fill="rgb(var(--muted))">
          {look.x_title}
        </text>
      )}
      {look.y_title && (
        <text x={12} y={top + plotH / 2} textAnchor="middle" fontSize="11" fill="rgb(var(--muted))" transform={`rotate(-90 12 ${top + plotH / 2})`}>
          {look.y_title}
        </text>
      )}
    </svg>
    </div>
  );
}

/** Kołowy i pierścień: wycinki od godziny 12, legenda z udziałem procentowym, w pierścieniu suma w środku. */
function PieChart({ points, look, fmt, label }: { points: Point[]; look: ChartLook; fmt: Fmt; label: string }) {
  const t = useT();
  const name = useLabel();
  const pageLook = usePageLook();
  const styled = pageLook === "plain" ? null : pageLook;
  const uid = useId().replace(/:/g, "");
  const total = points.reduce((s, p) => s + Math.max(0, p.value), 0);
  if (total <= 0) return <p className="text-sm text-muted">{t("pages.no_data")}</p>;
  const donut = look.kind === "donut";
  let angle = -Math.PI / 2;
  const slices = points.map((p, i) => {
    const part = Math.max(0, p.value) / total;
    const a0 = angle;
    angle += part * Math.PI * 2;
    const large = part > 0.5 ? 1 : 0;
    const pt = (a: number, r = 45) => `${50 + r * Math.cos(a)} ${50 + r * Math.sin(a)}`;
    const d = part >= 0.9999 ? "M 50 5 A 45 45 0 1 1 49.99 5 Z" : `M 50 50 L ${pt(a0)} A 45 45 0 ${large} 1 ${pt(angle)} Z`;
    const mid = (a0 + angle) / 2;
    const r = donut ? 37 : 30;
    return { p, i, d, part, from: (a0 + Math.PI / 2) / (Math.PI * 2), lx: 50 + r * Math.cos(mid), ly: 50 + r * Math.sin(mid) };
  });
  const legend = look.legend === "auto" ? "right" : look.legend;
  const arcs = slices.map((s) => ({ color: paletteColor(look.palette, s.i, s.p.label), from: s.from, part: s.part, title: `${name(s.p.label)}: ${fmt(s.p.value)} (${Math.round(s.part * 100)}%)` }));
  const colors = [...new Set(arcs.map((a) => a.color))];
  // cienki pierścień nie mieści napisów, więc procenty stoją wtedy w legendzie
  const inside = look.show_values && !(styled && donut);
  const percent = (part: number) => `${Math.round(part * 100)}%`;
  return (
    <figure aria-label={label} className={cn("flex items-center gap-4", legend === "bottom" ? "flex-col" : "flex-wrap")}>
      <svg viewBox="0 0 100 100" role="img" aria-label={points.map((p) => `${name(p.label)}: ${fmt(p.value)}`).join(", ")} className={cn("h-44 w-44 shrink-0", styled && "overflow-visible")}>
        {styled && <MarkDefs look={styled} uid={uid} colors={colors} width={100} height={100} />}
        {styled && <LookPie look={styled} uid={uid} colors={colors} slices={arcs} donut={donut} />}
        {!styled && slices.map((s) => (
          <path key={s.p.label} d={s.d} fill={paletteColor(look.palette, s.i, s.p.label)} stroke="rgb(var(--surface))" strokeWidth="0.8">
            <title>{`${name(s.p.label)}: ${fmt(s.p.value)} (${Math.round(s.part * 100)}%)`}</title>
          </path>
        ))}
        {donut && !styled && <circle cx="50" cy="50" r="28" fill="rgb(var(--surface))" />}
        {donut && (
          <text x="50" y={styled ? 54 : 53} textAnchor="middle" fontSize={styled ? Math.min(14, 80 / Math.max(1, fmt(total).length)) : 9} fontWeight={styled ? 700 : 600} fill="rgb(var(--text))">
            {fmt(total)}
          </text>
        )}
        {inside &&
          slices
            .filter((s) => s.part >= 0.07)
            .map((s) => (
              <text key={s.p.label} x={s.lx} y={s.ly + 2} textAnchor="middle" fontSize="6" fontWeight="600" {...(styled === "sketch" || styled === "gazette" ? { fill: "rgb(var(--text))", stroke: "rgb(var(--surface))", strokeWidth: 2, paintOrder: "stroke" } : { fill: "rgb(var(--surface))" })}>
                {Math.round(s.part * 100)}%
              </text>
            ))}
      </svg>
      {legend !== "none" && <Legend vertical={legend === "right"} items={slices.map((s) => ({ label: name(s.p.label), color: paletteColor(look.palette, s.i, s.p.label), extra: look.show_values ? (styled && donut ? `${fmt(s.p.value)} (${percent(s.part)})` : fmt(s.p.value)) : `${Math.round(s.part * 100)}%` }))} />}
    </figure>
  );
}

/** Wykres komponentu strony: wybiera rysunek z rodzaju i dokłada legendę serii. */
export function Chart({ points, series = [], look, fmt, label }: { points: Point[]; series?: Series[]; look: ChartLook; fmt: Fmt; label: string }) {
  const name = useLabel();
  if (look.kind === "pie" || look.kind === "donut") return <PieChart points={points} look={look} fmt={fmt} label={label} />;
  const body = look.kind === "bar" ? <BarChart points={points} series={series} look={look} fmt={fmt} label={label} /> : <XYChart points={points} series={series} look={look} fmt={fmt} label={label} />;
  const legend = look.legend === "auto" ? (series.length > 1 ? "bottom" : "none") : series.length > 0 ? look.legend : "none";
  if (legend === "none") return <figure aria-label={label}>{body}</figure>;
  const items = series.map((s, k) => ({ label: name(s.label), color: paletteColor(look.palette, k, s.label) }));
  return (
    <figure aria-label={label} className={cn("gap-4", legend === "right" ? "flex items-start" : "space-y-2")}>
      <div className="min-w-0 flex-1">{body}</div>
      <div className={legend === "right" ? "w-40 shrink-0" : undefined}>
        <Legend items={items} vertical={legend === "right"} />
      </div>
    </figure>
  );
}
