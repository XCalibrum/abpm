// SPDX-License-Identifier: LicenseRef-ABPM
import { Card, Page } from "@/modules/design_system";
import { useT } from "@/shared/i18n";
import { RelationList } from "./RelationList";

/** Od elementu do wiedzy: powiązania ze wszystkich źródeł, które widzi użytkownik. */
export function RelationsSearchPage() {
  const t = useT();
  return (
    <Page title={t("rel.title")} crumbs={[{ label: t("nav.knowledge"), to: "/config/knowledge" }]}>
      <Card title={t("rel.title")} collapseKey="src.relations_search">
        <RelationList path="/knowledge-relations" global />
      </Card>
    </Page>
  );
}
