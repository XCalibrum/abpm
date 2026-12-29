// SPDX-License-Identifier: LicenseRef-ABPM
/** Ustawienia galerii, kalendarza, kanbana i wartości przekazywanych do formularza. Wszystko bez kodu. */
import { Plus, Trash2 } from "lucide-react";
import { Button, Card, ChoiceField, InputField, Segmented, Switch, type Choice } from "@/modules/design_system";
import { BookingRule } from "@/modules/objects/BookingRule";
import { useT } from "@/shared/i18n";
import { Group, Labeled } from "./ChartSettings";
import { FieldsField, type FieldInfo } from "./FieldsField";
import { APP_DEFAULTS, CALENDAR_VIEWS, END_PARAM, GALLERY_VIEWS, GUEST_EMAIL_PARAM, GUEST_PARAM, RECORD_PARAM, SLOT_MINUTES, START_PARAM, type CalendarViewKind, type Component, type GalleryView, type Prefill } from "./pagesApi";

type Patch = (patch: Partial<Component>) => void;

function FieldPick({ label, value, fields, types, none, onChange }: { label: string; value: string; fields: FieldInfo[]; types?: string[]; none?: string; onChange: (key: string) => void }) {
  const choices: Choice[] = [...(none ? [{ value: "", label: none }] : []), ...fields.filter((f) => !types || types.includes(f.type)).map((f) => ({ value: f.key, label: f.label }))];
  return (
    <Labeled label={label}>
      <ChoiceField modal label={label} value={value || (none ? "" : null)} onChange={onChange} choices={choices} />
    </Labeled>
  );
}

function NumberSetting({ label, value, min, max, onChange }: { label: string; value: number; min: number; max: number; onChange: (v: number) => void }) {
  return <InputField className="w-36" type="number" min={min} max={max} label={label} value={String(value)} onChange={(v) => onChange(Math.min(max, Math.max(min, Math.round(Number(v)) || min)))} />;
}

export function GallerySettings({ c, fields, onChange }: { c: Component; fields: FieldInfo[]; onChange: Patch }) {
  const t = useT();
  const v = { ...APP_DEFAULTS, ...c };
  return (
    <>
      <Group title={t("pages.c.look")}>
        <Segmented<GalleryView> label={t("pages.gallery.view")} value={v.gallery_view} onChange={(gallery_view) => onChange({ gallery_view, ...(gallery_view === "rows" ? {} : { group_by: "" }) })} options={GALLERY_VIEWS.map((m) => ({ value: m, label: t(`pages.gallery.view.${m}`) }))} />
        {v.gallery_view === "rows" && <FieldPick label={t("pages.gallery.category")} value={c.group_by} fields={fields} types={["choice", "reference"]} onChange={(group_by) => onChange({ group_by })} />}
        {v.gallery_view === "slides" && <NumberSetting label={t("pages.gallery.autoplay")} value={v.autoplay} min={0} max={60} onChange={(autoplay) => onChange({ autoplay })} />}
      </Group>
      <Group title={t("pages.c.data")}>
        <FieldPick label={t("pages.gallery.media")} value={v.media_field} fields={fields} types={["file"]} none={t("pages.gallery.media_none")} onChange={(media_field) => onChange({ media_field })} />
        {!fields.some((f) => f.type === "file") && <p className="text-xs text-muted">{t("pages.gallery.media_hint")}</p>}
        <FieldPick label={t("pages.c.title_field")} value={v.title_field} fields={fields} none={t("pages.c.title_field_auto")} onChange={(title_field) => onChange({ title_field })} />
        <FieldsField label={t("pages.c.card_fields")} empty={t("pages.c.card_fields_none")} fields={fields} value={c.columns} onChange={(columns) => onChange({ columns })} />
        <FieldPick label={t("pages.c.sort")} value={c.sort} fields={fields} none={t("pages.c.sort_none")} onChange={(sort) => onChange({ sort })} />
        <div className="flex flex-wrap items-end gap-4">
          {c.sort && <Switch checked={c.desc} onChange={(desc) => onChange({ desc })} label={t("pages.c.desc")} />}
          <NumberSetting label={t("pages.gallery.limit")} value={c.limit} min={1} max={60} onChange={(limit) => onChange({ limit })} />
        </div>
      </Group>
    </>
  );
}

export function KanbanSettings({ c, fields, onChange }: { c: Component; fields: FieldInfo[]; onChange: Patch }) {
  const t = useT();
  const v = { ...APP_DEFAULTS, ...c };
  return (
    <Group title={t("pages.c.data")}>
      <FieldPick label={t("pages.kanban.status")} value={c.group_by} fields={fields} types={["choice"]} onChange={(group_by) => onChange({ group_by })} />
      {!fields.some((f) => f.type === "choice") && <p className="text-xs text-muted">{t("pages.kanban.status_hint")}</p>}
      <FieldPick label={t("pages.c.title_field")} value={v.title_field} fields={fields} none={t("pages.c.title_field_auto")} onChange={(title_field) => onChange({ title_field })} />
      <FieldsField label={t("pages.c.card_fields")} empty={t("pages.c.card_fields_none")} fields={fields} value={c.columns} onChange={(columns) => onChange({ columns })} />
      <div className="flex flex-wrap items-end gap-4">
        <Switch checked={v.movable} onChange={(movable) => onChange({ movable })} label={t("pages.kanban.movable")} />
        <NumberSetting label={t("pages.kanban.limit")} value={c.limit} min={1} max={60} onChange={(limit) => onChange({ limit })} />
      </div>
    </Group>
  );
}

export function CalendarSettings({ c, fields, onChange }: { c: Component; fields: FieldInfo[]; onChange: Patch }) {
  const t = useT();
  const v = { ...APP_DEFAULTS, ...c };
  return (
    <>
      <Group title={t("pages.c.data")}>
        <FieldPick label={t("pages.calendar.start")} value={c.start_field} fields={fields} types={["date"]} onChange={(start_field) => onChange({ start_field })} />
        <FieldPick label={t("pages.calendar.end")} value={c.end_field} fields={fields.filter((f) => f.key !== c.start_field)} types={["date"]} none={t("pages.calendar.end_none")} onChange={(end_field) => onChange({ end_field })} />
        {!fields.some((f) => f.type === "date") && <p className="text-xs text-muted">{t("pages.calendar.date_hint")}</p>}
        <FieldsField label={t("pages.calendar.shown")} empty={t("pages.calendar.shown_none")} fields={fields} value={c.box.map((b) => b.key)} onChange={(keys) => onChange({ box: keys.map((key) => ({ key, label: "", show_label: true })) })} />
      </Group>
      <Group title={t("pages.c.look")}>
        <Segmented<CalendarViewKind> label={t("pages.calendar.view")} value={v.calendar_view} onChange={(calendar_view) => onChange({ calendar_view })} options={CALENDAR_VIEWS.map((m) => ({ value: m, label: t(`pages.calendar.${m}`) }))} />
        <Segmented<"workdays" | "all"> label={t("pages.calendar.weekdays")} value={v.weekdays} onChange={(weekdays) => onChange({ weekdays })} options={(["workdays", "all"] as const).map((m) => ({ value: m, label: t(`pages.calendar.weekdays.${m}`) }))} />
        <div className="flex flex-wrap items-end gap-4">
          <NumberSetting label={t("pages.calendar.from")} value={v.day_from} min={0} max={23} onChange={(day_from) => onChange({ day_from })} />
          <NumberSetting label={t("pages.calendar.to")} value={v.day_to} min={1} max={24} onChange={(day_to) => onChange({ day_to })} />
        </div>
        <Labeled label={t("pages.calendar.slot")}>
          <ChoiceField modal label={t("pages.calendar.slot")} value={String(v.slot_minutes)} onChange={(m) => onChange({ slot_minutes: Number(m) })} choices={SLOT_MINUTES.map((m) => ({ value: String(m), label: t("pages.calendar.minutes", { n: m }) }))} />
        </Labeled>
        <Switch checked={v.bookable} onChange={(bookable) => onChange({ bookable })} label={t("pages.calendar.bookable")} />
      </Group>
      {c.object_id && (
        <Card title={t("obj.booking")} info={t("obj.booking.info")} collapseKey="page.calendar.booking">
          <BookingRule key={c.object_id} objectId={c.object_id} start={c.start_field} end={c.end_field} />
        </Card>
      )}
    </>
  );
}

/** Pola nowego rekordu wypełniane ze strony: z linku, z kalendarza albo z filtra strony. */
export function PrefillSettings({ c, fields, params, onChange }: { c: Component; fields: FieldInfo[]; params: string[]; onChange: Patch }) {
  const t = useT();
  const rows = c.prefill ?? [];
  const sources: Choice[] = [
    { value: RECORD_PARAM, label: t("pages.c.record_link") },
    { value: START_PARAM, label: t("pages.prefill.start") },
    { value: END_PARAM, label: t("pages.prefill.end") },
    { value: GUEST_PARAM, label: t("pages.c.use_guest") },
    { value: GUEST_EMAIL_PARAM, label: t("pages.c.use_guest_email") },
    ...params.map((p) => ({ value: p, label: t("pages.c.form_record_param", { name: p }) })),
  ];
  const set = (i: number, change: Partial<Prefill>) => onChange({ prefill: rows.map((r, n) => (n === i ? { ...r, ...change } : r)) });
  const free = fields.filter((f) => f.type !== "file" && !rows.some((r) => r.field === f.key));
  return (
    <Group title={t("pages.prefill.title")}>
      <p className="text-xs text-muted">{t("pages.prefill.hint")}</p>
      {rows.map((row, i) => {
        const label = fields.find((f) => f.key === row.field)?.label ?? row.field;
        return (
          <div key={row.field} className="flex flex-wrap items-end gap-2">
            <span className="min-w-0 flex-1 break-words text-sm font-semibold">{label}</span>
            <ChoiceField modal label={`${t("pages.prefill.from")}: ${label}`} value={row.param} onChange={(param) => set(i, { param })} choices={sources} />
            <Button variant="ghost" aria-label={t("picker.remove", { name: label })} onClick={() => onChange({ prefill: rows.filter((_, n) => n !== i) })}>
              <Trash2 size={14} aria-hidden />
            </Button>
          </div>
        );
      })}
      {free.length > 0 && (
        <div className="flex items-center gap-2 text-sm">
          <Plus size={14} aria-hidden className="text-accent" />
          <ChoiceField modal label={t("pages.prefill.add")} value={null} onChange={(field) => onChange({ prefill: [...rows, { field, param: RECORD_PARAM }] })} choices={free.map((f) => ({ value: f.key, label: f.label }))} />
        </div>
      )}
    </Group>
  );
}
