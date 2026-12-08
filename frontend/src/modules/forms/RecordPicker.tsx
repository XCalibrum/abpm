// SPDX-License-Identifier: LicenseRef-ABPM
/** Wybór obiektu i jego rekordu: parametr „Rekord obiektu” procesu oraz „Dodaj rekord” w czacie i przy starcie. */
import { Database, X } from "lucide-react";
import { useEffect, useState } from "react";
import { ChoiceList, InputField, Modal } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

export interface RecordRef {
  object_id: string;
  record_id: string;
  /** „Obiekt: nazwa rekordu” do pokazania człowiekowi */
  label: string;
}

interface Target {
  id: string;
  name: string;
}
interface Detail {
  name: string;
  fields: { key: string; type: string; confidential?: boolean }[];
}

const SHOWN = 30;

/** Pole, które nazywa rekord: pierwsze tekstowe (potem liczba, data, wybór), nigdy poufne. */
function titleKey(detail: Detail): string | undefined {
  const open = detail.fields.filter((f) => !f.confidential);
  return (open.find((f) => f.type === "text") ?? open.find((f) => ["textarea", "number", "date", "choice"].includes(f.type)))?.key;
}

export function ObjectChoice({ value, onChange }: { value: string; onChange: (id: string, name: string) => void }) {
  const t = useT();
  const [objects, setObjects] = useState<Target[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<{ items: Target[] }>("/objects?limit=100").then(
      (r) => setObjects(r.items),
      (e: unknown) => setError(humanMessage(e)),
    );
  }, []);
  if (error) return <p className="text-xs text-danger">{error}</p>;
  if (objects && objects.length === 0) return <p className="text-sm text-muted">{t("record.no_objects")}</p>;
  return <ChoiceList label={t("record.object")} value={value || null} onChange={(id) => onChange(id, objects?.find((o) => o.id === id)?.name ?? "")} choices={(objects ?? []).map((o) => ({ value: o.id, label: o.name }))} />;
}

/** Rekordy obiektu z wyszukiwaniem po polu nazywającym. */
export function RecordChoice({ objectId, value, onChange, label }: { objectId: string; value: string; onChange: (id: string, title: string) => void; label: string }) {
  const t = useT();
  const [detail, setDetail] = useState<Detail | null>(null);
  const [search, setSearch] = useState("");
  const [items, setItems] = useState<{ id: string; title: string }[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setDetail(null);
    setItems(null);
    if (!objectId) return;
    api<Detail>(`/objects/${objectId}?live=true`).then(setDetail, (e: unknown) => setError(humanMessage(e)));
  }, [objectId]);
  useEffect(() => {
    if (!detail) return;
    const key = titleKey(detail);
    const filter = search && key ? `&filters=${encodeURIComponent(JSON.stringify({ op: "and", items: [{ field: key, op: "contains", value: search }] }))}` : "";
    let stop = false;
    api<{ items: { id: string; data: Record<string, unknown> }[] }>(`/objects/${objectId}/records?limit=${SHOWN}${filter}`).then(
      (r) => !stop && setItems(r.items.map((x) => ({ id: x.id, title: String((key && x.data[key]) || x.id) }))),
      (e: unknown) => !stop && setError(humanMessage(e)),
    );
    return () => void (stop = true);
  }, [detail, search, objectId]);
  if (!objectId) return null;
  return (
    <div className="space-y-2">
      <InputField label={`${t("record.search")}: ${label}`} value={search} onChange={setSearch} />
      {error && <p className="text-xs text-danger">{error}</p>}
      {items && items.length === 0 && <p className="text-sm text-muted">{t("record.none")}</p>}
      {items && items.length > 0 && <ChoiceList label={label} value={value || null} onChange={(id) => onChange(id, items.find((x) => x.id === id)?.title ?? id)} choices={items.map((x) => ({ value: x.id, label: x.title }))} />}
    </div>
  );
}

/** Okno „Dodaj rekord”: najpierw obiekt, potem rekord, wybór rekordu zamyka okno. */
export function RecordAttachDialog({ onClose, onPick }: { onClose: () => void; onPick: (ref: RecordRef) => void }) {
  const t = useT();
  const [object, setObject] = useState({ id: "", name: "" });
  return (
    <Modal open onOpenChange={(open) => !open && onClose()} title={t("record.attach")} icon={Database}>
      <div className="space-y-4">
        <ObjectChoice value={object.id} onChange={(id, name) => setObject({ id, name })} />
        <RecordChoice
          objectId={object.id}
          value=""
          label={t("record.record")}
          onChange={(id, title) => {
            onPick({ object_id: object.id, record_id: id, label: `${object.name}: ${title}` });
            onClose();
          }}
        />
      </div>
    </Modal>
  );
}

export function RecordChips({ items, onRemove }: { items: Pick<RecordRef, "label">[]; onRemove?: (index: number) => void }) {
  const t = useT();
  if (items.length === 0) return null;
  return (
    <ul className="flex flex-wrap gap-1.5">
      {items.map((item, i) => (
        <li key={`${item.label}-${i}`} className="flex max-w-full items-center gap-1 rounded-full border border-border bg-raised px-2 py-0.5 text-xs">
          <Database size={11} aria-hidden />
          <span className="truncate">{item.label}</span>
          {onRemove && (
            <button type="button" aria-label={t("record.remove", { name: item.label })} onClick={() => onRemove(i)} className="text-muted hover:text-text">
              <X size={11} aria-hidden />
            </button>
          )}
        </li>
      ))}
    </ul>
  );
}
