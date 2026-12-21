// SPDX-License-Identifier: LicenseRef-ABPM
import { RefreshCw, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AlphaBar, Alert, Button, Page, Pagination } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { CATALOG_BASE } from "./McpCatalogPage";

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

export const PORTAL_PATH = "/config/mcp/portal";

/**
 * Gotowe paczki z portalu Calibrum (podwidok `/config/mcp/portal`). Katalog pochodzi z bufora, internet jest
 * używany tylko przy włączonym ustawieniu i ręcznym odświeżeniu. Paczka MCP po „Pobierz” trafia do katalogu
 * pakietów, a instalację serwera (poświadczenia, zatwierdzenie poleceń) człowiek kończy w jej szczegółach.
 */
export const SHARING_PORTAL_PATH = "/config/sharing/portal";

export function McpPortalPage({ mode = "mcp" }: { mode?: "mcp" | "sharing" }) {
  const t = useT();
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [letter, setLetter] = useState("");
  const [size, setSize] = useState<number>(24);
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [data, setData] = useState<PortalPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => {
    const params = new URLSearchParams({ q, letter, limit: String(size), offset: String((page - 1) * size) });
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

  const fetchPack = async (item: PortalItem) => {
    setBusy(item.slug);
    setError(null);
    try {
      await api(`/mcp/portal/${item.slug}/install`, { method: "POST", body: {} });
      navigate(`${CATALOG_BASE}/${item.slug}`);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(null);
    }
  };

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
  return (
    <Page
      title={t("portal.title")}
      crumbs={mode === "sharing" ? [{ label: t("nav.sharing"), to: "/config/sharing?tab=import" }] : [{ label: t("nav.mcp"), to: "/config/mcp" }, { label: t("mcpcat.title"), to: CATALOG_BASE }]}
      actions={
        <Button variant="ghost" disabled={!data?.online} onClick={() => setRefresh((n) => n + 1)}>
          <RefreshCw size={14} aria-hidden />
          {t("portal.refresh")}
        </Button>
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
        <label className="relative block">
          <Search size={14} aria-hidden className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted" />
          <input type="search" aria-label={t("mcpcat.search")} placeholder={t("mcpcat.search")} value={q} onChange={(e) => (setQ(e.target.value), setPage(1))} className="w-full rounded-md border border-border bg-surface py-1.5 pl-8 pr-2 text-sm" />
        </label>
        <AlphaBar letters={Object.entries(data?.letters ?? {})} value={letter} onChange={(v) => (setLetter(v), setPage(1))} />
        {data && items.length === 0 && <p className="text-sm text-muted">{t("portal.empty")}</p>}
        <ul aria-label={t("portal.title")} className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((p) => (
            <li key={p.slug} className="min-w-0 space-y-2 rounded-lg border border-border p-3">
              <div className="min-w-0">
                <p className="break-words font-medium">{p.name}</p>
                <p className="line-clamp-2 text-xs text-muted">{p.description}</p>
                <p className="mt-1 text-xs text-muted">
                  {[t(`portal.kind.${p.kind}`), `v${p.version}`, p.supported ? "" : t("portal.unsupported", { version: p.min_version ?? "" })].filter(Boolean).join(" · ")}
                </p>
              </div>
              {mode === "sharing" ? (
                <Button variant="ghost" disabled={!p.supported || busy === p.slug} aria-label={`${t("portal.choose")}: ${p.name}`} onClick={() => void pick(p)}>
                  {t("portal.choose")}
                </Button>
              ) : p.kind === "mcp" ? (
                <Button variant="ghost" disabled={!p.supported || busy === p.slug} aria-label={`${t("portal.fetch")}: ${p.name}`} onClick={() => void fetchPack(p)}>
                  {t("portal.fetch")}
                </Button>
              ) : (
                <p className="text-xs text-muted">{t("portal.other_kind")}</p>
              )}
            </li>
          ))}
        </ul>
        <Pagination page={page} size={size} total={data?.total ?? 0} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} />
      </div>
    </Page>
  );
}
