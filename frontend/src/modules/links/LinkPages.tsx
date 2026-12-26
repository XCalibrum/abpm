// SPDX-License-Identifier: LicenseRef-ABPM
/** Ekrany adresu: skrót czeka na serwer albo nie ma takiej strony (brak i brak dostępu wyglądają tak samo). */
import { SearchX } from "lucide-react";
import { EmptyState, LinkButton, Page, ProgressIndicator } from "@/modules/design_system";
import { useT } from "@/shared/i18n";

export function PendingLinkPage() {
  return <ProgressIndicator active blocking />;
}

export function MissingLinkPage() {
  const t = useT();
  return (
    <Page title={t("links.missing.title")}>
      <EmptyState icon={SearchX} text={t("links.missing.text")} action={<LinkButton to="/">{t("links.missing.home")}</LinkButton>} />
    </Page>
  );
}
