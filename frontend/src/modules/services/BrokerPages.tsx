// SPDX-License-Identifier: LicenseRef-ABPM
import { Rabbit, Radio, Send, ShieldCheck, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button, Card, ConfirmDialog, FormPage, InputField, Segmented, Switch, TextArea, TextField, Editing } from "@/modules/design_system";
import { AdvancedOnly } from "@/modules/shell";
import { api, ApiError, humanMessage, type ApiIssue, type Page } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { CredentialPicker } from "./CredentialPicker";
import type { Credential } from "./credentialKinds";
import { slugifyOperation } from "./ServiceOperationFormPage";
import { EffectClassField } from "./EffectClassField";
import { HoldField, holdMinutes } from "./HoldField";
import type { BrokerKind, BrokerSettings, EffectClass, ServiceItem } from "./servicesApi";

const SERVICES = "/config/services";
export const BROKER_FORMATS: string[] = ["kafka", "rabbitmq"];
export const isBroker = (svc: Pick<ServiceItem, "format"> | null | undefined): boolean => !!svc && BROKER_FORMATS.includes(svc.format);
const BROKER_CREDENTIALS = ["basic", "bearer", "oauth2_client_credentials", "oauth2_jwt"];
const SASL = ["PLAIN", "SCRAM-SHA-256", "SCRAM-SHA-512"] as const;
type Sasl = (typeof SASL)[number];
export const BROKER_ICON = { kafka: Radio, rabbitmq: Rabbit };

function useBrokerCredentials(): Credential[] {
  const [creds, setCreds] = useState<Credential[]>([]);
  useEffect(() => {
    api<Page<Credential>>("/credentials?limit=100").then(
      (r) => setCreds(r.items.filter((c) => BROKER_CREDENTIALS.includes(c.kind))),
      () => setCreds([]),
    );
  }, []);
  return creds;
}

/** Nowa usługa publikująca do tematu albo kolejki (`/config/services/new-broker`). Nazwa tematu albo kolejki od razu
 *  zakłada operację publikacji (narzędzie), po zapisie ekran usługi. */
export function BrokerServicePage() {
  const t = useT();
  const navigate = useNavigate();
  const creds = useBrokerCredentials();
  const [kind, setKind] = useState<BrokerKind>("kafka");
  const [name, setName] = useState("");
  const [address, setAddress] = useState("");
  const [destination, setDestination] = useState("");
  const [tls, setTls] = useState(false);
  const [ca, setCa] = useState("");
  const [credential, setCredential] = useState<string | null>(null);
  const [sasl, setSasl] = useState<Sasl>("PLAIN");
  const [errors, setErrors] = useState<string[]>([]);
  const [issues, setIssues] = useState<ApiIssue[]>([]);
  const [busy, setBusy] = useState(false);
  const login = creds.find((c) => c.id === credential)?.kind === "basic";

  const submit = async () => {
    setBusy(true);
    try {
      const svc = await api<ServiceItem>("/services", {
        method: "POST",
        body: { name: name.trim(), base_url: address.trim(), credential_id: credential, broker: { kind, destination: destination.trim(), tls, ca_pem: tls && ca.trim() ? ca : null, sasl_mechanism: login ? sasl : "PLAIN" } },
      });
      navigate(`${SERVICES}/${svc.id}`, { replace: true });
    } catch (e) {
      setIssues(e instanceof ApiError ? e.issues : []);
      setErrors([humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };
  const field = (path: string) => issues.find((i) => i.path === path)?.message;

  return (
    <FormPage title={t("svc.broker.new")} submitLabel={t("agent.create")} crumbs={[{ label: t("nav.services"), to: SERVICES }]} cancelTo={SERVICES} onSubmit={submit} busy={busy} errors={errors}>
      <Segmented<BrokerKind> label={t("svc.broker.kind")} value={kind} onChange={setKind} options={[{ value: "kafka", label: t("svc.broker.kind.kafka"), icon: Radio }, { value: "rabbitmq", label: t("svc.broker.kind.rabbitmq"), icon: Rabbit }]} />
      <InputField label={t("svc.name")} value={name} onChange={setName} required error={field("name")} />
      <InputField label={t(`svc.broker.address.${kind}`)} value={address} onChange={setAddress} required placeholder={kind === "kafka" ? "broker1:9092,broker2:9092" : "amqps://mq.example.com/vhost"} error={field("base_url")} />
      <InputField label={t(`svc.broker.destination.${kind}`)} value={destination} onChange={setDestination} required placeholder="zamowienia" error={field("broker.destination")} />
      <p className="flex items-center gap-2 text-xs text-muted">
        <Send size={12} aria-hidden />
        {t("svc.broker.destination_hint")}
      </p>
      <BrokerSecurity kind={kind} tls={tls} ca={ca} onTls={setTls} onCa={setCa} />
      <CredentialPicker label={t("svc.broker.credential")} value={credential} creds={creds} onChange={setCredential} />
      {kind === "kafka" && login && <Segmented<Sasl> label={t("trigger.kafka.mechanism")} value={sasl} onChange={setSasl} options={SASL.map((m) => ({ value: m, label: m }))} />}
    </FormPage>
  );
}

function BrokerSecurity({ kind, tls, ca, onTls, onCa }: { kind: BrokerKind; tls: boolean; ca: string; onTls: (on: boolean) => void; onCa: (pem: string) => void }) {
  const t = useT();
  return (
    <>
      <Switch label={t("trigger.kafka.tls")} checked={tls} onChange={onTls} />
      {kind === "kafka" && tls && <TextArea label={t("trigger.kafka.ca")} value={ca} onChange={onCa} rows={4} mono placeholder="-----BEGIN CERTIFICATE-----" />}
    </>
  );
}

/** Ustawienia połączenia usługi brokera na ekranie usługi: TLS, CA i mechanizm SASL. */
export function BrokerSettingsCard({ svc, onSave }: { svc: ServiceItem; onSave: (broker: BrokerSettings) => void }) {
  const t = useT();
  const broker = svc.settings.broker ?? { kind: svc.format as BrokerKind, tls: false, sasl_mechanism: "PLAIN" };
  const kind = broker.kind;
  return (
    <Card title={t("svc.broker.security")} icon={ShieldCheck} collapseKey="service.broker">
      <Switch label={t("trigger.kafka.tls")} checked={broker.tls} onChange={(tls) => onSave({ ...broker, tls })} />
      {kind === "kafka" && broker.tls && <TextField label={t("trigger.kafka.ca")} value={broker.ca_pem ?? ""} onCommit={(ca_pem) => onSave({ ...broker, ca_pem: ca_pem.trim() || null })} />}
      {kind === "kafka" && svc.credential_id && <Segmented<Sasl> label={t("trigger.kafka.mechanism")} value={(broker.sasl_mechanism as Sasl) ?? "PLAIN"} onChange={(sasl_mechanism) => onSave({ ...broker, sasl_mechanism })} options={SASL.map((m) => ({ value: m, label: m }))} />}
    </Card>
  );
}

const DEFAULT_PUBLISH = "publikuj";
const publishTitle = (destination: string) => `Wyślij do ${destination}`;

/** Nazwa tematu albo kolejki na ekranie usługi: zmienia miejsce docelowe operacji publikacji (domyślnej `publikuj`
 *  albo pierwszej), a bez operacji zakłada `publikuj`. Tytuł „Wyślij do…” idzie za nazwą, jeśli nie był zmieniony. */
export function BrokerDestinationField({ svc, onSaved, onError }: { svc: ServiceItem; onSaved: () => void; onError: (message: string) => void }) {
  const t = useT();
  const kind = svc.format as BrokerKind;
  const ops = (svc.operations ?? []).filter((o) => o.broker);
  const op = ops.find((o) => o.name === DEFAULT_PUBLISH) ?? ops[0];
  const current = op?.broker ? (kind === "kafka" ? op.broker.topic : op.broker.routing_key) : "";
  const save = async (value: string) => {
    const destination = value.trim();
    if (!destination || destination === current) return;
    const where = kind === "kafka" ? { topic: destination } : { routing_key: destination };
    try {
      if (op?.broker) {
        const title = !op.title || op.title === publishTitle(current) ? publishTitle(destination) : op.title;
        await api(`/services/${svc.id}/operations/${op.name}`, {
          method: "PUT",
          body: { title, description: op.description, protocol: op.protocol, broker: { ...op.broker, ...where }, body_schema: op.body_schema, effect_class: op.effect_class ?? "unknown", hold_minutes: op.hold_minutes ?? 0, enabled: op.enabled, control: op.control ?? {} },
        });
      } else {
        const broker = { topic: "", exchange: "", routing_key: "", key_field: "", headers: {}, ...where };
        await api(`/services/${svc.id}/operations`, {
          method: "POST",
          body: { name: DEFAULT_PUBLISH, operation: { title: publishTitle(destination), protocol: kind === "kafka" ? "kafka" : "amqp", broker } },
        });
      }
      onSaved();
    } catch (e) {
      onError(humanMessage(e));
    }
  };
  return <TextField label={t(`svc.broker.destination.${kind}`)} value={current} onCommit={(v) => void save(v)} />;
}

/** Przykład wiadomości → schemat JSON (typy pól, wszystkie pola przykładu wymagane, przykład zostaje w `examples`). */
export function schemaFromExample(value: unknown, root = true): Record<string, unknown> {
  const base = (v: unknown): Record<string, unknown> => {
    if (Array.isArray(v)) return v.length ? { type: "array", items: schemaFromExample(v[0], false) } : { type: "array" };
    if (v !== null && typeof v === "object") {
      const entries = Object.entries(v as Record<string, unknown>);
      return { type: "object", properties: Object.fromEntries(entries.map(([k, x]) => [k, schemaFromExample(x, false)])), required: entries.map(([k]) => k) };
    }
    if (typeof v === "number") return { type: Number.isInteger(v) ? "integer" : "number" };
    if (typeof v === "boolean") return { type: "boolean" };
    return { type: "string" };
  };
  const schema = base(value);
  return root ? { ...schema, examples: [value] } : schema;
}

const headersText = (h: Record<string, string> | undefined) =>
  Object.entries(h ?? {})
    .map(([k, v]) => `${k}: ${v}`)
    .join("\n");
function parseHeaders(text: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const line of text.split("\n")) {
    const at = line.indexOf(":");
    if (at > 0) out[line.slice(0, at).trim()] = line.slice(at + 1).trim();
  }
  return out;
}

/** Operacja publikacji usługi brokera (nowa albo zmiana): dokąd (temat albo exchange i routing key), klucz wiadomości,
 *  stałe nagłówki i przykład wiadomości, z którego powstaje schemat argumentu `body` narzędzia agenta. */
export function BrokerOperationForm({ service, operation }: { service: ServiceItem; operation: string | null }) {
  const t = useT();
  const navigate = useNavigate();
  const kind = service.format as BrokerKind;
  const existing = operation ? service.operations?.find((o) => o.name === operation) : undefined;
  const [title, setTitle] = useState(existing?.title ?? "");
  const [identifier, setIdentifier] = useState(existing?.name ?? "");
  const [description, setDescription] = useState(existing?.description ?? "");
  const [topic, setTopic] = useState(existing?.broker?.topic ?? "");
  const [exchange, setExchange] = useState(existing?.broker?.exchange ?? "");
  const [routingKey, setRoutingKey] = useState(existing?.broker?.routing_key ?? "");
  const [keyField, setKeyField] = useState(existing?.broker?.key_field ?? "");
  const [headers, setHeaders] = useState(headersText(existing?.broker?.headers));
  const initialExample = (existing?.body_schema?.examples as unknown[] | undefined)?.[0];
  const [example, setExample] = useState(initialExample === undefined ? "" : JSON.stringify(initialExample, null, 2));
  const [schema, setSchema] = useState(existing?.body_schema && initialExample === undefined ? JSON.stringify(existing.body_schema, null, 2) : "");
  const [effectClass, setEffectClass] = useState<EffectClass>(existing?.effect_class ?? "unknown");
  const [hold, setHold] = useState(existing?.hold_minutes ? String(existing.hold_minutes) : "");
  const [errors, setErrors] = useState<string[]>(operation && !existing ? [t("errors.not_found")] : []);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const back = `${SERVICES}/${service.id}`;

  const submit = async () => {
    let bodySchema: Record<string, unknown> | null = null;
    try {
      if (schema.trim()) bodySchema = JSON.parse(schema) as Record<string, unknown>;
      else if (example.trim()) bodySchema = schemaFromExample(JSON.parse(example));
    } catch {
      setErrors([t("svc.broker.bad_json")]);
      return false;
    }
    const name = identifier.trim() || slugifyOperation(title);
    const body = {
      title: title.trim(),
      description: description.trim(),
      protocol: kind === "kafka" ? "kafka" : "amqp",
      broker: { topic: topic.trim(), exchange: exchange.trim(), routing_key: routingKey.trim(), key_field: keyField.trim(), headers: parseHeaders(headers) },
      body_schema: bodySchema,
      effect_class: effectClass,
      hold_minutes: holdMinutes(hold, effectClass),
      enabled: existing?.enabled ?? true,
      control: existing?.control ?? {},
    };
    setBusy(true);
    try {
      if (existing) await api(`/services/${service.id}/operations/${existing.name}`, { method: "PUT", body });
      else {
        await api(`/services/${service.id}/operations`, { method: "POST", body: { name, operation: body } });
        navigate(back, { replace: true });
      }
      setErrors([]);
      return true;
    } catch (e) {
      setErrors([humanMessage(e)]);
      return false;
    } finally {
      setBusy(false);
    }
  };
  const remove = async () => {
    try {
      await api(`/services/${service.id}/operations/${existing?.name}`, { method: "DELETE" });
      navigate(back, { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
      setDeleting(false);
    }
  };

  return (
    <FormPage
      title={existing ? existing.title : t("svc.broker.operation_new")}
      crumbs={[
        { label: t("nav.services"), to: SERVICES },
        { label: service.name, to: back },
      ]}
      cancelTo={back}
      onSubmit={submit}
      autoSave={existing ? [title, description, topic, exchange, routingKey, keyField, headers, example, schema, effectClass, hold] : undefined}
      submitLabel={existing ? undefined : t("agent.create")}
      busy={busy}
      errors={errors}
      extraActions={
        existing ? (
          <Editing><Button variant="ghost" aria-label={t("svc.operation.delete")} onClick={() => setDeleting(true)}>
            <Trash2 size={14} aria-hidden />
          </Button></Editing>
        ) : undefined
      }
    >
      <InputField label={t("svc.operation.title")} value={title} onChange={setTitle} required placeholder={t("svc.broker.title_placeholder")} />
      <AdvancedOnly>{!existing && <InputField label={t("svc.operation.identifier")} value={identifier} onChange={setIdentifier} placeholder={slugifyOperation(title) || "wyslij_zamowienie"} />}</AdvancedOnly>
      <TextArea label={t("svc.operation.description")} value={description} onChange={setDescription} rows={2} />
      {kind === "kafka" ? (
        <InputField label={t("svc.broker.destination.kafka")} value={topic} onChange={setTopic} required />
      ) : (
        <>
          <InputField label={t(exchange.trim() ? "svc.broker.routing_key" : "svc.broker.destination.rabbitmq")} value={routingKey} onChange={setRoutingKey} required={!exchange.trim()} />
          <AdvancedOnly>
            <InputField label={t("svc.broker.exchange")} value={exchange} onChange={setExchange} placeholder={t("svc.broker.exchange_default")} />
          </AdvancedOnly>
        </>
      )}
      <InputField label={t("svc.broker.key_field")} value={keyField} onChange={setKeyField} placeholder="order.id" />
      <EffectClassField value={effectClass} onChange={setEffectClass} />
      {effectClass === "irreversible" && <HoldField value={hold} onChange={setHold} />}
      <TextArea label={t("svc.broker.example")} value={example} onChange={setExample} rows={8} mono placeholder={'{\n  "id": "Z-1",\n  "items": []\n}'} />
      <AdvancedOnly>
        <TextArea label={t("svc.broker.schema")} value={schema} onChange={setSchema} rows={6} mono />
        <TextArea label={t("svc.broker.headers")} value={headers} onChange={setHeaders} rows={2} mono placeholder="x-source: abpm" />
      </AdvancedOnly>
      <p className="flex items-center gap-2 text-xs text-muted">
        <Send size={12} aria-hidden />
        {t("svc.broker.agent_hint")}
      </p>
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("svc.operation.delete")} message={t("svc.operation.delete_confirm", { name: existing?.title ?? "" })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </FormPage>
  );
}
