// SPDX-License-Identifier: LicenseRef-ABPM
import { ChevronLeft, ChevronRight, Globe, Lock, Search, UserPlus, UsersRound, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { Button } from "./Button";
import { InfoTip } from "./InfoTip";
import { Modal } from "./Modal";
import { Alert } from "./Page";
import { Segmented } from "./Segmented";
import { useReadOnly } from "./readOnly";

/** Rodzaje zasobów obsługiwane przez `/api/sharing/{rodzaj}/{id}`. */
export type ShareKind = "agent" | "skill" | "knowledge" | "process" | "service" | "mcp" | "trigger" | "credential" | "form_template" | "guide" | "library_file" | "object" | "folder" | `x.${string}`;

/** Rodzaj zasobu z początku ścieżki jego API (`/skills/…` → `skill`); `null`, gdy ścieżka nie jest znana. */
export function shareKindOf(path: string): ShareKind | null {
  const table: [string, ShareKind][] = [
    ["/agents/", "agent"],
    ["/skills/", "skill"],
    ["/knowledge/", "knowledge"],
    ["/processes/", "process"],
    ["/services/", "service"],
    ["/mcp/servers/", "mcp"],
    ["/trigger-services/", "trigger"],
    ["/credentials/", "credential"],
    ["/form-templates/", "form_template"],
    ["/guides/", "guide"],
    ["/library/files/", "library_file"],
    ["/objects/", "object"],
  ];
  return table.find(([prefix]) => path.startsWith(prefix))?.[1] ?? null;
}

/** Kiedy i przez kogo nadano dostęp. Dawne nadania nie mają autora. */
interface Granted {
  granted_at?: string;
  granted_by?: string | null;
}

interface Person extends Granted {
  id: string;
  username: string;
  display_name: string;
}

interface GroupRef extends Granted {
  id: string;
  name: string;
}

interface Dependency {
  kind: ShareKind;
  id: string;
  name: string;
  mine: boolean;
  blocked_by: string[];
}

interface Details {
  name: string;
  visibility: "private" | "public";
  users: Person[];
  groups?: GroupRef[];
  dependencies: Dependency[];
}

const PAGE = 8;

/** Druga linia pod nazwą: „Nadano 26.12.2026, 14:05 przez Jan Kowalski”. */
function GrantedLine({ granted }: { granted: Granted }) {
  const t = useT();
  if (!granted.granted_at) return null;
  const when = new Date(granted.granted_at).toLocaleString("pl-PL", { dateStyle: "short", timeStyle: "short" });
  return <span className="block truncate text-xs text-muted">{granted.granted_by ? t("access.granted_by", { when, who: granted.granted_by }) : t("access.granted", { when })}</span>;
}

/** Wybór osoby: szukanie i strony, jedno kliknięcie dodaje. Osoby już z dostępem są pominięte. */
function PersonPicker({ open, onOpenChange, taken, onPick }: { open: boolean; onOpenChange: (o: boolean) => void; taken: Set<string>; onPick: (p: Person) => void }) {
  return <EntityPicker<Person> open={open} onOpenChange={onOpenChange} taken={taken} onPick={onPick} path="/sharing/users" title="access.pick_title" search="access.search" empty="access.no_people" addNamed="access.add_named" nameOf={(p) => p.display_name} label={(p) => <>{p.display_name} <span className="text-muted">({p.username})</span></>} />;
}

/** Wybór grupy: tak samo jak osoby, z szukaniem i stronami. */
function GroupPicker({ open, onOpenChange, taken, onPick }: { open: boolean; onOpenChange: (o: boolean) => void; taken: Set<string>; onPick: (g: GroupRef) => void }) {
  return <EntityPicker<GroupRef> open={open} onOpenChange={onOpenChange} taken={taken} onPick={onPick} path="/sharing/groups" title="access.pick_group_title" search="access.search_group" empty="access.no_groups" addNamed="access.add_group_named" nameOf={(g) => g.name} label={(g) => g.name} />;
}

function EntityPicker<T extends { id: string }>({ open, onOpenChange, taken, onPick, path, title, search, empty, addNamed, nameOf, label }: { open: boolean; onOpenChange: (o: boolean) => void; taken: Set<string>; onPick: (p: T) => void; path: string; title: string; search: string; empty: string; addNamed: string; nameOf: (item: T) => string; label: (item: T) => React.ReactNode }) {
  const t = useT();
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  const [page, setPage] = useState(0);
  const [data, setData] = useState<{ items: T[]; total: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const h = setTimeout(() => {
      setDebounced(q.trim());
      setPage(0);
    }, 250);
    return () => clearTimeout(h);
  }, [q]);
  useEffect(() => {
    if (!open) return;
    const ctrl = new AbortController();
    setError(null);
    api<{ items: T[]; total: number }>(`${path}?limit=${PAGE}&offset=${page * PAGE}&q=${encodeURIComponent(debounced)}`, { signal: ctrl.signal }).then(setData, (e) => {
      if (!ctrl.signal.aborted) setError(humanMessage(e));
    });
    return () => ctrl.abort();
  }, [open, debounced, page, path]);
  const pages = Math.max(1, Math.ceil((data?.total ?? 0) / PAGE));
  return (
    <Modal open={open} onOpenChange={onOpenChange} title={t(title)}>
      <div className="space-y-3">
        <label className="flex items-center gap-2 rounded-md border border-border px-2 py-1.5">
          <Search size={14} aria-hidden className="text-muted" />
          <input aria-label={t(search)} placeholder={t(search)} value={q} onChange={(e) => setQ(e.target.value)} className="min-w-0 flex-1 bg-transparent text-sm outline-none" />
        </label>
        {error && <Alert>{error}</Alert>}
        {data && data.items.length === 0 && <p className="text-sm text-muted">{t(empty)}</p>}
        <ul className="divide-y divide-border rounded-md border border-border">
          {data?.items.map((p) => (
            <li key={p.id} className="flex items-center gap-2 px-3 py-2 text-sm">
              <span className="min-w-0 flex-1 truncate">{label(p)}</span>
              <Button variant="secondary" aria-label={t(addNamed, { name: nameOf(p) })} disabled={taken.has(p.id)} onClick={() => onPick(p)}>
                {taken.has(p.id) ? t("access.has_access") : t("access.add")}
              </Button>
            </li>
          ))}
        </ul>
        {pages > 1 && (
          <div className="flex items-center justify-between text-sm text-muted">
            <span>{t("access.page", { page: page + 1, pages })}</span>
            <span className="flex gap-1">
              <Button variant="ghost" aria-label={t("list.page.prev")} disabled={page === 0} onClick={() => setPage(page - 1)}>
                <ChevronLeft size={14} aria-hidden />
              </Button>
              <Button variant="ghost" aria-label={t("list.page.next")} disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>
                <ChevronRight size={14} aria-hidden />
              </Button>
            </span>
          </div>
        )}
      </div>
    </Modal>
  );
}

/**
 * Okno udostępniania zasobu: przełącznik prywatny/publiczny (publiczny dopiero po upublicznieniu zależności,
 * od najgłębszej) oraz, dla prywatnego, lista osób z dostępem.
 */
export function ShareDialog({ kind, id, open, onOpenChange, onChanged }: { kind: ShareKind; id: string; open: boolean; onOpenChange: (o: boolean) => void; onChanged: () => void | Promise<void> }) {
  const t = useT();
  const [info, setInfo] = useState<Details | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [picking, setPicking] = useState(false);
  const [pickingGroup, setPickingGroup] = useState(false);
  const base = `/sharing/${kind}/${id}`;

  const load = useCallback(async () => {
    try {
      setInfo(await api<Details>(base));
    } catch (e) {
      setError(humanMessage(e));
    }
  }, [base]);
  useEffect(() => {
    if (open) {
      setError(null);
      void load();
    }
  }, [open, load]);

  const act = async (fn: () => Promise<Details>) => {
    setBusy(true);
    setError(null);
    try {
      setInfo(await fn());
      await onChanged();
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const setVisibility = (visibility: "private" | "public", target: { kind: ShareKind; id: string } = { kind, id }) =>
    act(async () => {
      const out = await api<Details>(`/sharing/${target.kind}/${target.id}/visibility`, { method: "PUT", body: { visibility } });
      return target.id === id ? out : await api<Details>(base);
    });
  const setUsers = (users: Person[]) => act(() => api<Details>(`${base}/users`, { method: "PUT", body: { user_ids: users.map((u) => u.id) } }));

  const setGroups = (groups: GroupRef[]) => act(() => api<Details>(`${base}/groups`, { method: "PUT", body: { group_ids: groups.map((g) => g.id) } }));

  const deps = info?.dependencies ?? [];
  const onVisibility = (next: "private" | "public") => {
    if (!info || next === info.visibility) return;
    if (next === "public" && deps.length > 0) {
      setError(t("access.deps_first"));
      return;
    }
    void setVisibility(next);
  };

  return (
    <>
      <Modal open={open} onOpenChange={onOpenChange} title={t("access.title", { name: info?.name ?? "" })}>
        <div className="space-y-4">
          {error && <Alert>{error}</Alert>}
          {info && (
            <>
              <Segmented
                label={t("access.visibility")}
                value={info.visibility}
                onChange={onVisibility}
                options={[
                  { value: "private", label: t("access.private"), icon: Lock },
                  { value: "public", label: t("access.public"), icon: Globe },
                ]}
              />
              {deps.length > 0 && (
                <section aria-label={t("access.deps")} className="space-y-2">
                  <h3 className="text-sm font-semibold">{t("access.deps")}</h3>
                  <p className="text-sm text-muted">{info.visibility === "public" ? t("access.deps_hint_public") : t("access.deps_hint")}</p>
                  <ul className="divide-y divide-border rounded-md border border-border">
                    {deps.map((d) => (
                      <li key={d.id} className="flex items-center gap-2 px-3 py-2 text-sm">
                        <span className="min-w-0 flex-1 truncate">
                          {d.name} <span className="text-muted">({t(`access.kind.${d.kind}`)})</span>
                        </span>
                        {!d.mine ? (
                          <span className="text-muted">{t("access.not_yours")}</span>
                        ) : d.blocked_by.length > 0 ? (
                          <span className="text-muted">{t("access.after_deps")}</span>
                        ) : (
                          <Button variant="secondary" aria-label={t("access.publish_named", { name: d.name })} disabled={busy} onClick={() => void setVisibility("public", { kind: d.kind, id: d.id })}>
                            {t("access.publish")}
                          </Button>
                        )}
                      </li>
                    ))}
                  </ul>
                </section>
              )}
              {info.visibility === "public" ? (
                <p className="text-sm text-muted">{t("access.public_hint")}</p>
              ) : (
                <section aria-label={t("access.people")} className="space-y-2">
                  <div className="flex items-center gap-2">
                    <div className="flex min-w-0 flex-1 items-center gap-1">
                      <h3 className="text-sm font-semibold">{t("access.people")}</h3>
                      <InfoTip text={t("access.people_hint")} label={`${t("info.more")}: ${t("access.people")}`} />
                    </div>
                    <Button variant="secondary" disabled={busy} onClick={() => setPicking(true)}>
                      <UserPlus size={14} aria-hidden />
                      {t("access.add_person")}
                    </Button>
                  </div>
                  {info.users.length === 0 ? (
                    <p className="text-sm text-muted">{t("access.only_you")}</p>
                  ) : (
                    <ul className="divide-y divide-border rounded-md border border-border">
                      {info.users.map((u) => (
                        <li key={u.id} className="flex items-center gap-2 px-3 py-2 text-sm">
                          <span className="min-w-0 flex-1 truncate">
                            {u.display_name} <span className="text-muted">({u.username})</span>
                            <GrantedLine granted={u} />
                          </span>
                          <Button variant="ghost" className="h-7 w-7 p-0" aria-label={t("access.remove_named", { name: u.display_name })} title={t("access.remove")} disabled={busy} onClick={() => void setUsers(info.users.filter((x) => x.id !== u.id))}>
                            <X size={14} aria-hidden />
                          </Button>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
              )}
              {info.visibility !== "public" && (
                <section aria-label={t("access.groups")} className="space-y-2">
                  <div className="flex items-center gap-2">
                    <div className="flex min-w-0 flex-1 items-center gap-1">
                      <h3 className="text-sm font-semibold">{t("access.groups")}</h3>
                      <InfoTip text={t("access.groups_hint")} label={`${t("info.more")}: ${t("access.groups")}`} />
                    </div>
                    <Button variant="secondary" disabled={busy} onClick={() => setPickingGroup(true)}>
                      <UsersRound size={14} aria-hidden />
                      {t("access.add_group")}
                    </Button>
                  </div>
                  {(info.groups ?? []).length === 0 ? (
                    <p className="text-sm text-muted">{t("access.no_groups_added")}</p>
                  ) : (
                    <ul className="divide-y divide-border rounded-md border border-border">
                      {(info.groups ?? []).map((g) => (
                        <li key={g.id} className="flex items-center gap-2 px-3 py-2 text-sm">
                          <span className="min-w-0 flex-1 truncate">
                            {g.name}
                            <GrantedLine granted={g} />
                          </span>
                          <Button variant="ghost" className="h-7 w-7 p-0" aria-label={t("access.remove_named", { name: g.name })} title={t("access.remove")} disabled={busy} onClick={() => void setGroups((info.groups ?? []).filter((x) => x.id !== g.id))}>
                            <X size={14} aria-hidden />
                          </Button>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
              )}
            </>
          )}
        </div>
      </Modal>
      <GroupPicker
        open={pickingGroup}
        onOpenChange={setPickingGroup}
        taken={new Set(info?.groups?.map((g) => g.id))}
        onPick={(g) => {
          setPickingGroup(false);
          if (info) void setGroups([...(info.groups ?? []), g]);
        }}
      />
      <PersonPicker
        open={picking}
        onOpenChange={setPicking}
        taken={new Set(info?.users.map((u) => u.id))}
        onPick={(p) => {
          setPicking(false);
          if (info) void setUsers([...info.users, p]);
        }}
      />
    </>
  );
}

/** Kłódka (prywatny) albo globus (publiczny) na kafelku: otwiera okno udostępniania. */
export function ShareButton({ kind, id, name, visibility, onChanged }: { kind: ShareKind; id: string; name: string; visibility?: "private" | "public"; onChanged: () => void | Promise<void> }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const readOnly = useReadOnly();
  const label = `${t("access.open")}: ${name}`;
  if (readOnly) return null;
  return (
    <>
      <Button variant="ghost" className="h-7 w-7 p-0" aria-label={label} title={t(visibility === "public" ? "visibility.public" : "visibility.private")} onClick={() => setOpen(true)}>
        {visibility === "public" ? <Globe size={14} aria-hidden /> : <Lock size={14} aria-hidden />}
      </Button>
      {open && <ShareDialog kind={kind} id={id} open={open} onOpenChange={setOpen} onChanged={onChanged} />}
    </>
  );
}
