// SPDX-License-Identifier: LicenseRef-ABPM
import { Download, KeyRound, Plus } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Button, Card, ConfirmDialog, FilterBar, FormPage, InputField, PickerField, ProgressIndicator, Switch, TileActions, useClientList, type PickerSource } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { KEYS, type SettingItem } from "./api";
import { useFilterState } from "@/shared/filterState";

export interface ApiClient {
  id: string;
  name: string;
  client_id: string;
  objects: { id: string; key: string; name: string; api_enabled: boolean }[];
  created_at: string;
  last_used_at: string | null;
  client_secret?: string;
}

const BASE = "/settings?tab=system";
const clientPath = (id: string) => `${BASE}&api_client=${id}`;

const OBJECTS: PickerSource<{ id: string; key: string; name: string }> = {
  path: "/objects?api=true",
  toItem: (o) => ({ id: o.id, label: o.name, detail: o.key, to: `/config/objects/${o.id}` }),
};

/** Ustawienia → System: klienci API danych (inne systemy pobierające rekordy) i przełączniki dostępu. */
export function ApiClientsCard({ items, errors, save, onOpen }: { items: Record<string, SettingItem>; errors: Record<string, string | null>; save: (key: string, value: unknown) => Promise<boolean>; onOpen: (id: string) => void }) {
  const t = useT();
  const [clients, setClients] = useState<ApiClient[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useFilterState("api-clients.query", "");
  const load = useCallback(() => {
    api<{ items: ApiClient[] }>("/ext/api-clients").then((r) => setClients(r.items), (e: unknown) => setError(humanMessage(e)));
  }, []);
  useEffect(load, [load]);
  const needle = query.trim().toLowerCase();
  const found = (clients ?? []).filter((c) => c.name.toLowerCase().includes(needle));
  const list = useClientList({ inline: true, key: "api-clients", items: found, nameOf: (c) => c.name, query, onQuery: setQuery });
  return (
    <Card
      title={t("api_clients.title")}
      icon={KeyRound}
      info={t("api_clients.info")}
      collapseKey="settings-api-clients"
      actions={
        <Button onClick={() => onOpen("new")}>
          <Plus size={14} aria-hidden /> {t("api_clients.new")}
        </Button>
      }
    >
      <Switch checked={items[KEYS.extEnabled]?.value === true} onChange={(v) => void save(KEYS.extEnabled, v)} label={t("api_clients.enable")} />
      {items[KEYS.bridgeEnabled]?.value === true && <Switch checked={items[KEYS.extBridge]?.value === true} onChange={(v) => void save(KEYS.extBridge, v)} label={t("api_clients.bridge")} />}
      {errors[KEYS.extEnabled] && <p className="text-xs text-danger">{errors[KEYS.extEnabled]}</p>}
      {error && <Alert>{error}</Alert>}
      <ProgressIndicator active={clients === null && !error} />
      {!!clients?.length && (
        <>
          <FilterBar extra={list.views} search={query} onSearch={setQuery} searchLabel={t("api_clients.search")} label={t("filters.title")} active={[]} />
          {list.bar}
        </>
      )}
      {clients?.length === 0 && <p className="text-sm text-muted">{t("api_clients.empty")}</p>}
      <ul className="divide-y divide-border">
        {list.shown.map((c) => (
          <li key={c.id} className="flex items-center gap-3 py-1.5">
            <Link to={clientPath(c.id)} className="flex min-w-0 flex-1 flex-wrap items-baseline justify-between gap-2 rounded-md px-2 py-1 hover:bg-raised">
              <span className="break-words text-sm font-medium">{c.name}</span>
              <span className="break-words text-xs text-muted">{c.objects.map((o) => o.name).join(", ") || t("api_clients.no_objects")}</span>
            </Link>
            <TileActions name={c.name} editTo={clientPath(c.id)} deletePath={`/ext/api-clients/${c.id}`} deleteTitle={t("api_clients.delete.title")} deleteMessage={t("api_clients.delete.message", { name: c.name })} onDeleted={load} onError={setError} />
          </li>
        ))}
      </ul>
      {list.pager}
    </Card>
  );
}

function Value({ label, value }: { label: string; value: string }) {
  return (
    <p className="text-sm">
      <span className="text-muted">{label}: </span>
      <code className="select-all break-all font-mono text-xs">{value}</code>
    </p>
  );
}

/** Dodawanie i zmiana klienta API (`?tab=system&api_client=<id|new>`). Sekret widać tylko zaraz po utworzeniu. */
export function ApiClientFormPage({ clientId, onCreated }: { clientId: string; onCreated: (id: string) => void }) {
  const t = useT();
  const creating = clientId === "new";
  const [name, setName] = useState("");
  const [objects, setObjects] = useState<string[]>([]);
  const [client, setClient] = useState<ApiClient | null>(null);
  const [secret, setSecret] = useState<string | null>(null);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [rotating, setRotating] = useState(false);

  useEffect(() => {
    if (creating) return;
    api<ApiClient>(`/ext/api-clients/${clientId}`).then(
      (c) => {
        setClient(c);
        setName(c.name);
        setObjects(c.objects.map((o) => o.id));
      },
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, [clientId, creating]);

  const save = async () => {
    setBusy(true);
    setErrors([]);
    try {
      const body = { name, object_ids: objects };
      if (creating) {
        const made = await api<ApiClient>("/ext/api-clients", { method: "POST", body });
        setSecret(made.client_secret ?? null);
        setClient(made);
        onCreated(made.id);
      } else await api(`/ext/api-clients/${clientId}`, { method: "PUT", body });
      return true;
    } catch (e) {
      setErrors([humanMessage(e)]);
      return false;
    } finally {
      setBusy(false);
    }
  };
  const rotate = async () => {
    try {
      const made = await api<ApiClient>(`/ext/api-clients/${clientId}/secret`, { method: "POST" });
      setSecret(made.client_secret ?? null);
    } catch (e) {
      setErrors([humanMessage(e)]);
    }
    setRotating(false);
  };
  const base = `${window.location.origin}/api/ext`;

  return (
    <FormPage
      title={creating ? t("api_clients.new") : name || "…"}
      crumbs={[{ label: t("nav.settings"), to: BASE }]}
      cancelTo={BASE}
      onSubmit={save}
      autoSave={creating ? undefined : client?.id === clientId ? [name, objects] : null}
      submitLabel={creating ? t("agent.create") : undefined}
      busy={busy}
      errors={errors}
      cardTitle={t("api_clients.title")}
      collapseKey="api-client.definition"
      extraActions={
        creating ? undefined : (
          <>
            <a href={`/api/ext/api-clients/${clientId}/openapi.json`} download="openapi.json" className="inline-flex items-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium text-muted hover:bg-raised hover:text-text">
              <Download size={14} aria-hidden />
              {t("api_clients.openapi")}
            </a>
            <Button variant="ghost" onClick={() => setRotating(true)}>
              {t("api_clients.rotate")}
            </Button>
          </>
        )
      }
      below={
        client && (
          <Card title={t("api_clients.connect")} icon={KeyRound} collapseKey="api-client.connect">
            {secret && <p className="text-sm text-warning">{t("api_clients.secret.once")}</p>}
            <Value label={t("api_clients.client_id")} value={client.client_id} />
            {secret && <Value label={t("api_clients.secret")} value={secret} />}
            <Value label={t("api_clients.token_url")} value={`${base}/oauth/token`} />
            <Value label={t("api_clients.api_url")} value={`${base}/v1/objects`} />
          </Card>
        )
      }
    >
      <InputField label={t("api_clients.name")} value={name} onChange={setName} required />
      <div className="space-y-1">
        <p className="text-sm text-muted">{t("api_clients.objects")}</p>
        <PickerField label={t("api_clients.objects")} source={OBJECTS} value={objects} onChange={setObjects} addLabel={t("api_clients.objects.add")} empty={<p className="text-sm text-muted">{t("api_clients.objects.empty")}</p>} modalOnly />
      </div>
      <ConfirmDialog open={rotating} onOpenChange={setRotating} title={t("api_clients.rotate.title")} message={t("api_clients.rotate.message")} confirmLabel={t("api_clients.rotate")} onConfirm={rotate} />
    </FormPage>
  );
}
