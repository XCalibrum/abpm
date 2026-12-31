// SPDX-License-Identifier: LicenseRef-ABPM
import { Lock, Pencil, ShieldCheck, ShieldPlus, UserPlus, UserRound, UsersRound } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Alert, AlphaBar, EmptyState, FilterBar, LinkButton, Page, Pagination, SavedViewsMenu, Tabs, Tile, TileGrid, TileIcon, usePageSize, useSavedViews, PAGE_SIZES, type SavedView, type TabItem } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { letterParam, pageParams, savedViewParams, searchParam, useAssistantList, type ListParam } from "@/shared/assistantList";
import { useT } from "@/shared/i18n";
import { GROUPS_BASE, GroupsTab } from "./GroupPages";
import { ROLES_BASE, RolesTab } from "./RolePages";
import { useRoleLabels } from "./roles";
import { BASE, type UserItem } from "./usersApi";
import { useFilterState } from "@/shared/filterState";

/** Użytkownicy i grupy na jednej stronie, w zakładkach (`?tab=groups`); konto i grupa otwierają się w podwidokach. */
export function UsersPage() {
  const t = useT();
  const [params, setParams] = useSearchParams();
  const raw = params.get("tab");
  const tab = raw === "groups" || raw === "roles" ? raw : "users";
  const tabs: TabItem<"users" | "groups" | "roles">[] = [
    { value: "users", label: t("nav.users"), icon: UserRound },
    { value: "groups", label: t("nav.groups"), icon: UsersRound },
    { value: "roles", label: t("nav.roles"), icon: ShieldCheck },
  ];
  const add = {
    users: { to: `${BASE}/new`, icon: UserPlus, label: t("user.new") },
    groups: { to: `${GROUPS_BASE}/new`, icon: UsersRound, label: t("group.new") },
    roles: { to: `${ROLES_BASE}/new`, icon: ShieldPlus, label: t("role.new") },
  }[tab];
  const changeTab = (next: string) => setParams(next === "users" ? {} : { tab: next }, { replace: true });
  const tabParam: ListParam = { key: "tab", label: t("view.param.tab"), value: tab, set: changeTab, options: tabs.map(({ value, label }) => ({ value, label: String(label) })) };
  return (
    <Page
      title={t("nav.users_groups")}
      actions={
        <LinkButton to={add.to} variant="primary">
          <add.icon size={14} aria-hidden />
          {add.label}
        </LinkButton>
      }
    >
      <Tabs label={t("nav.users_groups")} value={tab} items={tabs} onChange={changeTab} />
      {tab === "groups" ? <GroupsTab tab={tabParam} /> : tab === "roles" ? <RolesTab tab={tabParam} /> : <UsersTab tab={tabParam} />}
    </Page>
  );
}

interface UsersState {
  query: string;
  letter: string;
}

interface UsersReply {
  items: UserItem[];
  total: number;
  letters: [string, number][];
}

/** Kont mogą być tysiące, więc szukanie, litery i strony robi serwer. */
function UsersTab({ tab }: { tab: ListParam }) {
  const t = useT();
  const roleLabel = useRoleLabels();
  const [data, setData] = useState<UsersReply | null>(null);
  const [query, setQuery] = useFilterState("users.query", "");
  const [letter, setLetter] = useFilterState("users.letter", "");
  const [page, setPage] = useState(1);
  const [viewId, setViewId] = useFilterState("users.view", "");
  const [size, setSize] = usePageSize();
  const saved = useSavedViews<UsersState>("users");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    const params = new URLSearchParams({ limit: String(size), offset: String((page - 1) * size) });
    if (query.trim()) params.set("q", query.trim());
    if (letter) params.set("letter", letter);
    api<UsersReply>(`/users?${params}`, { signal: ctrl.signal }).then(
      (r) => setData(r),
      (e: unknown) => (e as Error).name !== "AbortError" && setError(humanMessage(e)),
    );
    return () => ctrl.abort();
  }, [query, letter, page, size]);

  const search = (q: string) => (setQuery(q), setPage(1));
  const items = data?.items ?? null;
  const active = saved.views.find((v) => v.id === viewId);
  const dirty = active ? active.state.query !== query || active.state.letter !== letter : query !== "" || letter !== "";
  const apply = (view: SavedView<UsersState> | null) => {
    search(view?.state.query ?? "");
    setLetter(view?.state.letter ?? "");
    setViewId(view?.id ?? "");
  };
  useAssistantList({
    params: [
      tab,
      searchParam(t, query, search),
      letterParam(t, letter, data?.letters ?? [], (l) => (setLetter(l), setPage(1))),
      ...pageParams(t, page, setPage, size, (s) => (setSize(s), setPage(1)), PAGE_SIZES.tiles),
      ...savedViewParams(t, saved.views, viewId, apply, (name, id) => setViewId(saved.save(name, { query, letter }, id).id)),
    ],
    total: data?.total,
    items: (items ?? []).map((u) => ({ id: u.id, name: u.display_name })),
    open: `${BASE}/{id}`,
    ready: items !== null,
  });
  const views = (
    <SavedViewsMenu
      views={saved.views}
      activeId={viewId}
      dirty={dirty}
      onApply={apply}
      onSave={(name, id) => setViewId(saved.save(name, { query, letter }, id).id)}
      onRemove={(id) => {
        saved.remove(id);
        apply(null);
      }}
    />
  );
  return (
    <>
      {error && <Alert>{error}</Alert>}
      <FilterBar viewToggle extra={views} search={query} onSearch={search} searchLabel={t("user.search")} label={t("filters.title")} active={[]} />
      <AlphaBar top letters={data?.letters ?? []} value={letter} onChange={(l) => (setLetter(l), setPage(1))} />
      {items && items.length === 0 && <EmptyState icon={UserRound} text={t("empty.users")} />}
      {items && items.length > 0 && (
        <TileGrid label={t("nav.users")}>
          {items.map((u) => (
            <Tile
              key={u.id}
              to={`${BASE}/${u.id}`} main={{ text: t("common.edit"), name: u.display_name, icon: Pencil, to: `${BASE}/${u.id}` }}
              mark={<TileIcon icon={UserRound} of={{ kind: "user", id: u.id }} />}
              title={u.display_name}
              subtitle={u.email ?? u.username}
              meta={[
                u.roles.map(roleLabel).join(", ") || t("user.no_role"),
                u.locked ? (
                  <span key="lock" className="flex items-center gap-1 text-danger">
                    <Lock size={12} aria-hidden />
                    {t("user.locked")}
                  </span>
                ) : u.is_active ? (
                  t("user.active")
                ) : (
                  t("user.disabled")
                ),
              ]}
            />
          ))}
        </TileGrid>
      )}
      <Pagination top page={page} size={size} total={data?.total ?? 0} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} />
    </>
  );
}
