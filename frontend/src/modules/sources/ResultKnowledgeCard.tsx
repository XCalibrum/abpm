// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Card, ProgressIndicator } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { RelationName } from "./RelationList";
import type { Relation } from "./relationsApi";

interface ResultKnowledge {
  documents: { id: string; title: string; knowledge_id: string; knowledge_title: string }[];
  relations: Relation[];
}

/** Sekcja przy wyniku przebiegu: z jaką wiedzą powstał i z czym go powiązano. Bez wiedzy nie ma sekcji. */
export function ResultKnowledgeCard({ runId }: { runId: string }) {
  const t = useT();
  const [data, setData] = useState<ResultKnowledge | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let live = true;
    setData(null);
    setError("");
    api<ResultKnowledge>(`/knowledge-work/${runId}`).then(
      (r) => live && setData(r),
      (e: unknown) => live && setError(humanMessage(e)),
    );
    return () => {
      live = false;
    };
  }, [runId]);
  if (error) return <Alert>{error}</Alert>;
  if (!data) return <ProgressIndicator active />;
  // sam przebieg przypięty do wiedzy: ważne jest dokąd, a nie odnośnik do strony, na której już jesteśmy
  const itself = data.relations.filter((r) => r.kind === "process_run" && r.value === runId);
  const relations = data.relations.filter((r) => !itself.includes(r));
  const total = data.documents.length + data.relations.length;
  if (total === 0) return null;
  return (
    <Card title={t("rel.work")} collapseKey="run.knowledge" summary={String(total)}>
      {data.documents.length > 0 && (
        <section className="space-y-1">
          <h3 className="text-xs text-muted">{t("rel.work.documents")}</h3>
          <ul aria-label={t("rel.work.documents")} className="space-y-1 text-sm">
            {data.documents.map((d) => (
              <li key={d.id} className="break-words">
                <Link to={`/config/knowledge/${d.knowledge_id}/documents/${d.id}`} className="link">
                  {d.title}
                </Link>{" "}
                <span className="text-xs text-muted">{d.knowledge_title}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
      {itself.length > 0 && (
        <section className="space-y-1">
          <h3 className="text-xs text-muted">{t("rel.work.attached")}</h3>
          <ul aria-label={t("rel.work.attached")} className="space-y-1 text-sm">
            {itself.map((r) => (
              <li key={r.id} className="break-words">
                <Link to={`/config/knowledge/${r.knowledge_id}${r.document_id ? `/documents/${r.document_id}` : ""}`} className="link">
                  {r.document_title ?? r.knowledge_title}
                </Link>
                {r.document_title && <span className="text-xs text-muted"> {r.knowledge_title}</span>}
                {r.title && <span className="text-xs text-muted"> {r.title}</span>}
              </li>
            ))}
          </ul>
        </section>
      )}
      {relations.length > 0 && (
        <section className="space-y-1">
          <h3 className="text-xs text-muted">{t("rel.title")}</h3>
          <ul aria-label={t("rel.title")} className="space-y-2 text-sm">
            {relations.map((r) => (
              <li key={r.id}>
                <RelationName item={r} />
                {r.note && <p className="line-clamp-3 whitespace-pre-wrap break-words text-xs">{r.note}</p>}
              </li>
            ))}
          </ul>
        </section>
      )}
    </Card>
  );
}
