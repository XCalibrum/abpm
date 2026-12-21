// SPDX-License-Identifier: LicenseRef-ABPM
import { ArrowDown, ArrowUp, MoveHorizontal, MoveVertical, X, type LucideIcon } from "lucide-react";
import { ChoiceField, InputField, Segmented, Switch, type Choice } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { Group, Labeled, PalettePicker } from "./ChartSettings";
import { LayoutField } from "./EmbedSettings";
import { FieldsField, type FieldInfo } from "./FieldsField";
import { movedTo, ORIENTATIONS, TIMELINE_DEFAULTS, TIMELINE_SCALES, type BoxField, type Component, type Orientation } from "./pagesApi";

type Patch = (patch: Partial<Component>) => void;
const ORIENTATION_ICONS: Record<Orientation, LucideIcon> = { horizontal: MoveHorizontal, vertical: MoveVertical };

/** Pola boxa rekordu jak w formularzu: wybór, kolejność, własna etykieta i czy ją pokazać. */
function BoxFields({ fields, value, onChange }: { fields: FieldInfo[]; value: BoxField[]; onChange: (box: BoxField[]) => void }) {
  const t = useT();
  const labelOf = (k: string) => fields.find((f) => f.key === k)?.label ?? k;
  const set = (i: number, patch: Partial<BoxField>) => onChange(value.map((b, n) => (n === i ? { ...b, ...patch } : b)));
  return (
    <div className="space-y-2">
      <FieldsField label={t("pages.c.box_fields")} empty={t("pages.c.box_fields_none")} fields={fields} value={value.map((b) => b.key)} onChange={(keys) => onChange(keys.map((key) => value.find((b) => b.key === key) ?? { key, label: "", show_label: true }))} />
      {value.length > 0 && (
        <ol aria-label={t("pages.c.box_layout")} className="space-y-2">
          {value.map((b, i) => (
            <li key={b.key} className="flex flex-wrap items-end gap-3 rounded-md border border-border px-3 py-2">
              <span className="w-full text-sm font-medium">{labelOf(b.key)}</span>
              <InputField className="min-w-40 flex-1" label={t("pages.c.box_label", { name: labelOf(b.key) })} placeholder={labelOf(b.key)} value={b.label} onChange={(label) => set(i, { label: label.slice(0, 60) })} />
              <Switch checked={b.show_label} onChange={(show_label) => set(i, { show_label })} label={t("pages.c.box_show_label", { name: labelOf(b.key) })} />
              <span className="flex gap-1">
                <button type="button" aria-label={t("pages.c.box_up", { name: labelOf(b.key) })} disabled={i === 0} onClick={() => onChange(movedTo(value, i, i - 1))} className="grid h-7 w-7 place-items-center rounded-md text-muted hover:text-text disabled:opacity-40">
                  <ArrowUp size={14} aria-hidden />
                </button>
                <button type="button" aria-label={t("pages.c.box_down", { name: labelOf(b.key) })} disabled={i === value.length - 1} onClick={() => onChange(movedTo(value, i, i + 1))} className="grid h-7 w-7 place-items-center rounded-md text-muted hover:text-text disabled:opacity-40">
                  <ArrowDown size={14} aria-hidden />
                </button>
                <button type="button" aria-label={t("picker.remove", { name: labelOf(b.key) })} onClick={() => onChange(value.filter((_, n) => n !== i))} className="grid h-7 w-7 place-items-center rounded-md text-muted hover:text-danger">
                  <X size={14} aria-hidden />
                </button>
              </span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

/** Ustawienia osi czasu: pola dat, kolor, zakres i kierunek osi, wskaźnik „teraz”, box rekordu i pola szczegółów. */
export function TimelineSettings({ c, fields, onChange }: { c: Component; fields: FieldInfo[]; onChange: Patch }) {
  const t = useT();
  const v = { ...TIMELINE_DEFAULTS, ...c };
  const dates: Choice[] = fields.filter((f) => f.type === "date").map((f) => ({ value: f.key, label: f.label }));
  const all: Choice[] = fields.map((f) => ({ value: f.key, label: f.label }));
  return (
    <>
      <Group title={t("pages.c.data")}>
        {dates.length === 0 && <p className="text-sm text-muted">{t("pages.c.no_date_fields")}</p>}
        <Labeled label={t("pages.c.start_field")}>
          <ChoiceField modal label={t("pages.c.start_field")} value={v.start_field || null} onChange={(start_field) => onChange({ start_field, end_field: v.end_field === start_field ? "" : v.end_field })} choices={dates} />
        </Labeled>
        <Labeled label={t("pages.c.end_field")}>
          <ChoiceField modal label={t("pages.c.end_field")} value={v.end_field} onChange={(end_field) => onChange({ end_field })} choices={[{ value: "", label: t("pages.c.end_none") }, ...dates.filter((d) => d.value !== v.start_field)]} />
        </Labeled>
        <Labeled label={t("pages.c.color_field")}>
          <ChoiceField modal label={t("pages.c.color_field")} value={v.color_field} onChange={(color_field) => onChange({ color_field })} choices={[{ value: "", label: t("pages.c.color_none") }, ...all]} />
        </Labeled>
        <InputField className="w-40" type="number" label={t("pages.c.timeline_limit")} value={String(c.limit)} onChange={(x) => onChange({ limit: Math.min(200, Math.max(1, Math.round(Number(x)) || 100)) })} />
      </Group>
      <Group title={t("pages.c.axis")}>
        <Labeled label={t("pages.c.scale")}>
          <Segmented label={t("pages.c.scale")} value={v.scale} onChange={(scale) => onChange({ scale })} options={TIMELINE_SCALES.map((s) => ({ value: s, label: t(`pages.scale.${s}`) }))} />
        </Labeled>
        <Labeled label={t("pages.c.orientation")}>
          <Segmented<Orientation> label={t("pages.c.orientation")} value={v.orientation} onChange={(orientation) => onChange({ orientation })} options={ORIENTATIONS.map((o) => ({ value: o, label: t(`pages.orientation.${o}`), icon: ORIENTATION_ICONS[o] }))} />
        </Labeled>
        <Switch checked={v.show_now} onChange={(show_now) => onChange({ show_now })} label={t("pages.c.show_now")} />
        {v.color_field && <PalettePicker c={c} onChange={onChange} />}
      </Group>
      <Group title={t("pages.c.box")}>
        <BoxFields fields={fields} value={v.box} onChange={(box) => onChange({ box })} />
      </Group>
      <Group title={t("pages.c.detail")}>
        <LayoutField objectId={c.object_id} value={c.layout ?? ""} onChange={(layout) => onChange({ layout })} />
        {!c.layout && <FieldsField label={t("pages.c.detail_fields")} empty={t("pages.c.detail_fields_all")} fields={fields} value={v.detail_columns} onChange={(detail_columns) => onChange({ detail_columns })} />}
      </Group>
    </>
  );
}
