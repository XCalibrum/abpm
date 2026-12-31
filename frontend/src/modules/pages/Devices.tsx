// SPDX-License-Identifier: LicenseRef-ABPM
/** Urządzenia strony (`/config/triggers/:serviceId/devices`): tablety przy salce albo recepcji. Lista, dodawanie,
 *  połączenie kodem (także QR) i odwołanie, a obok ikona aplikacji strony. */
import { Plus, RefreshCw, Tablet, Trash2, Upload } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import { encode } from "uqr";
import { Alert, Button, Card, ConfirmDialog, FormPage, InputField, LinkButton, Page, PAGE_SIZES, Pagination, ProgressIndicator, TextField, Tile, TileActions, TileGrid, usePageSize } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { pageParams, searchParam, useAssistantList } from "@/shared/assistantList";
import { useLocale, useT } from "@/shared/i18n";
import { letterIcon, pictureIcon } from "./appIcon";
import { KioskHelp } from "./kioskHelp";
import { useFilterState } from "@/shared/filterState";

export interface Device {
  id: string;
  name: string;
  idle_seconds: number;
  refresh_seconds: number;
  paired: boolean;
  paired_at: string | null;
  last_seen_at: string | null;
  code_expires_at: string | null;
}
interface Overview {
  page: string;
  published: boolean;
  consent: boolean;
  slug: string;
  icon: string;
  items: Device[];
  total: number;
}
type Paired = Device & { slug: string; code?: string };

const CONFIG = "/config/triggers";

export const kioskAddress = (slug: string, code: string) => `${window.location.origin}/kiosk/${slug}/#kod=${code}`;

function useStatus() {
  const t = useT();
  const locale = useLocale();
  return (d: Device) => {
    if (d.paired) return d.last_seen_at ? t("pages.devices.seen", { when: new Date(d.last_seen_at).toLocaleString(locale) }) : t("pages.devices.paired");
    return t(d.code_expires_at ? "pages.devices.waiting" : "pages.devices.unpaired");
  };
}

function AppCard({ serviceId, data, onChanged, onError }: { serviceId: string; data: Overview; onChanged: () => void; onError: (m: string) => void }) {
  const t = useT();
  const [busy, setBusy] = useState(false);
  const send = async (make: () => Promise<unknown>) => {
    setBusy(true);
    try {
      await make();
      onChanged();
    } catch (e) {
      onError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const src = data.icon ? `/api/kiosk/${data.slug}/icon.png?v=${data.icon}` : "/icons/icon-192.png";
  return (
    <Card title={t("pages.devices.app")} collapseKey="page.devices.app">
      <div className="flex flex-wrap items-center gap-4">
        <img src={src} alt={t("pages.devices.icon")} width={72} height={72} className="rounded-2xl border border-border" />
        <div className="min-w-0 space-y-2">
          <p className="break-words text-sm font-semibold">{data.page}</p>
          <div className="flex flex-wrap gap-2">
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-md border border-border bg-raised px-3 py-1.5 text-sm font-medium focus-within:border-accent hover:border-accent/60">
              <Upload size={14} aria-hidden />
              {t("pages.devices.icon_choose")}
              <input
                type="file"
                accept="image/*"
                className="sr-only"
                disabled={busy}
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  e.target.value = "";
                  if (file) void send(async () => api(`/trigger-services/${serviceId}/app-icon`, { method: "PUT", body: { png: await pictureIcon(file) } }));
                }}
              />
            </label>
            {busy && <ProgressIndicator active step={t("pages.loading")} />}
            {data.icon && (
              <Button variant="ghost" busy={busy} onClick={() => void send(() => api(`/trigger-services/${serviceId}/app-icon`, { method: "DELETE" }))}>
                {t("pages.devices.icon_reset")}
              </Button>
            )}
          </div>
        </div>
      </div>
    </Card>
  );
}

export function PageDevicesPage() {
  const t = useT();
  const status = useStatus();
  const { serviceId = "" } = useParams();
  const [data, setData] = useState<Overview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useFilterState("devices.query", "");
  const [page, setPage] = useState(1);
  const [size, setSize] = usePageSize("tiles");
  const load = useCallback(async () => {
    try {
      const query = new URLSearchParams({ q, limit: String(size), offset: String((page - 1) * size) });
      setData(await api<Overview>(`/trigger-services/${serviceId}/devices?${query}`));
      setError(null);
    } catch (e) {
      setError(humanMessage(e));
    }
  }, [serviceId, q, page, size]);
  useEffect(() => {
    void load();
  }, [load]);
  const base = `${CONFIG}/${serviceId}/devices`;
  useAssistantList({
    params: [searchParam(t, q, (v) => (setQ(v), setPage(1))), ...pageParams(t, page, setPage, size, setSize, PAGE_SIZES.tiles)],
    total: data?.total,
    items: (data?.items ?? []).map((d) => ({ id: d.id, name: d.name })),
    open: `${base}/{id}`,
    ready: data !== null,
  });
  return (
    <Page
      title={t("pages.devices.title")}
      crumbs={[
        { label: t("nav.triggers"), to: CONFIG },
        { label: data?.page ?? "…", to: `${CONFIG}/${serviceId}` },
      ]}
      actions={
        <LinkButton to={`${base}/new`} variant="primary">
          <Plus size={14} aria-hidden />
          {t("pages.devices.add")}
        </LinkButton>
      }
    >
      {error && <Alert>{error}</Alert>}
      {!data && !error && <ProgressIndicator active step={t("pages.loading")} />}
      {data && (
        <>
          {(!data.published || !data.consent) && (
            <Alert>
              <span>{t(data.published ? "pages.devices.consent_missing" : "pages.devices.unpublished")} </span>
              {data.published && (
                <LinkButton to={`${CONFIG}/${serviceId}`} variant="ghost">
                  {t("pages.devices.consent_open")}
                </LinkButton>
              )}
            </Alert>
          )}
          <Card title={t("pages.devices.list")} collapseKey="page.devices.list" info={t("pages.devices.consent_info")}>
            <div className="space-y-3">
              {(data.total > 0 || q) && (
                <InputField
                  label={t("pages.devices.search")}
                  value={q}
                  onChange={(v) => {
                    setQ(v);
                    setPage(1);
                  }}
                />
              )}
              {data.items.length === 0 ? (
                <p className="text-sm text-muted">{t("pages.devices.empty")}</p>
              ) : (
                <TileGrid label={t("pages.devices.list")} without={["description", "created", "updated"]}>
                  {data.items.map((d) => (
                    <Tile
                      key={d.id}
                      to={`${base}/${d.id}`}
                      mark={<Tablet size={16} aria-hidden />}
                      title={d.name}
                      meta={[status(d)]}
                      action={<TileActions editTo={`${base}/${d.id}`} name={d.name} deletePath={`/trigger-services/${serviceId}/devices/${d.id}`} deleteTitle={t("pages.devices.revoke")} deleteMessage={t("pages.devices.revoke_confirm", { name: d.name })} onDeleted={load} onError={setError} />}
                    />
                  ))}
                </TileGrid>
              )}
              <Pagination kind="tiles" page={page} size={size} total={data.total} onPage={setPage} onSize={setSize} />
            </div>
          </Card>
          <AppCard serviceId={serviceId} data={data} onChanged={() => void load()} onError={setError} />
          <KioskHelp />
        </>
      )}
    </Page>
  );
}

function NewDevice({ serviceId }: { serviceId: string }) {
  const t = useT();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [idle, setIdle] = useState("60");
  const [refresh, setRefresh] = useState("60");
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  const back = `${CONFIG}/${serviceId}/devices`;
  const submit = async () => {
    setBusy(true);
    setErrors([]);
    try {
      const made = await api<Paired>(`/trigger-services/${serviceId}/devices`, { method: "POST", body: { name, idle_seconds: Number(idle || 0), refresh_seconds: Number(refresh || 60) } });
      // pierwsza ikona to litera nazwy strony, żeby na tablecie dało się ją odróżnić od XBPM
      const found = await api<Overview>(`/trigger-services/${serviceId}/devices?limit=1`);
      const letter = found.icon ? "" : letterIcon(found.page);
      if (letter) await api(`/trigger-services/${serviceId}/app-icon`, { method: "PUT", body: { png: letter } });
      navigate(`${back}/${made.id}`, { replace: true, state: { code: made.code } });
    } catch (e) {
      setErrors([humanMessage(e)]);
      setBusy(false);
    }
  };
  return (
    <FormPage title={t("pages.devices.new")} submitLabel={t("agent.create")} crumbs={[{ label: t("pages.devices.title"), to: back }]} cancelTo={back} onSubmit={submit} busy={busy} errors={errors}>
      <Card title={t("pages.devices.settings")} collapseKey="page.devices.new">
        <div className="space-y-3">
          <InputField label={t("pages.devices.name")} value={name} onChange={setName} placeholder={t("pages.devices.name_hint")} maxLength={80} required />
          <InputField label={t("pages.devices.idle")} type="number" min={0} max={3600} value={idle} onChange={setIdle} />
          <InputField label={t("pages.devices.refresh")} type="number" min={15} max={3600} value={refresh} onChange={setRefresh} />
          {busy && <ProgressIndicator active step={t("pages.loading")} />}
        </div>
      </Card>
    </FormPage>
  );
}

function Qr({ address }: { address: string }) {
  const t = useT();
  const matrix = useMemo(() => encode(address, { ecc: "M", border: 2 }).data, [address]);
  return (
    // biały podkład także w ciemnym motywie, bo czytnik potrzebuje ciemnych modułów na jasnym tle
    <svg role="img" aria-label={t("pages.devices.qr")} viewBox={`0 0 ${matrix.length} ${matrix.length}`} className="h-52 w-52 max-w-full rounded-md bg-white" shapeRendering="crispEdges">
      {matrix.flatMap((row, y) => row.map((on, x) => (on ? <rect key={`${x}-${y}`} x={x} y={y} width={1} height={1} fill="#000" /> : null)))}
    </svg>
  );
}

function ExistingDevice({ serviceId, deviceId }: { serviceId: string; deviceId: string }) {
  const t = useT();
  const locale = useLocale();
  const status = useStatus();
  const navigate = useNavigate();
  const state = useLocation().state as { code?: string } | null;
  const [code, setCode] = useState(state?.code ?? "");
  const [device, setDevice] = useState<Paired | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [revoking, setRevoking] = useState(false);
  const back = `${CONFIG}/${serviceId}/devices`;
  const path = `/trigger-services/${serviceId}/devices/${deviceId}`;
  const load = useCallback(() => api<Paired>(path).then(setDevice, (e: unknown) => setError(humanMessage(e))), [path]);
  useEffect(() => {
    void load();
  }, [load]);
  // dopóki czekamy na użycie kodu, sami sprawdzamy, czy tablet się połączył
  const waiting = !!code && !!device?.code_expires_at;
  useEffect(() => {
    if (!waiting) return;
    const timer = window.setInterval(() => void load(), 3000);
    return () => window.clearInterval(timer);
  }, [waiting, load]);
  const act = async (run: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await run();
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const change = (patch: Partial<Device>) =>
    void act(async () => {
      if (!device) return;
      const body = { name: device.name, idle_seconds: device.idle_seconds, refresh_seconds: device.refresh_seconds, ...patch };
      setDevice(await api<Paired>(path, { method: "PUT", body }));
    });
  const address = device && code ? kioskAddress(device.slug, code) : "";
  return (
    <Page
      title={device?.name ?? "…"}
      crumbs={[{ label: t("pages.devices.title"), to: back }]}
      actions={
        <Button variant="ghost" onClick={() => setRevoking(true)}>
          <Trash2 size={14} aria-hidden />
          {t("pages.devices.revoke")}
        </Button>
      }
    >
      {error && <Alert>{error}</Alert>}
      {!device && !error && <ProgressIndicator active step={t("pages.loading")} />}
      {device && (
        <>
          <Card title={t("pages.devices.connect")} collapseKey="page.devices.connect" info={t("pages.devices.connect_info")}>
            <div className="space-y-3">
              <p role="status" className="text-sm">
                {status(device)}
              </p>
              {waiting && device.code_expires_at && (
                <div className="flex flex-wrap items-start gap-4">
                  <Qr address={address} />
                  <div className="min-w-0 flex-1 basis-56 space-y-2">
                    <p className="font-mono text-2xl font-semibold tracking-widest">{code}</p>
                    <p className="text-sm text-muted">{t("pages.devices.expires", { when: new Date(device.code_expires_at).toLocaleTimeString(locale) })}</p>
                    <code aria-label={t("pages.devices.link")} className="block break-all rounded-md border border-border bg-raised px-3 py-2 text-xs">
                      {address}
                    </code>
                  </div>
                </div>
              )}
              <Button
                busy={busy}
                onClick={() =>
                  void act(async () => {
                    const next = await api<Paired>(`${path}/code`, { method: "POST" });
                    setCode(next.code ?? "");
                    setDevice(next);
                  })
                }
              >
                <RefreshCw size={14} aria-hidden />
                {t("pages.devices.new_code")}
              </Button>
              {busy && <ProgressIndicator active step={t("pages.loading")} />}
            </div>
          </Card>
          <Card title={t("pages.devices.settings")} collapseKey="page.devices.settings">
            <div className="space-y-3">
              <TextField label={t("pages.devices.name")} value={device.name} onCommit={(name) => change({ name })} />
              <TextField label={t("pages.devices.idle")} type="number" value={String(device.idle_seconds)} onCommit={(v) => change({ idle_seconds: Number(v) })} />
              <TextField label={t("pages.devices.refresh")} type="number" value={String(device.refresh_seconds)} onCommit={(v) => change({ refresh_seconds: Number(v) })} />
            </div>
          </Card>
          <KioskHelp />
        </>
      )}
      <ConfirmDialog
        open={revoking}
        onOpenChange={setRevoking}
        title={t("pages.devices.revoke")}
        message={t("pages.devices.revoke_confirm", { name: device?.name ?? "" })}
        confirmLabel={t("pages.devices.revoke")}
        busy={busy}
        onConfirm={() =>
          act(async () => {
            await api(path, { method: "DELETE" });
            navigate(back, { replace: true });
          })
        }
      />
    </Page>
  );
}

export function PageDevicePage() {
  const { serviceId = "", deviceId = "new" } = useParams();
  return deviceId === "new" ? <NewDevice serviceId={serviceId} /> : <ExistingDevice key={deviceId} serviceId={serviceId} deviceId={deviceId} />;
}
