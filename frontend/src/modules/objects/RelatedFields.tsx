// SPDX-License-Identifier: LicenseRef-ABPM
/** Ustawienia listy powiązanej (obiekt podrzędny, nazwa, kolumny): wspólne dla podwidoku i okna w kreatorze obiektu. */
import { useEffect, useState } from "react";
import { ChoiceField, InputField, Switch } from "@/modules/design_system";
import { api, ApiError, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { ColumnsField } from "./ColumnsField";
import type { ObjectField } from "./ObjectsPage";
import type { RelatedListDef } from "./related";

interface Candidate {
  object_id: string;
  object_name: string;
  field: string;
  field_label: string;
  fields: ObjectField[];
}

const sourceKey = (objectId: string, field: string) => `${objectId}/${field}`;

/** Stan formularza listy (`relatedId = "new"` = nowa). `save` zwraca, czy się udało. */
export function useRelatedForm(objectId: string, relatedId: string) {
  const t = useT();
  const editing = relatedId !== "new";
  const [candidates, setCandidates] = useState<Candidate[] | null>(null);
  const [source, setSource] = useState("");
  const [name, setName] = useState("");
  const [columns, setColumns] = useState<string[]>([]);
  const [links, setLinks] = useState<Set<string>>(() => new Set());
  const [runAction, setRunAction] = useState(true);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  /** czyja lista jest w polach (przy zmianie) */
  const [loadedId, setLoadedId] = useState("");

  useEffect(() => {
    Promise.all([
      api<{ items: Candidate[] }>(`/objects/${objectId}/related-candidates`),
      editing ? api<{ items: RelatedListDef[] }>(`/objects/${objectId}/related-lists`) : Promise.resolve(null),
    ]).then(
      ([found, lists]) => {
        setCandidates(found.items);
        const list = lists?.items.find((v) => v.id === relatedId);
        if (!list) return;
        setSource(sourceKey(list.child_object_id, list.field));
        setName(list.name);
        setColumns(list.columns.map((c) => c.field));
        setLinks(new Set(list.columns.filter((c) => c.link).map((c) => c.field)));
        setRunAction(list.run_action);
        setLoadedId(relatedId);
      },
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, [objectId, relatedId, editing]);

  const chosen = candidates?.find((c) => sourceKey(c.object_id, c.field) === source);
  const pickSource = (value: string) => {
    const next = candidates?.find((c) => sourceKey(c.object_id, c.field) === value);
    if (!next) return;
    setSource(value);
    // domyślnie wszystkie pola poza łączącym, pierwsze jako odnośnik do rekordu
    const keys = next.fields.filter((f) => f.key !== next.field).map((f) => f.key);
    setColumns(keys);
    setLinks(new Set(keys.slice(0, 1)));
    if (!name) setName(next.object_name);
  };
  const toggleLink = (key: string, on: boolean) => {
    const next = new Set(links);
    if (on) next.add(key);
    else next.delete(key);
    setLinks(next);
  };

  const save = async (): Promise<boolean> => {
    const problem = !chosen ? "obj.related.no_source" : !name.trim() ? "obj.related.no_name" : !columns.length ? "obj.view.no_columns" : null;
    if (problem || !chosen) {
      setErrors([t(problem ?? "obj.related.no_source")]);
      return false;
    }
    setBusy(true);
    setErrors([]);
    try {
      const body = { name, child_object_id: chosen.object_id, field: chosen.field, columns: columns.map((k) => ({ field: k, link: links.has(k) })), run_action: runAction };
      await api(`/objects/${objectId}/related-lists${editing ? `/${relatedId}` : ""}`, { method: editing ? "PUT" : "POST", body });
      if (editing) setBusy(false);
      return true;
    } catch (e) {
      const issues = e instanceof ApiError ? e.issues.map((i) => i.message) : [];
      setErrors(issues.length ? issues : [humanMessage(e)]);
      setBusy(false);
      return false;
    }
  };

  return { relatedId, editing, candidates, source, pickSource, chosen, name, setName, columns, setColumns, links, toggleLink, runAction, setRunAction, errors, setErrors, busy, save, loaded: editing && loadedId === relatedId && !!candidates };
}

export function RelatedFields({ form }: { form: ReturnType<typeof useRelatedForm> }) {
  const t = useT();
  const { candidates, chosen } = form;
  return (
    <>
      {candidates && candidates.length === 0 && <p className="text-sm text-muted">{t("obj.related.no_candidates")}</p>}
      {candidates && candidates.length > 0 && (
        <ChoiceField
          modal
          label={t("obj.related.source")}
          buttonLabel={t("obj.related.source")}
          value={form.source}
          onChange={form.pickSource}
          choices={candidates.map((c) => ({ value: sourceKey(c.object_id, c.field), label: t("obj.related.source_choice", { object: c.object_name, field: c.field_label }) }))}
        />
      )}
      <InputField label={t("obj.related.name")} translateRef={form.editing ? `objrel:${form.relatedId}:name` : undefined} required maxLength={80} value={form.name} onChange={form.setName} />
      {chosen && (
        <>
          <ColumnsField
            fields={chosen.fields}
            value={form.columns}
            onChange={form.setColumns}
            extra={(f) => f.type !== "file" && <Switch label={t("obj.related.link")} ariaLabel={`${t("obj.related.link")}: ${f.label}`} checked={form.links.has(f.key)} onChange={(v) => form.toggleLink(f.key, v)} />}
          />
          <Switch label={t("obj.related.run")} checked={form.runAction} onChange={form.setRunAction} />
        </>
      )}
    </>
  );
}
