// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { useLocale, useT } from "@/shared/i18n";
import type { ClockStyle } from "./pagesApi";

export interface ClockConfig {
  clock_style?: ClockStyle;
  timezone?: string;
  hour12?: boolean;
  seconds?: boolean;
  show_date?: boolean;
}

/** Bieżący czas odświeżany co sekundę (bez sekund co 10 s, żeby nie rysować strony bez potrzeby). */
function useNow(everySecond: boolean): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), everySecond ? 1000 : 10_000);
    return () => window.clearInterval(id);
  }, [everySecond]);
  return now;
}

/** Strefa, którą zna przeglądarka (błędna nazwa daje strefę oglądającego). */
export function safeZone(zone: string | undefined): string | undefined {
  if (!zone) return undefined;
  try {
    new Intl.DateTimeFormat("en", { timeZone: zone });
    return zone;
  } catch {
    return undefined;
  }
}

/** Godzina, minuta i sekunda w strefie zegara (do wskazówek). */
export function clockParts(now: Date, zone: string | undefined): { h: number; m: number; s: number } {
  const parts = new Intl.DateTimeFormat("en-GB", { timeZone: zone, hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" }).formatToParts(now);
  const num = (type: string) => Number(parts.find((p) => p.type === type)?.value ?? 0);
  return { h: num("hour") % 24, m: num("minute"), s: num("second") };
}

export function formatTime(now: Date, locale: string, cfg: ClockConfig): string {
  return new Intl.DateTimeFormat(locale, { timeZone: safeZone(cfg.timezone), hour: "2-digit", minute: "2-digit", second: cfg.seconds === false ? undefined : "2-digit", hour12: cfg.hour12 ?? false }).format(now);
}

export function formatDate(now: Date, locale: string, cfg: ClockConfig): string {
  return new Intl.DateTimeFormat(locale, { timeZone: safeZone(cfg.timezone), weekday: "long", day: "numeric", month: "long", year: "numeric" }).format(now);
}

function Analog({ now, cfg, label }: { now: Date; cfg: ClockConfig; label: string }) {
  const { h, m, s } = clockParts(now, safeZone(cfg.timezone));
  const showSeconds = cfg.seconds !== false;
  const hand = (deg: number, len: number, width: number, color: string) => {
    const a = ((deg - 90) * Math.PI) / 180;
    return <line x1="50" y1="50" x2={50 + len * Math.cos(a)} y2={50 + len * Math.sin(a)} stroke={color} strokeWidth={width} strokeLinecap="round" />;
  };
  return (
    <svg viewBox="0 0 100 100" role="img" aria-label={label} className="mx-auto h-40 w-40">
      <circle cx="50" cy="50" r="47" fill="rgb(var(--surface))" stroke="rgb(var(--field))" strokeWidth="1.5" />
      {Array.from({ length: 60 }, (_, i) => {
        const a = (i * 6 * Math.PI) / 180;
        const major = i % 5 === 0;
        const r1 = major ? 38 : 41;
        return <line key={i} x1={50 + r1 * Math.sin(a)} y1={50 - r1 * Math.cos(a)} x2={50 + 44 * Math.sin(a)} y2={50 - 44 * Math.cos(a)} stroke={major ? "rgb(var(--text))" : "rgb(var(--border))"} strokeWidth={major ? 1.6 : 0.6} />;
      })}
      {hand((h % 12) * 30 + m * 0.5, 22, 3.2, "rgb(var(--text))")}
      {hand(m * 6 + (showSeconds ? s * 0.1 : 0), 33, 2.2, "rgb(var(--text))")}
      {showSeconds && hand(s * 6, 37, 0.9, "rgb(var(--accent))")}
      <circle cx="50" cy="50" r="2.2" fill="rgb(var(--accent))" />
    </svg>
  );
}

/** Zegar strony: cyfrowy (duże cyfry), analogowy (tarcza ze wskazówkami) albo tekstowy (godzina i data w zdaniu). */
export function Clock({ cfg }: { cfg: ClockConfig }) {
  const t = useT();
  const locale = useLocale();
  const now = useNow(cfg.seconds !== false);
  const time = formatTime(now, locale, cfg);
  const date = cfg.show_date === false ? "" : formatDate(now, locale, cfg);
  const label = `${t("pages.type.clock")}: ${time}${date ? `, ${date}` : ""}`;
  const style = cfg.clock_style ?? "digital";
  if (style === "analog")
    return (
      <div className="space-y-1 text-center">
        <Analog now={now} cfg={cfg} label={label} />
        {date && <p className="text-sm text-muted first-letter:uppercase">{date}</p>}
      </div>
    );
  if (style === "text")
    return (
      <p aria-label={label} className="text-base">
        <time className="font-semibold tabular-nums">{time}</time>
        {date && <span className="text-muted">{`, ${date}`}</span>}
      </p>
    );
  return (
    <div aria-label={label} className="space-y-0.5 text-center">
      <time className="block text-4xl font-semibold tabular-nums tracking-tight">{time}</time>
      {date && <p className="text-sm text-muted first-letter:uppercase">{date}</p>}
    </div>
  );
}
