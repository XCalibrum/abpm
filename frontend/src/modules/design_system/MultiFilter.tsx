// SPDX-License-Identifier: LicenseRef-ABPM
import { Search, X } from "lucide-react";
import { useCallback, useRef, useState } from "react";
import { splitValues, toggleValue } from "@/shared/filterValues";
import { useT } from "@/shared/i18n";
import { Button } from "./Button";
import { chip, CHIPS } from "./chips";
import type { Choice } from "./ChoiceList";
import { Modal } from "./Modal";
import { PickerDialog, toggleRows, usePage, type PickerSource } from "./PickerField";
import { ToggleList } from "./ToggleList";

/** wierszy listy rysowanych naraz w oknie; resztę dostawia „Pokaż więcej” */
const PAGE = 50;

/**
 * Filtr z kilkoma opcjami widocznymi naraz: można włączyć dowolne z nich, „Wszystkie” czyści wybór.
 * `value` to wybrane wartości jako jeden napis (`splitValues`).
 */
export function MultiSegmented({ label, value, onChange, options, allLabel }: { label: string; value: string; onChange: (v: string) => void; options: { value: string; label: string }[]; allLabel: string }) {
  const chosen = splitValues(value);
  return (
    <div role="group" aria-label={label} className={CHIPS}>
      <button type="button" aria-pressed={chosen.length === 0} onClick={() => onChange("")} className={chip(chosen.length === 0)}>
        {allLabel}
      </button>
      {options.map((o) => (
        <button key={o.value} type="button" aria-pressed={chosen.includes(o.value)} onClick={() => onChange(toggleValue(value, o.value))} className={chip(chosen.includes(o.value))}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** Wybór kilku wartości z listy, która może urosnąć: przycisk z wybranymi i okno z szukaniem. */
export function MultiChoiceField({ label, choices, value, onChange, allLabel }: { label: string; choices: Choice[]; value: string; onChange: (v: string) => void; allLabel: string }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [shown, setShown] = useState(PAGE);
  const needle = q.trim().toLowerCase();
  const found = needle ? choices.filter((c) => c.label.toLowerCase().includes(needle)) : choices;
  const page = found.slice(0, shown);
  const chosen = splitValues(value);
  const names = chosen.map((v) => choices.find((c) => c.value === v)?.label ?? v);
  return (
    <span className="flex flex-wrap items-center gap-1">
      <Button aria-label={`${t("choice.choose")}: ${label}`} onClick={() => setOpen(true)} className="h-auto max-w-full justify-start text-left">
        <Search size={14} aria-hidden className="shrink-0" />
        <span className="min-w-0 whitespace-normal break-words">{names.length ? names.join(", ") : allLabel}</span>
      </Button>
      {chosen.length > 0 && <ClearFilter label={label} onClear={() => onChange("")} />}
      <Modal open={open} onOpenChange={setOpen} title={label}>
        <div className="space-y-3">
          <label className="flex items-center gap-2 rounded-md border border-border px-2 py-1.5">
            <Search size={14} aria-hidden className="text-muted" />
            <input
              aria-label={t("picker.search")}
              placeholder={t("picker.search")}
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                setShown(PAGE);
              }}
              className="min-w-0 flex-1 bg-transparent text-sm outline-none"
            />
          </label>
          {page.length === 0 ? (
            <p className="text-sm text-muted">{t("picker.no_results")}</p>
          ) : (
            <ToggleList label={label} items={page.map((c) => ({ key: c.value, label: c.label, checked: chosen.includes(c.value) }))} onToggle={(one, on) => onChange(toggleValue(value, one, on))} />
          )}
          {found.length > page.length && (
            <div className="flex items-center justify-between gap-2 text-xs text-muted">
              <span>{t("choice.shown", { shown: page.length, total: found.length })}</span>
              <Button variant="ghost" onClick={() => setShown(shown + PAGE)}>{t("choice.more")}</Button>
            </div>
          )}
        </div>
      </Modal>
    </span>
  );
}

function ClearFilter({ label, onClear }: { label: string; onClear: () => void }) {
  const t = useT();
  return (
    <Button variant="ghost" className="h-7 w-7 p-0" aria-label={t("list.filter.clear", { name: label })} title={t("list.filter.clear", { name: label })} onClick={onClear}>
      <X size={14} aria-hidden />
    </Button>
  );
}

/** Wybór kilku elementów z biblioteki, która może urosnąć (okno z szukaniem i stronami). */
export function EntitiesFilter<T>({ label, source, value, onChange, allLabel }: { label: string; source: PickerSource<T>; value: string; onChange: (ids: string) => void; /** napis, gdy nic nie wybrano (domyślnie „Wszystkie”) */ allLabel?: string }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const names = useRef(new Map<string, string>());
  const [, bump] = useState(0);
  const remember = useCallback(
    (rows: T[]) => {
      for (const r of rows) {
        const i = source.toItem(r);
        names.current.set(i.id, i.label);
      }
      bump((n) => n + 1);
    },
    [source],
  );
  const chosen = splitValues(value);
  // nazwy wybranych (np. po zastosowaniu zapisanego widoku) przychodzą osobnym zapytaniem po id
  const missing = chosen.filter((id) => !names.current.has(id)).join(",");
  usePage(source, { ids: missing, limit: 200 }, !missing, remember);
  const render = toggleRows(source, new Set(chosen), {}, (id, on) => onChange(toggleValue(value, id, on)));
  return (
    <span className="flex flex-wrap items-center gap-1">
      <Button aria-label={`${t("choice.choose")}: ${label}`} onClick={() => setOpen(true)} className="h-auto max-w-full justify-start text-left">
        <Search size={14} aria-hidden className="shrink-0" />
        <span className="min-w-0 whitespace-normal break-words">{chosen.length ? chosen.map((id) => names.current.get(id) ?? "…").join(", ") : (allLabel ?? t("list.filter.all"))}</span>
      </Button>
      {chosen.length > 0 && <ClearFilter label={label} onClear={() => onChange("")} />}
      <PickerDialog open={open} onOpenChange={setOpen} title={label} source={source} render={render} remember={remember} />
    </span>
  );
}
