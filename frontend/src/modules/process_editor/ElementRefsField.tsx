// SPDX-License-Identifier: LicenseRef-ABPM
import { Plus, X } from "lucide-react";
import { useMemo, useState } from "react";
import { Button, Card, Modal, PickerBody, Segmented, toggleRows, useReadOnly, type PickerSource } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import type { ElementRef, ElementRefKind } from "./processApi";

const KINDS: ElementRefKind[] = ["object", "page", "form", "process"];
const MAX_REFS = 10;

interface Row {
  id: string;
  name: string;
}

/** Elementy XBPM wskazane w zadaniu agenta: lista z usuwaniem, dodawanie w oknie z szukaniem i stronami. */
export function ElementRefsField({ value, onChange }: { value: ElementRef[]; onChange: (next: ElementRef[]) => void }) {
  const t = useT();
  const readOnly = useReadOnly();
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState<ElementRefKind>("object");
  const [names] = useState(() => new Map<string, string>());
  const source = useMemo<PickerSource<Row>>(() => ({ path: `/process-elements?kind=${kind}`, toItem: (r) => ({ id: r.id, label: r.name }) }), [kind]);
  const picked = new Set(value.map((r) => r.id));
  const toggle = (id: string, on: boolean) => {
    const rest = value.filter((r) => r.id !== id);
    if (!on) onChange(rest);
    else if (rest.length < MAX_REFS) onChange([...rest, { kind, id, name: names.get(id) ?? id }]);
  };
  const title = t("process.refs.title");
  return (
    <Card title={title} collapseKey="process-step.refs" summary={value.map((r) => r.name).join(", ") || t("process.refs.empty")} info={t("process.refs.info")}>
      <div className="space-y-2">
        {value.length === 0 && <p className="text-sm text-muted">{t("process.refs.empty")}</p>}
        {value.length > 0 && (
          <ul aria-label={title} className="divide-y divide-border">
            {value.map((r) => (
              <li key={r.id} className="flex items-center gap-2 py-1.5 text-sm">
                <span className="shrink-0 rounded border border-border px-1.5 text-xs text-muted">{t(`process.refs.kind.${r.kind}`)}</span>
                <span className="min-w-0 flex-1 break-words">{r.name}</span>
                {!readOnly && (
                  <button type="button" aria-label={t("picker.remove", { name: r.name })} onClick={() => toggle(r.id, false)} className="grid h-6 w-6 place-items-center rounded-md text-muted hover:bg-raised hover:text-text">
                    <X size={14} aria-hidden />
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
        {!readOnly && value.length < MAX_REFS && (
          <Button onClick={() => setOpen(true)}>
            <Plus size={14} aria-hidden />
            {t("process.refs.add")}
          </Button>
        )}
      </div>
      <Modal open={open} onOpenChange={setOpen} title={t("process.refs.add")}>
        <div className="space-y-3">
          <Segmented label={t("process.refs.kind_label")} value={kind} onChange={setKind} options={KINDS.map((k) => ({ value: k, label: t(`process.refs.kind.${k}`) }))} />
          <PickerBody key={kind} source={source} remember={(rows) => rows.forEach((r) => names.set(r.id, r.name))} render={toggleRows(source, picked, {}, toggle)} />
        </div>
      </Modal>
    </Card>
  );
}
