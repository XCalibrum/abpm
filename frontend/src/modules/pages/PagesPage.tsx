// SPDX-License-Identifier: LicenseRef-ABPM
import { Eye, LayoutDashboard, Users } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Card, FileImportButton, FolderView, FormPage, LinkButton, PERSON_SOURCE, PickerField, Tile, TileActions, TileIcon } from "@/modules/design_system";
import { useCurrentUser } from "@/modules/shell/CurrentUser";
import { useRoleSource } from "@/modules/users/roles";
import { api, humanMessage } from "@/shared/api";
import { LocalizedText } from "@/shared/LocalizedText";
import { useT } from "@/shared/i18n";
import type { PageSummary } from "./pagesApi";

/** Wszystkie strony widoczne dla zalogowanego (serwer oddaje najwyżej 100 naraz). */
async function allPages(): Promise<PageSummary[]> {
  const out: PageSummary[] = [];
  for (;;) {
    const r = await api<{ items: PageSummary[]; total?: number }>(`/pages?limit=100${out.length ? `&offset=${out.length}` : ""}`);
    out.push(...r.items);
    if (r.items.length === 0 || out.length >= (r.total ?? 0)) return out;
  }
}

/** Strony widoczne dla zalogowanego (własne, udostępnione, a dla zarządzających wszystkie), w tych samych folderach
 * w oglądaniu („Strony”) i w edycji. */
export function PagesPage({ config = false }: { config?: boolean }) {
  const t = useT();
  const { can } = useCurrentUser();
  const navigate = useNavigate();
  const manage = can("object.manage");
  const meta = (p: PageSummary) => [t("pages.component_count", { count: p.component_count })];
  const tile = (p: PageSummary) => ({
    subtitleRef: `page:${p.id}:description`,
    mark: <TileIcon icon={LayoutDashboard} of={{ kind: "page", id: p.id }} />,
    title: <LocalizedText refKey={`page:${p.id}:name`} fallback={p.name} />,
    subtitle: p.description,
    main: { text: t("pages.preview"), name: p.name, icon: Eye, to: `/pages/${p.id}` },
    audit: p,
    version: p,
    meta: meta(p),
  });
  return (
    <FolderView<PageSummary>
      key={config ? "config" : "view"}
      base={config ? "/config/pages" : "/pages"}
      scope="pages"
      visibility={false}
      readOnly={!config}
      hideEmpty={!config}
      title={t(config ? "nav.pages_config" : "nav.pages")}
      emptyIcon={LayoutDashboard}
      emptyText={t(manage ? "empty.pages" : "empty.pages_shared")}
      searchLabel={t("pages.search")}
      newItem={{ to: "/config/pages/new", label: t("pages.new") }}
      // strona bez komponentów nie ma czego pokazać, więc w oglądaniu jej nie widać (w edycji zostaje, bo tam ją uzupełniasz albo usuwasz)
      fetchItems={() => allPages().then((all) => (config ? all : all.filter((p) => p.component_count > 0)))}
      idOf={(p) => p.id}
      nameOf={(p) => p.name}
      folderOf={(p) => p.folder_id}
      metaPath={(p) => `/pages/${p.id}`}
      extraActions={({ fail }) =>
        manage ? (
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
      renderTile={(p, { dnd, reload, fail }) =>
        config ? (
          <Tile
            {...tile(p)}
            to={`/config/pages/${p.id}`}
            dnd={dnd}
            action={
              <TileActions
                editTo={`/config/pages/${p.id}`}
                name={p.name}
                deletePath={`/pages/${p.id}`}
                deleteTitle={t("pages.delete_title")}
                deleteMessage={t("pages.delete_confirm", { name: p.name })}
                onDeleted={reload}
                onError={fail}
                extra={
                  manage ? (
                    <LinkButton to={`/config/pages/${p.id}/share`} variant="ghost" className="h-7 w-7 p-0" aria-label={`${t("pages.share")}: ${p.name}`} title={`${t("pages.share")}: ${p.name}`}>
                      <Users size={14} aria-hidden />
                    </LinkButton>
                  ) : undefined
                }
              />
            }
          />
        ) : (
          <Tile {...tile(p)} to={`/pages/${p.id}`} />
        )
      }
    />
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
