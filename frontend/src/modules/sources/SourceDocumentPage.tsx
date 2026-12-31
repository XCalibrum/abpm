// SPDX-License-Identifier: LicenseRef-ABPM
import { ExternalLink } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { Alert, AutoSaveStatus, Card, ChoiceField, InputField, Page, ToggleList, useAutoSave } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { RelationsCard } from "./RelationsCard";
import { categoryNames, safeUrl, type Categories, type CategoryDimension, type DocumentDetail, type KnowledgeConfig } from "./sourcesApi";

const KNOWLEDGE = "/config/knowledge";

interface SourceHead {
  title: string;
  config?: KnowledgeConfig;
}

/** Dokument z indeksu: sekcje z treścią i poprawianie kategorii. */
export function SourceDocumentPage() {
  const t = useT();
  const { itemId = "", docId = "" } = useParams();
  const [source, setSource] = useState<SourceHead | null>(null);
  const [doc, setDoc] = useState<DocumentDetail | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const fail = (e: unknown) => setError(humanMessage(e));
    api<SourceHead>(`/knowledge/${itemId}`).then(setSource, fail);
    api<DocumentDetail>(`/knowledge/${itemId}/documents/${docId}`).then(setDoc, fail);
  }, [itemId, docId]);

  const dimensions = source?.config?.categories ?? [];
  const save = (sectionId: string | null, categories: Categories) => {
    setError("");
    return api(`/knowledge/${itemId}/documents/${docId}/categories`, { method: "PUT", body: { section_id: sectionId, categories } })
      .then(() => api<DocumentDetail>(`/knowledge/${itemId}/documents/${docId}`))
      .then(
        (fresh) => (setDoc(fresh), true),
        (e: unknown) => (setError(humanMessage(e)), false),
      );
  };
  const url = doc ? safeUrl(doc.url) : null;
  const documentDimensions = dimensions.filter((d) => d.level === "document");
  const sectionDimensions = dimensions.filter((d) => d.level !== "document");
  return (
    <Page
      title={doc?.title ?? "…"}
      crumbs={[
        { label: t("nav.knowledge"), to: KNOWLEDGE },
        { label: source?.title ?? "…", to: `${KNOWLEDGE}/${itemId}` },
      ]}
      actions={
        url && (
          <a href={url} target="_blank" rel="noreferrer noopener" className="link inline-flex items-center gap-1 text-sm">
            <ExternalLink size={14} aria-hidden />
            {t("src.doc.open")}
          </a>
        )
      }
    >
      {error && <Alert>{error}</Alert>}
      {doc?.location && <p className="break-all font-mono text-xs text-muted">{doc.location}</p>}
      {doc && documentDimensions.length > 0 && (
        <Card title={t("src.doc.categories")} collapseKey="src.doc_categories" summary={categoryNames(doc.categories).join(", ")}>
          <CategoryEditor name={doc.title} dimensions={documentDimensions} value={doc.categories} onSave={(c) => save(null, c)} />
        </Card>
      )}
      {doc && <RelationsCard key={docId} knowledgeId={itemId} documentId={docId} />}
      {doc?.sections.map((section) => {
        const heading = section.heading_path.join(" > ") || t("src.doc.intro");
        return (
          <Card key={section.id} title={heading} initialCollapsed={false} summary={categoryNames(section.categories).join(", ")}>
            <div className="space-y-3">
              <p className="whitespace-pre-wrap break-words text-sm">{section.text}</p>
              {section.manual && <p className="text-xs text-muted">{t("src.doc.manual")}</p>}
              {sectionDimensions.length > 0 && <CategoryEditor name={heading} dimensions={sectionDimensions} value={section.categories} onSave={(c) => save(section.id, c)} />}
            </div>
          </Card>
        );
      })}
    </Page>
  );
}

const list = (value: string | string[] | undefined): string[] => (Array.isArray(value) ? value : value ? [value] : []);

function CategoryEditor({ name, dimensions, value, onSave }: { name: string; dimensions: CategoryDimension[]; value: Categories; onSave: (next: Categories) => Promise<unknown> }) {
  const t = useT();
  const [draft, setDraft] = useState(value);
  const auto = useAutoSave(draft, () => onSave(draft));
  const base = useRef(value);
  const current = useRef(draft);
  current.current = draft;
  const { accept } = auto;
  // nowa wersja z serwera: przyjmujemy ją, o ile na ekranie nie ma nowszej zmiany
  useEffect(() => {
    if (JSON.stringify(current.current) === JSON.stringify(base.current)) {
      setDraft(value);
      accept(value);
    }
    base.current = value;
  }, [value, accept]);
  const set = (key: string, next: string | string[]) => {
    const copy = { ...draft };
    if (next.length) copy[key] = next;
    else delete copy[key];
    setDraft(copy);
  };
  return (
    <div className="flex flex-wrap items-end gap-3">
      {dimensions.map((d) =>
        d.multi && d.values.length ? (
          <div key={d.key} className="w-full min-w-0 space-y-1">
            <p className="text-sm text-muted">{d.label}</p>
            <ToggleList
              label={`${d.label}: ${name}`}
              items={d.values.map((v) => ({ key: v.value, label: v.value, checked: list(draft[d.key]).includes(v.value) }))}
              onToggle={(key, on) => set(d.key, on ? [...list(draft[d.key]), key] : list(draft[d.key]).filter((x) => x !== key))}
            />
          </div>
        ) : d.values.length ? (
          <div key={d.key} className="min-w-0 space-y-1">
            <p className="text-sm text-muted">{d.label}</p>
            <ChoiceField
              modal
              label={`${d.label}: ${name}`}
              value={list(draft[d.key])[0] ?? ""}
              choices={[{ value: "", label: t("src.categories.none") }, ...d.values.map((v) => ({ value: v.value, label: v.value }))]}
              onChange={(v) => set(d.key, v)}
            />
          </div>
        ) : (
          <InputField key={d.key} label={d.label} value={list(draft[d.key]).join(", ")} onChange={(v) => set(d.key, v)} />
        ),
      )}
      <AutoSaveStatus state={auto.state} onRetry={() => void auto.flush()} />
    </div>
  );
}
