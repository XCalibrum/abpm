// SPDX-License-Identifier: LicenseRef-ABPM
import { LayoutGrid, Rows3, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AlphaBar, Alert, Button, ChoiceField, Page, PAGE_SIZES, Pagination, Segmented, Tile } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { letterParam, pageParams, searchParam, useAssistantList } from "@/shared/assistantList";
import { useT } from "@/shared/i18n";
import { useFilterState } from "@/shared/filterState";

export interface PackageIcon {
  kind: "monogram" | "image";
  text?: string | null;
  color?: string | null;
  media_type?: string | null;
  data?: string | null;
}

export interface PackageItem {
  slug: string;
  name: string;
  provider: string;
  description: string;
  version: string;
  group: string;
  group_label: string;
  icon: PackageIcon;
  transport: "stdio" | "http" | null;
  credential_kind: string;
  credential_label: string;
  readiness: "ready" | "catalog";
  tools_count: number | null;
  installed: { server_id: string; name: string; tools: number; error: string | null }[];
}

interface PackagePage {
  items: PackageItem[];
  total: number;
  letters: Record<string, number>;
  providers: string[];
  groups: Record<string, string>;
  credential_kinds: Record<string, string>;
}

export const CATALOG_BASE = "/config/mcp/catalog";
const VIEW_KEY = "abpm.mcp.catalog.view";

/** Znak lub obrazek ikony paczki: bez pobierania czegokolwiek z sieci. */
export function PackageMark({ icon, name, size = 40 }: { icon: PackageIcon; name: string; size?: number }) {
  const box = { width: size, height: size };
  if (icon.kind === "image" && icon.data && icon.media_type) {
    return <img src={`data:${icon.media_type};base64,${icon.data}`} alt="" aria-hidden style={box} className="shrink-0 rounded-md object-contain" />;
  }
  return (
    <span aria-hidden style={{ ...box, backgroundColor: icon.color ?? "#374151" }} className="inline-flex shrink-0 items-center justify-center rounded-md text-sm font-semibold text-white">
      {icon.text ?? name.slice(0, 2).toUpperCase()}
    </span>
  );
}

function readView(): "tiles" | "table" {
  try {
    return localStorage.getItem(VIEW_KEY) === "table" ? "table" : "tiles";
  } catch {
    return "tiles";
  }
}

function Status({ p }: { p: PackageItem }) {
  const t = useT();
  if (p.installed.length > 0) return <span className="text-success">{t("mcpcat.installed")}</span>;
  return <span className={p.readiness === "ready" ? "text-accent" : "text-muted"}>{t(p.readiness === "ready" ? "mcpcat.ready" : "mcpcat.catalog_only")}</span>;
}

/**
 * Katalog paczek MCP (podwidok `/config/mcp/catalog`): wyszukiwanie po nazwie, alfabet, filtry, strony z serwera,
 * widok kafelków albo tabeli (zapamiętany lokalnie). Kliknięcie otwiera szczegóły i instalację.
 */
export function McpCatalogPage() {
  const t = useT();
  const navigate = useNavigate();
  const [view, setView] = useState<"tiles" | "table">(readView);
  const [q, setQ] = useFilterState("query", "");
  const [letter, setLetter] = useFilterState("letter", "");
  const [readiness, setReadiness] = useFilterState("readiness", "");
  const [kind, setKind] = useFilterState("kind", "");
  const [provider, setProvider] = useFilterState("provider", "");
  const [size, setSize] = useState<number>(24);
  const [page, setPage] = useState(1);
  const [data, setData] = useState<PackagePage | null>(null);
  const [error, setError] = useState<string | null>(null);

  const changeView = (next: "tiles" | "table") => {
    setView(next);
    try {
      localStorage.setItem(VIEW_KEY, next);
    } catch {
      /* wybór tylko do odświeżenia */
    }
  };
  const filter = (set: (v: string) => void) => (v: string) => {
    set(v);
    setPage(1);
  };

  useEffect(() => {
    const params = new URLSearchParams({ q, letter, readiness, credential_kind: kind, provider, limit: String(size), offset: String((page - 1) * size) });
    for (const [k, v] of [...params]) if (!v) params.delete(k);
    let live = true;
    const timer = setTimeout(() => {
      api<PackagePage>(`/mcp/packages?${params}`).then(
        (r) => {
          if (!live) return;
          setData(r);
          setError(null);
        },
        (e: unknown) => live && setError(humanMessage(e)),
      );
    }, 200);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [q, letter, readiness, kind, provider, size, page]);

  const all = t("mcpcat.filter.all");
  const items = data?.items ?? [];
  const letters = Object.entries(data?.letters ?? {});
  const open = (p: PackageItem) => navigate(`${CATALOG_BASE}/${p.slug}`);
  useAssistantList({
    params: [
      searchParam(t, q, filter(setQ)),
      letterParam(t, letter, letters, filter(setLetter)),
      { key: "readiness", label: t("mcpcat.filter.readiness"), value: readiness, set: filter(setReadiness), options: [{ value: "", label: all }, { value: "ready", label: t("mcpcat.ready") }, { value: "catalog", label: t("mcpcat.catalog_only") }] },
      { key: "credential_kind", label: t("mcpcat.filter.kind"), value: kind, set: filter(setKind), options: [{ value: "", label: all }, ...Object.entries(data?.credential_kinds ?? {}).map(([k, label]) => ({ value: k, label }))] },
      { key: "provider", label: t("mcpcat.filter.provider"), value: provider, set: filter(setProvider), options: [{ value: "", label: all }, ...(data?.providers ?? []).map((p) => ({ value: p, label: p }))] },
      { key: "layout", label: t("mcpcat.view"), value: view, set: changeView, options: [{ value: "tiles", label: t("mcpcat.view.tiles") }, { value: "table", label: t("mcpcat.view.table") }] },
      ...pageParams(t, page, setPage, size, (s) => (setSize(s), setPage(1)), PAGE_SIZES.tiles),
    ],
    total: data?.total,
    items: items.map((p) => ({ id: p.slug, name: p.name })),
    open: `${CATALOG_BASE}/{id}`,
    ready: data !== null,
  });

  return (
    <Page title={t("mcpcat.title")} crumbs={[{ label: t("nav.mcp"), to: "/config/mcp" }]} actions={<Segmented<"tiles" | "table"> label={t("mcpcat.view")} iconOnly value={view} onChange={changeView} options={[{ value: "tiles", label: t("mcpcat.view.tiles"), icon: LayoutGrid }, { value: "table", label: t("mcpcat.view.table"), icon: Rows3 }]} />}>
      <div className="space-y-4">
        {error && <Alert>{error}</Alert>}
        <div className="flex flex-wrap items-center gap-3">
          <label className="relative min-w-60 flex-1">
            <Search size={14} aria-hidden className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted" />
            <input type="search" aria-label={t("mcpcat.search")} placeholder={t("mcpcat.search")} value={q} onChange={(e) => filter(setQ)(e.target.value)} className="w-full rounded-md border border-border bg-surface py-1.5 pl-8 pr-2 text-sm" />
          </label>
          <ChoiceField modal label={t("mcpcat.filter.readiness")} buttonLabel={t("mcpcat.filter.readiness")} value={readiness || null} onChange={filter(setReadiness)} choices={[{ value: "", label: all }, { value: "ready", label: t("mcpcat.ready") }, { value: "catalog", label: t("mcpcat.catalog_only") }]} />
          <ChoiceField modal label={t("mcpcat.filter.kind")} buttonLabel={t("mcpcat.filter.kind")} value={kind || null} onChange={filter(setKind)} choices={[{ value: "", label: all }, ...Object.entries(data?.credential_kinds ?? {}).map(([k, label]) => ({ value: k, label }))]} />
          <ChoiceField modal label={t("mcpcat.filter.provider")} buttonLabel={t("mcpcat.filter.provider")} value={provider || null} onChange={filter(setProvider)} choices={[{ value: "", label: all }, ...(data?.providers ?? []).map((p) => ({ value: p, label: p }))]} />
        </div>
        <AlphaBar letters={letters} value={letter} onChange={filter(setLetter)} />
        {data && items.length === 0 && <p className="text-sm text-muted">{t("mcpcat.empty")}</p>}
        {view === "tiles" ? (
          <ul aria-label={t("mcpcat.title")} className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {items.map((p) => (
              <li key={p.slug} className="min-w-0">
                <Tile
                  to={`${CATALOG_BASE}/${p.slug}`}
                  mark={<PackageMark icon={p.icon} name={p.name} />}
                  title={p.name}
                  subtitle={p.description}
                  meta={[p.provider, p.credential_label, p.tools_count != null ? t("mcpcat.tools", { count: p.tools_count }) : t("mcpcat.tools_unknown"), <Status key="s" p={p} />]}
                />
              </li>
            ))}
          </ul>
        ) : (
          <div className="overflow-hidden rounded-lg border border-border">
            <table className="w-full table-fixed text-left text-sm">
              <thead className="bg-raised text-xs text-muted">
                <tr>
                  <th className="px-3 py-2">{t("mcpcat.col.name")}</th>
                  <th className="hidden px-3 py-2 sm:table-cell">{t("mcpcat.filter.provider")}</th>
                  <th className="hidden px-3 py-2 md:table-cell">{t("mcpcat.col.transport")}</th>
                  <th className="hidden px-3 py-2 md:table-cell">{t("mcpcat.filter.kind")}</th>
                  <th className="px-3 py-2">{t("mcpcat.col.status")}</th>
                  <th className="px-3 py-2 text-right">{t("mcpcat.col.action")}</th>
                </tr>
              </thead>
              <tbody>
                {items.map((p) => (
                  <tr key={p.slug} className="border-t border-border">
                    <td className="px-3 py-2">
                      <Link to={`${CATALOG_BASE}/${p.slug}`} className="flex items-center gap-2 link">
                        <PackageMark icon={p.icon} name={p.name} size={28} />
                        <span className="min-w-0 break-words">{p.name}</span>
                      </Link>
                    </td>
                    <td className="hidden break-words px-3 py-2 sm:table-cell">{p.provider}</td>
                    <td className="hidden px-3 py-2 md:table-cell">{p.transport ?? t("mcpcat.none")}</td>
                    <td className="hidden break-words px-3 py-2 md:table-cell">{p.credential_label}</td>
                    <td className="px-3 py-2">
                      <Status p={p} />
                    </td>
                    <td className="px-3 py-2 text-right">
                      <Button variant="ghost" aria-label={`${t(p.readiness === "ready" ? "mcpcat.install" : "mcpcat.details")}: ${p.name}`} onClick={() => open(p)}>
                        {t(p.readiness === "ready" ? "mcpcat.install" : "mcpcat.details")}
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pagination
          top
          page={page}
          size={size}
          total={data?.total ?? 0}
          onPage={setPage}
          onSize={(s) => {
            setSize(s);
            setPage(1);
          }}
        />
      </div>
    </Page>
  );
}
