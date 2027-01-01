// SPDX-License-Identifier: LicenseRef-ABPM
import { Database, Globe, Radio } from "lucide-react";
import { useLocale, useT } from "@/shared/i18n";
import { isConnector, say, type Connector } from "./connectors";
import { isBroker } from "./BrokerPages";
import type { ServiceItem } from "./servicesApi";

/** Nazwa systemu usługi: z dodatku (np. PostgreSQL), broker albo rodzaj API. Dodatek wyłączony zostawia swój identyfikator. */
export function systemName(s: Pick<ServiceItem, "format" | "settings">, connectors: Connector[] | null, locale: string, t: (key: string) => string): string {
  if (isConnector(s)) {
    const id = s.settings.connector ?? "";
    const found = connectors?.find((c) => c.id === id);
    return found ? say(found.label, locale) : id.split(".").pop() || t("svc.source.system");
  }
  if (isBroker(s)) return t(`trigger.kind.${s.format}`);
  return s.format === "wsdl" ? "SOAP" : "REST";
}

export function SystemBadge({ service, connectors }: { service: Pick<ServiceItem, "format" | "settings">; connectors: Connector[] | null }) {
  const t = useT();
  const locale = useLocale();
  const Icon = isConnector(service) ? Database : isBroker(service) ? Radio : Globe;
  return (
    <span title={t("svc.system")} className="inline-flex w-fit shrink-0 items-center gap-1.5 rounded-full border border-accent/50 bg-accent/10 px-2.5 py-0.5 text-xs font-medium text-accent">
      <Icon size={12} aria-hidden />
      {systemName(service, connectors, locale, t)}
    </span>
  );
}
