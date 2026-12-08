// SPDX-License-Identifier: LicenseRef-ABPM
import type { AuditInfo, VersionState } from "@/modules/design_system";
import { Database, Download, GripVertical, Minus, Plus, Table2, Trash2 } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Alert, Button, Card, ChoiceList, ConfirmDialog, FormPage, InputField, LinkButton, VersionActions, VersionStatus, Modal, Segmented, Switch, TextArea, IconField, TileIcon } from "@/modules/design_system";
import { api, ApiError, humanMessage, type ApiIssue } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { GRID_CLASS, slugify } from "@/modules/forms";
import { layoutOf, MAX_SECTION_COLUMNS, type ObjectSection, type SectionColumns } from "./layout";
import { AdvancedOnly } from "@/modules/shell";
import { FIELD_TYPES, NOT_UNIQUE, WITH_OPTIONS, type ObjectField, type ObjectFieldType, type ObjectOption } from "./ObjectsPage";

const BASE = "/config/objects";
const NO_SECTION = "";
const NEW_SECTION = "\u0000new";

interface ObjectDetail extends AuditInfo, VersionState {
  id: string;
  key?: string;
  name: string;
  description: string;
  folder_id?: string | null;
  fields: ObjectField[];
  sections?: ObjectSection[] | null;
}

const newField = (section = NO_SECTION): ObjectField => ({ key: "", label: "", type: "text", required: false, unique: false, filterable: false, options: [], ref_object: "", section });

/** Klucz opcji do pokazania: zapisany (stały) albo wyliczony z etykiety tak jak zrobi to serwer (unikalny w polu). */
function previewKeys(options: ObjectOption[]): string[] {
  const used = new Set(options.map((o) => o.key).filter(Boolean));
  return options.map((o) => {
    if (o.key) return o.key;
    const base = slugify(o.label, "opcja");
    let key = base;
    for (let n = 2; used.has(key); n += 1) key = `${base}_${n}`;
    used.add(key);
    return key;
  });
}

/** Opcje wyboru: etykieta jako pierwsza, klucz (zapisywana wartość) powstaje z niej sam i po zapisie jest stały. */
function OptionsEditor({ options, onChange }: { options: ObjectOption[]; onChange: (next: ObjectOption[]) => void }) {
  const t = useT();
  const keys = previewKeys(options);
  const set = (i: number, label: string) => onChange(options.map((o, j) => (j === i ? { ...o, label } : o)));
  return (
    <fieldset className="space-y-2">
      <legend className="mb-1 text-sm text-muted">{t("obj.field_options")}</legend>
      <ul className="space-y-1.5">
        {options.map((o, i) => (
          <li key={i} className="flex items-center gap-2">
            <InputField className="min-w-0 flex-1" label={`${t("obj.option.label")} ${i + 1}`} value={o.label} onChange={(v) => set(i, v)} />
            <span className="mt-6 w-40 shrink-0 truncate font-mono text-xs text-muted" title={keys[i]} aria-label={`${t("obj.option.key")} ${i + 1}`}>
              {o.label.trim() ? keys[i] : "—"}
            </span>
            <Button variant="ghost" className="mt-6" aria-label={`${t("obj.option.remove")} ${i + 1}`} onClick={() => onChange(options.filter((_, j) => j !== i))}>
              <Trash2 size={14} aria-hidden />
            </Button>
          </li>
        ))}
      </ul>
      <Button onClick={() => onChange([...options, { key: "", label: "" }])}>
        <Plus size={14} aria-hidden />
        {t("obj.option.add")}
      </Button>
      <p className="text-xs text-muted">{t("obj.option.hint")}</p>
    </fieldset>
  );
}

/**
 * ApiName: klucz techniczny. Przed pierwszym zapisem do czasu ręcznej zmiany wylicza się z nazwy lub etykiety.
 * Pole obiektu (`locked`) po zapisie jest tylko do odczytu, bo pod jego kluczem leżą dane rekordów.
 * ApiName obiektu można zmienić także później (dawny klucz nadal rozpoznają pakiety i pliki stron).
 */
function ApiName({ value, locked, onChange, error }: { value: string; locked: boolean; onChange?: (v: string) => void; error?: string }) {
  const t = useT();
  if (locked) {
    return (
      <div className="flex items-baseline gap-2 text-xs text-muted">
        <span>{t("obj.api_name")}</span>
        <code className="font-mono text-text">{value}</code>
      </div>
    );
  }
  return <InputField label={t("obj.api_name")} value={value} onChange={(v) => onChange?.(v.toLowerCase().replace(/[^a-z0-9_]/g, ""))} error={error} />;
}

/** Problem blokujący zatwierdzenie pola w oknie (serwer sprawdza resztę przy zapisie obiektu). */
export function fieldProblem(f: ObjectField): "label" | "options" | "ref" | null {
  if (!f.label.trim()) return "label";
  if (f.type === "reference" && !f.ref_object) return "ref";
  if (WITH_OPTIONS.includes(f.type) && !f.options.some((o) => o.label.trim())) return "options";
  return null;
}

/** Okno właściwości pola: etykieta, typ, opcje, sekcja i flagi. Zmiany wchodzą do obiektu po „Gotowe”, zapis robi „Zapisz” na stronie. */
function FieldModal({ field, sections, error, onDone, onClose }: { field: ObjectField; sections: string[]; error?: string; onDone: (f: ObjectField) => void; onClose: () => void }) {
  const t = useT();
  const [draft, setDraft] = useState<ObjectField>(field);
  const [keyEdited, setKeyEdited] = useState(false);
  const [choice, setChoice] = useState<string>(sections.includes(field.section ?? "") ? (field.section ?? "") : field.section ? NEW_SECTION : NO_SECTION);
  const [newSection, setNewSection] = useState(sections.includes(field.section ?? "") ? "" : (field.section ?? ""));
  const set = (patch: Partial<ObjectField>) => setDraft((d) => ({ ...d, ...patch }));
  const [targets, setTargets] = useState<{ id: string; name: string }[]>([]);
  useEffect(() => {
    if (draft.type !== "reference") return;
    api<{ items: { id: string; name: string }[] }>("/objects?limit=100").then((r) => setTargets(r.items), () => setTargets([]));
  }, [draft.type]);
  const setType = (type: ObjectFieldType) => set({ type, confidential: type === "file" || type === "reference" ? false : draft.confidential, ref_object: type === "reference" ? draft.ref_object : "", options: WITH_OPTIONS.includes(type) ? draft.options : [], unique: NOT_UNIQUE.includes(type) ? false : draft.unique, filterable: type === "file" ? false : draft.filterable });
  const problem = fieldProblem(draft);
  const section = choice === NEW_SECTION ? newSection.trim() : choice;
  return (
    <Modal
      open
      onOpenChange={(open) => !open && onClose()}
      title={field.key || field.label ? `${t("obj.field.edit")}: ${field.label}` : t("obj.field.new")}
      actions={
        <Button variant="primary" disabled={!!problem || (choice === NEW_SECTION && !newSection.trim())} onClick={() => onDone({ ...draft, key: field.key || (keyEdited ? draft.key : ""), label: draft.label.trim(), section, options: draft.options.filter((o) => o.label.trim()) })}>
          {t("obj.field.done")}
        </Button>
      }
    >
      <div className="space-y-4">
        {error && <Alert>{error}</Alert>}
        <InputField label={t("obj.field_label")} value={draft.label} onChange={(label) => set({ label })} required error={problem === "label" && draft.label !== field.label ? t("obj.field.problem_label") : undefined} />
        <AdvancedOnly>
          <ApiName
            value={field.key ? field.key : keyEdited ? draft.key : slugify(draft.label, "pole")}
            locked={!!field.key}
            onChange={(key) => {
              setKeyEdited(true);
              set({ key });
            }}
          />
        </AdvancedOnly>
        <Segmented<ObjectFieldType> label={t("obj.field_type")} value={draft.type} onChange={setType} options={FIELD_TYPES.map((v) => ({ value: v, label: t(`obj.type.${v}`) }))} />
        {WITH_OPTIONS.includes(draft.type) && <OptionsEditor options={draft.options} onChange={(options) => set({ options })} />}
        {draft.type === "reference" && (
          <fieldset className="space-y-2">
            <legend className="mb-1 text-sm text-muted">{t("obj.field.ref_object")}</legend>
            <ChoiceList label={t("obj.field.ref_object")} value={draft.ref_object || null} onChange={(ref_object) => set({ ref_object })} choices={targets.map((o) => ({ value: o.id, label: o.name }))} />
            {problem === "ref" && <p className="text-xs text-muted">{t("obj.field.problem_ref")}</p>}
          </fieldset>
        )}
        {problem === "options" && <p className="-mt-2 text-xs text-muted">{t("obj.field.problem_options")}</p>}
        <fieldset className="space-y-2">
          <legend className="mb-1 text-sm text-muted">{t("obj.section")}</legend>
          <ChoiceList
            label={t("obj.section")}
            value={choice}
            onChange={setChoice}
            choices={[{ value: NO_SECTION, label: t("obj.section.none") }, ...sections.filter(Boolean).map((s) => ({ value: s, label: s })), { value: NEW_SECTION, label: t("obj.section.new") }]}
          />
          {choice === NEW_SECTION && <InputField label={t("obj.section.name")} value={newSection} onChange={setNewSection} />}
        </fieldset>
        <div className="flex flex-wrap gap-x-5 gap-y-1">
          <Switch checked={draft.required} onChange={(required) => set({ required })} label={t("obj.field_required")} />
          <Switch checked={draft.unique} onChange={(unique) => set({ unique })} label={t("obj.field_unique")} disabled={NOT_UNIQUE.includes(draft.type) || !!draft.confidential} />
          <Switch checked={draft.filterable} onChange={(filterable) => set({ filterable })} label={t("obj.field_filterable")} disabled={draft.type === "file" || !!draft.confidential} />
          <Switch checked={!!draft.confidential} onChange={(confidential) => set({ confidential, ...(confidential ? { unique: false, filterable: false } : {}) })} label={t("obj.field_confidential")} disabled={draft.type === "file" || draft.type === "reference"} />
        </div>
        <p className="text-xs text-muted">{t(draft.confidential ? "obj.field_confidential_on" : "obj.field_confidential_hint")}</p>
      </div>
    </Modal>
  );
}

/** Zmiana nazwy sekcji: dotyczy wszystkich jej pól. */
function SectionModal({ name, onDone, onClose }: { name: string; onDone: (next: string) => void; onClose: () => void }) {
  const t = useT();
  const [value, setValue] = useState(name);
  return (
    <Modal open onOpenChange={(open) => !open && onClose()} title={`${t("obj.section.rename")}: ${name}`} actions={<Button variant="primary" onClick={() => onDone(value.trim())}>{t("obj.field.done")}</Button>}>
      <InputField label={t("obj.section.name")} value={value} onChange={setValue} />
      <p className="mt-2 text-xs text-muted">{t("obj.section.rename_hint")}</p>
    </Modal>
  );
}

const FLAGS: { key: "required" | "unique" | "filterable"; label: string }[] = [
  { key: "required", label: "obj.field_required" },
  { key: "unique", label: "obj.field_unique" },
  { key: "filterable", label: "obj.field_filterable" },
];

/**
 * Obiekt (`/config/objects/new`, `/config/objects/:id`): nazwa i opis oraz pola pogrupowane w sekcje. Pole dodaje się
 * i edytuje w oknie, kolejność i przynależność do sekcji zmienia się przeciąganiem (upuszczenie na pole innej sekcji
 * przenosi pole do niej). Klucze pól nadaje serwer z etykiet.
 */
export function ObjectFormPage() {
  const t = useT();
  const navigate = useNavigate();
  const { objectId = "new" } = useParams();
  const [params] = useSearchParams();
  const editing = objectId !== "new";
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [apiName, setApiName] = useState("");
  const [keyEdited, setKeyEdited] = useState(false);
  const [fields, setFields] = useState<ObjectField[]>([]);
  const [issues, setIssues] = useState<ApiIssue[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [editingField, setEditingField] = useState<{ index: number | null; field: ObjectField } | null>(null);
  const [renaming, setRenaming] = useState<string | null>(null);
  const dragFrom = useRef<number | null>(null);
  const [dragging, setDragging] = useState<number | null>(null);
  /** przeciągana sekcja (tytuł) i miejsce upuszczenia pod kursorem */
  const dragSection = useRef<string | null>(null);
  const [over, setOver] = useState<string | null>(null);
  const [layout, setLayout] = useState<ObjectSection[]>([]);

  const [audit, setAudit] = useState<ObjectDetail | null>(null);
  useEffect(() => {
    if (!editing) return;
    api<ObjectDetail>(`/objects/${objectId}`).then(
      (o) => {
        setAudit(o);
        setName(o.name);
        setApiName(o.key ?? "");
        setDescription(o.description);
        setFields(o.fields.map((f) => ({ ...f, section: f.section ?? "" })));
        setLayout(layoutOf(o.fields, o.sections).map(({ title, columns }) => ({ title, columns })));
      },
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, [editing, objectId]);

  /** Sekcje w kolejności układu (także puste), pola z pozycją na liście `fields`. */
  const groups = useMemo(() => layoutOf(fields.map((f, i) => ({ f, i, section: f.section ?? "" })), layout), [fields, layout]);
  const sections = groups.map((g) => g.title).filter(Boolean);
  /** Zmiana układu: zawsze zapisuje pełną listę sekcji (także tych znanych dotąd tylko z pól). */
  const setGroups = (next: (all: ObjectSection[]) => ObjectSection[]) => setLayout(next(groups.map(({ title, columns }) => ({ title, columns }))));
  const addSection = () => {
    let n = groups.length + 1;
    while (sections.includes(t("obj.section.default", { n }))) n += 1;
    setGroups((all) => [...all, { title: t("obj.section.default", { n }), columns: 1 }]);
  };
  /** Usunięcie sekcji: jej pola przechodzą do „Bez sekcji”. */
  const removeSection = (title: string) => {
    setFields((all) => all.map((f) => ((f.section ?? "") === title ? { ...f, section: "" } : f)));
    setGroups((all) => {
      const rest = all.filter((s) => s.title !== title);
      return groups.find((g) => g.title === title)?.fields.length && !rest.some((s) => s.title === "") ? [...rest, { title: "", columns: 1 }] : rest;
    });
  };
  const moveSection = (before: string) => {
    const from = dragSection.current;
    dragSection.current = null;
    setOver(null);
    if (from === null || from === before) return;
    setGroups((all) => {
      const moved = all.find((s) => s.title === from);
      const rest = all.filter((s) => s.title !== from);
      if (!moved) return all;
      const at = rest.findIndex((s) => s.title === before);
      rest.splice(at < 0 ? rest.length : at, 0, moved);
      return rest;
    });
  };

  const folder = params.get("folder") ?? audit?.folder_id ?? null;
  const back = folder ? `${BASE}?folder=${folder}` : BASE;
  const submit = async () => {
    setBusy(true);
    setIssues([]);
    try {
      // kolejność zapisu = kolejność pokazywania (pola jednej sekcji obok siebie)
      const ordered = groups.flatMap((g) => g.fields.map(({ f }) => f));
      const body = { name, description, fields: ordered, sections: groups.map(({ title, columns }) => ({ title, columns })), ...((editing || keyEdited) && apiName ? { key: apiName } : {}) };
      if (editing) await api(`/objects/${objectId}`, { method: "PUT", body });
      else {
        const created = await api<{ id: string }>("/objects", { method: "POST", body });
        if (folder) await api(`/objects/${created.id}/meta`, { method: "PATCH", body: { folder_id: folder } });
      }
      navigate(back, { replace: true });
    } catch (e) {
      setIssues(e instanceof ApiError ? e.issues : []);
      setErrors([humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };
  const remove = async () => {
    try {
      await api(`/objects/${objectId}`, { method: "DELETE" });
      navigate(back, { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
      setDeleting(false);
    }
  };
  const issueAt = (i: number) => issues.find((x) => (x.path ?? "").startsWith(`fields.${i}`))?.message;
  /** Przeniesienie pola do sekcji: przed pole `before` (pozycja na liście) albo na koniec sekcji. */
  const moveTo = (section: string, before: number | null) => {
    const from = dragFrom.current;
    dragFrom.current = null;
    setDragging(null);
    setOver(null);
    if (from === null || from === before) return;
    setFields((all) => {
      const item = all[from];
      if (!item) return all;
      const target = before === null ? null : all[before];
      const next = all.filter((_, i) => i !== from);
      const moved = { ...item, section };
      let at = target ? next.indexOf(target) : -1;
      if (at < 0) {
        const last = next.map((f) => f.section ?? "").lastIndexOf(section);
        at = last < 0 ? next.length : last + 1;
      }
      next.splice(at, 0, moved);
      return next;
    });
  };
  const applyField = (f: ObjectField) => {
    const at = editingField?.index;
    setFields((all) => (at === null || at === undefined ? [...all, f] : all.map((x, i) => (i === at ? f : x))));
    setEditingField(null);
  };
  const rename = (from: string, to: string) => {
    setRenaming(null);
    if (from === to || (to !== "" && sections.includes(to))) return;
    setFields((all) => all.map((f) => ((f.section ?? "") === from ? { ...f, section: to } : f)));
    setGroups((all) => all.map((s) => (s.title === from ? { ...s, title: to } : s)));
  };

  return (
    <>
      <FormPage
        title={editing ? name || "…" : t("obj.new")}
        audit={audit ?? undefined}
        crumbs={[{ label: t("nav.objects"), to: BASE }]}
        cancelTo={back}
        onSubmit={submit}
        busy={busy}
        errors={errors}
        extraActions={
          editing ? (
            <>
              {audit && <VersionActions apiBase={`/objects/${objectId}`} uiBase={`${BASE}/${objectId}`} state={audit} onChanged={() => window.location.reload()} />}
              <a href={`/api/objects/${objectId}/export`} download={`${name || "obiekt"}.json`} className="inline-flex items-center justify-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium text-muted hover:bg-raised hover:text-text">
                <Download size={14} aria-hidden />
                {t("obj.export_def")}
              </a>
              <LinkButton to={`${BASE}/${objectId}/data`} variant="ghost">
                <Table2 size={14} aria-hidden />
                {t("obj.data")}
              </LinkButton>
              <Button variant="ghost" aria-label={t("obj.delete")} onClick={() => setDeleting(true)}>
                <Trash2 size={14} aria-hidden />
              </Button>
            </>
          ) : undefined
        }
      >
        {audit && <VersionStatus state={audit} />}
        <InputField label={t("obj.name")} value={name} onChange={setName} required error={issues.find((x) => x.path === "name")?.message} />
        {editing && <IconField owner={{ kind: "object", id: objectId }} fallback={<TileIcon icon={Database} />} />}
        <AdvancedOnly>
          <ApiName
            value={editing || keyEdited ? apiName : slugify(name, "obiekt")}
            locked={false}
            onChange={(v) => {
              setKeyEdited(true);
              setApiName(v);
            }}
            error={issues.find((x) => x.path === "key")?.message}
          />
          {editing && <p className="text-xs text-muted">{t("obj.api_name.hint")}</p>}
        </AdvancedOnly>
        <TextArea label={t("obj.description")} value={description} onChange={setDescription} rows={2} />
        <Card
          title={t("obj.fields")}
          actions={
            <Button onClick={() => setEditingField({ index: null, field: newField() })}>
              <Plus size={14} aria-hidden />
              {t("obj.add_field")}
            </Button>
          }
        >
          {fields.length === 0 && <p className="text-sm text-muted">{t("obj.fields.empty")}</p>}
          <div className="space-y-3">
            {groups.map((g) => {
              const label = g.title || t("obj.section.none");
              return (
                <section
                  key={g.title || "__none"}
                  aria-label={label}
                  onDragOver={(e) => {
                    if (dragSection.current === null) return;
                    e.preventDefault();
                    if (over !== `s:${g.title}`) setOver(`s:${g.title}`);
                  }}
                  onDrop={(e) => {
                    if (dragSection.current === null) return;
                    e.preventDefault();
                    moveSection(g.title);
                  }}
                  className={cn("relative overflow-hidden rounded-lg border bg-surface", over === `s:${g.title}` ? "border-accent" : "border-border")}
                >
                  {over === `s:${g.title}` && <span aria-hidden className="pointer-events-none absolute inset-x-0 top-0 h-1 bg-accent" />}
                  <div className="flex items-center gap-1.5 border-b border-border bg-raised/60 px-2 py-1.5">
                    <button
                      type="button"
                      draggable
                      aria-label={`${t("obj.section.drag")}: ${label}`}
                      title={t("obj.section.drag")}
                      onDragStart={(e) => {
                        e.dataTransfer.setData("text/plain", g.title);
                        e.dataTransfer.effectAllowed = "move";
                        dragSection.current = g.title;
                      }}
                      onDragEnd={() => {
                        dragSection.current = null;
                        setOver(null);
                      }}
                      className="grid h-7 w-7 shrink-0 cursor-grab place-items-center rounded text-muted hover:bg-border/40"
                    >
                      <GripVertical size={14} aria-hidden />
                    </button>
                    <button type="button" onClick={() => setRenaming(g.title)} aria-label={`${t("obj.section.rename")}: ${label}`} className={cn("min-w-0 flex-1 truncate text-left text-sm font-semibold hover:text-accent", !g.title && "text-muted")}>
                      {label}
                    </button>
                    <div className="flex shrink-0 items-center gap-0.5 text-xs text-muted">
                      <button type="button" disabled={g.columns <= 1} onClick={() => setGroups((all) => all.map((s) => (s.title === g.title ? { ...s, columns: Math.max(1, s.columns - 1) as SectionColumns } : s)))} aria-label={`${t("obj.section.remove_column")}: ${label}`} title={t("obj.section.remove_column")} className="grid h-6 w-6 place-items-center rounded hover:bg-raised hover:text-text disabled:opacity-30">
                        <Minus size={12} aria-hidden />
                      </button>
                      <span className="min-w-16 text-center">{t("form.section.columns_n", { count: g.columns })}</span>
                      <button type="button" disabled={g.columns >= MAX_SECTION_COLUMNS} onClick={() => setGroups((all) => all.map((s) => (s.title === g.title ? { ...s, columns: Math.min(MAX_SECTION_COLUMNS, s.columns + 1) as SectionColumns } : s)))} aria-label={`${t("obj.section.add_column")}: ${label}`} title={t("obj.section.add_column")} className="grid h-6 w-6 place-items-center rounded hover:bg-raised hover:text-text disabled:opacity-30">
                        <Plus size={12} aria-hidden />
                      </button>
                    </div>
                    <Button variant="ghost" aria-label={`${t("obj.add_field")}: ${label}`} onClick={() => setEditingField({ index: null, field: newField(g.title) })}>
                      <Plus size={14} aria-hidden />
                    </Button>
                    <Button variant="ghost" aria-label={`${t("obj.section.remove")}: ${label}`} title={t("obj.section.remove")} onClick={() => removeSection(g.title)}>
                      <Trash2 size={14} aria-hidden />
                    </Button>
                  </div>
                  <div className="p-2">
                    <ul className={cn("grid gap-2", GRID_CLASS[g.columns])}>
                      {g.fields.map(({ f, i }) => (
                        <li
                          key={f.key || `new-${i}`}
                          onDragOver={(e) => {
                            if (dragFrom.current === null) return;
                            e.preventDefault();
                            e.stopPropagation();
                            if (over !== `f:${i}`) setOver(`f:${i}`);
                          }}
                          onDrop={(e) => {
                            if (dragFrom.current === null) return;
                            e.preventDefault();
                            e.stopPropagation();
                            moveTo(g.title, i);
                          }}
                          className={cn("relative flex min-w-0 items-center gap-1.5 rounded-md border bg-surface px-1.5 py-1", dragging === i && "opacity-40", over === `f:${i}` ? "border-accent" : "border-border")}
                        >
                          {over === `f:${i}` && <span aria-hidden className="pointer-events-none absolute inset-y-0 -left-1.5 w-1 rounded bg-accent" />}
                          <button
                            type="button"
                            draggable
                            aria-label={`${t("obj.drag")}: ${f.label}`}
                            title={t("obj.drag")}
                            onDragStart={(e) => {
                              e.dataTransfer.setData("text/plain", f.key || String(i));
                              e.dataTransfer.effectAllowed = "move";
                              dragFrom.current = i;
                              setDragging(i);
                            }}
                            onDragEnd={() => {
                              dragFrom.current = null;
                              setDragging(null);
                              setOver(null);
                            }}
                            className="grid h-7 w-6 shrink-0 cursor-grab place-items-center rounded text-muted hover:bg-raised"
                          >
                            <GripVertical size={14} aria-hidden />
                          </button>
                          <button type="button" onClick={() => setEditingField({ index: i, field: f })} aria-label={`${t("obj.field.edit")}: ${f.label}`} className="flex min-w-0 flex-1 flex-col text-left hover:text-accent">
                            <span className="truncate text-sm font-medium">
                              {f.label}
                              {f.required && <span className="text-danger"> *</span>}
                            </span>
                            <span className="flex min-w-0 items-center gap-1.5 text-xs text-muted">
                              <span className="shrink-0">{t(`obj.type.${f.type}`)}</span>
                              {FLAGS.filter((x) => x.key !== "required" && f[x.key]).map((x) => (
                                <span key={x.key} className="hidden shrink-0 sm:inline">· {t(x.label)}</span>
                              ))}
                              <AdvancedOnly inline>
                                <code className="truncate font-mono" title={t("obj.api_name")}>{f.key || slugify(f.label, "pole")}</code>
                              </AdvancedOnly>
                            </span>
                          </button>
                          {issueAt(i) && <span className="max-w-32 truncate text-xs text-danger" title={issueAt(i)}>{issueAt(i)}</span>}
                          <Button variant="ghost" aria-label={`${t("obj.remove_field")}: ${f.label}`} onClick={() => setFields((all) => all.filter((_, j) => j !== i))}>
                            <Trash2 size={14} aria-hidden />
                          </Button>
                        </li>
                      ))}
                    </ul>
                    <div
                      role="group"
                      aria-label={`${t("obj.drop_end")}: ${label}`}
                      onDragOver={(e) => {
                        if (dragFrom.current === null) return;
                        e.preventDefault();
                        e.stopPropagation();
                        if (over !== `e:${g.title}`) setOver(`e:${g.title}`);
                      }}
                      onDrop={(e) => {
                        if (dragFrom.current === null) return;
                        e.preventDefault();
                        e.stopPropagation();
                        moveTo(g.title, null);
                      }}
                      className={cn("mt-2 grid place-items-center rounded-md border border-dashed text-xs text-muted transition-colors", g.fields.length === 0 ? "min-h-16" : dragging !== null ? "h-8" : "hidden", over === `e:${g.title}` ? "border-accent bg-accent/10 text-accent" : "border-border/70")}
                    >
                      {g.fields.length === 0 ? t("obj.section.empty") : dragging !== null ? t("obj.drop_end") : null}
                    </div>
                  </div>
                </section>
              );
            })}
            <Button onClick={addSection}>
              <Plus size={14} aria-hidden />
              {t("obj.section.add")}
            </Button>
          </div>
        </Card>
      </FormPage>
      {editingField && <FieldModal field={editingField.field} sections={sections} error={editingField.index !== null ? issueAt(editingField.index) : undefined} onDone={applyField} onClose={() => setEditingField(null)} />}
      {renaming !== null && <SectionModal name={renaming} onDone={(next) => rename(renaming, next)} onClose={() => setRenaming(null)} />}
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("obj.delete_title")} message={t("obj.delete_confirm", { name })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </>
  );
}
