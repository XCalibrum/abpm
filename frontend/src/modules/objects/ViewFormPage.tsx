// SPDX-License-Identifier: LicenseRef-ABPM
import { textField, useAssistantForm } from "@/shared/assistantForm";
import { Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Button, ConfirmDialog, emptyFilter, FilterBuilder, FormPage, InputField, pruneFilter, Switch, toFilterTree, type FilterGroup } from "@/modules/design_system";
import { api, ApiError, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { ColumnsField } from "./ColumnsField";
import { useFilterValues } from "./filterValues";
import { rememberView, type ListView } from "./listViews";
import type { ObjectField } from "./ObjectsPage";

const BASE = "/config/objects";

/** Nowy widok listy rekordów albo jego zmiana (`/config/objects/:id/views/new|:viewId`). */
export function ViewFormPage() {
  const t = useT();
  const navigate = useNavigate();
  const { objectId = "", viewId = "new" } = useParams();
  const editing = viewId !== "new";
  const [objectName, setObjectName] = useState("…");
  const [fields, setFields] = useState<ObjectField[]>([]);
  const [name, setName] = useState("");
  const [columns, setColumns] = useState<string[]>([]);
  const [filters, setFilters] = useState<FilterGroup>(emptyFilter);
  const [runAction, setRunAction] = useState(true);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [loadedId, setLoadedId] = useState("");
  const { renderValue, valueText } = useFilterValues(fields);

  useEffect(() => {
    Promise.all([api<{ name: string; fields: ObjectField[] }>(`/objects/${objectId}?live=true`), editing ? api<{ items: ListView[] }>(`/objects/${objectId}/views`) : Promise.resolve(null)]).then(
      ([object, views]) => {
        setObjectName(object.name);
        setFields(object.fields);
        const view = views?.items.find((v) => v.id === viewId);
        if (view) setLoadedId(viewId);
        if (!view) return setColumns(object.fields.map((f) => f.key));
        setName(view.name);
        // kolumny usuniętych pól odpadają przy zapisie
        setColumns(view.columns.filter((k) => object.fields.some((f) => f.key === k)));
        setFilters(toFilterTree(view.filters));
        setRunAction(view.run_action);
      },
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, [objectId, viewId, editing]);

  const back = `${BASE}/${objectId}/data`;
  useAssistantForm({ saves: editing, fields: [textField("name", t("obj.view.name"), name, setName, { required: true })] });
  const submit = async () => {
    if (!name.trim() || !columns.length) {
      setErrors([t(name.trim() ? "obj.view.no_columns" : "obj.view.no_name")]);
      return false;
    }
    setBusy(true);
    setErrors([]);
    try {
      const body = { name, columns, filters: pruneFilter(filters), run_action: runAction };
      const saved = await api<ListView>(`/objects/${objectId}/views${editing ? `/${viewId}` : ""}`, { method: editing ? "PUT" : "POST", body });
      rememberView(objectId, saved.id);
      if (!editing) navigate(`${back}?view=${saved.id}`, { replace: true });
      return true;
    } catch (e) {
      const issues = e instanceof ApiError ? e.issues.map((i) => i.message) : [];
      setErrors(issues.length ? issues : [humanMessage(e)]);
      setBusy(false);
      return false;
    }
  };
  const remove = async () => {
    try {
      await api(`/objects/${objectId}/views/${viewId}`, { method: "DELETE" });
      rememberView(objectId, "");
      navigate(back, { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
      setDeleting(false);
    }
  };
  return (
    <>
      <FormPage
        title={t(editing ? "obj.view.edit" : "obj.view.new")}
        crumbs={[{ label: t("nav.objects"), to: BASE }, { label: objectName, to: back }]}
        cancelTo={back}
        autoSave={editing ? (loadedId === viewId ? [name, columns, filters, runAction] : null) : undefined}
        submitLabel={editing ? undefined : t("agent.create")}
        onSubmit={submit}
        busy={busy}
        errors={errors}
        extraActions={
          editing ? (
            <Button variant="ghost" aria-label={t("obj.view.delete")} onClick={() => setDeleting(true)}>
              <Trash2 size={14} aria-hidden />
            </Button>
          ) : undefined
        }
      >
        <InputField label={t("obj.view.name")} translateRef={editing ? `objview:${viewId}:name` : undefined} required maxLength={80} value={name} onChange={setName} />
        <ColumnsField fields={fields} value={columns} onChange={setColumns} />
        <FilterBuilder label={t("obj.filters")} fields={fields.filter((f) => f.type !== "file")} value={filters} onChange={setFilters} renderValue={renderValue} valueText={valueText} recentKey={objectId} />
        <Switch label={t("obj.view.run")} checked={runAction} onChange={setRunAction} />
      </FormPage>
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("obj.view.delete_title")} message={t("obj.view.delete_confirm", { name })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </>
  );
}
