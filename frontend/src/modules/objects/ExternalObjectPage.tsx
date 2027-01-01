// SPDX-License-Identifier: LicenseRef-ABPM
import { Database } from "lucide-react";
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Alert, Card, EmptyState, FormPage, InputField, LinkButton, Page, PickerChoiceField, ProgressIndicator, ToggleList, type PickerSource } from "@/modules/design_system";
import { useConnectors } from "@/modules/services/connectors";
import { useObjectMethods } from "@/modules/services/interfaces";
import type { ServiceItem } from "@/modules/services/servicesApi";
import { api, ApiError, humanMessage, type ApiIssue } from "@/shared/api";
import { textField, useAssistantForm } from "@/shared/assistantForm";
import { useT } from "@/shared/i18n";
import { emptySource, type External, type SourcePreview } from "./external";
import { SourceFields, useService } from "./SourceFields";

const BASE = "/config/objects";
const SERVICES: PickerSource<ServiceItem> = { path: "/services?format=object_source", folderScope: "services", toItem: (s) => ({ id: s.id, label: s.name, folder_id: s.folder_id }) };

/**
 * Nowy obiekt zewnętrzny (`/config/objects/new-external`): usługa, tabela albo zapytanie, klucz, prawa zapisu i pola
 * z kolumn. Po zapisie otwiera się edytor obiektu, w którym poprawia się etykiety i typy pól.
 */
export function ExternalObjectPage() {
  const t = useT();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const connectors = useConnectors();
  const methods = useObjectMethods();
  // źródłem jest system z dodatku albo zwykła usługa z kompletnym interfejsem
  const sources = connectors && methods ? connectors.length + methods.length : null;
  const [name, setName] = useState("");
  const [source, setSource] = useState<External>(() => emptySource(""));
  const [found, setFound] = useState<SourcePreview | null>(null);
  const [skipped, setSkipped] = useState<string[]>([]);
  const [issues, setIssues] = useState<ApiIssue[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const { service, error: missing } = useService(source.service_id);
  const folder = params.get("folder");
  const back = folder ? `${BASE}?folder=${folder}` : BASE;
  const crumbs = [{ label: t("nav.objects"), to: BASE }];

  // usługę i tabelę wybiera człowiek w oknach
  useAssistantForm(sources ? { fields: [textField("name", t("obj.name"), name, setName, { required: true })] } : null);
  if (sources === null) return <ProgressIndicator active />;
  if (!sources)
    return (
      <Page title={t("obj.ext.new")} crumbs={crumbs}>
        <EmptyState icon={Database} text={t("svc.connector.none")} action={<LinkButton to="/settings?tab=addons">{t("svc.connector.addons")}</LinkButton>} />
      </Page>
    );

  const fields = (found?.fields ?? []).filter((f) => !skipped.includes(f.key));
  const submit = async () => {
    const problem = !source.service_id ? "obj.ext.pick_service" : !found ? "obj.ext.source_needed" : !source.key.length ? "obj.ext.key_needed" : !fields.length ? "obj.ext.fields_needed" : null;
    if (problem) return setErrors([t(problem)]);
    setBusy(true);
    setErrors([]);
    setIssues([]);
    try {
      const created = await api<{ id: string }>("/objects", { method: "POST", body: { name: name.trim(), fields, external: source } });
      if (folder) await api(`/objects/${created.id}/meta`, { method: "PATCH", body: { folder_id: folder } });
      navigate(`${BASE}/${created.id}`, { replace: true });
    } catch (e) {
      setIssues(e instanceof ApiError ? e.issues : []);
      setErrors([humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <FormPage
      title={t("obj.ext.new")}
      crumbs={crumbs}
      cancelTo={back}
      onSubmit={submit}
      submitLabel={t("agent.create")}
      busy={busy}
      errors={errors}
      below={
        found && (
          <Card title={t("obj.fields")} info={t("obj.ext.fields_info")} collapseKey="object.external.fields">
            <ToggleList
              label={t("obj.fields")}
              items={found.fields.map((f) => ({ key: f.key, label: f.label, detail: `${f.column} · ${t(`obj.type.${f.type}`)}`, checked: !skipped.includes(f.key) }))}
              onToggle={(key, on) => setSkipped((all) => (on ? all.filter((k) => k !== key) : [...all, key]))}
            />
            {found.columns.length > found.fields.length && <p className="text-xs text-muted">{t("obj.ext.fields_limit", { shown: found.fields.length, total: found.columns.length })}</p>}
          </Card>
        )
      }
    >
      <InputField label={t("obj.name")} value={name} onChange={setName} required error={issues.find((i) => i.path === "name")?.message} />
      <div className="space-y-1">
        <p className="text-sm text-muted">{t("obj.ext.service")}</p>
        <PickerChoiceField<ServiceItem>
          label={t("obj.ext.service")}
          labelHidden
          modalOnly
          noneLabel={t("obj.ext.pick_service")}
          source={SERVICES}
          value={source.service_id || null}
          currentLabel={service?.name}
          empty={<LinkButton to="/config/services/new-system">{t("svc.connector.new")}</LinkButton>}
          onChange={(id) => {
            if (id === source.service_id) return;
            setSource(emptySource(id));
            setFound(null);
            setSkipped([]);
            setErrors([]);
          }}
        />
      </div>
      {missing && <Alert>{missing}</Alert>}
      <ProgressIndicator active={!!source.service_id && !service && !missing} />
      {service && (
        <SourceFields
          key={service.id}
          service={service}
          value={source}
          columns={found?.columns ?? []}
          onChange={(next, seen) => {
            setSource(next);
            if (!seen) return;
            setFound(seen);
            setSkipped([]);
            setName((now) => now || service.interfaces?.find((i) => i.id === next.resource)?.name || next.resource.split(".").pop() || "");
          }}
        />
      )}
    </FormPage>
  );
}
