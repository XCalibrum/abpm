// SPDX-License-Identifier: LicenseRef-ABPM
import { Copy, KeyRound, LogOut, Send, Trash2, UserCheck, UserX } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { Alert, Button, Card, ConfirmDialog, InputField, LinkButton, Page, Pagination, PickerField, ProgressIndicator, usePageSize } from "@/modules/design_system";
import { PAGE_SIZES } from "@/modules/design_system/listState";
import { useCurrentUser } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { pageParams, searchParam, useAssistantList } from "@/shared/assistantList";
import { useFilterState } from "@/shared/filterState";
import { useLocale, useT } from "@/shared/i18n";
import { BASE, CATALOG, groupSource, personSource, type Access, type Group } from "./guestsApi";
import { PrefillTable } from "./PrefillTable";

const TRIGGERS = "/config/triggers";
/** Lista odświeża się sama: stan wysyłki i ostatnie wejście zmieniają się w tle. */
const REFRESH_MS = 5000;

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
  problem?: "" | "gone" | "duplicate" | "disabled";
}
interface Overview {
  items: GuestRow[];
  total: number;
  access: Access;
  mail_ready: boolean;
  sends?: { queued: number; sent: number; error: number };
}
type Cursor = { source: number; offset: number } | null;

/** Goście usługi (`/config/triggers/:id/guests`). */
export function GuestsPage() {
  const t = useT();
  const { serviceId = "" } = useParams();
  return <GuestsPanel kind="trigger" subjectId={serviceId} crumbs={[{ label: t("nav.triggers"), to: TRIGGERS }, { label: t("trigger.back"), to: `${TRIGGERS}/${serviceId}` }]} />;
}

/** Kto ma dostęp do elementu (usługa albo element dodatku), kody wejścia i wysyłka zaproszeń. */
export function GuestsPanel({ kind, subjectId, crumbs }: { kind: string; subjectId: string; crumbs: { label: string; to: string }[] }) {
  const t = useT();
  const locale = useLocale();
  const manage = useCurrentUser().can("guest.manage");
  // pola do wstępnego wypełnienia ma tylko formularz usługi
  const serviceId = kind === "trigger" ? subjectId : "";
  const base = `/guests/${kind}/${subjectId}`;
  const [data, setData] = useState<Overview | null>(null);
  const [access, setAccess] = useState<Access | null>(null);
  const [q, setQ] = useFilterState("guests.query", "");
  const [page, setPage] = useState(1);
  const [size, setSize] = usePageSize();
  const [error, setError] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [busy, setBusy] = useState(false);
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [inviting, setInviting] = useState<"chosen" | "all" | null>(null);
  const [removing, setRemoving] = useState<GuestRow | null>(null);
  const [copied, setCopied] = useState("");
  const saves = useRef<Promise<unknown>>(Promise.resolve());
  const waiting = useRef(0);

  const load = useCallback(
    () =>
      api<Overview>(`${base}?q=${encodeURIComponent(q)}&limit=${size}&offset=${(page - 1) * size}`).then(
        (found) => {
          setData(found);
          // w trakcie zapisu odpowiedź z listy nie nadpisuje wyboru
          if (!waiting.current) setAccess(found.access);
        },
        (e: unknown) => setError(humanMessage(e)),
      ),
    [base, q, size, page],
  );
  const latest = useRef(load);
  latest.current = load;
  useEffect(() => {
    void load();
    const timer = setInterval(() => void load(), REFRESH_MS);
    return () => clearInterval(timer);
  }, [load]);

  // osoby z grup i rekordy dochodzą na listę porcjami: przy wejściu na ekran i po zmianie dostępu
  const sync = useCallback(async () => {
    setSyncing(true);
    try {
      for (let cursor: Cursor = { source: 0, offset: 0 }; cursor !== null; ) cursor = (await api<{ next: Cursor }>(`${base}/sync?source=${cursor.source}&offset=${cursor.offset}`, { method: "POST" })).next;
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setSyncing(false);
    }
  }, [base]);
  useEffect(() => {
    void sync().then(() => latest.current());
  }, [sync]);

  // zapisy po kolei: każdy niesie cały wybór, więc późniejszy nie może wyprzedzić wcześniejszego
  const save = (next: Access) => {
    setAccess(next);
    setError(null);
    setSaving(true);
    waiting.current += 1;
    saves.current = saves.current.then(async () => {
      try {
        await api(`${base}/access`, { method: "PUT", body: { people: next.people, groups: next.groups, prefill: next.prefill } });
      } catch (e) {
        setError(humanMessage(e));
      }
      waiting.current -= 1;
      if (waiting.current) return;
      await sync();
      await latest.current();
      setSaving(false);
    });
  };

  const people = useMemo(() => personSource(`${CATALOG}/people`, manage), [manage]);
  const groups = useMemo(() => groupSource(`${CATALOG}/groups`, manage, (g: Group) => (g.kind === "records" ? t("guests.group.records") : t("guests.group.count", { count: g.count ?? 0 }))), [manage, t]);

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
  const invite = () =>
    act(async () => {
      await api(`${base}/invite`, { method: "POST", body: inviting === "all" ? { all: true } : { ids: [...chosen] } });
      setChosen(new Set());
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
  const pickable = (data?.items ?? []).filter((g) => g.active && !g.problem);
  const pageChosen = pickable.length > 0 && pickable.every((g) => chosen.has(g.id));
  const choose = (ids: string[], on: boolean) =>
    setChosen((now) => {
      const next = new Set(now);
      for (const id of ids) {
        if (on) next.add(id);
        else next.delete(id);
      }
      return next;
    });
  const manageLink = manage ? (
    <LinkButton to={BASE} variant="ghost">
      {t("guests.manage")}
    </LinkButton>
  ) : undefined;
  const empty = (text: string) => <p className="text-sm text-muted">{text}</p>;

  return (
    <Page title={t("guests.title")} crumbs={crumbs}>
      {error && <Alert>{error}</Alert>}
      {!data || !access ? (
        !error && <ProgressIndicator active step={t("common.loading")} />
      ) : (
        <>
          <Card title={t("guests.access")} collapseKey="guests.access" actions={manageLink}>
            <div>
              <p className="pb-1 text-sm text-muted">{t("guests.groups")}</p>
              <PickerField label={t("guests.groups")} source={groups} value={access.groups} onChange={(ids) => save({ ...access, groups: ids })} empty={empty(t("guests.groups.none"))} addLabel={t("guests.groups.pick")} modalOnly />
            </div>
            <div>
              <p className="pb-1 text-sm text-muted">{t("guests.people")}</p>
              <PickerField label={t("guests.people")} source={people} value={access.people} onChange={(ids) => save({ ...access, people: ids })} empty={empty(t("guests.people.none"))} addLabel={t("guests.people.pick")} modalOnly />
            </div>
            {(saving || syncing) && <ProgressIndicator active step={t("guests.syncing")} />}
          </Card>
          {serviceId && access.objects.length > 0 && (
            <Card title={t("guests.prefill")} collapseKey="guests.prefill">
              <PrefillTable serviceId={serviceId} objects={access.objects} value={access.prefill} onChange={(prefill) => save({ ...access, prefill })} />
            </Card>
          )}
          <Card title={t("guests.list")} collapseKey="guests.list">
            <InputField
              label={t("guests.search")}
              value={q}
              onChange={(value) => {
                setQ(value);
                setPage(1);
              }}
            />
            {data.mail_ready ? (
              data.total > 0 && (
                <div className="flex flex-wrap items-center gap-3">
                  <Button variant="primary" onClick={() => setInviting("chosen")} disabled={busy || chosen.size === 0}>
                    <Send size={14} aria-hidden />
                    {t("guests.invite.chosen", { count: chosen.size })}
                  </Button>
                  <Button onClick={() => setInviting("all")} disabled={busy}>
                    {t("guests.invite.all")}
                  </Button>
                  {data.sends && data.sends.queued + data.sends.sent + data.sends.error > 0 && (
                    <span role="status" className="text-xs text-muted">
                      {t("guests.sends", data.sends)}
                    </span>
                  )}
                  {Boolean(data.sends?.queued) && <ProgressIndicator active step={t("guests.send_queued")} />}
                </div>
              )
            ) : (
              <p className="text-xs text-muted">{t("guests.no_mail")}</p>
            )}
            {data.items.length === 0 ? (
              empty(t("guests.empty"))
            ) : (
              <>
                {data.mail_ready && (
                  <label className="flex items-center gap-2 text-xs text-muted">
                    <input type="checkbox" checked={pageChosen} disabled={pickable.length === 0} onChange={(e) => choose(pickable.map((g) => g.id), e.target.checked)} />
                    {t("guests.choose_page")}
                  </label>
                )}
                <ul aria-label={t("guests.list")} className="divide-y divide-border">
                  {data.items.map((g) => (
                    <li key={g.id} aria-label={g.email} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2 text-sm">
                      {data.mail_ready && <input type="checkbox" aria-label={t("guests.choose", { email: g.email })} checked={chosen.has(g.id)} disabled={!g.active || Boolean(g.problem)} onChange={(e) => choose([g.id], e.target.checked)} />}
                      <span className="min-w-0 flex-1 basis-56">
                        <span className="block truncate">{g.name || g.email}</span>
                        {g.name && <span className="block truncate text-xs text-muted">{g.email}</span>}
                        <span className="flex flex-wrap gap-x-3 text-xs text-muted">
                          {g.record_id && !g.problem && <span>{t("guests.from_record")}</span>}
                          {g.problem && <span className="text-danger">{t(`guests.problem_${g.problem}`)}</span>}
                          {!g.active && <span className="text-warning">{t("guests.blocked")}</span>}
                          {g.locked_until && <span className="text-warning">{t("guests.locked", { time: when(g.locked_until) })}</span>}
                          {g.logged_in && <span className="text-success">{t("guests.logged_in")}</span>}
                          {g.last_login_at && <span>{t("guests.last_login", { time: when(g.last_login_at) })}</span>}
                          {g.send_state && (
                            <span className={g.send_state === "error" ? "text-danger" : undefined}>
                              {t(`guests.send_${g.send_state}`)}
                              {g.send_error ? `: ${g.send_error}` : ""}
                            </span>
                          )}
                        </span>
                      </span>
                      <span className="flex items-center gap-1">
                        {g.code ? (
                          <>
                            <code className="rounded-md border border-border bg-raised px-2 py-0.5 text-xs" title={g.code_expires_at ? t("guests.valid_to", { time: when(g.code_expires_at) }) : undefined}>
                              {g.code}
                            </code>
                            <Button variant="ghost" aria-label={t("guests.copy", { email: g.email })} title={copied === g.code ? t("trigger.copied") : t("trigger.copy")} onClick={() => void copy(g.code!)}>
                              <Copy size={14} aria-hidden className={copied === g.code ? "text-success" : undefined} />
                            </Button>
                          </>
                        ) : (
                          <span className="text-xs text-muted">{t("guests.no_code")}</span>
                        )}
                      </span>
                      <span className="flex items-center gap-1">
                        <Button variant="ghost" aria-label={t("guests.new_code", { email: g.email })} title={t("guests.new_code", { email: g.email })} disabled={busy} onClick={() => void act(() => api(`${base}/${g.id}/code`, { method: "POST" }))}>
                          <KeyRound size={14} aria-hidden />
                        </Button>
                        {data.mail_ready && g.active && !g.problem && (
                          <Button variant="ghost" aria-label={t("guests.send", { email: g.email })} title={t("guests.send", { email: g.email })} disabled={busy} onClick={() => void act(() => api(`${base}/${g.id}/send`, { method: "POST" }))}>
                            <Send size={14} aria-hidden />
                          </Button>
                        )}
                        {g.logged_in && (
                          <Button variant="ghost" aria-label={t("guests.logout", { email: g.email })} title={t("guests.logout", { email: g.email })} disabled={busy} onClick={() => void act(() => api(`${base}/${g.id}/logout`, { method: "POST" }))}>
                            <LogOut size={14} aria-hidden />
                          </Button>
                        )}
                        <Button variant="ghost" aria-label={t(g.active ? "guests.block" : "guests.unblock", { email: g.email })} title={t(g.active ? "guests.block" : "guests.unblock", { email: g.email })} disabled={busy} onClick={() => void act(() => api(`${base}/${g.id}`, { method: "PATCH", body: { active: !g.active } }))}>
                          {g.active ? <UserX size={14} aria-hidden /> : <UserCheck size={14} aria-hidden />}
                        </Button>
                        {/* kto ma dostęp, wróciłby na listę, więc usuwa się tylko tych bez dostępu */}
                        {g.problem === "gone" && (
                          <Button variant="ghost" aria-label={t("guests.delete", { email: g.email })} title={t("guests.delete", { email: g.email })} disabled={busy} onClick={() => setRemoving(g)}>
                            <Trash2 size={14} aria-hidden />
                          </Button>
                        )}
                      </span>
                    </li>
                  ))}
                </ul>
              </>
            )}
            <Pagination page={page} size={size} total={data.total} onPage={setPage} onSize={setSize} />
          </Card>
        </>
      )}
      <ConfirmDialog
        open={inviting !== null}
        onOpenChange={(open) => !open && setInviting(null)}
        title={t("guests.invite")}
        message={t("guests.invite_confirm", { count: inviting === "all" ? (data?.total ?? 0) : chosen.size })}
        confirmLabel={t("guests.invite_do")}
        onConfirm={async () => {
          setInviting(null);
          await invite();
        }}
      />
      <ConfirmDialog
        open={removing !== null}
        onOpenChange={(open) => !open && setRemoving(null)}
        title={t("guests.delete_title")}
        message={t("guests.delete_confirm", { email: removing?.email ?? "" })}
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
