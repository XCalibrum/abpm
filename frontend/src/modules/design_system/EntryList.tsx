// SPDX-License-Identifier: LicenseRef-ABPM
import { GripVertical, ListPlus, Pencil, Plus, X } from "lucide-react";
import { useState, type KeyboardEvent, type ReactNode } from "react";
import { useT } from "@/shared/i18n";
import { Button } from "./Button";
import { InputField } from "./InputField";
import { Modal } from "./Modal";

const ICON_BUTTON = "grid h-7 w-7 shrink-0 place-items-center rounded-md text-muted hover:bg-raised hover:text-text";

function moved<T>(items: T[], from: number, to: number): T[] {
  if (from === to || to < 0 || to >= items.length) return items;
  const next = [...items];
  next.splice(to, 0, ...next.splice(from, 1));
  return next;
}

/** Enter w polu okna zatwierdza (okno nie ma własnego `<form>`, żeby nie wysłać formularza pod nim). */
export const onEnter = (action: () => void) => (e: KeyboardEvent) => {
  if (e.key !== "Enter" || (e.target as HTMLElement).tagName !== "INPUT") return;
  e.preventDefault();
  action();
};

/**
 * Lista pozycji z dodawaniem, zmianą, usuwaniem i kolejnością (przeciąganie albo strzałki na uchwycie).
 * Samo okno pozycji daje wywołujący: `onAdd` i `onEdit` je otwierają. Z `onInsert` każda pozycja ma przycisk, który dodaje
 * następną zaraz pod nią.
 */
export function EntryList<T>({ label, showLabel, items, nameOf, render, onChange, onAdd, onEdit, onInsert, addLabel, max }: { label: string; showLabel?: boolean; items: T[]; nameOf: (item: T) => string; render: (item: T) => ReactNode; onChange: (next: T[]) => void; onAdd: () => void; onEdit: (index: number) => void; /** nowa pozycja pod tą o podanym numerze */ onInsert?: (after: number) => void; addLabel: string; max?: number }) {
  const t = useT();
  const [dragged, setDragged] = useState<number | null>(null);
  return (
    <div className="flex flex-col items-start gap-1.5">
      {showLabel && <p className="text-sm text-muted">{label}</p>}
      {items.length > 0 && (
        <ul aria-label={label} className="w-full divide-y divide-border rounded-md border border-border">
          {items.map((item, index) => (
            <li
              key={index}
              onDragOver={(e) => dragged !== null && e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                if (dragged !== null) onChange(moved(items, dragged, index));
                setDragged(null);
              }}
              className="flex items-center gap-1 px-1.5 py-1 text-sm"
            >
              <button
                type="button"
                draggable
                onDragStart={(e) => {
                  e.dataTransfer.effectAllowed = "move";
                  e.dataTransfer.setData("text/plain", String(index));
                  setDragged(index);
                }}
                onDragEnd={() => setDragged(null)}
                onKeyDown={(e) => {
                  if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
                  e.preventDefault();
                  onChange(moved(items, index, index + (e.key === "ArrowUp" ? -1 : 1)));
                }}
                aria-label={t("list.move", { name: nameOf(item) })}
                title={t("list.move", { name: nameOf(item) })}
                className="shrink-0 cursor-grab rounded p-1 text-muted hover:bg-raised active:cursor-grabbing"
              >
                <GripVertical size={14} aria-hidden />
              </button>
              <button type="button" onClick={() => onEdit(index)} className="min-w-0 flex-1 break-words rounded-md px-1 py-0.5 text-left hover:bg-raised">
                {render(item)}
              </button>
              {onInsert && (max === undefined || items.length < max) && (
                <button type="button" aria-label={t("list.insert", { name: nameOf(item) })} title={t("list.insert", { name: nameOf(item) })} onClick={() => onInsert(index)} className={ICON_BUTTON}>
                  <ListPlus size={14} aria-hidden />
                </button>
              )}
              <button type="button" aria-label={t("list.edit", { name: nameOf(item) })} title={t("list.edit", { name: nameOf(item) })} onClick={() => onEdit(index)} className={ICON_BUTTON}>
                <Pencil size={14} aria-hidden />
              </button>
              <button type="button" aria-label={t("list.remove", { name: nameOf(item) })} title={t("list.remove", { name: nameOf(item) })} onClick={() => onChange(items.filter((_, i) => i !== index))} className={`${ICON_BUTTON} hover:text-danger`}>
                <X size={14} aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      )}
      <Button disabled={max !== undefined && items.length >= max} onClick={onAdd}>
        <Plus size={14} aria-hidden />
        {addLabel}
      </Button>
    </div>
  );
}

/** Przyciski na dole okna pozycji. Przy dodawaniu okno może zostać otwarte, wtedy zamyka je „Gotowe”. */
export function EntryActions({ adding, stays, disabled, onSave, onClose }: { adding: boolean; stays?: boolean; disabled?: boolean; onSave: () => void; onClose: () => void }) {
  const t = useT();
  return (
    <div className="flex flex-wrap gap-2">
      <Button variant="primary" disabled={disabled} onClick={onSave}>
        {adding ? t("list.add") : t("common.save")}
      </Button>
      <Button onClick={onClose}>{adding && stays ? t("list.done") : t("common.cancel")}</Button>
    </div>
  );
}

function TextEntry({ title, valueLabel, initial, adding, placeholder, chips, onSave, onClose }: { title: string; valueLabel: string; initial: string; adding: boolean; placeholder?: string; chips?: { label: string; items: string[] }; onSave: (value: string) => void; onClose: () => void }) {
  const [text, setText] = useState(initial);
  const value = text.trim();
  const save = () => {
    if (!value) return;
    onSave(value);
    if (adding) setText("");
    else onClose();
  };
  return (
    <Modal open onOpenChange={(open) => !open && onClose()} title={title}>
      <div className="flex flex-col gap-3" role="presentation" onKeyDown={onEnter(save)}>
        <InputField label={valueLabel} value={text} onChange={setText} placeholder={placeholder} />
        {chips && chips.items.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-sm text-muted">{chips.label}</span>
            {chips.items.map((chip) => (
              <button key={chip} type="button" onClick={() => setText((v) => v + chip)} className="rounded-full border border-border bg-raised px-2 py-0.5 font-mono text-xs hover:border-accent/60">
                {chip}
              </button>
            ))}
          </div>
        )}
        <EntryActions adding={adding} stays disabled={!value} onSave={save} onClose={onClose} />
      </div>
    </Modal>
  );
}

/** Lista krótkich tekstów (np. argumenty programu): każdy dodaje się i zmienia w oknie, powtórzenia są dozwolone. */
export function StringListField({ label, showLabel, items, onChange, addLabel, valueLabel, placeholder, chips, max }: { label: string; showLabel?: boolean; items: string[]; onChange: (next: string[]) => void; addLabel: string; valueLabel: string; placeholder?: string; /** fragmenty do wstawienia jednym kliknięciem */ chips?: { label: string; items: string[] }; max?: number }) {
  const [editing, setEditing] = useState<number | "new" | null>(null);
  return (
    <>
      <EntryList label={label} showLabel={showLabel} items={items} max={max} addLabel={addLabel} nameOf={(x) => x} render={(x) => <span className="font-mono text-xs">{x}</span>} onChange={onChange} onAdd={() => setEditing("new")} onEdit={setEditing} />
      {editing !== null && (
        <TextEntry
          title={editing === "new" ? addLabel : label}
          valueLabel={valueLabel}
          placeholder={placeholder}
          chips={chips}
          initial={editing === "new" ? "" : (items[editing] ?? "")}
          adding={editing === "new"}
          onClose={() => setEditing(null)}
          // dodawanie po kolei: każde wywołanie dostaje już listę z poprzednią pozycją
          onSave={(value) => onChange(editing === "new" ? [...items, value] : items.map((x, i) => (i === editing ? value : x)))}
        />
      )}
    </>
  );
}

/** `value` pominięte = wartość zapisana na serwerze, której UI nie zna i nie zmienia. */
export interface KeyValue {
  key: string;
  value?: string;
}

function PairEntry({ title, items, index, secret, keyPattern, onSave, onClose }: { title: string; items: KeyValue[]; index: number | "new"; secret?: boolean; keyPattern: RegExp; onSave: (pair: KeyValue) => void; onClose: () => void }) {
  const t = useT();
  const adding = index === "new";
  const current = adding ? undefined : items[index];
  const stored = !!current && current.value === undefined;
  const [key, setKey] = useState(current?.key ?? "");
  const [value, setValue] = useState(current?.value ?? "");
  const name = key.trim();
  const taken = items.some((x, i) => i !== index && x.key === name);
  const issue = name && !keyPattern.test(name) ? t("list.key_invalid") : taken ? t("list.key_taken") : undefined;
  // zapisanej wartości nie da się przenieść pod inną nazwę, bo UI jej nie zna
  const keeps = stored && value === "" && name === current.key;
  const blocked = !name || !!issue || (stored && value === "" && !keeps);
  const save = () => {
    if (blocked) return;
    onSave(keeps ? { key: name } : { key: name, value });
    if (adding) {
      setKey("");
      setValue("");
    } else onClose();
  };
  return (
    <Modal open onOpenChange={(open) => !open && onClose()} title={title}>
      <div className="flex flex-col gap-3" role="presentation" onKeyDown={onEnter(save)}>
        <InputField label={t("list.key")} value={key} onChange={setKey} error={issue} />
        <InputField label={t("list.value")} type={secret ? "password" : "text"} value={value} onChange={setValue} info={stored ? t("list.value_keep") : undefined} />
        <EntryActions adding={adding} stays disabled={blocked} onSave={save} onClose={onClose} />
      </div>
    </Modal>
  );
}

/** Pary nazwa i wartość (np. zmienne środowiskowe). Przy `secret` wartości nie są pokazywane. */
export function KeyValueField({ label, items, onChange, addLabel, secret, keyPattern = /^[A-Za-z_][A-Za-z0-9_]{0,63}$/, max }: { label: string; items: KeyValue[]; onChange: (next: KeyValue[]) => void; addLabel: string; secret?: boolean; keyPattern?: RegExp; max?: number }) {
  const t = useT();
  const [editing, setEditing] = useState<number | "new" | null>(null);
  return (
    <>
      <EntryList
        label={label}
        showLabel
        items={items}
        max={max}
        addLabel={addLabel}
        nameOf={(x) => x.key}
        render={(x) => (
          <span className="flex flex-wrap items-baseline gap-x-3">
            <span className="font-mono text-xs font-semibold">{x.key}</span>
            <span className="min-w-0 break-all font-mono text-xs text-muted">{x.value === undefined ? t("list.value_stored") : secret ? "••••••" : x.value}</span>
          </span>
        )}
        onChange={onChange}
        onAdd={() => setEditing("new")}
        onEdit={setEditing}
      />
      {editing !== null && (
        <PairEntry
          title={editing === "new" ? addLabel : label}
          items={items}
          index={editing}
          secret={secret}
          keyPattern={keyPattern}
          onClose={() => setEditing(null)}
          onSave={(pair) => onChange(editing === "new" ? [...items, pair] : items.map((x, i) => (i === editing ? pair : x)))}
        />
      )}
    </>
  );
}
