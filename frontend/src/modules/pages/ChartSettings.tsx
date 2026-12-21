// SPDX-License-Identifier: LicenseRef-ABPM
import { AlarmClock, AreaChart, BarChart3, BarChartHorizontal, Donut, LineChart, PieChart, Type, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { ChoiceField, InputField, Segmented, Switch, type Choice } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { paletteColor } from "./charts";
import { CHART_DEFAULTS, CHART_ORDERS, CHARTS, CLOCK_DEFAULTS, CLOCK_STYLES, DATE_UNITS, LEGENDS, NUMBER_FORMATS, PALETTES, SERIES_CHARTS, STACKS, type ChartKind, type ClockStyle, type Component } from "./pagesApi";

export interface FieldInfo {
  key: string;
  label: string;
  type: string;
}
type Patch = (patch: Partial<Component>) => void;

export const CHART_ICONS: Record<ChartKind, LucideIcon> = { column: BarChart3, bar: BarChartHorizontal, line: LineChart, area: AreaChart, pie: PieChart, donut: Donut };
const CLOCK_ICONS: Record<ClockStyle, LucideIcon> = { digital: AlarmClock, analog: AlarmClock, text: Type };
const DATE_TYPES = ["date", "datetime"];

export function Labeled({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="space-y-1">
      <span className="block text-sm text-muted">{label}</span>
      {children}
    </div>
  );
}

export function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <fieldset className="space-y-3 rounded-lg border border-border p-3">
      <legend className="px-1 text-sm font-semibold">{title}</legend>
      {children}
    </fieldset>
  );
}

/** Format liczb karty wartości i wykresu: rodzaj, przedrostek i przyrostek (np. waluta). */
export function NumberFormatSettings({ c, onChange }: { c: Component; onChange: Patch }) {
  const t = useT();
  const v = { ...CHART_DEFAULTS, ...c };
  return (
    <>
      <Labeled label={t("pages.c.number_format")}>
        <Segmented label={t("pages.c.number_format")} value={v.number_format} onChange={(number_format) => onChange({ number_format })} options={NUMBER_FORMATS.map((f) => ({ value: f, label: t(`pages.format.${f}`) }))} />
      </Labeled>
      <div className="flex flex-wrap gap-3">
        <InputField className="w-40" label={t("pages.c.prefix")} value={v.prefix} onChange={(prefix) => onChange({ prefix: prefix.slice(0, 12) })} />
        <InputField className="w-40" label={t("pages.c.suffix")} value={v.suffix} onChange={(suffix) => onChange({ suffix: suffix.slice(0, 12) })} />
      </div>
    </>
  );
}

/** Wybór palety kolorów (wykres, kolory boxów osi czasu). */
export function PalettePicker({ c, onChange }: { c: Component; onChange: Patch }) {
  const t = useT();
  const v = { ...CHART_DEFAULTS, ...c };
  return (
    <Labeled label={t("pages.c.palette")}>
      <div role="radiogroup" aria-label={t("pages.c.palette")} className="flex flex-wrap gap-2">
        {PALETTES.map((p) => (
          <button key={p} type="button" role="radio" aria-checked={v.palette === p} onClick={() => onChange({ palette: p })} className={`flex items-center gap-2 rounded-md border px-2 py-1 text-sm ${v.palette === p ? "border-accent bg-accent/10" : "border-border hover:border-field"}`}>
            <span aria-hidden className="flex">
              {[0, 1, 2, 3, 4].map((i) => (
                <span key={i} className="h-3 w-3 first:rounded-l-sm last:rounded-r-sm" style={{ backgroundColor: paletteColor(p, i) }} />
              ))}
            </span>
            {t(`pages.palette.${p}`)}
          </button>
        ))}
      </div>
    </Labeled>
  );
}

/** Ustawienia wykresu: dane (rodzaj, grupy, serie, daty, kolejność, top N) i wygląd (paleta, legenda, osie, cel, liczby). */
export function ChartSettings({ c, fields, onChange }: { c: Component; fields: FieldInfo[]; onChange: Patch }) {
  const t = useT();
  const v = { ...CHART_DEFAULTS, ...c };
  const typeOf = (key: string) => fields.find((f) => f.key === key)?.type ?? "";
  const choices = (exclude: string): Choice[] => fields.filter((f) => f.key !== exclude).map((f) => ({ value: f.key, label: f.label }));
  const pie = c.chart === "pie" || c.chart === "donut";
  const withSeries = SERIES_CHARTS.includes(c.chart) && !!v.series_by;
  const groupIsDate = DATE_TYPES.includes(typeOf(c.group_by));
  const unit = v.date_unit !== "none" ? v.date_unit : c.by_month ? "month" : "none";
  return (
    <>
      <Group title={t("pages.c.data")}>
        <Labeled label={t("pages.c.chart")}>
          <Segmented<ChartKind> label={t("pages.c.chart")} value={c.chart} onChange={(chart) => onChange({ chart })} options={CHARTS.map((k) => ({ value: k, label: t(`pages.chart.${k}`), icon: CHART_ICONS[k] }))} />
        </Labeled>
        <Labeled label={t("pages.c.group_by")}>
          <ChoiceField modal label={t("pages.c.group_by")} value={c.group_by || null} onChange={(group_by) => onChange({ group_by, series_by: v.series_by === group_by ? "" : v.series_by, ...(DATE_TYPES.includes(typeOf(group_by)) ? {} : { by_month: false, date_unit: "none" }) })} choices={choices(v.series_by)} />
        </Labeled>
        {groupIsDate && (
          <Labeled label={t("pages.c.date_unit")}>
            <Segmented label={t("pages.c.date_unit")} value={unit} onChange={(date_unit) => onChange({ date_unit, by_month: false })} options={DATE_UNITS.map((u) => ({ value: u, label: t(`pages.date_unit.${u}`) }))} />
          </Labeled>
        )}
        {!pie && (
          <Labeled label={t("pages.c.series_by")}>
            <ChoiceField modal label={t("pages.c.series_by")} value={v.series_by} onChange={(series_by) => onChange({ series_by })} choices={[{ value: "", label: t("pages.c.series_none") }, ...choices(c.group_by)]} />
          </Labeled>
        )}
        {withSeries && c.chart !== "line" && (
          <Labeled label={t("pages.c.stack")}>
            <Segmented label={t("pages.c.stack")} value={v.stack} onChange={(stack) => onChange({ stack })} options={STACKS.map((s) => ({ value: s, label: t(`pages.stack.${s}`) }))} />
          </Labeled>
        )}
        <Labeled label={t("pages.c.order")}>
          <Segmented label={t("pages.c.order")} value={v.order} onChange={(order) => onChange({ order })} options={CHART_ORDERS.map((o) => ({ value: o, label: t(`pages.order.${o}`) }))} />
        </Labeled>
        <div className="flex flex-wrap items-end gap-4">
          <InputField className="w-40" type="number" label={t("pages.c.top")} value={v.top ? String(v.top) : ""} placeholder={t("pages.c.top_all")} onChange={(x) => onChange({ top: Math.min(50, Math.max(0, Math.round(Number(x) || 0))) })} />
          {v.top > 0 && <Switch checked={v.others} onChange={(others) => onChange({ others })} label={t("pages.c.others")} />}
        </div>
        <div className="flex flex-wrap gap-x-6 gap-y-2">
          <Switch checked={v.skip_empty} onChange={(skip_empty) => onChange({ skip_empty })} label={t("pages.c.skip_empty")} />
          {!pie && <Switch checked={v.cumulative} onChange={(cumulative) => onChange({ cumulative })} label={t("pages.c.cumulative")} />}
        </div>
      </Group>
      <Group title={t("pages.c.look")}>
        <PalettePicker c={c} onChange={onChange} />
        <Labeled label={t("pages.c.legend")}>
          <Segmented label={t("pages.c.legend")} value={v.legend} onChange={(legend) => onChange({ legend })} options={LEGENDS.map((l) => ({ value: l, label: t(`pages.legend.${l}`) }))} />
        </Labeled>
        <div className="flex flex-wrap gap-x-6 gap-y-2">
          <Switch checked={v.show_values} onChange={(show_values) => onChange({ show_values })} label={t("pages.c.show_values")} />
          {!pie && <Switch checked={v.grid} onChange={(grid) => onChange({ grid })} label={t("pages.c.grid")} />}
        </div>
        {!pie && (
          <>
            <div className="flex flex-wrap gap-3">
              <InputField className="min-w-48 flex-1" label={t("pages.c.x_title")} value={v.x_title} onChange={(x_title) => onChange({ x_title: x_title.slice(0, 60) })} />
              <InputField className="min-w-48 flex-1" label={t("pages.c.y_title")} value={v.y_title} onChange={(y_title) => onChange({ y_title: y_title.slice(0, 60) })} />
            </div>
            <div className="flex flex-wrap gap-3">
              <InputField className="w-40" type="number" label={t("pages.c.target")} value={v.target === null ? "" : String(v.target)} onChange={(x) => onChange({ target: x.trim() === "" || Number.isNaN(Number(x)) ? null : Number(x) })} />
              {v.target !== null && <InputField className="min-w-48 flex-1" label={t("pages.c.target_label")} value={v.target_label} onChange={(target_label) => onChange({ target_label: target_label.slice(0, 60) })} />}
            </div>
          </>
        )}
        <NumberFormatSettings c={c} onChange={onChange} />
      </Group>
    </>
  );
}

/** Strefy czasowe przeglądarki (pusta = strefa oglądającego). */
function zones(): string[] {
  const intl = Intl as unknown as { supportedValuesOf?: (key: string) => string[] };
  try {
    return intl.supportedValuesOf?.("timeZone") ?? [];
  } catch {
    return [];
  }
}
const FALLBACK_ZONES = ["UTC", "Europe/Warsaw", "Europe/London", "Europe/Berlin", "America/New_York", "America/Los_Angeles", "Asia/Tokyo", "Asia/Shanghai", "Australia/Sydney"];

/** Ustawienia zegara: styl, strefa, 12 albo 24 godziny, sekundy, data. */
export function ClockSettings({ c, onChange }: { c: Component; onChange: Patch }) {
  const t = useT();
  const v = { ...CLOCK_DEFAULTS, ...c };
  const list = zones();
  const all = list.length ? list : FALLBACK_ZONES;
  const choices: Choice[] = [{ value: "", label: t("pages.c.timezone_local") }, ...(v.timezone && !all.includes(v.timezone) ? [v.timezone] : []).concat(all).map((z) => ({ value: z, label: z.replace(/_/g, " ") }))];
  return (
    <>
      <Labeled label={t("pages.c.clock_style")}>
        <Segmented<ClockStyle> label={t("pages.c.clock_style")} value={v.clock_style} onChange={(clock_style) => onChange({ clock_style })} options={CLOCK_STYLES.map((s) => ({ value: s, label: t(`pages.clock.${s}`), icon: CLOCK_ICONS[s] }))} />
      </Labeled>
      <Labeled label={t("pages.c.timezone")}>
        <ChoiceField modal label={t("pages.c.timezone")} value={v.timezone} onChange={(timezone) => onChange({ timezone })} choices={choices} />
      </Labeled>
      <div className="flex flex-wrap gap-x-6 gap-y-2">
        <Switch checked={v.hour12} onChange={(hour12) => onChange({ hour12 })} label={t("pages.c.hour12")} />
        <Switch checked={v.seconds} onChange={(seconds) => onChange({ seconds })} label={t("pages.c.seconds")} />
        <Switch checked={v.show_date} onChange={(show_date) => onChange({ show_date })} label={t("pages.c.show_date")} />
      </div>
    </>
  );
}
