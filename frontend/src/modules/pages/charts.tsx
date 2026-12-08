// SPDX-License-Identifier: LicenseRef-ABPM
import { useT } from "@/shared/i18n";

export interface Point {
  label: string;
  value: number;
}

/** Kolory serii z tokenów motywu (≥ 3:1 względem tła w obu motywach). */
const SERIES = ["rgb(var(--lvl1))", "rgb(var(--lvl2))", "rgb(var(--lvl3))", "rgb(var(--warning))", "rgb(var(--success))", "rgb(var(--danger))"];
const color = (i: number) => SERIES[i % SERIES.length] ?? SERIES[0]!;

const fmt = (n: number) => new Intl.NumberFormat("pl-PL", { maximumFractionDigits: 2 }).format(n);

/** Słupki poziome: etykieta, pasek proporcjonalny do największej wartości i liczba. Czytelne i bez przewijania. */
export function BarChart({ points, label }: { points: Point[]; label: string }) {
  const max = Math.max(1, ...points.map((p) => p.value));
  return (
    <ul aria-label={label} className="space-y-1.5">
      {points.map((p, i) => (
        <li key={p.label} className="grid grid-cols-[minmax(4rem,9rem)_1fr_auto] items-center gap-2 text-sm">
          <span className="truncate" title={p.label}>
            {p.label}
          </span>
          <svg role="img" aria-label={`${p.label}: ${fmt(p.value)}`} viewBox="0 0 100 8" preserveAspectRatio="none" className="h-3 w-full">
            <rect x="0" y="0" width="100" height="8" rx="1" fill="rgb(var(--raised))" />
            <rect x="0" y="0" width={Math.max(0.5, (Math.max(0, p.value) / max) * 100)} height="8" rx="1" fill={color(i)} />
          </svg>
          <span className="tabular-nums text-muted">{fmt(p.value)}</span>
        </li>
      ))}
    </ul>
  );
}

/** Linia w czasie: punkty co równy odstęp, oś pozioma z pierwszą i ostatnią etykietą. */
export function LineChart({ points, label }: { points: Point[]; label: string }) {
  const W = 300;
  const H = 120;
  const max = Math.max(1, ...points.map((p) => p.value));
  const x = (i: number) => (points.length <= 1 ? W / 2 : 8 + (i / (points.length - 1)) * (W - 16));
  const y = (v: number) => H - 8 - (Math.max(0, v) / max) * (H - 20);
  const path = points.map((p, i) => `${i === 0 ? "M" : "L"} ${x(i)} ${y(p.value)}`).join(" ");
  return (
    <figure aria-label={label} className="space-y-1">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={points.map((p) => `${p.label}: ${fmt(p.value)}`).join(", ")} className="h-40 w-full">
        <line x1="8" y1={H - 8} x2={W - 8} y2={H - 8} stroke="rgb(var(--border))" />
        <path d={path} fill="none" stroke={color(0)} strokeWidth="2" vectorEffect="non-scaling-stroke" />
        {points.map((p, i) => (
          <circle key={p.label} cx={x(i)} cy={y(p.value)} r="3" fill={color(0)}>
            <title>{`${p.label}: ${fmt(p.value)}`}</title>
          </circle>
        ))}
      </svg>
      <figcaption className="flex justify-between text-xs text-muted">
        <span>{points[0]?.label}</span>
        <span>{points.length > 1 ? points[points.length - 1]?.label : ""}</span>
      </figcaption>
    </figure>
  );
}

/** Kołowy: wycinki od godziny 12, legenda z udziałem procentowym. */
export function PieChart({ points, label }: { points: Point[]; label: string }) {
  const t = useT();
  const total = points.reduce((s, p) => s + Math.max(0, p.value), 0);
  if (total <= 0) return <p className="text-sm text-muted">{t("pages.no_data")}</p>;
  let angle = -Math.PI / 2;
  const slices = points.map((p, i) => {
    const part = Math.max(0, p.value) / total;
    const a0 = angle;
    angle += part * Math.PI * 2;
    const large = part > 0.5 ? 1 : 0;
    const pt = (a: number) => `${50 + 45 * Math.cos(a)} ${50 + 45 * Math.sin(a)}`;
    const d = part >= 0.9999 ? "M 50 5 A 45 45 0 1 1 49.99 5 Z" : `M 50 50 L ${pt(a0)} A 45 45 0 ${large} 1 ${pt(angle)} Z`;
    return { p, i, d, part };
  });
  return (
    <figure aria-label={label} className="flex flex-wrap items-center gap-4">
      <svg viewBox="0 0 100 100" role="img" aria-label={points.map((p) => `${p.label}: ${fmt(p.value)}`).join(", ")} className="h-40 w-40 shrink-0">
        {slices.map((s) => (
          <path key={s.p.label} d={s.d} fill={color(s.i)} stroke="rgb(var(--surface))" strokeWidth="0.8">
            <title>{`${s.p.label}: ${fmt(s.p.value)}`}</title>
          </path>
        ))}
      </svg>
      <ul className="min-w-0 flex-1 space-y-1 text-sm">
        {slices.map((s) => (
          <li key={s.p.label} className="flex items-center gap-2">
            <span aria-hidden className="h-3 w-3 shrink-0 rounded-sm" style={{ backgroundColor: color(s.i) }} />
            <span className="min-w-0 flex-1 truncate">{s.p.label}</span>
            <span className="tabular-nums text-muted">{Math.round(s.part * 100)}%</span>
          </li>
        ))}
      </ul>
    </figure>
  );
}
