// SPDX-License-Identifier: LicenseRef-ABPM
/** Pole „Odwołanie” formularza strony: rekord wybiera się w oknie z szukaniem i stronami (rekordów bywa dużo). */
import { Search, X } from "lucide-react";
import { useCallback, useMemo, useState } from "react";
import { Button, ChoiceList, PickerDialog, type PickerSource } from "@/modules/design_system";
import { useT } from "@/shared/i18n";

interface Row {
  id: string;
  name: string;
}

export function RefField({ path, label, required, value, known, onChange, error, help }: { path: string; label: string; required: boolean; value: string; /** nazwa już wybranego rekordu (z odczytu formularza) */ known?: string; onChange: (id: string) => void; error?: string; help?: string }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [names, setNames] = useState<Record<string, string>>({});
  const source = useMemo<PickerSource<Row>>(() => ({ path, toItem: (r) => ({ id: r.id, label: r.name }) }), [path]);
  const remember = useCallback((rows: Row[]) => setNames((all) => (rows.every((r) => all[r.id] === r.name) ? all : { ...all, ...Object.fromEntries(rows.map((r) => [r.id, r.name])) })), []);
  return (
    <div className="space-y-1">
      <span className="block text-sm text-muted">
        {label}
        {required && <span aria-hidden> *</span>}
      </span>
      <div className="flex items-center gap-1">
        <Button aria-label={`${t("choice.choose")}: ${label}`} onClick={() => setOpen(true)} className="h-auto max-w-full justify-start text-left">
          <Search size={14} aria-hidden className="shrink-0" />
          <span className="min-w-0 whitespace-normal break-words">{value ? (names[value] ?? known ?? "…") : t("pages.form.pick")}</span>
        </Button>
        {value && (
          <Button variant="ghost" aria-label={`${t("pages.c.agent_clear")}: ${label}`} onClick={() => onChange("")}>
            <X size={14} aria-hidden />
          </Button>
        )}
      </div>
      {help && <p className="text-xs text-muted">{help}</p>}
      {error && <p className="text-xs text-danger">{error}</p>}
      <PickerDialog
        open={open}
        onOpenChange={setOpen}
        title={label}
        source={source}
        remember={remember}
        render={(rows) => (
          <ChoiceList
            label={label}
            value={value}
            choices={rows.map((r) => ({ value: r.id, label: r.name }))}
            onChange={(id) => {
              const row = rows.find((r) => r.id === id);
              if (row) remember([row]);
              onChange(id);
              setOpen(false);
            }}
          />
        )}
      />
    </div>
  );
}
