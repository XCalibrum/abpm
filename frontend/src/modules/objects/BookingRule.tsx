// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Rezerwacje bez nakładania. Ustawia się je w komponencie kalendarza na stronie, a reguła jest zapisana w obiekcie,
 * więc serwer pilnuje jej przy każdym zapisie.
 */
import { useEffect, useState } from "react";
import { Alert, ChoiceField, ProgressIndicator, Switch, ToggleList, type Choice } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

export interface Booking {
  start_field: string;
  end_field: string;
  resource_field: string;
  free_field: string;
  free_values: string[];
}
interface Field {
  key: string;
  label: string;
  type: string;
  date_format?: string;
  confidential?: boolean;
  options?: { key: string; label: string }[];
}
interface Detail {
  fields: Field[];
  booking?: Booking | null;
}

const EMPTY: Booking = { start_field: "", end_field: "", resource_field: "", free_field: "", free_values: [] };

export function BookingRule({ objectId, start = "", end = "" }: { objectId: string; /** propozycja pól, np. z kalendarza */ start?: string; end?: string }) {
  const t = useT();
  const [fields, setFields] = useState<Field[] | null>(null);
  const [rule, setRule] = useState<Booking>(EMPTY);
  const [on, setOn] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    setFields(null);
    setError(null);
    api<Detail>(`/objects/${objectId}?live=true`).then(
      (o) => {
        setFields(o.fields);
        setRule(o.booking ?? EMPTY);
        setOn(!!o.booking);
      },
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [objectId]);

  if (!fields) return error ? <Alert>{error}</Alert> : <ProgressIndicator active step={t("pages.loading")} />;
  const save = async (next: Booking) => {
    setRule(next);
    setBusy(true);
    setError(null);
    try {
      await api(`/objects/${objectId}/booking`, { method: "PUT", body: next });
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const usable = fields.filter((f) => !f.confidential);
  const dates = usable.filter((f) => f.type === "date" && f.date_format !== "time");
  const toggle = (value: boolean) => {
    setOn(value);
    if (!value) return void save(EMPTY);
    const first = dates.find((f) => f.key === start) ?? dates[0];
    if (first) void save({ ...EMPTY, start_field: first.key, end_field: dates.some((f) => f.key === end) ? end : "" });
  };
  const pick = (label: string, value: string, choices: Field[], apply: (key: string) => Booking, none?: string) => {
    const list: Choice[] = [...(none ? [{ value: "", label: none }] : []), ...choices.map((f) => ({ value: f.key, label: f.label }))];
    return (
      <div className="space-y-1">
        <span className="block text-sm text-muted">{label}</span>
        <ChoiceField modal label={label} value={value} onChange={(v) => void save(apply(v))} choices={list} />
      </div>
    );
  };
  const format = dates.find((f) => f.key === rule.start_field)?.date_format ?? "date";
  const free = usable.find((f) => f.key === rule.free_field);
  return (
    <div className="space-y-3">
      <Switch checked={on} onChange={toggle} label={t("obj.booking.on")} disabled={dates.length === 0 || busy} />
      {dates.length === 0 && <p className="text-sm text-muted">{t("obj.booking.no_date")}</p>}
      {on && (
        <div className="grid gap-3 sm:grid-cols-2">
          {pick(t("obj.booking.start"), rule.start_field, dates, (start_field) => ({ ...rule, start_field, end_field: "" }))}
          {pick(t("obj.booking.end"), rule.end_field, dates.filter((f) => f.key !== rule.start_field && (f.date_format ?? "date") === format), (end_field) => ({ ...rule, end_field }), t("obj.booking.end_none"))}
          {pick(t("obj.booking.resource"), rule.resource_field, usable.filter((f) => ["reference", "choice", "text", "number"].includes(f.type)), (resource_field) => ({ ...rule, resource_field }), t("obj.booking.resource_none"))}
          {pick(t("obj.booking.free_field"), rule.free_field, usable.filter((f) => f.type === "choice"), (free_field) => ({ ...rule, free_field, free_values: [] }), t("obj.booking.free_none"))}
          {free && (
            <div className="space-y-1 sm:col-span-2">
              <span className="block text-sm text-muted">{t("obj.booking.free_values")}</span>
              <ToggleList
                label={t("obj.booking.free_values")}
                items={(free.options ?? []).map((o) => ({ key: o.key, label: o.label, checked: rule.free_values.includes(o.key) }))}
                onToggle={(key, checked) => void save({ ...rule, free_values: checked ? [...rule.free_values, key] : rule.free_values.filter((v) => v !== key) })}
              />
            </div>
          )}
        </div>
      )}
      {error && <Alert>{error}</Alert>}
    </div>
  );
}
