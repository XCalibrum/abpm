// SPDX-License-Identifier: LicenseRef-ABPM
import { Search, X } from "lucide-react";
import { useState } from "react";
import { Button, Modal, ToggleList } from "@/modules/design_system";
import { useT } from "@/shared/i18n";

export interface FieldInfo {
  key: string;
  label: string;
  type: string;
}

/** Wybór wielu pól obiektu: wybrane w kolejności i okno z szukaniem, bo pól bywa dużo. */
export function FieldsField({ label, fields, value, onChange, empty }: { label: string; fields: FieldInfo[]; value: string[]; onChange: (keys: string[]) => void; empty?: string }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const needle = q.trim().toLowerCase();
  const labelOf = (k: string) => fields.find((f) => f.key === k)?.label ?? k;
  const found = needle ? fields.filter((f) => f.label.toLowerCase().includes(needle)) : fields;
  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm text-muted">{label}</span>
        <Button aria-label={`${t("pages.c.pick_fields")}: ${label}`} onClick={() => setOpen(true)} className="h-7 px-2 text-xs">
          <Search size={13} aria-hidden />
          {t("pages.c.pick_fields")}
        </Button>
      </div>
      {value.length === 0 ? (
        <p className="text-sm text-muted">{empty ?? t("pages.c.fields_none")}</p>
      ) : (
        <ul aria-label={label} className="flex flex-wrap gap-1.5">
          {value.map((k) => (
            <li key={k} className="flex items-center gap-1 rounded-full border border-border bg-raised py-0.5 pl-2.5 pr-1 text-xs">
              {labelOf(k)}
              <button type="button" aria-label={t("picker.remove", { name: labelOf(k) })} onClick={() => onChange(value.filter((x) => x !== k))} className="grid h-5 w-5 place-items-center rounded-full text-muted hover:text-text">
                <X size={12} aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      )}
      <Modal
        open={open}
        onOpenChange={setOpen}
        title={label}
        actions={
          <Button variant="primary" onClick={() => setOpen(false)}>
            {t("filter.done")}
          </Button>
        }
      >
        <div className="space-y-3">
          <label className="flex items-center gap-2 rounded-md border border-border px-2 py-1.5">
            <Search size={14} aria-hidden className="text-muted" />
            <input aria-label={t("filter.search_field")} placeholder={t("filter.search_field")} value={q} onChange={(e) => setQ(e.target.value)} className="min-w-0 flex-1 bg-transparent text-sm outline-none" />
          </label>
          {found.length === 0 ? (
            <p className="text-sm text-muted">{t("picker.no_results")}</p>
          ) : (
            <ToggleList label={label} items={found.map((f) => ({ key: f.key, label: f.label, checked: value.includes(f.key) }))} onToggle={(k, on) => onChange(on ? [...value.filter((x) => x !== k), k] : value.filter((x) => x !== k))} />
          )}
        </div>
      </Modal>
    </div>
  );
}
