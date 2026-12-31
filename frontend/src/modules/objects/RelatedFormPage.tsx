// SPDX-License-Identifier: LicenseRef-ABPM
import { Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import { Button, ConfirmDialog, FormPage } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { RelatedFields, useRelatedForm } from "./RelatedFields";

const BASE = "/config/objects";

/** Nowa lista powiązana albo jej zmiana z widoku rekordu (`/config/objects/:id/related/new|:relatedId`). */
export function RelatedFormPage() {
  const t = useT();
  const navigate = useNavigate();
  const { objectId = "", relatedId = "new" } = useParams();
  const from = (useLocation().state as { from?: string } | null)?.from;
  const back = from ?? `${BASE}/${objectId}`;
  const [objectName, setObjectName] = useState("…");
  const [deleting, setDeleting] = useState(false);
  const form = useRelatedForm(objectId, relatedId);
  const { setErrors } = form;

  useEffect(() => {
    api<{ name: string }>(`/objects/${objectId}`).then(
      (o) => setObjectName(o.name),
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, [objectId, setErrors]);

  const submit = async () => {
    const ok = await form.save();
    if (ok && !form.editing) navigate(back, { replace: true });
    return ok;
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
        title={t(form.editing ? "obj.related.edit" : "obj.related.new")}
        crumbs={[{ label: t("nav.objects"), to: BASE }, { label: objectName, to: back }]}
        cancelTo={back}
        autoSave={form.editing ? (form.loaded ? [form.name, form.source, form.columns, [...form.links], form.runAction] : null) : undefined}
        submitLabel={form.editing ? undefined : t("agent.create")}
        onSubmit={submit}
        busy={form.busy}
        errors={form.errors}
        extraActions={
          form.editing ? (
            <Button variant="ghost" aria-label={t("obj.related.delete")} onClick={() => setDeleting(true)}>
              <Trash2 size={14} aria-hidden />
            </Button>
          ) : undefined
        }
      >
        <RelatedFields form={form} />
      </FormPage>
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("obj.related.delete_title")} message={t("obj.related.delete_confirm", { name: form.name })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </>
  );
}
