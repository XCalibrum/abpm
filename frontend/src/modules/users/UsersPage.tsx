// SPDX-License-Identifier: LicenseRef-ABPM
import { Lock, UserPlus, UserRound } from "lucide-react";
import { useEffect, useState } from "react";
import { Alert, EmptyState, FilterBar, LinkButton, Page, Tile, TileGrid, TileIcon, useClientList } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { BASE, type UserItem } from "./usersApi";

/** Lista użytkowników jako kafelki z szukaniem; konto otwiera się w podwidoku z uprawnieniami. */
export function UsersPage() {
  const t = useT();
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
    <Page
      title={t("nav.users")}
      actions={
        <LinkButton to={`${BASE}/new`} variant="primary">
          <UserPlus size={14} aria-hidden />
          {t("user.new")}
        </LinkButton>
      }
    >
      {error && <Alert>{error}</Alert>}
      <FilterBar search={query} onSearch={setQuery} searchLabel={t("user.search")} label={t("filters.title")} active={[]} />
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
                u.roles.map((r) => t(`role.${r}`)).join(", ") || t("user.no_role"),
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
    </Page>
  );
}
