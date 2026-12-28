// SPDX-License-Identifier: LicenseRef-ABPM
import { ExternalLink } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Alert, InputField, Pagination, ProgressIndicator, TileActions, usePageSize } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { relationPath, relationRoute, type Relation } from "./relationsApi";
import { safeUrl, when } from "./sourcesApi";

/**
 * Lista powiązań z szukaniem i stronami. `path` to adres API, który oddaje `{items, total}`;
 * `global` pokazuje przy wpisie, z którego źródła pochodzi.
 */
export function RelationList({ path, global, onTotal }: { path: string; global?: boolean; onTotal?: (total: number) => void }) {
  const t = useT();
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [size, setSize] = usePageSize("rows");
  const [data, setData] = useState<{ items: Relation[]; total: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const reload = useCallback(() => setRevision((r) => r + 1), []);

  useEffect(() => {
    let live = true;
    setBusy(true);
    const query = new URLSearchParams({ limit: String(size), offset: String((page - 1) * size) });
    if (q) query.set("q", q);
    api<{ items: Relation[]; total: number }>(`${path}${path.includes("?") ? "&" : "?"}${query}`).then(
      (next) => {
        if (!live) return;
        setData(next);
        setError("");
        setBusy(false);
        if (!q) onTotal?.(next.total);
      },
      (e: unknown) => {
        if (!live) return;
        setError(humanMessage(e));
        setBusy(false);
      },
    );
    return () => {
      live = false;
    };
  }, [path, q, page, size, revision, onTotal]);

  return (
    <div className="space-y-3">
      {error && <Alert>{error}</Alert>}
      <InputField
        label={t("rel.search")}
        value={q}
        onChange={(v) => {
          setQ(v);
          setPage(1);
        }}
      />
      <ProgressIndicator active={busy && !data} />
      {data && data.items.length === 0 && <p className="text-sm text-muted">{t(q ? "rel.none_found" : "rel.empty")}</p>}
      {data && data.items.length > 0 && (
        <ul aria-label={t("rel.title")} className="divide-y divide-border">
          {data.items.map((item) => {
            const name = item.title || item.value;
            const url = safeUrl(item.value);
            return (
              <li key={item.id} aria-label={name} className="flex items-start gap-2 py-2">
                <div className="min-w-0 flex-1">
                  <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
                    <span className="shrink-0 rounded-full bg-raised px-2 py-0.5 text-xs text-muted">{t(`rel.kind.${item.kind}`)}</span>
                    <span className="min-w-0 break-words font-medium">{name}</span>
                    {item.match === "similar" && <span className="shrink-0 text-xs text-muted">{t("rel.similar")}</span>}
                    {url && (
                      <a href={url} target="_blank" rel="noreferrer noopener" aria-label={`${t("rel.open")}: ${name}`} className="text-muted hover:text-text">
                        <ExternalLink size={14} aria-hidden />
                      </a>
                    )}
                  </p>
                  {item.title && <p className="break-all font-mono text-xs text-muted">{item.value}</p>}
                  {item.note && <p className="line-clamp-3 whitespace-pre-wrap break-words text-xs">{item.note}</p>}
                  <p className="flex flex-wrap gap-x-2 break-words text-xs text-muted">
                    {global && (
                      <Link to={`/config/knowledge/${item.knowledge_id}`} className="link">
                        {item.knowledge_title}
                      </Link>
                    )}
                    {item.document_id && (
                      <Link to={`/config/knowledge/${item.knowledge_id}/documents/${item.document_id}`} className="link">
                        {item.document_title}
                      </Link>
                    )}
                    {item.document_missing && <span>{t("rel.document_missing")}</span>}
                    <span>{[item.origin === "agent" ? t("rel.by_agent", { name: item.agent || item.author }) : item.author, when(item.created_at)].filter(Boolean).join(" · ")}</span>
                    {item.limited_to !== null && <span>{t("rel.limited", { name: item.limited_to })}</span>}
                  </p>
                </div>
                {item.can_change && (
                  <TileActions
                    editTo={relationRoute(item.knowledge_id, item.id)}
                    name={name}
                    deletePath={relationPath(item.knowledge_id, item.id)}
                    deleteTitle={t("rel.delete_title")}
                    deleteMessage={t("rel.delete_confirm", { name })}
                    onDeleted={reload}
                    onError={setError}
                  />
                )}
              </li>
            );
          })}
        </ul>
      )}
      {data && <Pagination kind="rows" page={page} size={size} total={data.total} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} label={t("rel.pages")} />}
    </div>
  );
}
