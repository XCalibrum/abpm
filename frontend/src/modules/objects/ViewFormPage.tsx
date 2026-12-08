// SPDX-License-Identifier: LicenseRef-ABPM
import { GripVertical, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Button, ConfirmDialog, emptyFilter, FilterBuilder, FormPage, InputField, pruneFilter, Switch, toFilterTree, type FilterGroup } from "@/modules/design_system";
import { api, ApiError, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { useFilterValues } from "./filterValues";
import { rememberView, type ListView } from "./listViews";
import type { ObjectField } from "./ObjectsPage";

const BASE = "/config/objects";

/** Kolumny widoku: włączone na górze w kolejności z tabeli (przeciąganie albo strzałki na uchwycie). */
function Columns({ fields, value, onChange }: { fields: ObjectField[]; value: string[]; onChange: (v: string[]) => void }) {
  const t = useT();
  const [drag, setDrag] = useState<string | null>(null);
  const on = value.map((k) => fields.find((f) => f.key === k)).filter((f): f is ObjectField => !!f);
  const off = fields.filter((f) => !value.includes(f.key));
  const move = (key: string, to: number) => {
    const rest = value.filter((k) => k !== key);
    rest.splice(Math.max(0, Math.min(to, rest.length)), 0, key);
    onChange(rest);
  };
  return (
    <fieldset className="space-y-1">
      <legend className="text-sm text-muted">{t("obj.view.columns")}</legend>
      <ul className="divide-y divide-border rounded-md border border-border">
        {[...on, ...off].map((f) => {
          const index = value.indexOf(f.key);
          const chosen = index >= 0;
          return (
            <li
              key={f.key}
              draggable={chosen}
              onDragStart={() => setDrag(f.key)}
              onDragEnd={() => setDrag(null)}
              onDragOver={(e) => chosen && drag && e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                if (drag && chosen && drag !== f.key) move(drag, index);
                setDrag(null);
              }}
              className="flex items-center gap-2 px-2 py-1.5"
            >
              <button
                type="button"
                disabled={!chosen}
                aria-label={t("obj.view.move", { name: f.label })}
                title={t("obj.view.move", { name: f.label })}
                onKeyDown={(e) => {
                  const step = e.key === "ArrowUp" ? -1 : e.key === "ArrowDown" ? 1 : 0;
                  if (!step) return;
                  e.preventDefault();
                  move(f.key, index + step);
                }}
                className="cursor-grab rounded p-0.5 text-muted disabled:cursor-default disabled:opacity-30"
              >
                <GripVertical size={14} aria-hidden />
              </button>
              <Switch className="min-w-0 flex-1" label={f.label} checked={chosen} onChange={(v) => onChange(v ? [...value, f.key] : value.filter((k) => k !== f.key))} />
            </li>
          );
        })}
      </ul>
    </fieldset>
  );
}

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
  const { renderValue, valueText } = useFilterValues(fields);

  useEffect(() => {
    Promise.all([api<{ name: string; fields: ObjectField[] }>(`/objects/${objectId}?live=true`), editing ? api<{ items: ListView[] }>(`/objects/${objectId}/views`) : Promise.resolve(null)]).then(
      ([object, views]) => {
        setObjectName(object.name);
        setFields(object.fields);
        const view = views?.items.find((v) => v.id === viewId);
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
  const submit = async () => {
    if (!name.trim()) return setErrors([t("obj.view.no_name")]);
    if (!columns.length) return setErrors([t("obj.view.no_columns")]);
    setBusy(true);
    try {
      const body = { name, columns, filters: pruneFilter(filters), run_action: runAction };
      const saved = await api<ListView>(`/objects/${objectId}/views${editing ? `/${viewId}` : ""}`, { method: editing ? "PUT" : "POST", body });
      rememberView(objectId, saved.id);
      navigate(`${back}?view=${saved.id}`, { replace: true });
    } catch (e) {
      const issues = e instanceof ApiError ? e.issues.map((i) => i.message) : [];
      setErrors(issues.length ? issues : [humanMessage(e)]);
      setBusy(false);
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
        <InputField label={t("obj.view.name")} required maxLength={80} value={name} onChange={setName} />
        <Columns fields={fields} value={columns} onChange={setColumns} />
        <FilterBuilder label={t("obj.filters")} fields={fields.filter((f) => f.type !== "file")} value={filters} onChange={setFilters} renderValue={renderValue} valueText={valueText} recentKey={objectId} />
        <Switch label={t("obj.view.run")} checked={runAction} onChange={setRunAction} />
      </FormPage>
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("obj.view.delete_title")} message={t("obj.view.delete_confirm", { name })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </>
  );
}
