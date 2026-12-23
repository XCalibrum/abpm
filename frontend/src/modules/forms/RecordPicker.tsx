// SPDX-License-Identifier: LicenseRef-ABPM
/** Wybór obiektu i jego rekordu: parametr „Rekord obiektu” procesu oraz „Dodaj rekord” w czacie i przy starcie. */
import { Database, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Button, ChoiceField, ChoiceList, InputField, Modal } from "@/modules/design_system";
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

const PAGE = 20;

/** Pole, które nazywa rekord: pierwsze tekstowe (potem liczba, data, wybór), nigdy poufne. */
function titleKey(detail: Detail): string | undefined {
  const open = detail.fields.filter((f) => !f.confidential);
  return (open.find((f) => f.type === "text") ?? open.find((f) => ["textarea", "number", "date", "choice"].includes(f.type)))?.key;
}

function titleOf(detail: Detail, record: { id: string; data: Record<string, unknown> }): string {
  const key = titleKey(detail);
  return String((key && record.data[key]) || record.id);
}

function searchFilter(detail: Detail, search: string): string {
  const key = titleKey(detail);
  return search && key ? `&filters=${encodeURIComponent(JSON.stringify({ op: "and", items: [{ field: key, op: "contains", value: search }] }))}` : "";
}

/** Wybór obiektu zawsze w oknie z szukaniem (lista obiektów rośnie). */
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
  return <ChoiceField modal label={t("record.object")} buttonLabel={t("record.pick_object")} value={value || null} onChange={(id) => onChange(id, objects?.find((o) => o.id === id)?.name ?? "")} choices={(objects ?? []).map((o) => ({ value: o.id, label: o.name }))} />;
}

/** Rekordy obiektu z szukaniem po polu nazywającym i stronami (treść okna wyboru). */
function RecordList({ objectId, value, onChange, label }: { objectId: string; value: string; onChange: (id: string, title: string) => void; label: string }) {
  const t = useT();
  const [detail, setDetail] = useState<Detail | null>(null);
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [found, setFound] = useState<{ items: { id: string; title: string }[]; total: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setDetail(null);
    setFound(null);
    setOffset(0);
    api<Detail>(`/objects/${objectId}?live=true`).then(setDetail, (e: unknown) => setError(humanMessage(e)));
  }, [objectId]);
  useEffect(() => {
    if (!detail) return;
    let stop = false;
    api<{ items: { id: string; data: Record<string, unknown> }[]; total?: number }>(`/objects/${objectId}/records?limit=${PAGE}${offset ? `&offset=${offset}` : ""}${searchFilter(detail, search)}`).then(
      (r) => !stop && setFound({ items: r.items.map((x) => ({ id: x.id, title: titleOf(detail, x) })), total: r.total ?? r.items.length }),
      (e: unknown) => !stop && setError(humanMessage(e)),
    );
    return () => void (stop = true);
  }, [detail, search, offset, objectId]);
  return (
    <div className="space-y-2">
      <InputField
        label={t("record.search")}
        value={search}
        onChange={(q) => {
          setSearch(q);
          setOffset(0);
        }}
      />
      {error && <p className="text-xs text-danger">{error}</p>}
      {found && found.items.length === 0 && <p className="text-sm text-muted">{t("record.none")}</p>}
      {found && found.items.length > 0 && <ChoiceList label={label} value={value || null} onChange={(id) => onChange(id, found.items.find((x) => x.id === id)?.title ?? id)} choices={found.items.map((x) => ({ value: x.id, label: x.title }))} />}
      {found && found.total > PAGE && (
        <div className="flex items-center justify-between gap-2 text-xs text-muted">
          <Button variant="ghost" disabled={offset === 0} onClick={() => setOffset(offset - PAGE)}>
            {t("picker.prev", { count: PAGE })}
          </Button>
          <span>{t("picker.range", { from: offset + 1, to: offset + found.items.length, total: found.total })}</span>
          <Button variant="ghost" disabled={offset + PAGE >= found.total} onClick={() => setOffset(offset + PAGE)}>
            {t("picker.next", { count: PAGE })}
          </Button>
        </div>
      )}
    </div>
  );
}

/** Wybór rekordu obiektu: przycisk z nazwą wybranego i okno z szukaniem oraz stronami. */
export function RecordChoice({ objectId, value, onChange, label }: { objectId: string; value: string; onChange: (id: string, title: string) => void; label: string }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [title, setTitle] = useState({ id: "", text: "" });
  // rekord wybrany z góry (play przy rekordzie, stała wartość): nazwa z serwera
  useEffect(() => {
    if (!objectId || !value || title.id === value) return;
    let stop = false;
    Promise.all([api<Detail>(`/objects/${objectId}?live=true`), api<{ id: string; data: Record<string, unknown> }>(`/objects/${objectId}/records/${value}`)]).then(
      ([detail, record]) => !stop && setTitle({ id: value, text: titleOf(detail, record) }),
      () => !stop && setTitle({ id: value, text: value }),
    );
    return () => void (stop = true);
  }, [objectId, value, title.id]);
  if (!objectId) return null;
  return (
    <div>
      <Button aria-label={`${t("record.pick")}: ${label}`} onClick={() => setOpen(true)} className="h-auto max-w-full justify-start text-left">
        <Database size={14} aria-hidden className="shrink-0" />
        <span className="min-w-0 whitespace-normal break-words">{value ? (title.id === value ? title.text : value) : t("record.pick")}</span>
      </Button>
      {open && (
        <Modal open onOpenChange={setOpen} title={label} icon={Database}>
          <RecordList
            objectId={objectId}
            value={value}
            label={label}
            onChange={(id, text) => {
              setTitle({ id, text });
              onChange(id, text);
              setOpen(false);
            }}
          />
        </Modal>
      )}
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
        {object.id && (
          <RecordList
            objectId={object.id}
            value=""
            label={t("record.record")}
            onChange={(id, title) => {
              onPick({ object_id: object.id, record_id: id, label: `${object.name}: ${title}` });
              onClose();
            }}
          />
        )}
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
