// SPDX-License-Identifier: LicenseRef-ABPM
import { Link2, MessageSquare, PackagePlus, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Alert, Button, Card, EmptyState, FilterBar, Page, Pagination, Switch, Tabs, TextArea, TextField, type TabItem } from "@/modules/design_system";
import { useCurrentUser } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { DiveStage } from "./DiveStage";
import { BASE, COMMENTABLE, KINDS, KIND_META, type PackageSummary, type PickItem, type Resolved, type SharingKind } from "./sharingApi";

const keyOf = (i: { kind: string; id: string }) => `${i.kind}:${i.id}`;
const PAGE_SIZE = 25;

/** Nowa paczka: nazwa, wybór elementów z przeskakiwaniem między rodzajami (szukanie i strony), podgląd z zależnościami. */
export function PackageBuilderPage() {
  const t = useT();
  const nav = useNavigate();
  const { can } = useCurrentUser();
  const kinds = useMemo(() => KINDS.filter((k) => can(KIND_META[k].permission)), [can]);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [kind, setKind] = useState<SharingKind>(kinds[0] ?? "agent");
  const [picked, setPicked] = useState<Map<string, PickItem>>(new Map());
  const [withDeps, setWithDeps] = useState(true);
  // elementy, których komentarze jadą w paczce (domyślnie żaden)
  const [commented, setCommented] = useState<Set<string>>(new Set());
  const [resolved, setResolved] = useState<Resolved | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [created, setCreated] = useState<PackageSummary | null>(null);

  const crumbs = [{ label: t("nav.sharing"), to: BASE }];
  const selection = useMemo(() => [...picked.values()], [picked]);

  // podgląd zawartości razem z zależnościami: serwer wie, na co wskazują wybrane elementy
  useEffect(() => {
    if (selection.length === 0) {
      setResolved(null);
      return;
    }
    const ctrl = new AbortController();
    const id = window.setTimeout(() => {
      api<Resolved>("/transfer/resolve", { method: "POST", body: { items: selection.map(({ kind: k, id: i }) => ({ kind: k, id: i, comments: commented.has(`${k}:${i}`) })), with_dependencies: withDeps }, signal: ctrl.signal }).then(
        (r) => setResolved(r),
        (e: unknown) => (e as Error).name !== "AbortError" && setError(humanMessage(e)),
      );
    }, 200);
    return () => {
      window.clearTimeout(id);
      ctrl.abort();
    };
  }, [selection, withDeps, commented]);

  const toggle = (item: PickItem) =>
    setPicked((prev) => {
      const next = new Map(prev);
      if (next.has(keyOf(item))) next.delete(keyOf(item));
      else next.set(keyOf(item), item);
      return next;
    });

  const save = async () => {
    setError(null);
    if (!name.trim()) return setError(t("sharing.error.name"));
    if (selection.length === 0) return setError(t("sharing.error.empty"));
    setSaving(true);
    try {
      const pkg = await api<PackageSummary>("/transfer/packages", { method: "POST", body: { name: name.trim(), description, items: selection.map(({ kind: k, id }) => ({ kind: k, id, comments: commented.has(`${k}:${id}`) })), with_dependencies: withDeps } });
      setCreated(pkg);
    } catch (e) {
      setError(humanMessage(e));
      setSaving(false);
    }
  };

  if (saving) {
    const items = (resolved?.items ?? selection.map((i) => ({ ...i, dependency: false }))).map((i) => ({ kind: i.kind, name: i.name }));
    return (
      <Page title={t("sharing.new")} crumbs={crumbs}>
        {error && <Alert>{error}</Alert>}
        <Card title={name}>
          <DiveStage mode="pack" items={items} finished={created !== null} onDone={() => created && nav(`${BASE}/${created.id}`)} />
        </Card>
      </Page>
    );
  }

  const counts = (k: SharingKind) => selection.filter((i) => i.kind === k).length;
  const tabs: TabItem<SharingKind>[] = kinds.map((k) => ({ value: k, label: `${t(`sharing.kind.${k}`)}${counts(k) ? ` (${counts(k)})` : ""}`, icon: KIND_META[k].icon }));

  return (
    <Page
      title={t("sharing.new")}
      crumbs={crumbs}
      actions={
        <>
          <Button variant="ghost" onClick={() => nav(BASE)}>
            {t("common.cancel")}
          </Button>
          <Button variant="primary" onClick={() => void save()} disabled={selection.length === 0}>
            <PackagePlus size={14} aria-hidden />
            {t("sharing.create")}
          </Button>
        </>
      }
    >
      {error && <Alert>{error}</Alert>}
      <Card title={t("sharing.builder.about")} collapseKey="sharing.about">
        <div className="space-y-3">
          <TextField label={t("sharing.field.name")} value={name} onCommit={setName} />
          <TextArea label={t("sharing.field.description")} value={description} onChange={setDescription} rows={3} />
        </div>
      </Card>
      {kinds.length === 0 ? (
        <EmptyState icon={PackagePlus} text={t("sharing.builder.no_access")} />
      ) : (
        <Card title={t("sharing.builder.pick")} collapseKey="sharing.pick">
          <div className="space-y-3">
            <Tabs<SharingKind> label={t("sharing.builder.kinds")} value={kind} items={tabs} onChange={setKind} />
            <KindPicker key={kind} kind={kind} picked={picked} onToggle={toggle} />
          </div>
        </Card>
      )}
      <Card
        title={`${t("sharing.builder.contents")}${resolved ? ` (${resolved.items.length})` : ""}`}
        collapseKey="sharing.contents"
        actions={<Switch checked={withDeps} onChange={setWithDeps} label={t("sharing.builder.deps")} />}
      >
        {selection.length === 0 ? (
          <p className="text-sm text-muted">{t("sharing.builder.nothing")}</p>
        ) : (
          <ul className="divide-y divide-border">
            {(resolved?.items ?? selection.map((i) => ({ ...i, dependency: false }))).map((it) => {
              const Icon = KIND_META[it.kind].icon;
              return (
                <li key={keyOf(it)} className="flex items-center gap-3 py-2 text-sm">
                  <span className="grid h-7 w-7 shrink-0 place-items-center rounded-md bg-accent/10 text-accent" title={t(`sharing.kind.${it.kind}`)}>
                    <Icon size={15} aria-hidden />
                  </span>
                  <span className="min-w-0 flex-1 truncate">{it.name}</span>
                  {it.dependency ? (
                    <span className="flex shrink-0 items-center gap-1 rounded-full bg-raised px-2 py-0.5 text-xs text-muted">
                      <Link2 size={11} aria-hidden />
                      {t("sharing.dependency")}
                    </span>
                  ) : (
                    <>
                      {COMMENTABLE.has(it.kind) && (
                        <button
                          type="button"
                          aria-pressed={commented.has(keyOf(it))}
                          title={t("sharing.with_comments")}
                          aria-label={`${t("sharing.with_comments")}: ${it.name}`}
                          className={cn("rounded p-1 hover:bg-raised", commented.has(keyOf(it)) ? "text-accent" : "text-muted hover:text-text")}
                          onClick={() => setCommented((prev) => { const next = new Set(prev); if (!next.delete(keyOf(it))) next.add(keyOf(it)); return next; })}
                        >
                          <MessageSquare size={14} aria-hidden />
                        </button>
                      )}
                      <button type="button" className="rounded p-1 text-muted hover:bg-raised hover:text-text" aria-label={`${t("sharing.remove")}: ${it.name}`} onClick={() => toggle(it)}>
                        <X size={14} aria-hidden />
                      </button>
                    </>
                  )}
                </li>
              );
            })}
          </ul>
        )}
        {resolved && resolved.external.length > 0 && (
          <p role="note" className="mt-3 rounded-md border border-border bg-raised px-3 py-2 text-sm text-muted">
            {t("sharing.builder.external")} {resolved.external.map((e) => `${t(`sharing.kind.${e.kind in KIND_META || e.kind === "credential" ? e.kind : "other"}`)}: ${e.name}`).join(", ")}
          </p>
        )}
      </Card>
    </Page>
  );
}

/** Elementy jednego rodzaju: szukanie po nazwie i strony po stronie serwera, zaznaczanie z pamięcią między rodzajami. */
export function KindPicker({
  kind,
  picked,
  onToggle,
  readOnly = false,
  urlFor,
  meta,
  emptyText,
}: {
  kind: string;
  picked?: Map<string, PickItem>;
  onToggle?: (item: PickItem) => void;
  /** tylko oglądanie: bez pól wyboru, ta sama lista z szukaniem i stronami */
  readOnly?: boolean;
  /** własne źródło listy (domyślnie `/transfer/items`) */
  urlFor?: (kind: string, q: string, limit: number, offset: number) => string;
  /** dopisek po prawej stronie wiersza */
  meta?: (item: PickItem) => React.ReactNode;
  emptyText?: string;
}) {
  const t = useT();
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<{ items: PickItem[]; total: number } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    const id = window.setTimeout(() => {
      const q = query.trim();
      const offset = (page - 1) * PAGE_SIZE;
      const url = urlFor ? urlFor(kind, q, PAGE_SIZE, offset) : `/transfer/items?kind=${kind}&q=${encodeURIComponent(q)}&limit=${PAGE_SIZE}&offset=${offset}`;
      api<{ items: PickItem[]; total: number }>(url, { signal: ctrl.signal }).then(
        (r) => {
          setData(r);
          setError(null);
        },
        (e: unknown) => (e as Error).name !== "AbortError" && setError(humanMessage(e)),
      );
    }, 150);
    return () => {
      window.clearTimeout(id);
      ctrl.abort();
    };
  }, [kind, query, page, urlFor]);

  const chosen = picked ?? new Map<string, PickItem>();
  const toggle = onToggle ?? (() => undefined);
  const allHere = !!data && data.items.length > 0 && data.items.every((i) => chosen.has(keyOf(i)));
  const toggleAll = () => data?.items.forEach((i) => (allHere ? chosen.has(keyOf(i)) : !chosen.has(keyOf(i))) && toggle(i));

  return (
    <div className="space-y-2">
      <FilterBar search={query} onSearch={(q) => { setQuery(q); setPage(1); }} searchLabel={t("sharing.search_items")} label={t("filters.title")} active={[]} />
      {error && <Alert>{error}</Alert>}
      {data && data.items.length === 0 && <p className="py-3 text-sm text-muted">{emptyText ?? t("sharing.builder.none_of_kind")}</p>}
      {data && data.items.length > 0 && (
        <>
          {!readOnly && (
            <label className="flex items-center gap-2 px-1 text-xs text-muted">
              <input type="checkbox" checked={allHere} onChange={toggleAll} />
              {t("sharing.builder.all_here")}
            </label>
          )}
          <ul className="divide-y divide-border rounded-md border border-border">
            {data.items.map((it) => {
              if (readOnly) {
                return (
                  <li key={it.id} className="flex items-center gap-3 px-3 py-2 text-sm">
                    <span className="min-w-0 flex-1 truncate">{it.name}</span>
                    {meta?.(it)}
                  </li>
                );
              }
              const on = chosen.has(keyOf(it));
              return (
                <li key={it.id}>
                  <label className={cn("flex cursor-pointer items-center gap-3 px-3 py-2 text-sm hover:bg-raised", on && "bg-accent/5")}>
                    <input type="checkbox" checked={on} onChange={() => toggle(it)} />
                    <span className="min-w-0 flex-1 truncate">{it.name}</span>
                    {meta?.(it)}
                  </label>
                </li>
              );
            })}
          </ul>
          <Pagination kind="rows" page={page} size={PAGE_SIZE} total={data.total} onPage={setPage} onSize={() => undefined} />
        </>
      )}
    </div>
  );
}
