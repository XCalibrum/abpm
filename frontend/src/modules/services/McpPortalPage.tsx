// SPDX-License-Identifier: LicenseRef-ABPM
import { BookOpen, Bot, Boxes, Compass, LayoutGrid, LayoutTemplate, Package, Plug, RefreshCw, Rows3, Search, Server, Sparkles, Workflow, type LucideIcon } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AlphaBar, Alert, Button, Page, PAGE_SIZES, Pagination, RichTextView, Segmented, Tile, TileIcon } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { letterParam, pageParams, searchParam, useAssistantList } from "@/shared/assistantList";
import { useT } from "@/shared/i18n";
import { ImportPanel } from "@/modules/sharing/ImportPanel";
import { useFilterState } from "@/shared/filterState";

interface PortalItem {
  slug: string;
  kind: string;
  name: string;
  description: string;
  category: string;
  version: string;
  min_version: string | null;
  featured: boolean;
  supported: boolean;
  verified_at?: string | null;
}

interface PortalPage {
  items: PortalItem[];
  total: number;
  letters: Record<string, number>;
  online: boolean;
  fetched_at: string | null;
  error: string | null;
  stale: boolean;
}

export const SHARING_CATALOG_PATH = "/config/sharing/catalog";
const KIND_ICON: Record<string, LucideIcon> = { mcp: Plug, agent: Bot, process: Workflow, skill: Sparkles, knowledge: BookOpen, service: Server, page: LayoutTemplate, object: Boxes, guide: Compass, bundle: Package, package: Package };
/** Katalog Współdzielenia pokazuje tylko paczki (zestawy elementów), pojedyncze elementy mają swoje katalogi. */
function firstLine(text: string): string {
  return text.split("\n").find((l) => l.trim() && !l.startsWith("#"))?.trim() ?? "";
}

const PACK_KINDS = "package,bundle";

/**
 * Katalog paczek z portalu Calibrum (widok `/config/sharing/catalog`, wejście z przycisku we Współdzieleniu).
 * Katalog pochodzi z bufora, internet jest używany tylko przy włączonym ustawieniu i ręcznym odświeżeniu.
 * „Wybierz” pobiera paczkę i przenosi ją do podglądu importu, gdzie człowiek zatwierdza jej zawartość.
 */
export function PortalCatalogPage() {
  const t = useT();
  const navigate = useNavigate();
  const [q, setQ] = useFilterState("query", "");
  const [letter, setLetter] = useFilterState("letter", "");
  const [view, setView] = useFilterState<"tiles" | "table">("layout", "tiles");
  const [size, setSize] = useState<number>(24);
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [data, setData] = useState<PortalPage | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const params = new URLSearchParams({ q, kind: PACK_KINDS, letter, limit: String(size), offset: String((page - 1) * size) });
    if (refresh > 0) params.set("refresh", "true");
    for (const [k, v] of [...params]) if (!v) params.delete(k);
    let live = true;
    const timer = setTimeout(() => {
      api<PortalPage>(`/mcp/portal?${params}`).then(
        (r) => live && (setData(r), setError(null)),
        (e: unknown) => live && setError(humanMessage(e)),
      );
    }, 200);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [q, letter, size, page, refresh]);

  const items = data?.items ?? [];
  const filter = <T,>(set: (v: T) => void) => (v: T) => (set(v), setPage(1));
  useAssistantList({
    params: [
      searchParam(t, q, filter(setQ)),
      letterParam(t, letter, Object.entries(data?.letters ?? {}), filter(setLetter)),
      { key: "layout", label: t("mcpcat.view"), value: view, set: setView, options: [{ value: "tiles", label: t("mcpcat.view.tiles") }, { value: "table", label: t("mcpcat.view.table") }] },
      ...pageParams(t, page, setPage, size, (s) => (setSize(s), setPage(1)), PAGE_SIZES.tiles),
    ],
    total: data?.total,
    items: items.map((p) => ({ id: p.slug, name: p.name })),
    open: `${SHARING_CATALOG_PATH}/{id}`,
    ready: data !== null,
  });
  const choose = (p: PortalItem) => (
    <Button variant="ghost" disabled={!p.supported} aria-label={`${t("portal.choose")}: ${p.name}`} onClick={() => navigate(`${SHARING_CATALOG_PATH}/${p.slug}`)}>
      {t("portal.choose")}
    </Button>
  );
  return (
    <Page
      title={t("sharing.catalog.title")}
      crumbs={[{ label: t("nav.sharing"), to: "/config/sharing" }]}
      actions={
        <>
          <Button variant="ghost" disabled={!data?.online} onClick={() => setRefresh((n) => n + 1)}>
            <RefreshCw size={14} aria-hidden />
            {t("portal.refresh")}
          </Button>
          <Segmented<"tiles" | "table"> label={t("mcpcat.view")} iconOnly value={view} onChange={setView} options={[{ value: "tiles", label: t("mcpcat.view.tiles"), icon: LayoutGrid }, { value: "table", label: t("mcpcat.view.table"), icon: Rows3 }]} />
        </>
      }
    >
      <div className="space-y-4">
        {error && <Alert>{error}</Alert>}
        {data && !data.online && (
          <Alert>
            {t("portal.offline")} <Link to="/settings?tab=system" className="link">{t("settings.packs")}</Link>
          </Alert>
        )}
        {data?.online && data.error && <Alert>{data.error}</Alert>}
        {data?.fetched_at && <p className="text-xs text-muted">{t("portal.fetched", { date: new Date(data.fetched_at).toLocaleString() })}</p>}
        <div className="flex flex-wrap items-center gap-3">
          <label className="relative min-w-60 flex-1">
            <Search size={14} aria-hidden className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted" />
            <input type="search" aria-label={t("mcpcat.search")} placeholder={t("mcpcat.search")} value={q} onChange={(e) => filter(setQ)(e.target.value)} className="w-full rounded-md border border-border bg-surface py-1.5 pl-8 pr-2 text-sm" />
          </label>
        </div>
        <AlphaBar top letters={Object.entries(data?.letters ?? {})} value={letter} onChange={filter(setLetter)} />
        {data && items.length === 0 && <p className="text-sm text-muted">{t("portal.empty")}</p>}
        {view === "tiles" ? (
          <ul aria-label={t("sharing.catalog.title")} className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {items.map((p) => (
              <Tile key={p.slug} to={`${SHARING_CATALOG_PATH}/${p.slug}`} mark={<TileIcon icon={KIND_ICON[p.kind] ?? Package} />} title={p.name} subtitle={firstLine(p.description)} meta={[`v${p.version}`, p.supported ? "" : t("portal.unsupported", { version: p.min_version ?? "" })].filter(Boolean)} />
            ))}
          </ul>
        ) : (
          <div className="overflow-hidden rounded-lg border border-border">
            <table className="w-full table-fixed text-left text-sm">
              <thead className="bg-raised text-xs text-muted">
                <tr>
                  <th className="px-3 py-2">{t("mcpcat.col.name")}</th>
                  <th className="hidden px-3 py-2 md:table-cell">{t("sharing.catalog.version")}</th>
                  <th className="px-3 py-2 text-right">{t("mcpcat.col.action")}</th>
                </tr>
              </thead>
              <tbody>
                {items.map((p) => (
                  <tr key={p.slug} className="border-t border-border">
                    <td className="px-3 py-2">
                      <Link to={`${SHARING_CATALOG_PATH}/${p.slug}`} className="link break-words font-medium">{p.name}</Link>
                      <p className="line-clamp-1 text-xs text-muted">{firstLine(p.description)}</p>
                    </td>
                    <td className="hidden px-3 py-2 md:table-cell">{[`v${p.version}`, p.supported ? "" : t("portal.unsupported", { version: p.min_version ?? "" })].filter(Boolean).join(" · ")}</td>
                    <td className="px-3 py-2 text-right">{choose(p)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pagination top page={page} size={size} total={data?.total ?? 0} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} />
      </div>
    </Page>
  );
}

/**
 * Strona jednej paczki z katalogu (`/config/sharing/catalog/<slug>`, własny adres): opis i lista tego, co paczka
 * zawiera (elementy, polecenia serwerów MCP, braki), a w nagłówku „Anuluj” (wraca do katalogu) i „Zainstaluj”
 * (uruchamia import). Podgląd i import to ten sam panel co przy imporcie z pliku.
 */
export function PortalPackPage() {
  const t = useT();
  const { slug = "" } = useParams();
  const [item, setItem] = useState<PortalItem | null>(null);
  const [pack, setPack] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<PortalItem>(`/mcp/portal/${slug}`).then(setItem, (e: unknown) => setError(humanMessage(e)));
    api<Record<string, unknown>>(`/mcp/portal/${slug}/pack`).then(setPack, (e: unknown) => setError(humanMessage(e)));
  }, [slug]);
  return (
    <Page title={item?.name ?? slug} crumbs={[{ label: t("nav.sharing"), to: "/config/sharing" }, { label: t("sharing.catalog.title"), to: SHARING_CATALOG_PATH }]}>
      <div className="space-y-4">
        {error && <Alert>{error}</Alert>}
        {item && (
          <>
            <p className="text-sm text-muted">{[`v${item.version}`, item.verified_at ? t("portal.verified", { date: item.verified_at }) : "", item.supported ? "" : t("portal.unsupported", { version: item.min_version ?? "" })].filter(Boolean).join(" · ")}</p>
            <RichTextView value={item.description} label={item.name} />
          </>
        )}
        {pack && <ImportPanel pack={pack} cancelTo={SHARING_CATALOG_PATH} />}
      </div>
    </Page>
  );
}
