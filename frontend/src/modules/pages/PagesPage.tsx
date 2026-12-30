// SPDX-License-Identifier: LicenseRef-ABPM
import { Eye, LayoutDashboard, Users } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Alert, Card, EmptyState, FileImportButton, FilterBar, FolderView, FormPage, Page, LinkButton, PERSON_SOURCE, PickerField, Tile, TileActions, TileGrid, TileIcon, useClientList } from "@/modules/design_system";
import { useCurrentUser } from "@/modules/shell/CurrentUser";
import { useRoleSource } from "@/modules/users/roles";
import { api, humanMessage } from "@/shared/api";
import { useAssistantList } from "@/shared/assistantList";
import { LocalizedText } from "@/shared/LocalizedText";
import { useT } from "@/shared/i18n";
import type { PageSummary } from "./pagesApi";
import { useFilterState } from "@/shared/filterState";

/** Strony widoczne dla zalogowanego (własne, udostępnione, a dla zarządzających wszystkie). W edycji ułożone w foldery. */
export function PagesPage({ config = false }: { config?: boolean }) {
  const t = useT();
  const { can } = useCurrentUser();
  const navigate = useNavigate();
  const [items, setItems] = useState<PageSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useFilterState("pages.query", "");
  // strona bez komponentów nie ma czego pokazać, więc w „Pracy" nie widać jej kafelka (w Konfiguracji zostaje, bo tam ją uzupełniasz albo usuwasz)
  const visible = (items ?? []).filter((p) => p.component_count > 0 && p.name.toLocaleLowerCase("pl").includes(query.trim().toLocaleLowerCase("pl")));
  const list = useClientList({ key: "pages", items: visible, nameOf: (p) => p.name, query, onQuery: setQuery });
  useEffect(() => {
    if (config) return;
    api<{ items: PageSummary[] }>("/pages?limit=100").then(
      (r) => setItems(r.items),
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [config]);
  // w konfiguracji listę zgłasza `FolderView`
  useAssistantList(config ? null : { params: list.params, total: list.total, items: list.shown.map((p) => ({ id: p.id, name: p.name })), open: "/pages/{id}", ready: items !== null });
  const tileMeta = (p: PageSummary) => [t("pages.component_count", { count: p.component_count })];
  if (config) {
    return (
      <FolderView<PageSummary>
        base="/config/pages"
        scope="pages"
        visibility={false}
        title={t("nav.pages_config")}
        emptyIcon={LayoutDashboard}
        emptyText={t(can("object.manage") ? "empty.pages" : "empty.pages_shared")}
        searchLabel={t("pages.search")}
        newItem={{ to: "/config/pages/new", label: t("pages.new") }}
        fetchItems={() => api<{ items: PageSummary[] }>("/pages?limit=100").then((r) => r.items)}
        idOf={(p) => p.id}
        nameOf={(p) => p.name}
        folderOf={(p) => p.folder_id}
        metaPath={(p) => `/pages/${p.id}`}
        extraActions={({ fail }) =>
          can("object.manage") ? (
            <FileImportButton
              onLoad={(data) =>
                api<PageSummary>("/pages/import", { method: "POST", body: data }).then(
                  (p) => navigate(`/config/pages/${p.id}`),
                  (e: unknown) => fail(humanMessage(e)),
                )
              }
              onError={(key) => fail(t(key))}
            >
              {t("pages.import")}
            </FileImportButton>
          ) : undefined
        }
        renderTile={(p, { dnd, reload, fail }) => <Tile subtitleRef={`page:${p.id}:description`} to={`/config/pages/${p.id}`} mark={<TileIcon icon={LayoutDashboard} of={{ kind: "page", id: p.id }} />} title={<LocalizedText refKey={`page:${p.id}:name`} fallback={p.name} />} subtitle={p.description} main={{ text: t("pages.preview"), name: p.name, icon: Eye, to: `/pages/${p.id}` }} dnd={dnd} audit={p} version={p} meta={tileMeta(p)} action={<TileActions editTo={`/config/pages/${p.id}`} name={p.name} deletePath={`/pages/${p.id}`} deleteTitle={t("pages.delete_title")} deleteMessage={t("pages.delete_confirm", { name: p.name })} onDeleted={reload} onError={fail} extra={can("object.manage") ? <LinkButton to={`/config/pages/${p.id}/share`} variant="ghost" className="h-7 w-7 p-0" aria-label={`${t("pages.share")}: ${p.name}`} title={`${t("pages.share")}: ${p.name}`}><Users size={14} aria-hidden /></LinkButton> : undefined} />} />}
      />
    );
  }
  return (
    <Page title={t("nav.pages")}>
      {error && <Alert>{error}</Alert>}
      {items && items.some((p) => p.component_count > 0) && <FilterBar viewToggle extra={list.views} search={query} onSearch={setQuery} searchLabel={t("pages.search")} label={t("filters.title")} active={[]} />}
      {list.bar}
      {items && visible.length === 0 && <EmptyState icon={LayoutDashboard} text={t(can("object.manage") ? "empty.pages" : "empty.pages_shared")} />}
      {items && visible.length > 0 && (
        <TileGrid label={t("nav.pages")}>
          {list.shown.map((p) => (
            <Tile subtitleRef={`page:${p.id}:description`} key={p.id} to={`/pages/${p.id}`} mark={<TileIcon icon={LayoutDashboard} of={{ kind: "page", id: p.id }} />} title={<LocalizedText refKey={`page:${p.id}:name`} fallback={p.name} />} subtitle={p.description} main={{ text: t("pages.preview"), name: p.name, icon: Eye, to: `/pages/${p.id}` }} audit={p} version={p} meta={tileMeta(p)} />
          ))}
        </TileGrid>
      )}
      {list.pager}
    </Page>
  );
}

interface Shares {
  users: string[];
  roles: string[];
}

/** Udostępnienie strony (`/config/pages/:id/share`): kto ją ogląda, osobno użytkownicy i role. Zapis zmienia dostęp od razu. */
export function PageSharePage() {
  const t = useT();
  const { pageId = "" } = useParams();
  const roleSource = useRoleSource();
  const [name, setName] = useState("…");
  const [shares, setShares] = useState<Shares>({ users: [], roles: [] });
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  useEffect(() => {
    Promise.all([api<{ name: string }>(`/pages/${pageId}`), api<Shares>(`/pages/${pageId}/shares`)]).then(
      ([p, sh]) => {
        setName(p.name);
        setShares(sh);
      },
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, [pageId]);
  const submit = async () => {
    setBusy(true);
    try {
      setShares(await api<Shares>(`/pages/${pageId}/shares`, { method: "PUT", body: shares }));
      setSaved(true);
      setErrors([]);
    } catch (e) {
      setErrors([humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };
  return (
    <FormPage title={t("pages.share")} crumbs={[{ label: t("nav.pages_config"), to: "/config/pages" }, { label: name, to: `/config/pages/${pageId}` }]} cancelTo="/config/pages" onSubmit={submit} busy={busy} errors={errors}>
      {saved && <p role="status" className="text-sm text-success">{t("pages.share_saved")}</p>}
      <Card title={t("pages.share_users")} collapseKey="page.share.users">
        <PickerField modalOnly label={t("pages.share_users")} source={PERSON_SOURCE} value={shares.users} onChange={(users) => (setSaved(false), setShares((s) => ({ ...s, users })))} empty={<p className="text-sm text-muted">{t("pages.share_no_users")}</p>} addLabel={t("picker.add")} />
      </Card>
      <Card title={t("pages.share_roles")} collapseKey="page.share.roles">
        <PickerField modalOnly label={t("pages.share_roles")} source={roleSource} value={shares.roles} onChange={(roles) => (setSaved(false), setShares((s) => ({ ...s, roles })))} empty={null} addLabel={t("picker.add")} />
      </Card>
      <p className="text-xs text-muted">{t("pages.share_hint")}</p>
    </FormPage>
  );
}
