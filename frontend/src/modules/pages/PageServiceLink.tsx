// SPDX-License-Identifier: LicenseRef-ABPM
/** Odnośnik z edytora strony do jej usługi „Strona” (link publiczny i urządzenia). Gdy jej nie ma, prowadzi do
 *  formularza nowej usługi z wybraną stroną. */
import { Globe } from "lucide-react";
import { useEffect, useState } from "react";
import { LinkButton } from "@/modules/design_system";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";

export function PageServiceLink({ pageId }: { pageId: string }) {
  const t = useT();
  const [serviceId, setServiceId] = useState<string | null>(null);
  useEffect(() => {
    api<{ items: { id: string }[] }>(`/trigger-services?page=${pageId}&limit=1`).then(
      (r) => setServiceId(r.items?.[0]?.id ?? null),
      () => undefined,
    );
  }, [pageId]);
  return (
    <LinkButton to={serviceId ? `/config/triggers/${serviceId}` : `/config/triggers/new?kind=page&page=${pageId}`} variant="ghost">
      <Globe size={14} aria-hidden />
      {t("pages.public.button")}
    </LinkButton>
  );
}
