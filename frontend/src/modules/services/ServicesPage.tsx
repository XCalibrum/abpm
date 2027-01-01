// SPDX-License-Identifier: LicenseRef-ABPM
import { Globe, KeyRound, Plug, Wrench } from "lucide-react";
import { FolderView, Tile, TileActions, TileIcon } from "@/modules/design_system";
import { api, type Page } from "@/shared/api";
import { useLocale, useT } from "@/shared/i18n";
import { LocalizedText } from "@/shared/LocalizedText";
import { isConnector, say, useConnectors } from "./connectors";
import { SystemBadge } from "./SystemBadge";
import { hostOf, type Environment, type ServiceItem } from "./servicesApi";

export const SERVICES = "/config/services";

/** Rodzaj usługi do filtra: import OpenAPI/Swagger i ręczna definicja to REST, WSDL to SOAP, system z dodatku (np. baza danych) osobno, reszta to brokery. */
export const serviceKind = (format: string) => (format === "wsdl" ? "soap" : format === "kafka" || format === "rabbitmq" ? format : format === "connector" ? "system" : "rest");

export function ServicesPage() {
  const t = useT();
  const locale = useLocale();
  const connectors = useConnectors();
  return (
    <FolderView<ServiceItem>
      base={SERVICES}
      scope="services"
      transfer="service"
      title={t("nav.services")}
      emptyIcon={Plug}
      emptyText={t("empty.services")}
      searchLabel={t("svc.search")}
      kinds={{
        of: (s) => (isConnector(s) && connectors?.some((c) => c.id === s.settings.connector) ? s.settings.connector! : serviceKind(s.format)),
        options: [
          { value: "rest", label: "REST" },
          { value: "soap", label: "SOAP" },
          { value: "kafka", label: t("trigger.kind.kafka") },
          { value: "rabbitmq", label: t("trigger.kind.rabbitmq") },
          ...(connectors ?? []).map((c) => ({ value: c.id, label: say(c.label, locale) })),
          { value: "system", label: t("svc.source.system") },
        ],
      }}
      newItem={{ to: `${SERVICES}/new`, label: t("svc.add") }}
      fetchItems={(scope) => api<Page<ServiceItem>>(`/services?limit=100${scope === "all" ? "" : `&scope=${scope}`}`).then((r) => r.items)}
      idOf={(s) => s.id}
      nameOf={(s) => s.name}
      folderOf={(s) => s.folder_id}
      metaPath={(s) => `/services/${s.id}`}
      renderTile={(s, { dnd, reload, fail }) => (
        <Tile
          to={`${SERVICES}/${s.id}`}
          mark={<TileIcon icon={Plug} of={{ kind: "service", id: s.id }} />}
          title={<LocalizedText refKey={`service:${s.id}:name`} fallback={s.name} />}
          subtitle={hostOf(s.base_url)}
          dnd={dnd}
          audit={s}
          action={<TileActions sharing={{ visibility: s.visibility, path: `/services/${s.id}`, onChanged: reload }} editTo={`${SERVICES}/${s.id}`} name={s.name} deletePath={`/services/${s.id}`} deleteTitle={t("svc.delete_title")} deleteMessage={t("svc.delete_confirm", { name: s.name })} onDeleted={reload} onError={fail} />}
          meta={[
            <SystemBadge key="system" service={s} connectors={connectors} />,
            <EnvironmentBadge key="env" environment={s.settings.mock ? "local" : s.settings.active_environment} />,
            <>
              <Wrench size={12} aria-hidden />
              {t("svc.op_count", { count: s.enabled_count })}
            </>,
            s.credential_id ? (
              <>
                <KeyRound size={12} aria-hidden />
                {t("svc.has_credential")}
              </>
            ) : (
              <>
                <Globe size={12} aria-hidden />
                {t("svc.cred.none")}
              </>
            ),
          ]}
        />
      )}
    />
  );
}

const BADGE = {
  local: "border-border bg-raised text-muted",
  test: "border-warning/50 bg-warning/10 text-warning",
  integration: "border-warning/50 bg-warning/10 text-warning",
  preproduction: "border-danger/50 bg-danger/10 text-danger",
  production: "border-danger bg-danger text-bg",
};

export function EnvironmentBadge({ environment }: { environment: "local" | Environment }) {
  const t = useT();
  return (
    <span data-environment={environment} className={`rounded border px-1.5 py-px text-[11px] font-semibold uppercase tracking-wide ${BADGE[environment]}`}>
      {t(`svc.environment.${environment}`)}
    </span>
  );
}
