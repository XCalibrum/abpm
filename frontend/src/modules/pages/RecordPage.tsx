// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { Alert, Card, Page } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { useLocalizedPage } from "./localize";
import { RecordSections, type RecordField, type RecordSection } from "./RecordSections";
import type { PageDetail } from "./pagesApi";

interface RecordDetail {
  id: string;
  object: string;
  title: string;
  fields: RecordField[];
  sections: RecordSection[];
}

/**
 * Pełny rekord z osi czasu strony, tylko do odczytu (`/pages/:pageId/records/:componentId/:recordId`). Dostęp jak do
 * strony, więc działa też dla osób bez dostępu do obiektu. Breadcrumb prowadzi z powrotem do strony.
 */
export function PageRecordPage() {
  const t = useT();
  const { pageId = "", componentId = "", recordId = "" } = useParams();
  const [search] = useSearchParams();
  const params = search.get("params") ?? "";
  const [rawPage, setPage] = useState<PageDetail | null>(null);
  const page = useLocalizedPage(rawPage);
  const [record, setRecord] = useState<RecordDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<PageDetail>(`/pages/${pageId}`).then(setPage, () => setPage(null));
    const q = params ? `?params=${encodeURIComponent(params)}` : "";
    api<RecordDetail>(`/pages/${pageId}/components/${componentId}/records/${recordId}${q}`).then(setRecord, (e: unknown) => setError(humanMessage(e)));
  }, [pageId, componentId, recordId, params]);
  return (
    <Page
      title={record?.title || record?.object || t("pages.record_view")}
      crumbs={[
        { label: t("nav.pages"), to: "/pages" },
        { label: page?.name ?? "…", to: `/pages/${pageId}` },
      ]}
    >
      {error && <Alert>{error}</Alert>}
      {!record && !error && <p className="text-sm text-muted">{t("pages.loading")}</p>}
      {record && (
        <Card title={record.object}>
          <div className="space-y-4">
            <RecordSections fields={record.fields} sections={record.sections} wrap />
          </div>
        </Card>
      )}
    </Page>
  );
}
