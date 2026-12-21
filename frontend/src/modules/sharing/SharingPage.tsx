// SPDX-License-Identifier: LicenseRef-ABPM
import { Download, Library, Package, PackagePlus, Upload } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Alert, EmptyState, FilterBar, LinkButton, Page, Tabs, Tile, TileGrid, TileIcon, useClientList } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { PortalCatalog } from "@/modules/services/McpPortalPage";
import { ImportPanel } from "./ImportPanel";
import { BASE, downloadUrl, type PackageSummary } from "./sharingApi";

type Tab = "packages" | "import" | "catalog";

/** Współdzielenie: zapisane paczki do ponownego pobrania i import paczki z pliku. */
export function SharingPage() {
  const t = useT();
  const [params, setParams] = useSearchParams();
  const raw = params.get("tab");
  const tab: Tab = raw === "import" || raw === "catalog" ? raw : "packages";
  const setTab = (next: Tab) => setParams(next === "packages" ? {} : { tab: next }, { replace: true });
  return (
    <Page
      title={t("nav.sharing")}
      actions={
        <LinkButton to={`${BASE}/new`} variant="primary">
          <PackagePlus size={14} aria-hidden />
          {t("sharing.new")}
        </LinkButton>
      }
    >
      <Tabs<Tab>
        label={t("nav.sharing")}
        value={tab}
        onChange={setTab}
        items={[
          { value: "packages", label: t("sharing.tab.packages"), icon: Package },
          { value: "catalog", label: t("sharing.tab.catalog"), icon: Library },
          { value: "import", label: t("sharing.tab.import"), icon: Upload },
        ]}
      />
      {tab === "packages" ? <PackageList /> : tab === "catalog" ? <PortalCatalog /> : <ImportPanel />}
    </Page>
  );
}

function PackageList() {
  const t = useT();
  const [items, setItems] = useState<PackageSummary[] | null>(null);
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => {
    api<{ items: PackageSummary[] }>("/transfer/packages").then(
      (r) => setItems(r.items),
      (e: unknown) => setError(humanMessage(e)),
    );
  }, []);
  useEffect(load, [load]);
  const list = useClientList({ key: "sharing", items: items ?? [], nameOf: (p) => p.name, query, onQuery: setQuery });
  return (
    <>
      {error && <Alert>{error}</Alert>}
      {items && items.length > 0 && <FilterBar viewToggle search={query} onSearch={setQuery} searchLabel={t("sharing.search")} label={t("filters.title")} active={[]} />}
      {list.bar}
      {items && items.length === 0 && (
        <EmptyState
          icon={Package}
          text={t("sharing.empty")}
          action={
            <LinkButton to={`${BASE}/new`} variant="primary">
              <PackagePlus size={14} aria-hidden />
              {t("sharing.new")}
            </LinkButton>
          }
        />
      )}
      {items && items.length > 0 && (
        <TileGrid label={t("sharing.tab.packages")}>
          {list.shown.map((p) => (
            <Tile
              key={p.id}
              to={`${BASE}/${p.id}`}
              mark={<TileIcon icon={Package} />}
              title={p.name}
              subtitle={p.description.split("\n").find((l) => l.trim()) ?? ""}
              meta={[t("sharing.items_count", { count: p.items.length }), new Date(p.created_at).toLocaleDateString()]}
              action={
                <a href={downloadUrl(p.id)} download className="inline-flex items-center rounded-md p-1.5 text-muted hover:bg-raised hover:text-text" aria-label={`${t("sharing.download")}: ${p.name}`} title={t("sharing.download")}>
                  <Download size={16} aria-hidden />
                </a>
              }
            />
          ))}
        </TileGrid>
      )}
      {list.pager}
    </>
  );
}
