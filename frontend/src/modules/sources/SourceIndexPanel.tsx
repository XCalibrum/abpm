// SPDX-License-Identifier: LicenseRef-ABPM
import { ExternalLink, RefreshCw, Search, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Alert, Button, Card, ConfirmDialog, InputField, ProgressIndicator, Switch, TextArea, Editing, useReadOnly } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { BrowseCard } from "./BrowseCard";
import { FilesCard } from "./FilesCard";
import { categoryNames, safeUrl, when, type CategoryFacet, type DocumentRow, type IndexOverview, type SearchHit, type SourceItem } from "./sourcesApi";
import { useFilterState } from "@/shared/filterState";

const PAGE = 20;
/** stała liczba wyników próbnego wyszukiwania */
const SEARCH_LIMIT = 10;

/** Panel leży poza formularzem źródła, więc własne formularze obsługują klawisz Enter. */
const submitting = (run: () => void) => (e: FormEvent) => {
  e.preventDefault();
  run();
};

/**
 * Indeks zapisanego źródła pod formularzem: synchronizacja (z linkami), wybór ze źródła, dokumenty i próbne
 * wyszukiwanie. Dokumenty i wyszukiwanie pojawiają się dopiero, gdy jest co pokazać.
 */
export function SourceIndexPanel({ knowledgeId, kind, mcp }: {
  knowledgeId: string;
  kind: string;
  /** zapisane źródło korzysta z serwera MCP albo usługi */
  mcp: boolean;
}) {
  const base = `/knowledge/${knowledgeId}`;
  const [overview, setOverview] = useState<IndexOverview | null>(null);
  const [error, setError] = useState("");
  /** licznik zmian indeksu: lista dokumentów czyta się od nowa */
  const [revision, setRevision] = useState(0);
  const fail = useCallback((e: unknown) => setError(humanMessage(e)), []);

  const load = useCallback(() => api<IndexOverview>(`${base}/index`).then(setOverview, fail), [base, fail]);
  useEffect(() => {
    void load();
  }, [load]);

  const changed = (next?: IndexOverview) => {
    if (next) setOverview(next);
    setRevision((r) => r + 1);
  };

  /** coś czeka na pierwsze pobranie w tle: odczytujemy stan, aż się pojawi wynik */
  const waiting = !!overview?.items.some((i) => i.status === "pending");
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => void load(), 4000);
    return () => clearInterval(timer);
  }, [waiting, load]);

  if (!overview) return error ? <Alert>{error}</Alert> : null;
  if (!overview.supported) return null;
  return (
    <>
      {error && <Alert>{error}</Alert>}
      {kind === "files" && <FilesCard knowledgeId={knowledgeId} onChanged={() => void load().then(() => changed())} />}
      <ItemsCard base={base} kind={kind} mcp={mcp} overview={overview} onChanged={changed} reload={load} onError={setError} />
      {overview.browsable && <BrowseCard base={base} kind={kind} hierarchical={!!overview.hierarchical} mcp={mcp} items={overview.items} onChanged={changed} reload={load} />}
      {overview.documents > 0 && (
        <>
          <DocumentsCard base={base} knowledgeId={knowledgeId} revision={revision + overview.documents} unclassified={overview.unclassified ?? 0} />
          <SearchCard base={base} knowledgeId={knowledgeId} />
        </>
      )}
    </>
  );
}

const STATUS_TONE: Record<SourceItem["status"], string> = {
  pending: "text-muted",
  ok: "text-accent",
  error: "text-danger",
  restricted: "text-danger",
  gone: "text-danger",
};

function ItemsCard({ base, kind, mcp, overview, onChanged, reload, onError }: {
  base: string;
  kind: string;
  mcp: boolean;
  overview: IndexOverview;
  onChanged: (next?: IndexOverview) => void;
  reload: () => Promise<void>;
  onError: (message: string) => void;
}) {
  const t = useT();
  const readOnly = useReadOnly();
  const [links, setLinks] = useState("");
  const [children, setChildren] = useState(false);
  /** klucz trwającej operacji: id pozycji, „all” albo „add” */
  const [busy, setBusy] = useState("");
  const [removing, setRemoving] = useState<SourceItem | null>(null);
  /** pozycje zaznaczone do odświeżenia zbiorczego */
  const [picked, setPicked] = useState<string[]>([]);
  /** opis bieżącego kroku pobierania */
  const [step, setStep] = useState("");
  const chosen = picked.filter((id) => overview.items.some((i) => i.id === id));

  const run = async (key: string, work: () => Promise<void>) => {
    setBusy(key);
    onError("");
    try {
      await work();
    } catch (e) {
      onError(humanMessage(e));
    } finally {
      setBusy("");
      setStep("");
    }
  };
  /** pozycje po kolei, żeby było widać, co się teraz pobiera */
  const fetchItems = async (items: SourceItem[]) => {
    for (const [i, item] of items.entries()) {
      setStep(t("src.sync.step", { n: i + 1, count: items.length, name: item.title || item.ref || t("src.content") }));
      onChanged(await api<IndexOverview>(`${base}/items/${item.id}/check`, { method: "POST" }));
    }
  };
  const check = (key: string, items: SourceItem[]) => run(key, () => fetchItems(items));
  const checkPicked = async () => {
    await check("picked", overview.items.filter((i) => chosen.includes(i.id)));
    setPicked([]);
  };
  const add = () =>
    run("add", async () => {
      const refs = links.split(/\s*\n\s*/).map((x) => x.trim()).filter(Boolean);
      const added = await api<{ items: SourceItem[] }>(`${base}/items`, { method: "POST", body: { refs, include_children: children } });
      setLinks("");
      await reload();
      await fetchItems(added.items);
    });
  const remove = (item: SourceItem) =>
    run(item.id, async () => {
      await api(`${base}/items/${item.id}`, { method: "DELETE" });
      await reload();
      onChanged();
    });

  /** przez serwer MCP i usługę treść wybiera się z drzewa, adresów się nie wkleja */
  const pasting = overview.accepts_links && !mcp;
  const title = t(pasting ? "src.sync.links" : "src.sync");
  const latest = (dates: (string | null | undefined)[]) => dates.filter((d): d is string => !!d).sort();
  const checked = latest(overview.items.map((i) => i.checked_at)).pop();
  const next = overview.automatic === false ? undefined : latest(overview.items.map((i) => i.next_check_at))[0];
  const counts = (["ok", "error", "restricted", "gone", "pending"] as const)
    .map((status) => ({ status, count: overview.items.filter((i) => i.status === status).length }))
    .filter((c) => c.count > 0);
  const failed = overview.items.filter((i) => i.status !== "ok" && i.status !== "pending").length;
  return (
    <Card
      title={title}
      collapseKey="src.items"
      summary={[
        checked ? t("src.sync.last", { date: when(checked) }) : t("src.sync.never"),
        t("src.item.documents", { count: overview.documents }),
        failed ? t("src.sync.failed", { count: failed }) : "",
      ].filter(Boolean).join(" · ")}
      actions={
        <>
          {!readOnly && chosen.length > 0 && (
            <Button busy={busy === "picked"} disabled={!!busy} onClick={() => void checkPicked()}>
              {t("src.check_selected", { count: chosen.length })}
            </Button>
          )}
          <Editing><Button busy={busy === "all"} disabled={!!busy || overview.items.length === 0} onClick={() => void check("all", overview.items)}>
            <RefreshCw size={14} aria-hidden />
            {t("src.check_all")}
          </Button></Editing>
        </>
      }
    >
      <div className="space-y-3">
        <ProgressIndicator active={!!step} step={step} />
        <ProgressIndicator active={!busy && overview.items.some((i) => i.status === "pending")} step={t("src.sync.waiting")} />
        <p className="text-sm">
          {[checked ? t("src.sync.last", { date: when(checked) }) : t("src.sync.never"), next ? t("src.sync.next", { date: when(next) }) : ""].filter(Boolean).join(" · ")}
        </p>
        {counts.length > 0 && (
          <p className="flex flex-wrap gap-x-3 text-xs">
            {counts.map((c) => (
              <span key={c.status} className={STATUS_TONE[c.status]}>{`${t(`src.status.${c.status}`)}: ${c.count}`}</span>
            ))}
          </p>
        )}
        <p className="text-xs text-muted">
          {t("src.stats", { documents: overview.documents, chunks: overview.chunks, vectors: overview.vectors })}
          {overview.chunks > 0 && overview.vectors === 0 && ` · ${t("src.stats.no_vectors")}`}
        </p>
        {overview.automatic !== undefined && overview.accepts_links && overview.items.length > 0 && <p className="text-xs text-muted">{t(overview.automatic ? "src.refresh.auto" : "src.refresh.manual")}</p>}
        {overview.embedding_error && <p className="text-xs text-danger">{t("src.embedding_error", { error: overview.embedding_error })}</p>}
        {overview.items.length === 0 && <p className="text-sm text-muted">{t(pasting ? "src.links.empty" : "src.sync.pick")}</p>}
        {overview.items.length > 0 && (
          <ul aria-label={title} className="divide-y divide-border">
            {overview.items.map((item) => {
              const name = item.title || item.ref || t("src.content");
              const url = safeUrl(item.ref);
              return (
                <li key={item.id} aria-label={name} className="flex items-start gap-2 py-2">
                  {overview.items.length > 1 && (
                    <input
                      type="checkbox"
                      aria-label={t("src.pick_one", { name })}
                      checked={picked.includes(item.id)}
                      onChange={(e) => setPicked(e.target.checked ? [...picked, item.id] : picked.filter((x) => x !== item.id))}
                      className="mt-1 shrink-0 accent-accent"
                    />
                  )}
                  <div className="min-w-0 flex-1">
                    <p className="flex flex-wrap items-center gap-x-2 text-sm">
                      <span className="min-w-0 break-all font-medium">{name}</span>
                      {url && (
                        <a href={url} target="_blank" rel="noreferrer noopener" aria-label={`${t("src.doc.open")}: ${name}`} className="text-muted hover:text-text">
                          <ExternalLink size={14} aria-hidden />
                        </a>
                      )}
                      <span className={cn("text-xs", STATUS_TONE[item.status])}>{t(`src.status.${item.status}`)}</span>
                    </p>
                    <p className="break-words text-xs text-muted">
                      {[
                        kind === "dir" && item.implicit ? t("src.browse.whole") : "",
                        item.include_children ? t("src.links.children") : "",
                        t("src.item.documents", { count: item.documents }),
                        item.remote_updated_at
                          ? t(item.remote_author ? "src.item.updated_by" : "src.item.updated", { date: when(item.remote_updated_at), author: item.remote_author })
                          : "",
                        item.checked_at ? t("src.item.checked", { date: when(item.checked_at) }) : "",
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </p>
                    {item.error && <p className="break-words text-xs text-danger">{item.error}</p>}
                  </div>
                  <Editing><Button variant="ghost" aria-label={t("src.check_one", { name })} busy={busy === item.id} disabled={!!busy} onClick={() => void check(item.id, [item])}>
                    <RefreshCw size={14} aria-hidden />
                  </Button></Editing>
                  {!readOnly && !item.implicit && (
                    <Button variant="ghost" aria-label={t("src.remove_one", { name })} disabled={!!busy} onClick={() => setRemoving(item)}>
                      <Trash2 size={14} aria-hidden />
                    </Button>
                  )}
                </li>
              );
            })}
          </ul>
        )}
        {!readOnly && pasting && (
          <div className="space-y-2">
            <TextArea label={t("src.links.add_label")} rows={3} mono value={links} onChange={setLinks} />
            <div className="flex flex-wrap items-center justify-between gap-2">
              {overview.hierarchical ? <Switch label={t("src.links.children")} checked={children} onChange={setChildren} /> : <span />}
              <Button busy={busy === "add"} disabled={!!busy || !links.trim()} onClick={() => void add()}>
                {t("src.links.add")}
              </Button>
            </div>
          </div>
        )}
      </div>
      <ConfirmDialog
        open={!!removing}
        onOpenChange={(open) => !open && setRemoving(null)}
        title={t("src.remove_title")}
        message={t("src.remove_confirm", { name: removing?.title || removing?.ref || "" })}
        confirmLabel={t("common.delete")}
        onConfirm={() => {
          const item = removing;
          setRemoving(null);
          if (item) void remove(item);
        }}
      />
    </Card>
  );
}

type DocumentPage = { items: DocumentRow[]; total: number; categories?: CategoryFacet[] };

function DocumentsCard({ base, knowledgeId, revision, unclassified }: { base: string; knowledgeId: string; revision: number; unclassified: number }) {
  const t = useT();
  const [q, setQ] = useFilterState("documents.query", "");
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<DocumentPage | null>(null);
  /** wybrana kategoria jako „klucz:wartość”; pusto = wszystkie */
  const [category, setCategory] = useFilterState("documents.category", "");
  const facets = data?.categories ?? [];
  const several = new Set(facets.map((f) => f.key)).size > 1;
  const [error, setError] = useState("");
  useEffect(() => {
    let live = true;
    api<DocumentPage>(`${base}/documents?q=${encodeURIComponent(q)}&limit=${PAGE}&offset=${offset}${category ? `&category=${encodeURIComponent(category)}` : ""}`).then(
      (page) => live && setData(page),
      (e: unknown) => live && setError(humanMessage(e)),
    );
    return () => {
      live = false;
    };
  }, [base, q, offset, revision, category]);
  return (
    <Card title={t("src.documents")} collapseKey="src.documents" summary={data ? String(data.total) : undefined}>
      <div className="space-y-3">
        {error && <Alert>{error}</Alert>}
        <InputField label={t("src.documents.search")} value={q} onChange={(v) => { setQ(v); setOffset(0); }} />
        {unclassified > 0 && <p className="text-xs text-muted">{t("src.categories.pending", { count: unclassified })}</p>}
        {(facets.length > 0 || category) && (
          <div role="group" aria-label={t("src.categories")} className="flex flex-wrap gap-1">
            {[{ id: "", text: t("src.categories.all") }, ...facets.map((f) => ({ id: `${f.key}:${f.value}`, text: `${several ? `${f.label}: ` : ""}${f.value} (${f.count})` }))].map((chip) => (
              <button
                key={chip.id}
                type="button"
                aria-pressed={category === chip.id}
                onClick={() => {
                  setCategory(chip.id);
                  setOffset(0);
                }}
                className={cn("rounded-full border px-2.5 py-0.5 text-xs", category === chip.id ? "border-accent text-accent" : "border-border text-muted hover:text-text")}
              >
                {chip.text}
              </button>
            ))}
          </div>
        )}
        {data && data.items.length === 0 && <p className="text-sm text-muted">{t("src.documents.empty")}</p>}
        <ul aria-label={t("src.documents")} className="divide-y divide-border">
          {data?.items.map((doc) => (
            <li key={doc.id} className="py-1.5">
              <Link to={`/config/knowledge/${knowledgeId}/documents/${doc.id}`} className="link break-words text-sm">
                {doc.title}
              </Link>
              {doc.location && <span className="block break-all font-mono text-xs text-muted">{doc.location}</span>}
              <span className="block break-words text-xs text-muted">{[when(doc.updated_at), ...categoryNames(doc.categories)].filter(Boolean).join(" · ")}</span>
            </li>
          ))}
        </ul>
        {data && data.total > PAGE && (
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs text-muted">{t("src.documents.range", { from: offset + 1, to: offset + data.items.length, total: data.total })}</span>
            <div className="flex gap-1">
              <Button variant="ghost" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
                {t("src.documents.prev")}
              </Button>
              <Button variant="ghost" disabled={offset + PAGE >= data.total} onClick={() => setOffset(offset + PAGE)}>
                {t("src.documents.next")}
              </Button>
            </div>
          </div>
        )}
      </div>
    </Card>
  );
}

function SearchCard({ base, knowledgeId }: { base: string; knowledgeId: string }) {
  const t = useT();
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const search = async () => {
    if (!query.trim()) return;
    setBusy(true);
    setError("");
    try {
      setHits((await api<{ items: SearchHit[] }>(`${base}/search`, { method: "POST", body: { query: query.trim(), limit: SEARCH_LIMIT } })).items);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card title={t("src.search")} initialCollapsed>
      <div className="space-y-3">
        <form className="flex flex-col items-start gap-2" onSubmit={submitting(() => void search())}>
          <InputField className="w-full" label={t("src.search.query")} value={query} onChange={setQuery} />
          <Button type="submit" busy={busy} disabled={!query.trim()} aria-label={t("src.search.run")} title={t("src.search.run")}>
            <Search size={16} aria-hidden />
          </Button>
        </form>
        <ProgressIndicator active={busy} />
        {error && <Alert>{error}</Alert>}
        <p className="text-xs text-muted">{t("src.search.limit", { count: SEARCH_LIMIT })}</p>
        {hits?.length === 0 && <p className="text-sm text-muted">{t("src.search.empty")}</p>}
        <ul aria-label={t("src.search")} className="divide-y divide-border">
          {hits?.map((hit, i) => (
            <li key={`${hit.document_id}-${i}`} className="py-2">
              <Link to={`/config/knowledge/${knowledgeId}/documents/${hit.document_id}`} className="link break-words text-sm">
                {[hit.title, hit.heading].filter(Boolean).join(" > ")}
              </Link>
              <p className="line-clamp-3 break-words text-xs text-muted">{hit.text}</p>
              {safeUrl(hit.url) && (
                <a href={hit.url} target="_blank" rel="noreferrer noopener" className="link break-all text-xs">
                  {hit.url}
                </a>
              )}
            </li>
          ))}
        </ul>
      </div>
    </Card>
  );
}
