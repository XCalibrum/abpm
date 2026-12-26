// SPDX-License-Identifier: LicenseRef-ABPM
import { Lock, ShieldCheck, ShieldPlus, UserPlus, UserRound, UsersRound } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Alert, EmptyState, FilterBar, LinkButton, Page, Tabs, Tile, TileGrid, TileIcon, useClientList, type TabItem } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { GROUPS_BASE, GroupsTab } from "./GroupPages";
import { ROLES_BASE, RolesTab } from "./RolePages";
import { useRoleLabels } from "./roles";
import { BASE, type UserItem } from "./usersApi";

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
      <Tabs label={t("nav.users_groups")} value={tab} items={tabs} onChange={(next) => setParams(next === "users" ? {} : { tab: next }, { replace: true })} />
      {tab === "groups" ? <GroupsTab /> : tab === "roles" ? <RolesTab /> : <UsersTab />}
    </Page>
  );
}

function UsersTab() {
  const t = useT();
  const roleLabel = useRoleLabels();
  const [items, setItems] = useState<UserItem[] | null>(null);
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    api<{ items: UserItem[] }>(`/users${query.trim() ? `?q=${encodeURIComponent(query.trim())}` : ""}`, { signal: ctrl.signal }).then(
      (r) => setItems(r.items),
      (e: unknown) => (e as Error).name !== "AbortError" && setError(humanMessage(e)),
    );
    return () => ctrl.abort();
  }, [query]);

  const list = useClientList({ key: "users", items: items ?? [], nameOf: (u) => u.display_name, query, onQuery: setQuery });
  return (
    <>
      {error && <Alert>{error}</Alert>}
      <FilterBar viewToggle extra={list.views} search={query} onSearch={setQuery} searchLabel={t("user.search")} label={t("filters.title")} active={[]} />
      {list.bar}
      {items && items.length === 0 && <EmptyState icon={UserRound} text={t("empty.users")} />}
      {items && items.length > 0 && (
        <TileGrid label={t("nav.users")}>
          {list.shown.map((u) => (
            <Tile
              key={u.id}
              to={`${BASE}/${u.id}`}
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
      {list.pager}
    </>
  );
}
