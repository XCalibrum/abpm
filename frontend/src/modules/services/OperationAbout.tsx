// SPDX-License-Identifier: LicenseRef-ABPM
import { Link } from "react-router-dom";
import { Card } from "@/modules/design_system";
import { useCurrentUser } from "@/modules/shell";
import { useT } from "@/shared/i18n";
import type { Connector } from "./connectors";
import type { Operation, ServiceItem } from "./servicesApi";

function Commands({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null;
  return (
    <div className="space-y-1">
      <p className="text-sm text-muted">{title}</p>
      {items.map((text) => (
        <pre key={text} className="overflow-x-hidden whitespace-pre-wrap break-words rounded-md bg-raised p-2 font-mono text-xs">{text}</pre>
      ))}
    </div>
  );
}

/** Co operacja naprawdę robi: polecenia listy tabel z łącznika albo skąd bierze się treść dowolnego zapytania. */
export function OperationAbout({ service, operation, connector }: { service: ServiceItem; operation: Operation; connector: Connector | undefined }) {
  const t = useT();
  const { can } = useCurrentUser();
  const mode = operation.query?.mode;
  if (!mode) return null;
  return (
    <Card title={t("svc.about")} collapseKey="service.operation.about">
      {mode === "saved" ? (
        <Commands title={t("svc.about.saved")} items={[operation.query?.text ?? ""]} />
      ) : mode === "catalog" ? (
        <>
          <p className="text-sm">{t(connector?.catalog?.length ? "svc.about.catalog.editable" : "svc.about.catalog")}</p>
          <Commands title={t("svc.about.catalog.tables")} items={connector?.commands?.resources ?? []} />
          <Commands title={t("svc.about.catalog.columns")} items={connector?.commands?.describe ?? []} />
          {!!connector?.catalog?.length && can("settings.manage") && (
            <p className="text-sm">
              <Link to="/settings?tab=system" className="link">
                {t("svc.about.catalog.change")}
              </Link>
            </p>
          )}
        </>
      ) : (
        <>
          <p className="text-sm">{t(operation.read_only ? "svc.about.free" : "svc.about.free_write")}</p>
          {connector && <Commands title={t("svc.about.example")} items={[connector.example]} />}
          <p className="text-sm">
            <Link to={`/config/services/${service.id}/operations/new`} className="link">
              {t("svc.about.add_saved")}
            </Link>
          </p>
        </>
      )}
    </Card>
  );
}
