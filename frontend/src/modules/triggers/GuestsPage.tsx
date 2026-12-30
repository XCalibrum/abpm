// SPDX-License-Identifier: LicenseRef-ABPM
import { Copy, KeyRound, LogOut, Send, Trash2, UserCheck, UserX } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Alert, Button, Card, ConfirmDialog, InputField, Page, Pagination, ProgressIndicator, Switch, TextArea, usePageSize } from "@/modules/design_system";
import { PAGE_SIZES } from "@/modules/design_system/listState";
import { api, humanMessage } from "@/shared/api";
import { GuestSource, type Source } from "./GuestSource";
import { useLocale, useT } from "@/shared/i18n";
import { useFilterState } from "@/shared/filterState";
import { pageParams, searchParam, useAssistantList } from "@/shared/assistantList";

const BASE = "/config/triggers";
/** Lista odświeża się sama: stan wysyłki i ostatnie wejście zmieniają się w tle. */
const REFRESH_MS = 5000;

interface Config extends Source {
  code_hours: number;
  session_hours: number;
  send_after_login: boolean;
  code_request: boolean;
}
export interface GuestRow {
  id: string;
  email: string;
  name: string;
  active: boolean;
  code: string | null;
  code_expires_at: string | null;
  locked_until: string | null;
  last_login_at: string | null;
  logged_in: boolean;
  send_state: "" | "queued" | "sent" | "error";
  send_error: string;
  record_id?: string | null;
  problem?: "" | "gone" | "duplicate";
}
type Draft = Omit<Config, "code_hours" | "session_hours"> & { code_hours: string; session_hours: string };
interface Overview {
  items: GuestRow[];
  total: number;
  config: Config;
  mail_ready: boolean;
  sends?: { queued: number; sent: number; error: number };
}

/** Goście usługi (`/config/triggers/:id/guests`). */
export function GuestsPage() {
  const t = useT();
  const { serviceId = "" } = useParams();
  return <GuestsPanel kind="trigger" subjectId={serviceId} crumbs={[{ label: t("nav.triggers"), to: BASE }, { label: t("trigger.back"), to: `${BASE}/${serviceId}` }]} />;
}

/** Kto może wejść z kodem jednorazowym do elementu (usługa albo element dodatku), ich kody i ustawienia. */
export function GuestsPanel({ kind, subjectId, crumbs }: { kind: string; subjectId: string; crumbs: { label: string; to: string }[] }) {
  const t = useT();
  const locale = useLocale();
  // pola do wstępnego wypełnienia ma tylko formularz usługi
  const serviceId = kind === "trigger" ? subjectId : "";
  const base = `/guests/${kind}/${subjectId}`;
  const [data, setData] = useState<Overview | null>(null);
  const [q, setQ] = useFilterState("guests.query", "");
  const [page, setPage] = useState(1);
  const [size, setSize] = usePageSize();
  const [error, setError] = useState<string | null>(null);
  const [config, setConfig] = useState<Draft | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [inviting, setInviting] = useState(false);
  const [saved, setSaved] = useState(false);
  const [text, setText] = useState("");
  const [added, setAdded] = useState<{ added: number; existing: number; invalid: string[] } | null>(null);
  const [busy, setBusy] = useState(false);
  const [removing, setRemoving] = useState<GuestRow | null>(null);
  const [copied, setCopied] = useState("");

  const load = useCallback(
    () =>
      api<Overview>(`${base}?q=${encodeURIComponent(q)}&limit=${size}&offset=${(page - 1) * size}`).then(
        (found) => {
          setData(found);
          // ustawienia wczytują się raz, żeby odświeżanie listy nie nadpisało edycji
          setConfig((now) => now ?? { ...found.config, code_hours: String(found.config.code_hours), session_hours: String(found.config.session_hours) });
        },
        (e: unknown) => setError(humanMessage(e)),
      ),
    [base, q, size, page],
  );
  useEffect(() => {
    void load();
    const timer = setInterval(() => void load(), REFRESH_MS);
    return () => clearInterval(timer);
  }, [load]);

  // rekordy z obiektu dochodzą na listę porcjami: przy wejściu na ekran i po zapisie źródła
  const sync = useCallback(async () => {
    setSyncing(true);
    try {
      for (let offset: number | null = 0; offset !== null; ) offset = (await api<{ next: number | null }>(`${base}/sync?offset=${offset}`, { method: "POST" })).next;
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setSyncing(false);
    }
  }, [base]);
  const hasObject = Boolean(data?.config.object_id);
  useEffect(() => {
    if (hasObject) void sync().then(load);
    // tylko przy wejściu i zmianie źródła, nie przy każdym odświeżeniu listy
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hasObject, sync]);

  // czat na ekranie: lista gości bez kodów wejścia
  useAssistantList(data ? { params: [searchParam(t, q, (v) => (setQ(v), setPage(1))), ...pageParams(t, page, setPage, size, setSize, PAGE_SIZES.tiles)], total: data.total, items: data.items.map((g) => ({ id: g.id, name: g.name || g.email })), ready: true } : null);

  const act = async (work: () => Promise<unknown>) => {
    setError(null);
    setBusy(true);
    try {
      await work();
      await load();
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const saveConfig = () =>
    config &&
    act(async () => {
      setSaved(false);
      await api(`${base}/settings`, { method: "PUT", body: { ...config, code_hours: Number(config.code_hours) || 24, session_hours: Number(config.session_hours) || 12 } });
      setSaved(true);
      if (config.object_id) await sync();
    });
  const add = () =>
    act(async () => {
      setAdded(null);
      const result = await api<{ added: number; existing: number; invalid: string[] }>(`${base}/import`, { method: "POST", body: { text, language: locale } });
      setAdded(result);
      // niepoprawne fragmenty zostają w polu do poprawienia
      setText(result.invalid.join("\n"));
    });
  const copy = async (code: string) => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(code);
    } catch {
      setCopied("");
    }
  };
  const when = (iso: string) => new Date(iso).toLocaleString(locale === "pl" ? "pl-PL" : "en-GB", { dateStyle: "short", timeStyle: "short" });

  return (
    <Page title={t("trigger.guests")} crumbs={crumbs}>
      {error && <Alert>{error}</Alert>}
      {!data || !config ? (
        !error && <ProgressIndicator active step={t("common.loading")} />
      ) : (
        <>
          <Card title={t("trigger.guests.source")} collapseKey="trigger.guests.source">
            <GuestSource serviceId={serviceId} value={config} onChange={(source) => setConfig({ ...config, ...source })} />
            <div className="flex items-center gap-3">
              <Button variant="primary" aria-label={t("trigger.guests.source_save")} onClick={() => void saveConfig()} disabled={busy || (Boolean(config.object_id) && !config.email_field)}>
                {t("common.save")}
              </Button>
              {syncing && <ProgressIndicator active step={t("trigger.guests.syncing")} />}
            </div>
          </Card>
          <Card title={t("trigger.guests.add")} collapseKey="trigger.guests.add">
            <TextArea mono label={t("trigger.guests.addresses")} value={text} onChange={setText} rows={3} placeholder={"anna@firma.pl\nJan Kowalski <jan@firma.pl>"} />
            <div className="flex flex-wrap items-center gap-3">
              <Button variant="primary" onClick={() => void add()} disabled={!text.trim() || busy}>
                {t("trigger.guests.add_do")}
              </Button>
              {added && (
                <span role="status" className="text-sm text-muted">
                  {t("trigger.guests.added", { added: added.added, existing: added.existing, invalid: added.invalid.length })}
                </span>
              )}
            </div>
          </Card>
          <Card title={t("trigger.guests.list")} collapseKey="trigger.guests.list">
            <InputField
              label={t("trigger.guests.search")}
              value={q}
              onChange={(value) => {
                setQ(value);
                setPage(1);
              }}
            />
            {data.mail_ready && data.total > 0 && (
              <div className="flex flex-wrap items-center gap-3">
                <Button onClick={() => setInviting(true)} disabled={busy}>
                  <Send size={14} aria-hidden />
                  {t("trigger.guests.invite")}
                </Button>
                {data.sends && data.sends.queued + data.sends.sent + data.sends.error > 0 && (
                  <span role="status" className="text-xs text-muted">
                    {t("trigger.guests.sends", data.sends)}
                  </span>
                )}
                {Boolean(data.sends?.queued) && <ProgressIndicator active step={t("trigger.guests.send_queued")} />}
              </div>
            )}
            {data.items.length === 0 ? (
              <p className="text-sm text-muted">{t("trigger.guests.empty")}</p>
            ) : (
              <ul aria-label={t("trigger.guests.list")} className="divide-y divide-border">
                {data.items.map((g) => (
                  <li key={g.id} aria-label={g.email} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2 text-sm">
                    <span className="min-w-0 flex-1 basis-56">
                      <span className="block truncate">{g.name || g.email}</span>
                      {g.name && <span className="block truncate text-xs text-muted">{g.email}</span>}
                      <span className="flex flex-wrap gap-x-3 text-xs text-muted">
                        {g.record_id && !g.problem && <span>{t("trigger.guests.from_record")}</span>}
                        {g.problem && <span className="text-danger">{t(`trigger.guests.problem_${g.problem}`)}</span>}
                        {!g.active && <span className="text-warning">{t("trigger.guests.off")}</span>}
                        {g.locked_until && <span className="text-warning">{t("trigger.guests.locked", { time: when(g.locked_until) })}</span>}
                        {g.logged_in && <span className="text-success">{t("trigger.guests.logged_in")}</span>}
                        {g.last_login_at && <span>{t("trigger.guests.last_login", { time: when(g.last_login_at) })}</span>}
                        {g.send_state && (
                          <span className={g.send_state === "error" ? "text-danger" : undefined}>
                            {t(`trigger.guests.send_${g.send_state}`)}
                            {g.send_error ? `: ${g.send_error}` : ""}
                          </span>
                        )}
                      </span>
                    </span>
                    <span className="flex items-center gap-1">
                      {g.code ? (
                        <>
                          <code className="rounded-md border border-border bg-raised px-2 py-0.5 text-xs" title={g.code_expires_at ? t("trigger.guests.valid_to", { time: when(g.code_expires_at) }) : undefined}>
                            {g.code}
                          </code>
                          <Button variant="ghost" aria-label={t("trigger.guests.copy", { email: g.email })} title={copied === g.code ? t("trigger.copied") : t("trigger.copy")} onClick={() => void copy(g.code!)}>
                            <Copy size={14} aria-hidden className={copied === g.code ? "text-success" : undefined} />
                          </Button>
                        </>
                      ) : (
                        <span className="text-xs text-muted">{t("trigger.guests.no_code")}</span>
                      )}
                    </span>
                    <span className="flex items-center gap-1">
                      <Button variant="ghost" aria-label={t("trigger.guests.new_code", { email: g.email })} title={t("trigger.guests.new_code", { email: g.email })} disabled={busy} onClick={() => void act(() => api(`${base}/${g.id}/code`, { method: "POST" }))}>
                        <KeyRound size={14} aria-hidden />
                      </Button>
                      {data.mail_ready && g.active && (
                        <Button variant="ghost" aria-label={t("trigger.guests.send", { email: g.email })} title={t("trigger.guests.send", { email: g.email })} disabled={busy} onClick={() => void act(() => api(`${base}/${g.id}/send`, { method: "POST" }))}>
                          <Send size={14} aria-hidden />
                        </Button>
                      )}
                      {g.logged_in && (
                        <Button variant="ghost" aria-label={t("trigger.guests.logout", { email: g.email })} title={t("trigger.guests.logout", { email: g.email })} disabled={busy} onClick={() => void act(() => api(`${base}/${g.id}/logout`, { method: "POST" }))}>
                          <LogOut size={14} aria-hidden />
                        </Button>
                      )}
                      <Button variant="ghost" aria-label={t(g.active ? "trigger.guests.disable" : "trigger.guests.enable", { email: g.email })} title={t(g.active ? "trigger.guests.disable" : "trigger.guests.enable", { email: g.email })} disabled={busy} onClick={() => void act(() => api(`${base}/${g.id}`, { method: "PATCH", body: { active: !g.active } }))}>
                        {g.active ? <UserX size={14} aria-hidden /> : <UserCheck size={14} aria-hidden />}
                      </Button>
                      {/* gościa z działającego rekordu się wyłącza, bo usunięty wróciłby z obiektu */}
                      {(!g.record_id || g.problem) && (
                        <Button variant="ghost" aria-label={t("trigger.guests.delete", { email: g.email })} title={t("trigger.guests.delete", { email: g.email })} disabled={busy} onClick={() => setRemoving(g)}>
                          <Trash2 size={14} aria-hidden />
                        </Button>
                      )}
                    </span>
                  </li>
                ))}
              </ul>
            )}
            <Pagination page={page} size={size} total={data.total} onPage={setPage} onSize={setSize} />
          </Card>
          <Card title={t("trigger.guests.settings")} collapseKey="trigger.guests.settings">
            <div className="grid gap-3 sm:grid-cols-2">
              <InputField label={t("trigger.guests.code_hours")} type="number" min={1} max={8760} value={config.code_hours} onChange={(code_hours) => setConfig({ ...config, code_hours })} />
              <InputField label={t("trigger.guests.session_hours")} type="number" min={1} max={720} value={config.session_hours} onChange={(session_hours) => setConfig({ ...config, session_hours })} />
            </div>
            <Switch label={t("trigger.guests.code_request")} checked={config.code_request} onChange={(code_request) => setConfig({ ...config, code_request })} />
            <Switch label={t("trigger.guests.send_after_login")} checked={config.send_after_login} onChange={(send_after_login) => setConfig({ ...config, send_after_login })} />
            {!data.mail_ready && <p className="text-xs text-muted">{t("trigger.guests.no_mail")}</p>}
            <div className="flex items-center gap-3">
              <Button variant="primary" onClick={() => void saveConfig()} disabled={busy}>
                {t("common.save")}
              </Button>
              {saved && (
                <span role="status" className="text-xs text-success">
                  {t("trigger.guests.saved")}
                </span>
              )}
            </div>
          </Card>
        </>
      )}
      <ConfirmDialog
        open={inviting}
        onOpenChange={setInviting}
        title={t("trigger.guests.invite")}
        message={t("trigger.guests.invite_confirm", { count: data?.total ?? 0 })}
        confirmLabel={t("trigger.guests.invite_do")}
        onConfirm={async () => {
          setInviting(false);
          await act(() => api(`${base}/invite`, { method: "POST", body: {} }));
        }}
      />
      <ConfirmDialog
        open={removing !== null}
        onOpenChange={(open) => !open && setRemoving(null)}
        title={t("trigger.guests.delete_title")}
        message={t("trigger.guests.delete_confirm", { email: removing?.email ?? "" })}
        confirmLabel={t("common.delete")}
        onConfirm={async () => {
          const guest = removing;
          setRemoving(null);
          if (guest) await act(() => api(`${base}/${guest.id}`, { method: "DELETE" }));
        }}
      />
    </Page>
  );
}
