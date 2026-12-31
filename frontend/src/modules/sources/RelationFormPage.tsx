// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ChoiceField, FormPage, InputField, PickerChoiceField, ProgressIndicator, Segmented, Switch, TextArea, type PickerSource } from "@/modules/design_system";
import { api, ApiError, humanMessage, type ApiIssue } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { ELEMENT_KINDS, isElement, relationPath, RELATION_KINDS, type Relation, type RelationKind } from "./relationsApi";
import { when, type DocumentDetail, type DocumentRow } from "./sourcesApi";

const KNOWLEDGE = "/config/knowledge";

interface Draft {
  kind: RelationKind;
  value: string;
  title: string;
  note: string;
  document_id: string | null;
}

interface ElementRow {
  id: string;
  title: string;
  detail: string;
}
const elementItem = (e: ElementRow) => ({ id: e.id, label: e.title, detail: when(e.detail) || e.detail });

/** Wybór elementu XBPM w oknie. Rekord wybiera się z jednego obiektu. */
function ElementField({ kind, value, label, onChange }: { kind: string; value: string; label?: string; onChange: (value: string) => void }) {
  const t = useT();
  const [object, setObject] = useState<string | null>(kind === "record" && value ? value.split("/")[0]! : null);
  const objects = useMemo<PickerSource<ElementRow>>(() => ({ path: "/knowledge-elements?kind=object", toItem: (o) => ({ id: o.id, label: o.title, detail: o.detail }) }), []);
  const source = useMemo<PickerSource<ElementRow>>(
    () => ({ path: `/knowledge-elements?kind=${kind}${object ? `&object_id=${encodeURIComponent(object)}` : ""}`, toItem: elementItem }),
    [kind, object],
  );
  const empty = <p className="text-sm text-muted">{t("rel.no_elements")}</p>;
  return (
    <>
      {kind === "record" && (
        <PickerChoiceField
          label={t("rel.object")}
          source={objects}
          value={object}
          onChange={(id) => {
            setObject(id);
            onChange("");
          }}
          currentLabel={label?.split(": ")[0]}
          empty={empty}
          modalOnly
        />
      )}
      {(kind !== "record" || object) && <PickerChoiceField key={`${kind}/${object}`} label={t(`rel.kind.${kind}`)} source={source} value={value || null} onChange={(id) => onChange(id ?? "")} currentLabel={label} empty={empty} modalOnly />}
    </>
  );
}

/** Dodanie albo zmiana jednego powiązania. */
export function RelationFormPage() {
  const t = useT();
  const navigate = useNavigate();
  const { itemId = "", relationId } = useParams();
  const [params] = useSearchParams();
  const fromDocument = params.get("document");
  const editing = !!relationId;
  const [draft, setDraft] = useState<Draft>({ kind: "issue", value: "", title: "", note: "", document_id: fromDocument });
  const [scope, setScope] = useState<"source" | "document">(fromDocument ? "document" : "source");
  const [loaded, setLoaded] = useState<Relation | null>(null);
  const [documentName, setDocumentName] = useState("");
  const [sourceTitle, setSourceTitle] = useState("…");
  const [release, setRelease] = useState(false);
  /** bez dokumentów w źródle nie ma o co pytać: powiązanie dotyczy całego źródła */
  const [hasDocuments, setHasDocuments] = useState(false);
  const [busy, setBusy] = useState(false);
  const [issues, setIssues] = useState<ApiIssue[]>([]);
  const [errors, setErrors] = useState<string[]>([]);

  useEffect(() => {
    const fail = (e: unknown) => setErrors([humanMessage(e)]);
    api<{ title: string }>(`/knowledge/${itemId}`).then((k) => setSourceTitle(k.title), fail);
    api<{ total: number }>(`/knowledge/${itemId}/documents?limit=1`).then((d) => setHasDocuments(d.total > 0), fail);
    if (relationId) {
      api<Relation>(relationPath(itemId, relationId)).then((r) => {
        setLoaded(r);
        setDraft({ kind: r.kind, value: r.value, title: r.title, note: r.note, document_id: r.document_id });
        setScope(r.document_id || r.document_missing ? "document" : "source");
        setDocumentName(r.document_title ?? "");
      }, fail);
    } else if (fromDocument) {
      api<DocumentDetail>(`/knowledge/${itemId}/documents/${fromDocument}`).then((d) => setDocumentName(d.title), fail);
    }
  }, [itemId, relationId, fromDocument]);

  const documents = useMemo<PickerSource<DocumentRow>>(
    () => ({ path: `/knowledge/${itemId}/documents`, toItem: (d) => ({ id: d.id, label: d.title, detail: d.location }) }),
    [itemId],
  );
  const back = fromDocument ? `${KNOWLEDGE}/${itemId}/documents/${fromDocument}` : `${KNOWLEDGE}/${itemId}`;
  const set = (patch: Partial<Draft>) => setDraft((d) => ({ ...d, ...patch }));
  const issue = (path: string) => issues.find((i) => i.path === path)?.message;
  const missing = !!loaded?.document_missing;
  /** pola pokazują się po wczytaniu wpisu, inaczej wczytanie nadpisałoby to, co ktoś już wpisał */
  const waiting = editing && !loaded;

  const submit = async () => {
    if (waiting) return false;
    if (scope === "document" && !draft.document_id && !missing) {
      setErrors([t("rel.pick_document")]);
      return false;
    }
    if (isElement(draft.kind) && !draft.value) {
      setErrors([t("rel.pick_element")]);
      return false;
    }
    setBusy(true);
    setIssues([]);
    setErrors([]);
    try {
      const body = { ...draft, document_id: scope === "document" ? draft.document_id : null, ...(editing ? { release } : {}) };
      await api(editing ? relationPath(itemId, relationId!) : `/knowledge/${itemId}/relations`, { method: editing ? "PUT" : "POST", body });
      if (!editing) navigate(back, { replace: true });
      return true;
    } catch (e) {
      setIssues(e instanceof ApiError ? e.issues : []);
      setErrors([humanMessage(e)]);
      return false;
    } finally {
      setBusy(false);
    }
  };

  return (
    <FormPage
      title={editing ? loaded?.title || loaded?.element?.title || loaded?.value || "…" : t("rel.new")}
      crumbs={[
        { label: t("nav.knowledge"), to: KNOWLEDGE },
        { label: sourceTitle, to: `${KNOWLEDGE}/${itemId}` },
      ]}
      cancelTo={back}
      onSubmit={submit}
      autoSave={editing ? (loaded?.id === relationId ? [draft, scope, release] : null) : undefined}
      submitLabel={editing ? undefined : t("agent.create")}
      busy={busy}
      errors={errors}
    >
      <ProgressIndicator active={waiting && errors.length === 0} />
      {!waiting && (
        <>
          <div className="space-y-1">
            <p aria-hidden className="text-sm text-muted">{t("rel.kind")}</p>
            <ChoiceField
              label={t("rel.kind")}
              value={draft.kind}
              onChange={(next) => {
                const kind = next as RelationKind;
                // identyfikator elementu nie pasuje do innego rodzaju
                set(isElement(kind) || isElement(draft.kind) ? { kind, value: "" } : { kind });
              }}
              choices={[...RELATION_KINDS, ...ELEMENT_KINDS].map((k) => ({ value: k, label: t(`rel.kind.${k}`) }))}
            />
          </div>
          {isElement(draft.kind) ? (
            <ElementField key={draft.kind} kind={draft.kind} value={draft.value} label={loaded?.value === draft.value ? loaded?.element?.title : undefined} onChange={(value) => set({ value })} />
          ) : (
            <InputField label={t(draft.kind === "answer" ? "rel.question" : "rel.value")} value={draft.value} onChange={(value) => set({ value })} required error={issue("value")} />
          )}
          <InputField label={t("rel.name")} value={draft.title} onChange={(title) => set({ title })} error={issue("title")} />
          <TextArea label={t(draft.kind === "answer" ? "rel.answer" : "rel.note")} value={draft.note} onChange={(note) => set({ note })} mono={draft.kind === "script"} rows={6} error={issue("note")} />
          {(hasDocuments || scope === "document") && (
            <Segmented<"source" | "document">
              showLabel
              label={t("rel.scope")}
              value={scope}
              onChange={setScope}
              options={[
                { value: "source", label: t("rel.scope.source") },
                { value: "document", label: t("rel.scope.document") },
              ]}
            />
          )}
          {scope === "document" && (
            <>
              {missing && <p className="text-sm text-muted">{t("rel.document_missing")}</p>}
              <PickerChoiceField
                label={t("rel.document")}
                source={documents}
                value={draft.document_id}
                onChange={(document_id) => set({ document_id })}
                currentLabel={documentName || undefined}
                empty={<p className="text-sm text-muted">{t("src.documents.empty")}</p>}
                modalOnly
              />
            </>
          )}
          {loaded?.can_release && <Switch label={t("rel.release")} checked={release} onChange={setRelease} />}
        </>
      )}
    </FormPage>
  );
}
