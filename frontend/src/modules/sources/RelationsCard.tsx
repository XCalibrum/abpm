// SPDX-License-Identifier: LicenseRef-ABPM
import { Plus } from "lucide-react";
import { useState } from "react";
import { Card, LinkButton } from "@/modules/design_system";
import { useCurrentUser } from "@/modules/shell/CurrentUser";
import { useT } from "@/shared/i18n";
import { RelationList } from "./RelationList";

/** Sekcja „Powiązania” przy źródle albo przy jednym dokumencie. */
export function RelationsCard({ knowledgeId, documentId }: { knowledgeId: string; documentId?: string }) {
  const t = useT();
  const { can } = useCurrentUser();
  const [total, setTotal] = useState<number | null>(null);
  const path = `/knowledge/${knowledgeId}/relations${documentId ? `?document_id=${encodeURIComponent(documentId)}` : ""}`;
  return (
    <Card
      title={t("rel.title")}
      info={t("rel.info")}
      collapseKey="src.relations"
      summary={total === null ? undefined : String(total)}
      actions={
        can("agent.run") && (
          <LinkButton variant="ghost" to={`/config/knowledge/${knowledgeId}/relations/new${documentId ? `?document=${encodeURIComponent(documentId)}` : ""}`}>
            <Plus size={14} aria-hidden />
            {t("rel.add")}
          </LinkButton>
        )
      }
    >
      <RelationList path={path} onTotal={setTotal} />
    </Card>
  );
}
