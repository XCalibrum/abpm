// SPDX-License-Identifier: LicenseRef-ABPM
import { LayoutGrid, RefreshCw, Rows3, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AlphaBar, Alert, Button, ChoiceField, Page, Pagination, Segmented } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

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
const KINDS = ["mcp", "agent", "process", "skill", "knowledge", "service", "page", "object", "guide", "bundle", "package"];

/**
 * Katalog paczek z portalu Calibrum (widok `/config/sharing/catalog`, wejście z przycisku we Współdzieleniu).
 * Katalog pochodzi z bufora, internet jest używany tylko przy włączonym ustawieniu i ręcznym odświeżeniu.
 * „Wybierz” pobiera paczkę i przenosi ją do podglądu importu, gdzie człowiek zatwierdza jej zawartość.
 */
export function PortalCatalogPage() {
  const t = useT();
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [letter, setLetter] = useState("");
  const [kind, setKind] = useState("");
  const [view, setView] = useState<"tiles" | "table">("tiles");
  const [size, setSize] = useState<number>(24);
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [data, setData] = useState<PortalPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => {
    const params = new URLSearchParams({ q, kind, letter, limit: String(size), offset: String((page - 1) * size) });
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
  }, [q, kind, letter, size, page, refresh]);

  const pick = async (item: PortalItem) => {
    setBusy(item.slug);
    setError(null);
    try {
      const pack = await api<Record<string, unknown>>(`/mcp/portal/${item.slug}/pack`);
      navigate("/config/sharing?tab=import", { state: { pack } });
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(null);
    }
  };

  const items = data?.items ?? [];
  const filter = <T,>(set: (v: T) => void) => (v: T) => (set(v), setPage(1));
  const choose = (p: PortalItem) => (
    <Button variant="ghost" disabled={!p.supported || busy === p.slug} aria-label={`${t("portal.choose")}: ${p.name}`} onClick={() => void pick(p)}>
      {t("portal.choose")}
    </Button>
  );
  const note = (p: PortalItem) => [t(`portal.kind.${p.kind}`), `v${p.version}`, p.supported ? "" : t("portal.unsupported", { version: p.min_version ?? "" })].filter(Boolean).join(" · ");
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
          <ChoiceField modal label={t("sharing.catalog.kind")} buttonLabel={t("sharing.catalog.kind")} value={kind || null} onChange={filter(setKind)} choices={[{ value: "", label: t("mcpcat.filter.all") }, ...KINDS.map((k) => ({ value: k, label: t(`portal.kind.${k}`) }))]} />
        </div>
        <AlphaBar letters={Object.entries(data?.letters ?? {})} value={letter} onChange={filter(setLetter)} />
        {data && items.length === 0 && <p className="text-sm text-muted">{t("portal.empty")}</p>}
        {view === "tiles" ? (
          <ul aria-label={t("sharing.catalog.title")} className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {items.map((p) => (
              <li key={p.slug} className="min-w-0 space-y-2 rounded-lg border border-border p-3">
                <div className="min-w-0">
                  <p className="break-words font-medium">{p.name}</p>
                  <p className="line-clamp-2 text-xs text-muted">{p.description}</p>
                  <p className="mt-1 text-xs text-muted">{note(p)}</p>
                </div>
                {choose(p)}
              </li>
            ))}
          </ul>
        ) : (
          <div className="overflow-hidden rounded-lg border border-border">
            <table className="w-full table-fixed text-left text-sm">
              <thead className="bg-raised text-xs text-muted">
                <tr>
                  <th className="px-3 py-2">{t("mcpcat.col.name")}</th>
                  <th className="hidden px-3 py-2 sm:table-cell">{t("sharing.catalog.kind")}</th>
                  <th className="hidden px-3 py-2 md:table-cell">{t("sharing.catalog.version")}</th>
                  <th className="px-3 py-2 text-right">{t("mcpcat.col.action")}</th>
                </tr>
              </thead>
              <tbody>
                {items.map((p) => (
                  <tr key={p.slug} className="border-t border-border">
                    <td className="px-3 py-2">
                      <p className="break-words font-medium">{p.name}</p>
                      <p className="line-clamp-1 text-xs text-muted">{p.description}</p>
                    </td>
                    <td className="hidden px-3 py-2 sm:table-cell">{t(`portal.kind.${p.kind}`)}</td>
                    <td className="hidden px-3 py-2 md:table-cell">{[`v${p.version}`, p.supported ? "" : t("portal.unsupported", { version: p.min_version ?? "" })].filter(Boolean).join(" · ")}</td>
                    <td className="px-3 py-2 text-right">{choose(p)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pagination page={page} size={size} total={data?.total ?? 0} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} />
      </div>
    </Page>
  );
}
