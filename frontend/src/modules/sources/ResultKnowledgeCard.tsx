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
      {data.relations.length > 0 && (
        <section className="space-y-1">
          <h3 className="text-xs text-muted">{t("rel.title")}</h3>
          <ul aria-label={t("rel.title")} className="space-y-2 text-sm">
            {data.relations.map((r) => (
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
