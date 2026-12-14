// SPDX-License-Identifier: LicenseRef-ABPM
import { Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import { Button, ChoiceField, ConfirmDialog, FormPage, InputField, Switch } from "@/modules/design_system";
import { api, ApiError, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { ColumnsField } from "./ColumnsField";
import type { ObjectField } from "./ObjectsPage";
import type { RelatedListDef } from "./related";

const BASE = "/config/objects";

interface Candidate {
  object_id: string;
  object_name: string;
  field: string;
  field_label: string;
  fields: ObjectField[];
}

const sourceKey = (objectId: string, field: string) => `${objectId}/${field}`;

/** Nowa lista powiązana albo jej zmiana (`/config/objects/:id/related/new|:relatedId`). */
export function RelatedFormPage() {
  const t = useT();
  const navigate = useNavigate();
  const { objectId = "", relatedId = "new" } = useParams();
  const editing = relatedId !== "new";
  const from = (useLocation().state as { from?: string } | null)?.from;
  const back = from ?? `${BASE}/${objectId}`;
  const [objectName, setObjectName] = useState("…");
  const [candidates, setCandidates] = useState<Candidate[] | null>(null);
  const [source, setSource] = useState("");
  const [name, setName] = useState("");
  const [columns, setColumns] = useState<string[]>([]);
  const [links, setLinks] = useState<Set<string>>(() => new Set());
  const [runAction, setRunAction] = useState(true);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    Promise.all([
      api<{ name: string }>(`/objects/${objectId}`),
      api<{ items: Candidate[] }>(`/objects/${objectId}/related-candidates`),
      editing ? api<{ items: RelatedListDef[] }>(`/objects/${objectId}/related-lists`) : Promise.resolve(null),
    ]).then(
      ([object, found, lists]) => {
        setObjectName(object.name);
        setCandidates(found.items);
        const list = lists?.items.find((v) => v.id === relatedId);
        if (!list) return;
        setSource(sourceKey(list.child_object_id, list.field));
        setName(list.name);
        setColumns(list.columns.map((c) => c.field));
        setLinks(new Set(list.columns.filter((c) => c.link).map((c) => c.field)));
        setRunAction(list.run_action);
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

  const submit = async () => {
    if (!chosen) return setErrors([t("obj.related.no_source")]);
    if (!name.trim()) return setErrors([t("obj.related.no_name")]);
    if (!columns.length) return setErrors([t("obj.view.no_columns")]);
    setBusy(true);
    try {
      const body = { name, child_object_id: chosen.object_id, field: chosen.field, columns: columns.map((k) => ({ field: k, link: links.has(k) })), run_action: runAction };
      await api(`/objects/${objectId}/related-lists${editing ? `/${relatedId}` : ""}`, { method: editing ? "PUT" : "POST", body });
      navigate(back, { replace: true });
    } catch (e) {
      const issues = e instanceof ApiError ? e.issues.map((i) => i.message) : [];
      setErrors(issues.length ? issues : [humanMessage(e)]);
      setBusy(false);
    }
  };
  const remove = async () => {
    try {
      await api(`/objects/${objectId}/related-lists/${relatedId}`, { method: "DELETE" });
      navigate(back, { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
      setDeleting(false);
    }
  };
  return (
    <>
      <FormPage
        title={t(editing ? "obj.related.edit" : "obj.related.new")}
        crumbs={[{ label: t("nav.objects"), to: BASE }, { label: objectName, to: back }]}
        cancelTo={back}
        onSubmit={submit}
        busy={busy}
        errors={errors}
        extraActions={
          editing ? (
            <Button variant="ghost" aria-label={t("obj.related.delete")} onClick={() => setDeleting(true)}>
              <Trash2 size={14} aria-hidden />
            </Button>
          ) : undefined
        }
      >
        {candidates && candidates.length === 0 && <p className="text-sm text-muted">{t("obj.related.no_candidates")}</p>}
        {candidates && candidates.length > 0 && (
          <ChoiceField
            modal
            label={t("obj.related.source")}
            buttonLabel={t("obj.related.source")}
            value={source}
            onChange={pickSource}
            choices={candidates.map((c) => ({ value: sourceKey(c.object_id, c.field), label: t("obj.related.source_choice", { object: c.object_name, field: c.field_label }) }))}
          />
        )}
        <InputField label={t("obj.related.name")} required maxLength={80} value={name} onChange={setName} />
        {chosen && (
          <>
            <ColumnsField
              fields={chosen.fields}
              value={columns}
              onChange={setColumns}
              extra={(f) =>
                f.type !== "file" && (
                  <Switch
                    label={t("obj.related.link")}
                    ariaLabel={`${t("obj.related.link")}: ${f.label}`}
                    checked={links.has(f.key)}
                    onChange={(v) => {
                      const next = new Set(links);
                      if (v) next.add(f.key);
                      else next.delete(f.key);
                      setLinks(next);
                    }}
                  />
                )
              }
            />
            <Switch label={t("obj.related.run")} checked={runAction} onChange={setRunAction} />
          </>
        )}
      </FormPage>
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("obj.related.delete_title")} message={t("obj.related.delete_confirm", { name })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </>
  );
}
