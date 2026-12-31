// SPDX-License-Identifier: LicenseRef-ABPM
import { ExternalLink, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Button, ConfirmDialog, InputField, PAGE_SIZES, Pagination, ProgressIndicator, TileActions, usePageSize, ReadOnlyProvider } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { pageParams, searchParam, useAssistantList } from "@/shared/assistantList";
import { useT } from "@/shared/i18n";
import { isElement, relationPath, relationRoute, type Relation } from "./relationsApi";
import { safeUrl, when } from "./sourcesApi";
import { useFilterState } from "@/shared/filterState";
import { useCurrentUser } from "@/modules/shell/CurrentUser";

/** Rodzaj i nazwa powiązania z odnośnikiem: do elementu XBPM albo na zewnątrz. */
export function RelationName({ item, name = item.title || item.element?.title || item.value }: { item: Relation; name?: string }) {
  const t = useT();
  const url = safeUrl(item.value);
  return (
    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
      <span className="shrink-0 rounded-full bg-raised px-2 py-0.5 text-xs text-muted">{t(`rel.kind.${item.kind}`)}</span>
      {item.element ? (
        <Link to={item.element.url} className="link min-w-0 break-words font-medium">
          {name}
        </Link>
      ) : (
        <span className="min-w-0 break-words font-medium">{name}</span>
      )}
      {item.match === "similar" && <span className="shrink-0 text-xs text-muted">{t("rel.similar")}</span>}
      {url && (
        <a href={url} target="_blank" rel="noreferrer noopener" aria-label={`${t("rel.open")}: ${name}`} className="text-muted hover:text-text">
          <ExternalLink size={14} aria-hidden />
        </a>
      )}
    </p>
  );
}

/**
 * Lista powiązań z szukaniem i stronami. `path` to adres API, który oddaje `{items, total}`;
 * `global` pokazuje przy wpisie, z którego źródła pochodzi.
 */
export function RelationList(props: Parameters<typeof Relations>[0]) {
  const { can } = useCurrentUser();
  return (
    <ReadOnlyProvider value={!can("agent.run")}>
      <Relations {...props} />
    </ReadOnlyProvider>
  );
}

function Relations({ path, global, onTotal }: { path: string; global?: boolean; onTotal?: (total: number) => void }) {
  const t = useT();
  const [q, setQ] = useFilterState("relations.query", "");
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

  // na karcie elementu to część ekranu szczegółów, listę zgłasza tylko przeszukiwanie wszystkich powiązań
  useAssistantList(
    global
      ? {
          params: [searchParam(t, q, (v) => (setQ(v), setPage(1))), ...pageParams(t, page, setPage, size, (s) => (setSize(s), setPage(1)), PAGE_SIZES.rows)],
          total: data?.total,
          items: (data?.items ?? []).filter((i) => !i.hidden).map((i) => ({ id: i.id, name: i.title || i.element?.title || i.value })),
          ready: data !== null && !busy,
        }
      : null,
  );

  const author = (item: Relation) => {
    if (item.hidden) return "";
    if (item.origin === "system") return t("rel.by_background", { name: item.author });
    return item.origin === "agent" ? t("rel.by_agent", { name: item.agent || item.author }) : item.author;
  };

  return (
    <div className="space-y-3">
      {error && <Alert>{error}</Alert>}
      {(q || (data?.total ?? 0) > 0) && (
        <InputField
          label={t("rel.search")}
          value={q}
          onChange={(v) => {
            setQ(v);
            setPage(1);
          }}
        />
      )}
      <ProgressIndicator active={busy && !data} />
      {data && data.items.length === 0 && <p className="text-sm text-muted">{t(q ? "rel.none_found" : "rel.empty")}</p>}
      {data && data.items.length > 0 && (
        <ul aria-label={t("rel.title")} className="divide-y divide-border">
          {data.items.map((item) => {
            const blank = isElement(item.kind) ? "rel.hidden_element" : "rel.hidden";
            const name = item.hidden ? t(blank) : item.title || item.element?.title || item.value;
            const detail = item.element ? item.element.title : item.value;
            return (
              <li key={item.id} aria-label={name} className="flex items-start gap-2 py-2">
                <div className="min-w-0 flex-1">
                  <RelationName item={item} name={name} />
                  {item.title && <p className={item.element ? "break-words text-xs text-muted" : "break-all font-mono text-xs text-muted"}>{detail}</p>}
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
                    <span>{[author(item), when(item.created_at)].filter(Boolean).join(" · ")}</span>
                    {item.limited_to !== null && !item.hidden && <span>{t("rel.limited", { name: item.limited_to })}</span>}
                  </p>
                </div>
                {item.can_change && (
                  <TileActions
                    editTo={relationRoute(item.knowledge_id, item.id)}
                    readOnly={item.hidden}
                    extra={item.hidden ? <DeleteHidden path={relationPath(item.knowledge_id, item.id)} name={name} onDeleted={reload} onError={setError} /> : undefined}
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

/** Cudzego prywatnego wpisu nie da się otworzyć do zmiany, zostaje samo usunięcie. */
function DeleteHidden({ path, name, onDeleted, onError }: { path: string; name: string; onDeleted: () => void; onError: (message: string) => void }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const remove = async () => {
    setBusy(true);
    try {
      await api(path, { method: "DELETE" });
      onDeleted();
    } catch (e) {
      onError(humanMessage(e));
    } finally {
      setOpen(false);
      setBusy(false);
    }
  };
  const label = `${t("common.delete")}: ${name}`;
  return (
    <>
      <Button variant="ghost" className="h-7 w-7 p-0" aria-label={label} title={label} onClick={() => setOpen(true)}>
        <Trash2 size={14} aria-hidden />
      </Button>
      <ConfirmDialog open={open} onOpenChange={(next) => !next && setOpen(false)} title={t("rel.delete_title")} message={t("rel.delete_confirm", { name })} confirmLabel={t("common.delete")} busy={busy} onConfirm={remove} />
    </>
  );
}
