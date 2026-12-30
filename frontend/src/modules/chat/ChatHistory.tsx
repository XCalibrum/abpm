// SPDX-License-Identifier: LicenseRef-ABPM
import { ChevronLeft, ChevronRight, List, MessageSquarePlus, Pencil, Star, Trash2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { Alert, Button, ConfirmDialog, FilterBar, LinkButton, Modal, Page, Switch } from "@/modules/design_system";
import { AgentAvatar } from "@/modules/agents/AgentAvatar";
import type { AgentDetail } from "@/modules/agents/agentsApi";
import { api, humanMessage } from "@/shared/api";
import { searchParam, useAssistantList } from "@/shared/assistantList";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import type { ConversationPage, ConversationSummary, TagCount } from "./chatApi";
import { ConversationTagsEdit, loadTags, TagFilter } from "./ConversationTags";
import { useFilterState } from "@/shared/filterState";

/** Tyle ostatnich rozmów pokazuje panel historii, reszta jest na stronie „Wszystkie rozmowy”. */
export const HISTORY_LIMIT = 8;
const PAGE_SIZE = 20;

export const chatsUrl = (agentId: string) => `/agents/${agentId}/chats`;

export function setFavorite(c: ConversationSummary, favorite: boolean) {
  return api<ConversationSummary>(`/conversations/${c.id}`, { method: "PATCH", body: { favorite } });
}

export function rename(c: ConversationSummary, title: string) {
  return api<ConversationSummary>(`/conversations/${c.id}`, { method: "PATCH", body: { title } });
}

function StarButton({ conv, onChange }: { conv: ConversationSummary; onChange: (c: ConversationSummary) => void }) {
  const t = useT();
  return (
    <button
      type="button"
      aria-pressed={conv.favorite}
      aria-label={conv.favorite ? t("chat.favorite.remove", { title: conv.title }) : t("chat.favorite.add", { title: conv.title })}
      title={conv.favorite ? t("chat.favorite.remove", { title: conv.title }) : t("chat.favorite.add", { title: conv.title })}
      onClick={() => void setFavorite(conv, !conv.favorite).then(onChange, () => undefined)}
      className="shrink-0 rounded p-1 text-muted hover:bg-raised hover:text-text"
    >
      <Star size={14} aria-hidden className={conv.favorite ? "fill-warning text-warning" : ""} />
    </button>
  );
}

/** Tytuł rozmowy jako pole do poprawienia: Enter zapisuje, Esc anuluje. */
function TitleEdit({ conv, onDone }: { conv: ConversationSummary; onDone: (c: ConversationSummary | null) => void }) {
  const t = useT();
  const [value, setValue] = useState(conv.title);
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => input.current?.focus(), []);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!value.trim() || value.trim() === conv.title) return onDone(null);
    try {
      onDone(await rename(conv, value));
    } catch (err) {
      setError(humanMessage(err));
    }
  };
  return (
    <form onSubmit={(e) => void submit(e)} className="min-w-0 flex-1">
      <input
        ref={input}
        aria-label={t("chat.rename.label")}
        value={value}
        maxLength={200}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={(e) => e.key === "Escape" && onDone(null)}
        onBlur={() => onDone(null)}
        className="w-full rounded-md border border-field bg-surface px-2 py-1 text-sm"
      />
      {error && <p className="text-xs text-danger">{error}</p>}
    </form>
  );
}

/** Panel historii po prawej: kilka ostatnich rozmów z gwiazdką i zmianą tytułu, przejście do pełnej listy. */
export function HistoryPanel({ agentId, items, currentId, onChanged }: { agentId: string; items: ConversationSummary[]; currentId?: string; onChanged: () => void }) {
  const t = useT();
  const [editing, setEditing] = useState<string | null>(null);
  return (
    <nav aria-label={t("chat.conversations")} className="flex max-h-48 min-h-0 flex-col gap-2 md:max-h-none">
      <LinkButton to={`/agents/${agentId}/chat`} variant="secondary">
        <MessageSquarePlus size={14} aria-hidden />
        {t("chat.new")}
      </LinkButton>
      <ul className="min-h-0 flex-1 space-y-0.5 overflow-y-auto overflow-x-hidden">
        {items.length === 0 && <li className="px-2.5 py-1.5 text-sm text-muted">{t("chat.history.empty")}</li>}
        {items.map((c) => (
          <li key={c.id} className="group flex items-center gap-0.5">
            {editing === c.id ? (
              <TitleEdit conv={c} onDone={(saved) => (setEditing(null), saved && onChanged())} />
            ) : (
              <>
                <Link to={`/agents/${agentId}/chat/${c.id}`} aria-current={c.id === currentId ? "page" : undefined} className={cn("block min-w-0 flex-1 truncate rounded-md px-2.5 py-1.5 text-sm", c.id === currentId ? "bg-accent/10 font-medium text-accent" : "text-muted hover:bg-raised hover:text-text")}>
                  {c.title}
                </Link>
                <button type="button" aria-label={t("chat.rename", { title: c.title })} title={t("chat.rename", { title: c.title })} onClick={() => setEditing(c.id)} className="shrink-0 rounded p-1 text-muted opacity-0 hover:bg-raised hover:text-text focus-visible:opacity-100 group-hover:opacity-100">
                  <Pencil size={13} aria-hidden />
                </button>
                <StarButton conv={c} onChange={onChanged} />
              </>
            )}
          </li>
        ))}
      </ul>
      <LinkButton to={chatsUrl(agentId)} variant="ghost">
        <List size={14} aria-hidden />
        {t("chat.all")}
      </LinkButton>
    </nav>
  );
}

/** Okno z ulubionymi rozmowami agenta (gwiazdka przy tytule). */
export function FavoritesDialog({ agentId, open, onOpenChange }: { agentId: string; open: boolean; onOpenChange: (open: boolean) => void }) {
  const t = useT();
  const [items, setItems] = useState<ConversationSummary[] | null>(null);
  useEffect(() => {
    if (!open) return;
    api<ConversationPage>(`/agents/${agentId}/conversations?favorite=true`).then((r) => setItems(r.items), () => setItems([]));
  }, [open, agentId]);
  return (
    <Modal open={open} onOpenChange={onOpenChange} title={t("chat.favorites")} icon={Star}>
      {items === null ? null : items.length === 0 ? (
        <p className="text-sm text-muted">{t("chat.favorites.empty")}</p>
      ) : (
        <ul className="space-y-1">
          {items.map((c) => (
            <li key={c.id}>
              <Link to={`/agents/${agentId}/chat/${c.id}`} onClick={() => onOpenChange(false)} className="flex items-center gap-2 rounded-md px-2.5 py-1.5 text-sm hover:bg-raised">
                <Star size={14} aria-hidden className="shrink-0 fill-warning text-warning" />
                <span className="min-w-0 flex-1 truncate">{c.title}</span>
                <span className="shrink-0 text-xs text-muted">{new Date(c.updated_at).toLocaleDateString()}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Modal>
  );
}

/** Pełna lista rozmów agenta: szukanie, filtr ulubionych i tagów, strony, gwiazdka, tagi, zmiana tytułu i usuwanie. */
export function ConversationsPage({ agentId }: { agentId: string }) {
  const t = useT();
  const [agent, setAgent] = useState<AgentDetail | null>(null);
  const [page, setPage] = useState<ConversationPage | null>(null);
  const [offset, setOffset] = useState(0);
  const [query, setQuery] = useFilterState("query", "");
  const [onlyFavorites, setOnlyFavorites] = useFilterState("favorites", false);
  const [tagFilter, setTagFilter] = useFilterState<string[]>("tags", []);
  const [agentTags, setAgentTags] = useState<TagCount[]>([]);
  const [allTags, setAllTags] = useState<string[]>([]);
  const [editing, setEditing] = useState<string | null>(null);
  const [removing, setRemoving] = useState<ConversationSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<AgentDetail>(`/agents/${agentId}`).then(setAgent, () => undefined);
  }, [agentId]);
  const load = useCallback(() => {
    const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(offset) });
    if (query.trim()) params.set("q", query.trim());
    if (onlyFavorites) params.set("favorite", "true");
    for (const tag of tagFilter) params.append("tag", tag);
    api<ConversationPage>(`/agents/${agentId}/conversations?${params.toString()}`).then(setPage, (e: unknown) => setError(humanMessage(e)));
  }, [agentId, offset, query, onlyFavorites, tagFilter]);
  useEffect(load, [load]);
  const loadTagList = useCallback(() => {
    void loadTags(agentId).then(setAgentTags);
    void loadTags().then((items) => setAllTags(items.map((x) => x.tag)));
  }, [agentId]);
  useEffect(loadTagList, [loadTagList]);
  const filterTags = (next: string[]) => (setOffset(0), setTagFilter(next));
  const tagsChanged = (c: ConversationSummary) => {
    setPage((p) => p && { ...p, items: p.items.map((x) => (x.id === c.id ? { ...x, tags: c.tags } : x)) });
    loadTagList();
  };

  const remove = async () => {
    if (!removing) return;
    try {
      await api(`/conversations/${removing.id}`, { method: "DELETE" });
      setRemoving(null);
      load();
    } catch (e) {
      setRemoving(null);
      setError(humanMessage(e));
    }
  };
  const total = page?.total ?? 0;
  useAssistantList({
    params: [
      searchParam(t, query, (v) => (setOffset(0), setQuery(v))),
      { key: "favorite", label: t("chat.favorites"), value: onlyFavorites, set: (on: boolean) => (setOffset(0), setOnlyFavorites(on)) },
      { key: "tags", label: t("view.param.tags"), value: tagFilter.join(", "), hint: agentTags.map((x) => x.tag).slice(0, 30).join(", "), set: (v: string) => filterTags(v.split(",").map((x) => x.trim()).filter(Boolean)) },
      { key: "page", label: t("view.param.page"), value: Math.floor(offset / PAGE_SIZE) + 1, type: "number", set: (p: number) => setOffset((p - 1) * PAGE_SIZE) },
    ],
    total,
    items: (page?.items ?? []).map((c) => ({ id: c.id, name: c.title })),
    open: `/agents/${agentId}/chat/{id}`,
    ready: page !== null,
  });
  return (
    <Page
      title={t("chat.all")}
      crumbs={[
        { label: t("nav.agents"), to: "/agents" },
        { label: agent?.name ?? "…", to: `/agents/${agentId}` },
        { label: t("chat.title"), to: `/agents/${agentId}/chat` },
      ]}
    >
      {error && <Alert>{error}</Alert>}
      <FilterBar
        search={query}
        onSearch={(v) => (setOffset(0), setQuery(v))}
        searchLabel={t("chat.search")}
        label={t("filters.title")}
        active={[...(onlyFavorites ? [t("chat.favorites")] : []), ...tagFilter.map((tag) => `#${tag}`)]}
      >
        <Switch checked={onlyFavorites} onChange={(on) => (setOffset(0), setOnlyFavorites(on))} label={t("chat.favorites")} />
        <TagFilter tags={agentTags} selected={tagFilter} onChange={filterTags} />
      </FilterBar>
      {page && page.items.length === 0 && <p className="text-sm text-muted">{t("chat.history.empty")}</p>}
      <ul className="divide-y divide-border rounded-lg border border-border bg-surface">
        {page?.items.map((c) => (
          <li key={c.id} className="flex items-center gap-2 px-3 py-2">
            {agent && <AgentAvatar id={agent.id} name={agent.name} color={agent.avatar.color} size={24} />}
            <div className="min-w-0 flex-1 space-y-0.5">
              {editing === c.id ? (
                <TitleEdit conv={c} onDone={(saved) => (setEditing(null), saved && load())} />
              ) : (
                <Link to={`/agents/${agentId}/chat/${c.id}`} className="block truncate text-sm hover:underline">
                  {c.title}
                </Link>
              )}
              <ConversationTagsEdit conv={c} suggestions={allTags} onChanged={tagsChanged} onPick={(tag) => !tagFilter.includes(tag) && filterTags([...tagFilter, tag])} />
            </div>
            <span className="shrink-0 text-xs text-muted">{new Date(c.updated_at).toLocaleString()}</span>
            <StarButton conv={c} onChange={() => load()} />
            <button type="button" aria-label={t("chat.rename", { title: c.title })} title={t("chat.rename", { title: c.title })} onClick={() => setEditing(c.id)} className="shrink-0 rounded p-1 text-muted hover:bg-raised hover:text-text">
              <Pencil size={14} aria-hidden />
            </button>
            <button type="button" aria-label={t("chat.delete", { title: c.title })} title={t("chat.delete", { title: c.title })} onClick={() => setRemoving(c)} className="shrink-0 rounded p-1 text-muted hover:bg-raised hover:text-danger">
              <Trash2 size={14} aria-hidden />
            </button>
          </li>
        ))}
      </ul>
      {total > PAGE_SIZE && (
        <div className="flex items-center justify-between gap-2 text-xs text-muted">
          <Button variant="ghost" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))} aria-label={t("chat.page.prev")}>
            <ChevronLeft size={14} aria-hidden />
          </Button>
          <span>{t("chat.page.range", { from: offset + 1, to: Math.min(offset + PAGE_SIZE, total), total })}</span>
          <Button variant="ghost" disabled={offset + PAGE_SIZE >= total} onClick={() => setOffset(offset + PAGE_SIZE)} aria-label={t("chat.page.next")}>
            <ChevronRight size={14} aria-hidden />
          </Button>
        </div>
      )}
      <p className="text-xs text-muted">{t("chat.retention")}</p>
      <ConfirmDialog open={removing !== null} onOpenChange={(o) => !o && setRemoving(null)} title={t("chat.delete.title")} message={t("chat.delete.message", { title: removing?.title ?? "" })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </Page>
  );
}

export function ConversationsRoute() {
  const { agentId = "" } = useParams();
  return <ConversationsPage agentId={agentId} />;
}
