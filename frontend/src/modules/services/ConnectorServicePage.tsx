// SPDX-License-Identifier: LicenseRef-ABPM
import { Database } from "lucide-react";
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ChoiceField, EmptyState, FormPage, InputField, LinkButton, Page as PageLayout, ProgressIndicator } from "@/modules/design_system";
import { api, ApiError, humanMessage, type ApiIssue } from "@/shared/api";
import { choiceField, textField, useAssistantForm } from "@/shared/assistantForm";
import { useLocale, useT } from "@/shared/i18n";
import { ConnectorFields } from "./ConnectorFields";
import { isComplete, say, useConnectors, withDefaults, type Options } from "./connectors";
import { CredentialPicker } from "./CredentialPicker";
import type { ServiceItem } from "./servicesApi";

const SERVICES = "/config/services";

/** Nowa usługa systemu z dodatku, np. bazy danych (`/config/services/new-system`). Po zapisie ekran usługi. */
export function ConnectorServicePage() {
  const t = useT();
  const locale = useLocale();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const connectors = useConnectors();
  const [id, setId] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [options, setOptions] = useState<Options>({});
  const [credential, setCredential] = useState<string | null>(null);
  const [issues, setIssues] = useState<ApiIssue[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const crumbs = [{ label: t("nav.services"), to: SERVICES }];

  const chosen = connectors?.find((c) => c.id === (id ?? (connectors.length === 1 ? connectors[0]!.id : null)));
  const choose = (next: string) => {
    setId(next);
    setOptions({});
    setCredential(null);
    setIssues([]);
    setErrors([]);
  };
  // adres systemu i poświadczenie wybiera człowiek
  useAssistantForm(
    connectors?.length
      ? {
          fields: [
            choiceField("system", t("svc.connector.system"), chosen?.id ?? null, connectors.map((c) => ({ value: c.id, label: say(c.label, locale) })), choose),
            chosen && textField("name", t("svc.name"), name, setName, { required: true }),
          ],
        }
      : null,
  );
  if (!connectors) return <ProgressIndicator active />;
  if (!connectors.length)
    return (
      <PageLayout title={t("svc.connector.new")} crumbs={crumbs}>
        <EmptyState icon={Database} text={t("svc.connector.none")} action={<LinkButton to="/settings?tab=addons">{t("svc.connector.addons")}</LinkButton>} />
      </PageLayout>
    );
  const values = chosen ? withDefaults(chosen.fields, options) : {};
  const issueAt = (path: string) => issues.find((i) => i.path === path)?.message;

  const submit = async () => {
    if (!chosen) return setErrors([t("svc.connector.choose")]);
    if (!isComplete(chosen.fields, values)) return setErrors([t("svc.connector.incomplete")]);
    if (chosen.credential_required && !credential) return setErrors([t("svc.connector.credential_needed")]);
    setBusy(true);
    setErrors([]);
    setIssues([]);
    try {
      const svc = await api<ServiceItem>("/services", { method: "POST", body: { name: name.trim(), credential_id: credential, connector: { id: chosen.id, options: values } } });
      const folder = params.get("folder");
      if (folder) await api(`/services/${svc.id}/meta`, { method: "PATCH", body: { folder_id: folder } });
      navigate(`${SERVICES}/${svc.id}`, { replace: true });
    } catch (e) {
      setIssues(e instanceof ApiError ? e.issues : []);
      setErrors([humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <FormPage title={t("svc.connector.new")} submitLabel={t("agent.create")} crumbs={crumbs} cancelTo={SERVICES} onSubmit={submit} busy={busy} errors={errors}>
      <ChoiceField
        label={t("svc.connector.system")}
        value={chosen?.id ?? null}
        buttonLabel={t("svc.connector.choose")}
        choices={connectors.map((c) => ({ value: c.id, label: say(c.label, locale) }))}
        onChange={choose}
      />
      {chosen && (
        <>
          <InputField label={t("svc.name")} value={name} onChange={setName} required error={issueAt("name")} />
          <ConnectorFields fields={chosen.fields} value={values} onChange={setOptions} errorAt={(key) => issueAt(`options.${key}`)} />
          {chosen.credentials.length > 0 && <CredentialPicker label={t("svc.broker.credential")} value={credential} kinds={chosen.credentials} onChange={setCredential} error={issueAt("credential_id")} />}
        </>
      )}
    </FormPage>
  );
}
