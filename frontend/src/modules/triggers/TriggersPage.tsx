// SPDX-License-Identifier: LicenseRef-ABPM
import { flagField, textField, useAssistantForm } from "@/shared/assistantForm";
import type { AuditInfo } from "@/modules/design_system";
import { AlertTriangle, CalendarClock, DatabaseZap, ClipboardList, FileCode2, Globe, ListOrdered, Play, RefreshCw, Radio, Rabbit, Send, Square, Cable, Trash2, Users, Webhook, Zap } from "lucide-react";
import { useCallback, useEffect, useId, useState, type MouseEvent, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Alert, Button, Card, PickerChoiceField, ProgressIndicator, type PickerSource, ConfirmDialog, FolderView, FormPage, InfoTip, InputField, LinkButton, Page, RelatedList, Segmented, Switch, TextArea, Tile, TileActions, TileIcon, IconField, type ListFilter, type PagedItems, MultiSegmented, Editing } from "@/modules/design_system";
import { splitValues } from "@/shared/filterValues";
import { AddonSlot, useAddons, type TriggerDraft } from "@/modules/addons";
import { addonIcon } from "@/modules/shell";
import { AdvancedOnly, useCurrentUser } from "@/modules/shell";
import { PageServicePage } from "@/modules/pages/PublicLink";
import type { PageSummary } from "@/modules/pages/pagesApi";
import { CredentialPicker, useSelectedCredential } from "@/modules/services/CredentialPicker";
import type { Credential } from "@/modules/services/credentialKinds";
import { api, ApiError, humanMessage, type ApiIssue } from "@/shared/api";
import { useLocale, useT } from "@/shared/i18n";
import { EventsPanel, EventStatsLine, formatTime, STATUS_LOOK, type EventStats, type TriggerEvent } from "./TriggerEvents";
import { TriggerSample, type TriggerSampleValue } from "./TriggerSample";
import { SoapContract, soapConfig, soapState, type SoapContractValue } from "./SoapContract";
import { formConfig, FormTriggerBuilder, FormTriggerFields, FormTriggerProcess, FormThemeField, FormAccessFields, formState, type FormAccess, type FormChannels, type FormTriggerState } from "./FormTrigger";
import { CronField, ScheduleCountdown, SchedulePanel, type ScheduleInfo } from "./ScheduleTrigger";
import { webhookConfig, WebhookOptions, webhookState, type WebhookConfig } from "./WebhookOptions";

const BASE = "/config/triggers";
const BROKER_CREDENTIALS = ["basic", "bearer", "oauth2_client_credentials", "oauth2_jwt"];

const listens = (kind: TriggerKind) => kind === "kafka" || kind === "rabbitmq" || kind === "addon";

/** `addon`: zdarzenia daje dodatek (np. urządzenie w UDM). Pola źródła w formularzu daje dodatek. */
/** `record`: usługę zakłada obiekt zewnętrzny z polem daty zmiany, odpytuje go co kilka minut. */
export type TriggerKind = "webhook" | "soap" | "kafka" | "rabbitmq" | "schedule" | "form" | "addon" | "page" | "record";
// kolejność kluczy to kolejność w filtrze „Rodzaj”, dodatek zostaje na końcu
const KIND_ICON = { webhook: Webhook, soap: FileCode2, kafka: Radio, rabbitmq: Rabbit, schedule: CalendarClock, form: ClipboardList, page: Globe, record: DatabaseZap, addon: Cable };
/** Proces usługi i powód, dla którego usługa go teraz nie uruchomi. */
type ServiceProcess = { id: string; name: string; inactive?: "unpublished" | "draft" | null };
/** Harmonogram nie publikuje zdarzenia: uruchamia wskazane procesy z zapisanymi parametrami. */
const scheduled = (k: TriggerKind) => k === "schedule";
/** Rodzaje przyjmujące żądania HTTP na adres z tokenem. */
const hasAddress = (k: TriggerKind) => k === "webhook" || k === "soap";
/** Formularz publiczny: adres strony z tokenem, zatwierdzenie uruchamia wskazany proces. */
const isForm = (k: TriggerKind) => k === "form";
type AuthMode = "token" | "oauth_external" | "oauth_internal";
interface OAuthConfig {
  mode?: AuthMode;
  issuer?: string;
  audience?: string;
  jwks_url?: string;
  scopes?: string[];
}
export interface TriggerService extends AuditInfo {
  id: string;
  visibility?: "private" | "public";
  name: string;
  kind: TriggerKind;
  event_name: string;
  enabled: boolean;
  folder_id?: string | null;
  address_available?: boolean;
  config: { bootstrap_servers?: string; topic?: string; group_id?: string; auth?: OAuthConfig; security_protocol?: string; tls?: boolean; sasl_mechanism?: string; credential_id?: string; ca_pem?: string; sample?: TriggerSampleValue; external?: boolean; url?: string; queue?: string; exchange?: string; routing_key?: string; prefetch?: number; cron?: string; addon?: string; label?: string; path?: string; contract?: SoapContractValue; interval_minutes?: number; field?: string } & WebhookConfig & Partial<FormTriggerState>;
  last_error: string | null;
  listener?: ListenerStatus | null;
  events?: EventStats | null;
  schedule?: ScheduleInfo | null;
  page_id?: string | null;
  /** tylko rodzaj „Strona”: stan z publikacji strony */
  page?: { name: string; published: boolean; login_required: boolean; stale: number; devices: number } | null;
  object_id?: string | null;
  /** tylko rodzaj „Rekord zewnętrzny”: obiekt, pole daty zmiany i stan odpytywania */
  record?: RecordInfo | null;
}
interface RecordInfo {
  object_id: string | null;
  object_name: string | null;
  field: string | null;
  mark: string | null;
  last_at: string | null;
  next_at: string | null;
}
/** Usługę „Rekord zewnętrzny” zakłada i usuwa jej obiekt. */
const isRecord = (k: TriggerKind) => k === "record";
export type ListenerState = "stopped" | "connecting" | "connected" | "waiting" | "error";
interface ListenerStatus {
  state: ListenerState;
  since: string | null;
  error: string | null;
}
const STATE_DOT: Record<ListenerState, string> = { connected: "bg-success", connecting: "bg-warning animate-pulse", waiting: "bg-warning", stopped: "bg-warning", error: "bg-danger" };
const STATE_TEXT: Record<ListenerState, string> = { connected: "text-success", connecting: "text-warning", waiting: "text-warning", stopped: "text-warning", error: "text-danger" };

function StateBadge({ state, title }: { state: ListenerState; title?: string }) {
  const t = useT();
  return (
    <span className={`flex items-center gap-1.5 ${STATE_TEXT[state]}`} title={title}>
      <span className={`inline-block size-2 rounded-full ${STATE_DOT[state]}`} aria-hidden />
      {t(`trigger.state.${state}`)}
    </span>
  );
}

/** Stan słuchacza kolejki lub tematu odświeżany co kilka sekund, z przyciskiem Start albo Stop. */
function ListenerPanel({ serviceId, onChange }: { serviceId: string; onChange: (enabled: boolean) => void }) {
  const t = useT();
  const [status, setStatus] = useState<ListenerStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => api<TriggerService>(`/trigger-services/${serviceId}`).then((s) => setStatus(s.listener ?? null), () => undefined), [serviceId]);
  useEffect(() => {
    void load();
    const timer = setInterval(() => void load(), 3000);
    return () => clearInterval(timer);
  }, [load]);
  if (!status) return null;
  const running = status.state !== "stopped";
  const toggle = async () => {
    setBusy(true);
    setError(null);
    try {
      const s = await api<TriggerService>(`/trigger-services/${serviceId}/${running ? "stop" : "start"}`, { method: "POST" });
      setStatus(s.listener ?? null);
      onChange(s.enabled);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <section aria-label={t("trigger.state")} className="space-y-2 rounded-md border border-border p-3">
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-sm font-medium">{t("trigger.state")}</span>
        <span role="status" className="text-sm">
          <StateBadge state={status.state} />
        </span>
        {status.since && <span className="text-xs text-muted">{t("trigger.state.since", { time: formatTime(status.since) })}</span>}
        <Editing><Button className="ml-auto" variant={running ? "ghost" : "primary"} onClick={() => void toggle()} disabled={busy}>
          {running ? <Square size={14} aria-hidden /> : <Play size={14} aria-hidden />}
          {t(running ? "trigger.stop" : "trigger.start")}
        </Button></Editing>
      </div>
      {status.error && <p className={`break-words text-xs ${STATE_TEXT[status.state]}`}>{status.error}</p>}
      {error && <Alert>{error}</Alert>}
    </section>
  );
}


/** Most dla wyzwalaczy z internetu (włączany w Ustawieniach). Bez niego opcji „z zewnątrz” w ogóle nie widać. */
function useBridge() {
  const [bridge, setBridge] = useState<{ enabled: boolean; public_url: string | null }>({ enabled: false, public_url: null });
  useEffect(() => {
    api<{ enabled: boolean; public_url: string | null }>("/trigger-services/bridge").then(
      (r) => setBridge({ enabled: r.enabled === true, public_url: r.public_url ?? null }),
      () => undefined,
    );
  }, []);
  return bridge;
}

/** Usługi wyzwalające: źródła zdarzeń (webhook, SOAP, temat, kolejka), które uruchamiają procesy z bloczkiem startowym „Zdarzenie”. Ułożone w foldery. */
/** Co ile ms lista usług prosi niepołączonych słuchaczy o kolejną próbę i co ile odświeża ich stan. */
export const RECONNECT_MS = 30000;
export const REFRESH_MS = 5000;

export function TriggersPage() {
  const t = useT();
  const bridge = useBridge();
  const { can } = useCurrentUser();
  // edytor stron bez uprawnień do usług prowadzi tu tylko usługi „Strona”
  const manages = can("trigger.manage");
  useEffect(() => drafts.clear(), []);
  useEffect(() => {
    if (!manages) return;
    const reconnect = () => void api("/trigger-services/reconnect", { method: "POST", note: "save.reconnect" }).catch(() => undefined);
    reconnect();
    const timer = setInterval(reconnect, RECONNECT_MS);
    return () => clearInterval(timer);
  }, [manages]);
  // usługi dodatków rozróżnia dodatek: nazwa i ikona z jego opisu, po odinstalowaniu zwykłe „Dodatek”
  const locale = useLocale();
  const addons = useAddons().installed.filter((a) => a.triggers);
  const addonOf = (id?: string) => addons.find((a) => a.id === id);
  const addonName = (id?: string) => addonOf(id)?.triggers?.[locale] ?? addonOf(id)?.triggers?.en ?? t("trigger.kind.addon");
  const kindName = (value: string) => {
    const [kind, id] = value.split(":") as [TriggerKind, string?];
    return kind === "addon" && id ? addonName(id) : t(`trigger.kind.${kind}`);
  };
  const kindOptions = (values: string[]) => values.map((value) => ({ value, label: kindName(value) }));
  const allKinds = [...(Object.keys(KIND_ICON) as TriggerKind[]).filter((k) => k !== "addon"), ...addons.map((a) => `addon:${a.id}`)];
  // w filtrze tylko rodzaje, które występują wśród usług (przychodzą z serwera razem ze stroną)
  const kindLabel = t("filters.kind");
  const kindFilter: ListFilter<never> = {
    id: "kind",
    label: kindLabel,
    summary: (v) => splitValues(v).map(kindName).join(", "),
    assistant: { multi: true, options: [{ value: "", label: t("filters.kind.all") }, ...kindOptions(allKinds)] },
    control: (value, onChange, meta) => {
      const present = (meta as { kinds?: string[] } | null)?.kinds ?? [];
      const shown = [...new Set([...allKinds, ...present, ...splitValues(value)])].filter((k) => splitValues(value).includes(k) || present.includes(k));
      return <MultiSegmented label={kindLabel} value={value} onChange={onChange} allLabel={t("filters.kind.all")} options={kindOptions(shown)} />;
    },
  };
  return (
    <FolderView<TriggerService>
      base={BASE}
      refreshMs={REFRESH_MS}
      scope="triggers"
      title={t("nav.triggers")}
      emptyIcon={Zap}
      emptyText={t("empty.triggers")}
      searchLabel={t("trigger.search")}
      filters={[kindFilter]}
      newItem={{ to: `${BASE}/new`, label: t("trigger.new") }}
      fetchPage={(query) => api<PagedItems<TriggerService> & { kinds?: string[] }>(`/trigger-services?${query}`)}
      idOf={(s) => s.id}
      nameOf={(s) => s.name}
      folderOf={(s) => s.folder_id}
      metaPath={(s) => `/trigger-services/${s.id}`}
      renderTile={(s, { dnd, reload, fail }) => (
        <Tile
          to={`${BASE}/${s.id}`}
          mark={<TileIcon icon={s.kind === "addon" ? addonIcon(addonOf(s.config.addon)?.menu?.icon) : (KIND_ICON[s.kind] ?? Radio)} of={{ kind: "trigger", id: s.id }} />}
          title={s.name}
          subtitle={s.kind === "page" ? (s.page?.name ?? "") : isRecord(s.kind) ? t("trigger.record.tile", { object: s.record?.object_name ?? "", event: s.event_name }) : scheduled(s.kind) ? t("trigger.schedule.tile", { event: s.event_name, cron: s.config.cron ?? "" }) : isForm(s.kind) ? t("trigger.form.tile", { count: s.config.form?.sections.reduce((n, sec) => n + sec.fields.length, 0) ?? 0 }) : `${t("trigger.event")}: ${s.event_name}`}
          dnd={dnd}
          audit={s}
          action={<TileActions sharing={s.kind === "page" && !manages ? undefined : { visibility: s.visibility, path: `/trigger-services/${s.id}`, onChanged: reload }} editTo={`${BASE}/${s.id}`} name={s.name} undeletable={isRecord(s.kind)} deletePath={`/trigger-services/${s.id}`} deleteTitle={t("trigger.delete_title")} deleteMessage={t(s.kind === "page" ? "pages.public.delete_confirm" : "trigger.delete_confirm", { name: s.name })} onDeleted={reload} onError={fail} />}
          metaStacked
          meta={[
            // rodzaj i stan w jednej linii, reszta każda w swojej
            <span key="head" className="flex flex-wrap items-center gap-x-4 gap-y-1">
              <span>{s.kind === "addon" ? addonName(s.config.addon) : t(`trigger.kind.${s.kind}`)}</span>
              {scheduled(s.kind) ? (
                <ScheduleCountdown info={s.schedule} />
              ) : s.listener ? (
                <StateBadge state={s.listener.state} title={s.listener.error ?? undefined} />
              ) : s.last_error ? (
                <span className="flex items-center gap-1 text-danger" title={s.last_error}>
                  <AlertTriangle size={12} aria-hidden />
                  {t("trigger.error")}
                </span>
              ) : (
                <span>{t(s.kind === "page" ? (s.enabled ? "trigger.page.on" : "trigger.page.off") : s.enabled ? "trigger.enabled" : "trigger.disabled")}</span>
              )}
            </span>,
            ...(s.page?.stale ? [<span key="stale" className="text-warning">{t("pages.public.stale_tile")}</span>] : []),
            ...(s.page?.devices ? [<span key="devices">{t("trigger.page.devices", { count: s.page.devices })}</span>] : []),
            ...(bridge.enabled && s.config.external ? [<span key="external">{t("trigger.external.tile")}</span>] : []),
            ...(s.address_available === false ? [<span key="legacy" className="text-warning">{t("trigger.legacy_tile")}</span>] : []),
            ...(s.events && s.kind !== "page" ? [<EventStatsLine key="events" stats={s.events} schedule={scheduled(s.kind)} />] : []),
          ]}
        />
      )}
    />
  );
}

/** Strony do wyboru w oknie z szukaniem i stronami. */
const PAGE_SOURCE: PickerSource<PageSummary> = { path: "/pages", toItem: (p) => ({ id: p.id, label: p.name, detail: p.description, folder_id: p.folder_id }) };

/** Niezapisane zmiany usługi na czas wejścia w jej podwidok (goście, zdarzenia, test). Lista usług je porzuca. */
const drafts = new Map<string, unknown[]>();

/** Nowa usługa albo jej zmiana (`/config/triggers/new`, `/config/triggers/:id`): nazwa, rodzaj, zdarzenie, połączenie. */
export function TriggerFormPage() {
  const t = useT();
  const navigate = useNavigate();
  const { serviceId = "new" } = useParams();
  const [params] = useSearchParams();
  const editing = serviceId !== "new";
  const [name, setName] = useState("");
  const { can } = useCurrentUser();
  const manages = can("trigger.manage");
  const [kind, setKind] = useState<TriggerKind>((["schedule", "form", "page"] as const).find((k) => k === params.get("kind")) ?? (manages ? "webhook" : "page"));
  const [pageId, setPageId] = useState(params.get("page") ?? "");
  // nazwa nowej usługi „Strona” to domyślnie nazwa strony
  useEffect(() => {
    if (editing || kind !== "page" || !pageId) return;
    api<{ name: string }>(`/pages/${pageId}`).then(
      (found) => setName((now) => now || found.name),
      () => undefined,
    );
  }, [editing, kind, pageId]);
  const [cron, setCron] = useState("0 8 * * 1-5");
  const [interval, setInterval_] = useState("5");
  const [eventName, setEventName] = useState("");
  const [enabled, setEnabled] = useState(true);
  const [cfg, setCfg] = useState({ bootstrap_servers: "", topic: "", group_id: "" });
  const [sec, setSec] = useState({ tls: false, sasl_mechanism: "PLAIN", credential_id: "", ca_pem: "" });
  const [rabbit, setRabbit] = useState({ url: "", queue: "", exchange: "", routing_key: "", prefetch: "10", credential_id: "" });
  // poświadczenia ogólne do brokerów: login i hasło, token albo OAuth2
  const chosen = useSelectedCredential(sec.credential_id || rabbit.credential_id);
  const [pickedCred, setPickedCred] = useState<Credential | null>(null);
  const loginCred = (pickedCred?.id === sec.credential_id ? pickedCred : chosen.find((c) => c.id === sec.credential_id))?.kind === "basic";
  const secConfig = () => ({
    tls: sec.tls,
    ...(sec.tls && sec.ca_pem.trim() ? { ca_pem: sec.ca_pem } : {}),
    ...(sec.credential_id ? { credential_id: sec.credential_id, sasl_mechanism: loginCred ? sec.sasl_mechanism : "PLAIN" } : {}),
  });
  const [authMode, setAuthMode] = useState<AuthMode>("token");
  const [webhook, setWebhook] = useState(() => webhookState());
  const [soap, setSoap] = useState(() => soapState());
  const [formTrigger, setFormTrigger] = useState(() => formState());
  /** Zapisany wybór zostaje także przy wyłączonym moście, wtedy tylko go nie widać. */
  const [external, setExternal] = useState(false);
  const bridge = useBridge();
  const outside = bridge.enabled && external;
  const formApi = isForm(kind) && formTrigger.channels !== "form";
  /** Autoryzację nadawcy wybiera się dla webhooka, SOAP i API formularza. */
  const withAuth = hasAddress(kind) || formApi;
  const [oauth, setOauth] = useState({ issuer: "", audience: "", jwks_url: "", scopes: "" });
  const [checked, setChecked] = useState<string | null>(null);
  const [audit, setAudit] = useState<TriggerService | null>(null);
  // usługi z dodatku: rodzaj do wyboru obok pozostałych; trasy dodatku wymagają uprawnienia z jego menu
  const locale = useLocale();
  const sources = useAddons().installed.filter((a) => a.triggers && (!a.menu?.permission || can(a.menu.permission)));
  const [picked, setPicked] = useState("");
  const addonId = editing ? audit?.config.addon : picked;
  const addon = kind === "addon" ? sources.find((a) => a.id === addonId) : undefined;
  const [draft, setDraft] = useState<TriggerDraft | null>(null);
  const suggestedName = draft?.suggested?.name;
  const suggestedEvent = draft?.suggested?.event_name;
  useEffect(() => {
    if (suggestedName) setName((now) => now || suggestedName);
    if (suggestedEvent) setEventName((now) => now || suggestedEvent);
  }, [suggestedName, suggestedEvent]);
  const sourceName = (a: (typeof sources)[number]) => `${a.triggers?.[locale] ?? a.triggers?.en ?? ""} (${a.name})`;
  const pickKind = (value: string) => {
    const [first, id = ""] = value.split(":");
    setKind(first as TriggerKind);
    setPicked(id);
    setDraft(null);
    setErrors([]);
  };
  const [lastError, setLastError] = useState<string | null>(null);
  const [processes, setProcesses] = useState<ServiceProcess[]>([]);
  const [issues, setIssues] = useState<ApiIssue[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    if (!editing) return;
    api<TriggerService & { processes?: ServiceProcess[] }>(`/trigger-services/${serviceId}`).then(
      (s) => {
        setAudit(s);
        setProcesses(s.processes ?? []);
        setName(s.name);
        setKind(s.kind);
        setEventName(s.event_name);
        setEnabled(s.enabled);
        setLastError(s.last_error);
        setCron(s.config.cron ?? "");
        setInterval_(String(s.config.interval_minutes ?? 5));
        setCfg({ bootstrap_servers: s.config.bootstrap_servers ?? "", topic: s.config.topic ?? "", group_id: s.config.group_id ?? "" });
        setRabbit({ url: s.config.url ?? "", queue: s.config.queue ?? "", exchange: s.config.exchange ?? "", routing_key: s.config.routing_key ?? "", prefetch: String(s.config.prefetch ?? 10), credential_id: s.config.credential_id ?? "" });
        setSec({ tls: s.config.tls ?? (s.config.security_protocol ?? "").includes("SSL"), sasl_mechanism: s.config.sasl_mechanism ?? "PLAIN", credential_id: s.config.credential_id ?? "", ca_pem: s.config.ca_pem ?? "" });
        setWebhook(webhookState(s.config));
        setSoap(soapState(s.config.contract));
        if (s.kind === "form") setFormTrigger(formState(s.config));
        setExternal(s.config.external ?? false);
        const a = s.config.auth;
        setAuthMode(a?.mode ?? "token");
        setOauth({ issuer: a?.issuer ?? "", audience: a?.audience ?? "", jwks_url: a?.jwks_url ?? "", scopes: (a?.scopes ?? []).join(" ") });
        // powrót z podwidoku: to, czego nie zapisano, wraca na to, co przyszło z serwera (kolejność jak w keepDraft)
        const kept = drafts.get(serviceId);
        drafts.delete(serviceId);
        const setters = [setName, setEventName, setEnabled, setCron, setCfg, setSec, setRabbit, setAuthMode, setWebhook, setSoap, setFormTrigger, setExternal, setOauth, setInterval_] as ((value: unknown) => void)[];
        kept?.forEach((value, i) => setters[i]?.(value));
      },
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, [editing, serviceId]);

  const keepDraft = (e: MouseEvent) => {
    if ((e.target as Element).closest("a")?.getAttribute("href")?.startsWith(`${BASE}/${serviceId}/`)) drafts.set(serviceId, [name, eventName, enabled, cron, cfg, sec, rabbit, authMode, webhook, soap, formTrigger, external, oauth, interval]);
  };
  const authConfig = () => (authMode === "oauth_internal" ? { auth: { mode: authMode } } : authMode === "oauth_external" ? { auth: { mode: authMode, ...oauth, scopes: oauth.scopes.split(/[\s,]+/).filter(Boolean) } } : {});
  const checkIdp = async () => {
    setChecked(null);
    setErrors([]);
    try {
      const body = authConfig().auth;
      const r = await api<{ keys: number }>("/trigger-services/check-auth", { method: "POST", body });
      setChecked(t("trigger.auth.checked", { count: r.keys }));
    } catch (e) {
      setErrors([humanMessage(e)]);
    }
  };
  const rabbitConfig = () => ({ url: rabbit.url.trim(), queue: rabbit.queue.trim(), exchange: rabbit.exchange.trim(), routing_key: rabbit.routing_key.trim(), prefetch: Number(rabbit.prefetch) || 10, ...(rabbit.credential_id ? { credential_id: rabbit.credential_id } : {}) });
  const folder = params.get("folder") ?? audit?.folder_id ?? null;
  const back = folder ? `${BASE}?folder=${folder}` : BASE;
  /** Usługę z dodatku zapisuje dodatek: tylko on zna i sprawdza jej źródło. */
  const submitAddon = async (source: TriggerDraft) => {
    const body = { ...source.body, name, event_name: eventName };
    if (editing) {
      await api(`${source.url}/${serviceId}`, { method: "PUT", body });
      return;
    } else {
      const created = await api<{ id: string }>(source.url, { method: "POST", body });
      if (!enabled) await api(`/trigger-services/${created.id}/stop`, { method: "POST" });
      if (folder) await api(`/trigger-services/${created.id}/meta`, { method: "PATCH", body: { folder_id: folder } });
    }
    navigate(back, { replace: true });
  };
  const submit = async () => {
    if (kind === "page" && !pageId) {
      setErrors([t("trigger.page.pick")]);
      return false;
    }
    if (kind === "addon" && !editing && !draft) {
      setErrors([t("trigger.addon.incomplete")]);
      return false;
    }
    if (formApi && formTrigger.access !== "open" && authMode === "token") {
      setErrors([t("trigger.form.auth_required")]);
      return false;
    }
    setBusy(true);
    setErrors([]);
    setIssues([]);
    try {
      if (kind === "addon" && draft) {
        await submitAddon(draft);
        return true;
      }
      if (kind === "page") {
        const made = await api<{ id: string }>("/trigger-services", { method: "POST", body: { name, kind, event_name: "", config: { page_id: pageId } } });
        if (folder) await api(`/trigger-services/${made.id}/meta`, { method: "PATCH", body: { folder_id: folder } });
        navigate(`${BASE}/${made.id}`, { replace: true });
        return true;
      }
      const config = isRecord(kind) ? { interval_minutes: Number(interval) } : kind === "kafka" ? { ...cfg, ...secConfig() } : kind === "rabbitmq" ? rabbitConfig() : scheduled(kind) ? { cron: cron.trim() } : isForm(kind) ? { ...formConfig(formTrigger, new Set(formState(audit?.config).form.sections.flatMap((sec) => sec.fields.map((f) => f.key)))), ...(formApi ? authConfig() : {}), ...(external ? { external: true } : {}) } : { ...authConfig(), ...(kind === "webhook" ? webhookConfig(webhook) : {}), ...(kind === "soap" ? soapConfig(soap) : {}), ...(external ? { external: true } : {}) };
      if (editing) {
        const saved = await api<TriggerService>(`/trigger-services/${serviceId}`, { method: "PUT", body: { name, event_name: isForm(kind) ? "" : eventName, enabled, config } });
        // od zapisanej konfiguracji zależą klucze pól formularza przy następnym zapisie
        if (saved?.config) setAudit((now) => (now ? { ...now, ...saved } : saved));
      } else {
        const created = await api<{ id: string; hook_path: string | null; public_base?: string | null }>("/trigger-services", { method: "POST", body: { name, kind, event_name: isForm(kind) ? "" : eventName, enabled, config } });
        if (folder) await api(`/trigger-services/${created.id}/meta`, { method: "PATCH", body: { folder_id: folder } });
        // token webhooka widać tylko raz — osobny ekran z adresem
        navigate(created.hook_path ? `${BASE}/${created.id}/hook` : back, { replace: true, state: { hookPath: created.hook_path, wsdl: kind === "soap" && "contract" in config, publicBase: created.public_base, external: outside, channels: formTrigger.channels } });
      }
      return true;
    } catch (e) {
      setIssues(e instanceof ApiError ? e.issues : []);
      setErrors([humanMessage(e)]);
      return false;
    } finally {
      setBusy(false);
    }
  };
  const remove = async () => {
    try {
      await api(`/trigger-services/${serviceId}`, { method: "DELETE" });
      navigate(back, { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
      setDeleting(false);
    }
  };
  const field = (path: string) => issues.find((i) => i.path === path)?.message;
  /** Usługi mają ustawienia w sekcjach (podstawowe informacje, konfiguracja). Bez nich zostają usługi z dodatków,
   *  zapisaną „Stronę” prowadzi osobny ekran z tymi samymi sekcjami. */
  const broker = kind === "rabbitmq" || kind === "kafka";
  const kindSection = (title: string, key: string, content: ReactNode) =>
    broker || hasAddress(kind) || scheduled(kind) || isForm(kind) || kind === "page" || kind === "addon" || isRecord(kind) ? (
      <Card title={title} collapseKey={`trigger.sections.${key}`}>
        {content}
      </Card>
    ) : (
      content
    );
  /** Dostęp do formularza. Samo API nie zapisuje logowania, więc „Tylko zalogowani” poznaje się po autoryzacji. */
  const formAccess: FormAccess = formTrigger.channels === "api" ? (formTrigger.access !== "open" || authMode !== "token" ? "login" : "open") : formTrigger.access;
  const formRestricted = formAccess !== "open";
  const setFormAccess = (access: FormAccess) => {
    setFormTrigger({ ...formTrigger, access, login_required: access === "login" });
    if (access === "open") setAuthMode("token");
  };
  /** Nowa usługa ma „Podstawowe informacje” przy każdym rodzaju, więc wybór rodzaju nie skacze przy zmianie. */
  const basicsSection = (content: ReactNode) =>
    editing ? (
      kindSection(t("trigger.section.basics"), "basics", content)
    ) : (
      <Card title={t("trigger.section.basics")} collapseKey="trigger.sections.basics">
        {content}
      </Card>
    );
  /** Wybór autoryzacji nadawcy z ustawieniami. */
  const auth = (
    <>
    {withAuth && (
      <>
        <div>
          <Segmented<AuthMode>
            label={t(formApi ? "trigger.form.api_auth" : "trigger.auth")}
            value={authMode}
            onChange={setAuthMode}
            options={[
              // przy „Tylko zalogowani” sam adres nie wystarcza
              ...(isForm(kind) && formRestricted ? [] : [{ value: "token" as const, label: t("trigger.auth.token") }]),
              { value: "oauth_external", label: t("trigger.auth.oauth_external") },
              { value: "oauth_internal", label: t("trigger.auth.oauth_internal") },
            ]}
          />
        </div>
        {authMode === "oauth_external" && (
          <>
            <InputField label={t("trigger.auth.issuer")} value={oauth.issuer} onChange={(v) => setOauth({ ...oauth, issuer: v })} required placeholder="https://idp.firma.pl/realms/abpm" />
            <InputField label={t("trigger.auth.audience")} value={oauth.audience} onChange={(v) => setOauth({ ...oauth, audience: v })} required />
            <InputField label={t("trigger.auth.jwks")} value={oauth.jwks_url} onChange={(v) => setOauth({ ...oauth, jwks_url: v })} placeholder={t("trigger.auth.jwks_placeholder")} />
            <InputField label={t("trigger.auth.scopes")} value={oauth.scopes} onChange={(v) => setOauth({ ...oauth, scopes: v })} placeholder="events:write" />
            <div className="flex items-center gap-3">
              <Button onClick={() => void checkIdp()}>{t("trigger.auth.check")}</Button>
              {checked && <span className="text-xs text-success">{checked}</span>}
            </div>
            <p className="text-xs text-muted">{t("trigger.auth.hint")}</p>
          </>
        )}
      </>
    )}
    {withAuth && authMode === "oauth_internal" && (editing ? <OAuthClients serviceId={serviceId} base={(outside && bridge.public_url) || window.location.origin} /> : <p className="text-xs text-muted">{t("trigger.clients.after_save")}</p>)}
    </>
  );
  const formProcess = processes.find((p) => p.id === formTrigger.process_id);
  /** „Włączona” stoi w pierwszym wierszu. Edytowaną kolejkę i temat włącza Start w polu „Stan”, „Strona” nie ma wyłącznika. */
  const enabledOnTop = kind !== "page" && !(editing && listens(kind));
  const enabledBox = enabledOnTop && (
    <div className="flex !min-w-0 !flex-none items-center rounded-lg border border-border px-3 py-2">
      <Switch checked={enabled} onChange={setEnabled} label={t(listens(kind) ? "trigger.start_after_save" : "trigger.enabled")} />
    </div>
  );
  // autoryzacja, adresy i poświadczenia zostają przy człowieku
  useAssistantForm(
    editing && (!audit || audit.kind === "page")
      ? null
      : {
          saves: editing,
          fields: [
            textField("name", t("trigger.name"), name, setName, { required: true }),
            !isForm(kind) && kind !== "page" && textField("event_name", t("trigger.event"), eventName, setEventName),
            !!enabledOnTop && flagField("enabled", t(listens(kind) ? "trigger.start_after_save" : "trigger.enabled"), enabled, setEnabled),
            scheduled(kind) && textField("cron", t("trigger.schedule.cron"), cron, setCron, { hint: "cron: minuta godzina dzień miesiąc dzień_tygodnia" }),
            isRecord(kind) && textField("interval_minutes", t("trigger.record.interval"), interval, setInterval_),
          ],
        },
  );
  /** Dostęp z zewnątrz: w „Konfiguracji”, a w usługach bez sekcji na końcu. */
  const switches = (hasAddress(kind) || isForm(kind)) && bridge.enabled && <Switch checked={external} onChange={setExternal} label={t("trigger.external")} />;

  if (editing && !audit && !errors.length) return <ProgressIndicator active step={t("common.loading")} />;
  if (audit?.kind === "page") return <PageServicePage service={audit} back={back} />;

  return (
    <div className="contents" onClickCapture={editing ? keepDraft : undefined}>
      <FormPage
        title={editing ? name || "…" : t("trigger.new")}
        comments={editing ? { kind: "trigger", id: serviceId } : undefined}
        audit={audit ?? undefined}
        crumbs={[{ label: t("nav.triggers"), to: BASE }]}
        cancelTo={back}
        autoSave={editing ? (audit?.id === serviceId && (kind !== "addon" || draft) ? [name, eventName, enabled, cron, cfg, sec, rabbit, authMode, webhook, soap, formTrigger, external, oauth, interval, draft?.body] : null) : undefined}
        submitLabel={editing ? undefined : t("agent.create")}
        onSubmit={submit}
        busy={busy}
        errors={errors}
        below={
          isForm(kind) || (editing && audit) ? (
            <div className="space-y-4">
              {isForm(kind) && <FormTriggerBuilder serviceId={editing ? serviceId : undefined} value={formTrigger} onChange={setFormTrigger} />}
              {editing && audit && !scheduled(kind) && !isForm(kind) && kind !== "soap" && <TriggerSample key={audit.id} serviceId={audit.id} webhook={hasAddress(kind) || kind === "addon"} initial={audit.config.sample ?? null} onSaved={() => undefined} />}
              {editing && audit && !isForm(kind) && <RelatedList
                label={t("trigger.used_by")}
                detailLabel={t("trigger.process_state")}
                empty={t("trigger.processes_empty")}
                items={processes.map((p) => ({
                  id: p.id,
                  name: p.name,
                  to: `/processes/${p.id}`,
                  detail: p.inactive ? <span className="text-warning">{t(`trigger.process_state.${p.inactive}`)}</span> : t("trigger.process_state.active"),
                }))}
              />}
            </div>
          ) : undefined
        }
        extraActions={
          editing ? (
            <>
              {(hasAddress(kind) || kind === "addon") && (
                <LinkButton to={`${BASE}/${serviceId}/test`} variant="ghost">
                  <Send size={14} aria-hidden />
                  {t("trigger.test")}
                </LinkButton>
              )}
              <LinkButton to={`${BASE}/${serviceId}/events`} variant="ghost">
                <ListOrdered size={14} aria-hidden />
                {t(scheduled(kind) ? "trigger.schedule.log" : "trigger.events")}
              </LinkButton>
              {!isRecord(kind) && (
                <Editing><Button variant="ghost" aria-label={t("trigger.delete")} onClick={() => setDeleting(true)}>
                  <Trash2 size={14} aria-hidden />
                </Button></Editing>
              )}
            </>
          ) : undefined
        }
      >
        {!editing ? (
          enabledBox && <div className="flex">{enabledBox}</div>
        ) : broker || enabledOnTop ? (
          // stan (albo „Włączona”) i dziennik w jednym wierszu, na wąskim ekranie jeden pod drugim
          <div className="flex flex-wrap items-stretch gap-3 *:min-w-72 *:flex-1">
            {enabledBox}
            {scheduled(kind) && <SchedulePanel serviceId={serviceId} />}
            {broker && <ListenerPanel serviceId={serviceId} onChange={setEnabled} />}
            <EventsPanel serviceId={serviceId} schedule={scheduled(kind)} />
          </div>
        ) : (
          <>
            {listens(kind) && <ListenerPanel serviceId={serviceId} onChange={setEnabled} />}
            <EventsPanel serviceId={serviceId} />
          </>
        )}
        {lastError && !listens(kind) && <Alert>{`${t("trigger.error")}: ${lastError}`}</Alert>}
        {basicsSection(<>
          {!editing && <div><Segmented<string> label={t("trigger.kind")} value={kind === "addon" ? `addon:${picked}` : kind} onChange={pickKind} options={[...(manages ? [{ value: "webhook", label: t("trigger.kind.webhook"), icon: Webhook }, { value: "soap", label: t("trigger.kind.soap"), icon: FileCode2 }, { value: "kafka", label: t("trigger.kind.kafka"), icon: Radio }, { value: "rabbitmq", label: t("trigger.kind.rabbitmq"), icon: Rabbit }, { value: "schedule", label: t("trigger.kind.schedule"), icon: CalendarClock }, { value: "form", label: t("trigger.kind.form"), icon: ClipboardList }, ...sources.map((a) => ({ value: `addon:${a.id}`, label: sourceName(a), icon: addonIcon(a.menu?.icon) }))] : []), ...(can("object.manage") ? [{ value: "page", label: t("trigger.kind.page"), icon: Globe }] : [])]} /></div>}
          <InputField label={t("trigger.name")} translateRef={editing && isForm(kind) ? `trigger:${serviceId}:name` : undefined} value={name} onChange={setName} required error={field("name")} />
          {!isForm(kind) && kind !== "page" && <InputField label={t("trigger.event")} value={eventName} onChange={setEventName} required placeholder={t("trigger.event_placeholder")} info={scheduled(kind) ? undefined : t("trigger.event_hint")} />}
          {editing && <IconField owner={{ kind: "trigger", id: serviceId }} fallback={<TileIcon icon={kind === "addon" ? addonIcon(sources.find((a) => a.id === addonId)?.menu?.icon) : (KIND_ICON[kind] ?? Radio)} />} />}
          {isForm(kind) && formTrigger.channels !== "api" && <FormThemeField value={formTrigger} onChange={setFormTrigger} />}
        </>)}
        {kind === "addon" && kindSection(t("trigger.section.config"), "config", <>
          {kind === "addon" && audit?.config.addon && (
            <p className="text-sm">
              {t("trigger.addon.source")}:{" "}
              <Link to={`/addons/${audit.config.addon}/${audit.config.path ?? ""}`} className="link">
                {audit.config.label || audit.config.addon}
              </Link>
            </p>
          )}
          {addon && (
            <AddonSlot
              key={addon.id}
              addon={addon}
              part="TriggerForm"
              props={{ serviceId: editing ? serviceId : undefined, onChange: setDraft }}
              fallback={
                <LinkButton to={`/addons/${addon.id}`} variant="ghost">
                  <Cable size={14} aria-hidden />
                  {sourceName(addon)}
                </LinkButton>
              }
            />
          )}
        </>)}
        {kind === "page" && !editing && kindSection(t("trigger.section.config"), "config", <PickerChoiceField label={t("trigger.kind.page")} source={PAGE_SOURCE} value={pageId || null} onChange={setPageId} modalOnly />)}
        {isForm(kind) && <FormTriggerProcess value={formTrigger} onChange={setFormTrigger} error={field("config.process_id")} warning={formProcess?.inactive ? t(`trigger.process_state.${formProcess.inactive}`) : undefined} />}
        {isRecord(kind) && kindSection(t("trigger.section.config"), "config", <RecordConfig record={audit?.record ?? null} interval={interval} onInterval={setInterval_} error={field("config.interval_minutes")} />)}
        {scheduled(kind) && kindSection(t("trigger.section.config"), "config", <>
          <CronField value={cron} onChange={setCron} error={field("config.cron")} />
          {switches}
        </>)}
        {kind === "kafka" && kindSection(t("trigger.section.config"), "config", <>
          <InputField label={t("trigger.kafka.servers")} value={cfg.bootstrap_servers} onChange={(v) => setCfg({ ...cfg, bootstrap_servers: v })} required placeholder="broker1:9092,broker2:9092" />
          <InputField label={t("trigger.kafka.topic")} value={cfg.topic} onChange={(v) => setCfg({ ...cfg, topic: v })} required />
          <InputField label={t("trigger.kafka.group")} value={cfg.group_id} onChange={(v) => setCfg({ ...cfg, group_id: v })} required />
          <CredentialPicker
            label={t("trigger.broker.credential")}
            value={sec.credential_id || null}
            creds={chosen}
            kinds={BROKER_CREDENTIALS}
            onChange={(id, cred) => {
              setPickedCred(cred ?? null);
              setSec({ ...sec, credential_id: id ?? "" });
            }}
          />
          {loginCred && (
            <Segmented<string>
              label={t("trigger.kafka.mechanism")}
              value={sec.sasl_mechanism}
              onChange={(v) => setSec({ ...sec, sasl_mechanism: v })}
              options={[
                { value: "PLAIN", label: "PLAIN" },
                { value: "SCRAM-SHA-256", label: "SCRAM-SHA-256" },
                { value: "SCRAM-SHA-512", label: "SCRAM-SHA-512" },
              ]}
            />
          )}
          <Switch label={t("trigger.kafka.tls")} checked={sec.tls} onChange={(v) => setSec({ ...sec, tls: v })} />
          {sec.tls && <TextArea label={t("trigger.kafka.ca")} value={sec.ca_pem} onChange={(v) => setSec({ ...sec, ca_pem: v })} rows={4} mono placeholder="-----BEGIN CERTIFICATE-----" />}
        </>)}
        {kind === "rabbitmq" && kindSection(t("trigger.section.config"), "config", <>
          <InputField label={t("trigger.rabbit.url")} value={rabbit.url} onChange={(v) => setRabbit({ ...rabbit, url: v })} required placeholder="amqps://broker.firma.pl:5671/vhost" />
          <InputField label={t("trigger.rabbit.queue")} value={rabbit.queue} onChange={(v) => setRabbit({ ...rabbit, queue: v })} required />
          <CredentialPicker label={t("trigger.broker.credential")} value={rabbit.credential_id || null} creds={chosen} kinds={BROKER_CREDENTIALS} onChange={(id) => setRabbit({ ...rabbit, credential_id: id ?? "" })} />
          <Card title={t("trigger.rabbit.binding")} collapseKey="trigger.sections.binding">
            <div className="grid gap-3 sm:grid-cols-3">
              <InputField label={t("trigger.rabbit.exchange")} value={rabbit.exchange} onChange={(v) => setRabbit({ ...rabbit, exchange: v })} />
              <InputField label={t("trigger.rabbit.routing_key")} value={rabbit.routing_key} onChange={(v) => setRabbit({ ...rabbit, routing_key: v })} />
              <InputField label={t("trigger.rabbit.prefetch")} type="number" value={rabbit.prefetch} onChange={(v) => setRabbit({ ...rabbit, prefetch: v })} />
            </div>
          </Card>
        </>)}
        {hasAddress(kind) && kindSection(t("trigger.section.config"), "config", <>
          {editing && <WebhookToken serviceId={serviceId} oauth={authMode !== "token"} soap={kind === "soap"} wsdl={Boolean(audit?.config.contract)} channels={formTrigger.channels} external={outside} />}
          <Card title={t("trigger.auth")} collapseKey="trigger.sections.auth">
            {auth}
          </Card>
          {kind === "webhook" && (
            <AdvancedOnly>
              <WebhookOptions value={webhook} onChange={setWebhook} error={field("config.credential_id")} />
            </AdvancedOnly>
          )}
          {kind === "soap" && <SoapContract value={soap} onChange={setSoap} />}
          {switches}
        </>)}
        {isForm(kind) && kindSection(t("trigger.section.config"), "config", <>
          <FormAccessFields value={formTrigger} onChange={setFormTrigger} access={formAccess} onAccess={setFormAccess} />
          {formAccess === "guest" &&
            (editing ? (
              <div>
                <LinkButton to={`${BASE}/${serviceId}/guests`}>
                  <Users size={14} aria-hidden />
                  {t("trigger.guests")}
                </LinkButton>
              </div>
            ) : (
              <p className="text-xs text-muted">{t("trigger.guests.after_save")}</p>
            ))}
          {editing && <WebhookToken serviceId={serviceId} oauth={authMode !== "token"} soap={false} wsdl={false} form channels={formTrigger.channels} external={outside} />}
          <FormTriggerFields serviceId={editing ? serviceId : undefined} value={formTrigger} onChange={setFormTrigger} />
          {formApi && (formRestricted || authMode !== "token") && (
            <Card title={t("trigger.form.api_auth")} collapseKey="trigger.sections.auth">
              {auth}
            </Card>
          )}
          {switches}
        </>)}
      </FormPage>
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("trigger.delete_title")} message={t("trigger.delete_confirm", { name })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </div>
  );
}

/** Konfiguracja usługi „Rekord zewnętrzny”: obiekt i pole daty zmiany (zmienia je obiekt), odstęp i stan odpytywania. */
function RecordConfig({ record, interval, onInterval, error }: { record: RecordInfo | null; interval: string; onInterval: (v: string) => void; error?: string }) {
  const t = useT();
  return (
    <>
      {record?.object_id && (
        <p className="text-sm">
          <span className="text-muted">{t("trigger.record.object")}: </span>
          <Link to={`/config/objects/${record.object_id}`} className="link">
            {record.object_name ?? record.object_id}
          </Link>
          {record.field && <span className="text-muted"> · {t("trigger.record.field")}: {record.field}</span>}
        </p>
      )}
      <InputField label={t("trigger.record.interval")} type="number" value={interval} onChange={onInterval} required error={error} info={t("trigger.record.interval_hint")} />
      <dl className="grid gap-x-4 gap-y-1 text-sm sm:grid-cols-[auto_1fr]">
        <dt className="text-muted">{t("trigger.record.mark")}</dt>
        <dd>{record?.mark || t("trigger.record.mark_none")}</dd>
        <dt className="text-muted">{t("trigger.record.last")}</dt>
        <dd>{record?.last_at ? formatTime(record.last_at) : t("trigger.record.never")}</dd>
        {record?.next_at && (
          <>
            <dt className="text-muted">{t("trigger.record.next")}</dt>
            <dd>{formatTime(record.next_at)}</dd>
          </>
        )}
      </dl>
    </>
  );
}

interface OAuthClient {
  id: string;
  name: string;
  client_id: string;
  last_used_at: string | null;
}

/** Klienci OAuth usługi (XBPM jako serwer): lista, dodanie z sekretem widocznym raz, usunięcie. */
function OAuthClients({ serviceId, base }: { serviceId: string; base: string }) {
  const t = useT();
  const [items, setItems] = useState<OAuthClient[]>([]);
  const [name, setName] = useState("");
  const [fresh, setFresh] = useState<{ client_id: string; client_secret: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [removing, setRemoving] = useState<OAuthClient | null>(null);
  const load = useCallback(
    () =>
      api<{ items: OAuthClient[] }>(`/trigger-services/${serviceId}/clients`).then(
        (r) => setItems(r.items),
        (e: unknown) => setError(humanMessage(e)),
      ),
    [serviceId],
  );
  useEffect(() => {
    void load();
  }, [load]);
  const add = async () => {
    setError(null);
    try {
      const c = await api<{ client_id: string; client_secret: string }>(`/trigger-services/${serviceId}/clients`, { method: "POST", body: { name } });
      setFresh(c);
      setName("");
      await load();
    } catch (e) {
      setError(humanMessage(e));
    }
  };
  const remove = async () => {
    if (!removing) return;
    try {
      await api(`/trigger-services/${serviceId}/clients/${removing.id}`, { method: "DELETE" });
      await load();
    } catch (e) {
      setError(humanMessage(e));
    }
    setRemoving(null);
  };
  const tokenUrl = `${base}/api/oauth/token`;
  return (
    <div className="space-y-2 rounded-lg border border-border bg-surface p-3">
      <h3 className="text-sm font-medium">{t("trigger.clients")}</h3>
      {error && <p className="text-xs text-danger">{error}</p>}
      {fresh && (
        <div role="status" className="space-y-1 rounded-md border border-border bg-raised p-2 text-xs">
          <p>{t("trigger.clients.once")}</p>
          <p className="break-all font-mono">client_id: {fresh.client_id}</p>
          <p className="break-all font-mono">client_secret: {fresh.client_secret}</p>
        </div>
      )}
      {items.length === 0 ? (
        <p className="text-xs text-muted">{t("trigger.clients.empty")}</p>
      ) : (
        <ul aria-label={t("trigger.clients")} className="divide-y divide-border text-sm">
          {items.map((c) => (
            <li key={c.id} className="flex items-center justify-between gap-2 py-1.5">
              <span className="min-w-0">
                <span className="block truncate">{c.name}</span>
                <span className="block truncate font-mono text-xs text-muted">{c.client_id}</span>
              </span>
              <span className="shrink-0 text-xs text-muted">{c.last_used_at ? formatTime(c.last_used_at) : t("trigger.clients.unused")}</span>
              <Editing><Button variant="ghost" aria-label={t("trigger.clients.delete", { name: c.name })} onClick={() => setRemoving(c)}>
                <Trash2 size={14} aria-hidden />
              </Button></Editing>
            </li>
          ))}
        </ul>
      )}
      <div className="flex items-end gap-2">
        <div className="min-w-0 flex-1">
          <InputField label={t("trigger.clients.name")} value={name} onChange={setName} />
        </div>
        <Editing><Button onClick={() => void add()} disabled={!name.trim()}>
          {t("trigger.clients.add")}
        </Button></Editing>
      </div>
      <p className="text-xs text-muted">{t("trigger.clients.usage", { url: tokenUrl })}</p>
      <ConfirmDialog open={removing !== null} onOpenChange={(o) => !o && setRemoving(null)} title={t("trigger.clients.delete_title")} message={t("trigger.clients.delete_confirm", { name: removing?.name ?? "" })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </div>
  );
}

/** Adres do skopiowania. */
function AddressField({ label, url, action }: { label: string; url: string; action?: ReactNode }) {
  const t = useT();
  const id = useId();
  const [copied, setCopied] = useState<string | null>(null);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(url);
    } catch {
      setCopied(null);
    }
  };
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm text-muted">
        {label}
      </label>
      <div className="flex gap-2">
        <input id={id} readOnly value={url} onFocus={(e) => e.currentTarget.select()} className="min-w-0 flex-1 rounded-md border border-field bg-surface px-2.5 py-1.5 font-mono text-xs" />
        <Button onClick={() => void copy()}>{copied === url ? t("trigger.copied") : t("trigger.copy")}</Button>
        {action}
      </div>
    </div>
  );
}

/** Adres w sieci wewnętrznej, a dla usługi dostępnej z zewnątrz także adres mostu. */
function Addresses({ path, soap, wsdl = false, form = false, channels = "form", external, publicBase, action }: { path: string; soap: boolean; wsdl?: boolean; form?: boolean; channels?: FormChannels; external: boolean; publicBase: string | null; action?: ReactNode }) {
  const t = useT();
  const apiPath = path.replace("/public/form/", "/api/form-api/");
  const list = !form
    ? [{ label: t(soap ? "trigger.soap_url" : "trigger.hook_url"), path }, ...(wsdl ? [{ label: t("trigger.soap.wsdl_url"), path: `${path}?wsdl` }] : [])]
    : [
        ...(channels !== "api" ? [{ label: t("trigger.form.url"), path }] : []),
        ...(channels !== "form"
          ? [
              { label: t("trigger.form.api_url"), path: apiPath },
              { label: t("trigger.form.openapi_url"), path: `${apiPath}/openapi.json` },
            ]
          : []),
      ];
  return (
    <>
      {list.map((a, i) => (
        <AddressField key={a.path} label={a.label} url={`${window.location.origin}${a.path}`} action={i === 0 ? action : undefined} />
      ))}
      {external && publicBase && list.map((a) => <AddressField key={a.path} label={form || wsdl ? `${a.label} (${t("trigger.external.tile")})` : t("trigger.external.url")} url={`${publicBase}${a.path}`} />)}
      {external && !publicBase && <p className="text-xs text-warning">{t("trigger.external.no_url")}</p>}
    </>
  );
}

const usageKey = (channels: FormChannels) => (channels === "form" ? "trigger.form.usage" : channels === "api" ? "trigger.form.api_usage" : "trigger.form.both_usage");

/** Wygenerowanie nowego tokena webhooka (stary przestaje działać); adres pokazuje osobny ekran. */
function WebhookToken({ serviceId, oauth, soap, wsdl, form = false, channels, external }: { serviceId: string; oauth: boolean; soap: boolean; wsdl: boolean; form?: boolean; channels: FormChannels; external: boolean }) {
  const t = useT();
  const [error, setError] = useState<string | null>(null);
  const [path, setPath] = useState<string | null | undefined>(undefined);
  const [publicBase, setPublicBase] = useState<string | null>(null);
  useEffect(() => {
    api<{ hook_path: string | null; public_base?: string | null }>(`/trigger-services/${serviceId}/token`).then(
      (r) => {
        setPath(r.hook_path);
        setPublicBase(r.public_base ?? null);
      },
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [serviceId]);
  const [confirming, setConfirming] = useState(false);
  const rotate = async () => {
    setConfirming(false);
    try {
      const r = await api<{ hook_path: string }>(`/trigger-services/${serviceId}/token`, { method: "POST" });
      setPath(r.hook_path);
    } catch (e) {
      setError(humanMessage(e));
    }
  };
  // nowy adres unieważnia stary u nadawców, więc ikona pyta przed wykonaniem
  const renew = (
    <span className="flex shrink-0 items-center gap-1">
      <Editing><Button variant="ghost" aria-label={t("trigger.rotate")} title={t("trigger.rotate")} onClick={() => setConfirming(true)}>
        <RefreshCw size={14} aria-hidden />
      </Button></Editing>
      <InfoTip text={t("trigger.rotate_hint")} label={`${t("info.more")}: ${t("trigger.rotate")}`} />
    </span>
  );
  return (
    <div className="space-y-2">
      {error && <p className="text-xs text-danger">{error}</p>}
      {path ? (
        <div className="flex flex-col gap-2">
          <Addresses path={path} soap={soap} wsdl={wsdl} form={form} channels={channels} external={external} publicBase={publicBase} action={renew} />
          <p className="text-xs text-muted">{t(form ? usageKey(channels) : soap ? "trigger.soap_usage" : oauth ? "trigger.hook_usage_oauth" : "trigger.hook_usage")}</p>
        </div>
      ) : (
        path === null && (
          <div className="flex items-center gap-2">
            <p className="text-xs text-muted">{t("trigger.hook_legacy")}</p>
            {renew}
          </div>
        )
      )}
      <ConfirmDialog open={confirming} onOpenChange={setConfirming} title={t("trigger.rotate")} message={t("trigger.rotate_confirm")} confirmLabel={t("trigger.rotate_do")} onConfirm={rotate} />
    </div>
  );
}

/** Adres webhooka (`/config/triggers/:id/hook`) — token widać tylko tutaj, zaraz po utworzeniu albo rotacji. */
export function TriggerHookPage() {
  const t = useT();
  const { serviceId = "" } = useParams();
  const { state } = useLocation() as { state: { hookPath?: string; wsdl?: boolean; publicBase?: string | null; external?: boolean; channels?: FormChannels } | null };
  const [stored, setStored] = useState<{ hook_path: string | null; public_base?: string | null; external?: boolean; channels?: FormChannels } | null>(null);
  useEffect(() => {
    if (state?.hookPath) return;
    api<{ hook_path: string | null; public_base?: string | null; external?: boolean; channels?: FormChannels }>(`/trigger-services/${serviceId}/token`).then(
      (r) => setStored(r),
      () => setStored(null),
    );
  }, [serviceId, state?.hookPath]);
  const path = state?.hookPath ?? stored?.hook_path;
  const soap = Boolean(path?.startsWith("/api/soap/"));
  const form = Boolean(path?.startsWith("/public/form/"));
  const bridge = useBridge();
  const external = Boolean(state?.hookPath ? state.external : stored?.external && bridge.enabled);
  const publicBase = (state?.hookPath ? state.publicBase : stored?.public_base) ?? null;
  const channels = (state?.hookPath ? state.channels : stored?.channels) ?? "form";
  return (
    <Page title={t(form ? "trigger.form.title" : soap ? "trigger.soap_title" : "trigger.hook_title")} crumbs={[{ label: t("nav.triggers"), to: BASE }]} actions={<LinkButton to={`${BASE}/${serviceId}`}>{t("trigger.hook_done")}</LinkButton>}>
      {path ? (
        <div className="space-y-3 rounded-lg border border-border bg-surface p-4">
          <p className="text-sm">{t("trigger.hook_once")}</p>
          <Addresses path={path} soap={soap} wsdl={state?.wsdl} form={form} channels={channels} external={external} publicBase={publicBase} />
          <p className="text-xs text-muted">{t(form ? usageKey(channels) : soap ? "trigger.soap_usage" : "trigger.hook_usage")}</p>
        </div>
      ) : (
        <Alert>{t("trigger.hook_gone")}</Alert>
      )}
    </Page>
  );
}

const EMPTY_ENVELOPE = `<?xml version="1.0" encoding="utf-8"?>
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">
  <soap:Body>
    <Zdarzenie>
      <klucz>wartość</klucz>
    </Zdarzenie>
  </soap:Body>
</soap:Envelope>`;

/** Testowe zdarzenie (`/config/triggers/:id/test`): treść JSON albo koperta SOAP, tą samą drogą co prawdziwe żądanie. */
export function TriggerTestPage() {
  const t = useT();
  const { serviceId = "" } = useParams();
  const [body, setBody] = useState("");
  /** Odbiornik SOAP testuje się kopertą; `examples` to przykład każdej operacji kontraktu. */
  const [soap, setSoap] = useState(false);
  const [examples, setExamples] = useState<{ name: string; envelope: string }[]>([]);
  const [operation, setOperation] = useState("");
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState<{ event_id: string; duplicate: boolean } | null>(null);
  const [event, setEvent] = useState<TriggerEvent | null>(null);

  const load = useCallback(
    (eventId: string) =>
      api<{ items: TriggerEvent[] }>(`/trigger-services/${serviceId}/events`).then(
        (r) => setEvent(r.items.find((e) => e.id === eventId) ?? null),
        () => undefined,
      ),
    [serviceId],
  );
  useEffect(() => {
    if (!sent) return;
    void load(sent.event_id);
    const timer = setInterval(() => void load(sent.event_id), 2000);
    return () => clearInterval(timer);
  }, [sent, load]);

  // przykład usługi to gotowa treść próby
  useEffect(() => {
    api<TriggerService>(`/trigger-services/${serviceId}`).then(
      (s) => {
        if (s.kind === "soap") {
          setSoap(true);
          api<{ operations: { name: string; envelope: string }[] }>(`/trigger-services/${serviceId}/soap-example`).then(
            (r) => {
              setExamples(r.operations);
              setOperation(r.operations[0]?.name ?? "");
              setBody((now) => now || (r.operations[0]?.envelope ?? EMPTY_ENVELOPE));
            },
            (e: unknown) => setError(humanMessage(e)),
          );
          return;
        }
        const sample = s.config?.sample;
        if (sample?.kind === "json") setBody((now) => now || JSON.stringify(sample.json, null, 2));
      },
      () => undefined,
    );
  }, [serviceId]);

  const send = async () => {
    setError(null);
    let payload: unknown = null;
    if (!soap) {
      try {
        payload = JSON.parse(body);
      } catch {
        setError(t("trigger.test.bad_json"));
        return;
      }
      if (typeof payload !== "object" || payload === null || Array.isArray(payload)) {
        setError(t("trigger.test.bad_json"));
        return;
      }
    }
    setBusy(true);
    setEvent(null);
    try {
      const idempotency_key = key.trim() || null;
      setSent(await api<{ event_id: string; duplicate: boolean }>(`/trigger-services/${serviceId}/${soap ? "test-soap" : "test-event"}`, { method: "POST", body: soap ? { envelope: body, idempotency_key } : { payload, idempotency_key } }));
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Page
      title={t("trigger.test")}
      crumbs={[{ label: t("nav.triggers"), to: BASE }, { label: t("trigger.back"), to: `${BASE}/${serviceId}` }]}
      actions={
        <Button variant="primary" onClick={() => void send()} disabled={busy}>
          <Send size={14} aria-hidden />
          {t("trigger.test.send")}
        </Button>
      }
    >
      {error && <Alert>{error}</Alert>}
      {examples.length > 1 && (
        <Segmented<string>
          label={t("trigger.soap.operation")}
          value={operation}
          onChange={(name) => {
            setOperation(name);
            setBody(examples.find((e) => e.name === name)?.envelope ?? "");
          }}
          options={examples.map((e) => ({ value: e.name, label: e.name }))}
        />
      )}
      <TextArea label={t(soap ? "trigger.soap.envelope" : "trigger.test.body")} value={body} onChange={setBody} rows={18} mono placeholder={soap ? EMPTY_ENVELOPE : "{\n  \"klucz\": \"wartość\"\n}"} />
      <InputField label={t("trigger.test.key")} value={key} onChange={setKey} />
      {sent && (
        <div role="status" className="space-y-1 rounded-lg border border-border bg-surface px-3 py-2 text-sm">
          <p>{sent.duplicate ? t("trigger.test.duplicate") : t("trigger.test.accepted")}</p>
          {event && (
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <span className={STATUS_LOOK[event.status].tone}>{t(`trigger.status.${event.status}`)}</span>
              {event.runs.map((id) => (
                <Link key={id} to={`/runs/${id}`} className="link">
                  {t("trigger.run")}
                </Link>
              ))}
              {event.error && <span className="text-danger">{event.error}</span>}
            </div>
          )}
        </div>
      )}
    </Page>
  );
}
