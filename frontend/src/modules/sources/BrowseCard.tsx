// SPDX-License-Identifier: LicenseRef-ABPM
import { ChevronDown, ChevronRight, FileText, Folder, Library, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Alert, Button, Card, ProgressIndicator, Switch, TextArea, useReadOnly } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { BrowseNode, IndexOverview, SourceItem } from "./sourcesApi";

const ICONS = { space: Library, folder: Folder, file: FileText, page: FileText };
const ROOT = "";
/** głębsze poziomy nie przesuwają się dalej w prawo */
const MAX_INDENT = 6;

type Level = { nodes?: BrowseNode[]; error?: string };

const wholeDirectory = (kind: string, items: SourceItem[]) => kind === "dir" && items.some((i) => i.implicit);

/** Drzewo źródła: rozwijanie poziomów i wybór elementów do listy pozycji. */
export function BrowseCard(props: { base: string; kind: string; hierarchical: boolean; mcp: boolean; items: SourceItem[]; onChanged: (next?: IndexOverview) => void; reload: () => Promise<void> }) {
  const t = useT();
  const readOnly = useReadOnly();
  const picked = props.items.filter((i) => !i.implicit).length;
  const summary = picked ? t("src.browse.selected", { count: picked }) : wholeDirectory(props.kind, props.items) ? t("src.browse.whole") : undefined;
  // drzewo służy tylko do dodawania pozycji, przy samym podglądzie go nie ma
  if (readOnly) return null;
  return (
    <Card title={t("src.browse")} initialCollapsed summary={summary}>
      <Tree {...props} />
    </Card>
  );
}

function Tree({ base, kind, hierarchical, mcp, items, onChanged, reload }: Parameters<typeof BrowseCard>[0]) {
  const t = useT();
  const itemsKey = items.map((i) => i.id).join();
  /** nadrzędne zaznaczonych teraz elementów: ref → refy od góry */
  const [trails, setTrails] = useState<Record<string, string[]>>({});
  const [levels, setLevels] = useState<Record<string, Level>>({});
  const [open, setOpen] = useState<string[]>([]);
  const [chosen, setChosen] = useState<string[]>([]);
  const [children, setChildren] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [step, setStep] = useState("");
  const [manual, setManual] = useState("");
  const openRef = useRef(open);
  openRef.current = open;

  const load = useCallback(
    (ref: string) =>
      api<{ items: BrowseNode[] }>(`${base}/browse?ref=${encodeURIComponent(ref)}`).then(
        (page) => setLevels((all) => ({ ...all, [ref]: { nodes: page.items } })),
        (e: unknown) => setLevels((all) => ({ ...all, [ref]: { error: humanMessage(e) } })),
      ),
    [base],
  );

  // po zmianie listy pozycji oznaczenia „dodane” czytają się od nowa
  useEffect(() => {
    void load(ROOT);
    openRef.current.forEach((ref) => void load(ref));
  }, [load, itemsKey]);

  const toggle = (ref: string) => {
    if (open.includes(ref)) {
      setOpen(open.filter((x) => x !== ref));
      return;
    }
    setOpen([...open, ref]);
    if (!levels[ref]?.nodes) void load(ref);
  };

  /** ile wybranych (dodanych i zaznaczonych teraz) jest pod elementem, także gdy jest zwinięty */
  const below = (ref: string) => {
    const found = new Set<string>();
    const under = (child: string, trail: string[]) => trail.includes(ref) || (kind === "dir" && child.startsWith(`${ref}/`));
    for (const item of items) if (!item.implicit && under(item.ref, item.trail ?? [])) found.add(item.ref);
    for (const child of chosen) if (under(child, trails[child] ?? [])) found.add(child);
    // pozycje bez zapisanej ścieżki (wklejony link) widać z wczytanych poziomów
    const seen = new Set<string>();
    const walk = (parent: string) => {
      if (seen.has(parent)) return;
      seen.add(parent);
      for (const node of levels[parent]?.nodes ?? []) {
        if (node.added && node.ref !== ref) found.add(node.ref);
        walk(node.ref);
      }
    };
    walk(ref);
    return found.size;
  };

  const refresh = () => {
    setLevels({});
    void load(ROOT);
    open.forEach((ref) => void load(ref));
  };
  const titleOf = (ref: string) => Object.values(levels).flatMap((l) => l.nodes ?? []).find((n) => n.ref === ref)?.title ?? ref;

  const add = async (refs: string[]) => {
    setBusy(true);
    setError("");
    try {
      const added = await api<{ items: SourceItem[] }>(`${base}/items`, { method: "POST", body: { refs, include_children: hierarchical && children, trails: Object.fromEntries(refs.map((ref) => [ref, trails[ref] ?? []])) } });
      setChosen([]);
      setManual("");
      await reload();
      for (const [i, item] of added.items.entries()) {
        setStep(t("src.sync.step", { n: i + 1, count: added.items.length, name: titleOf(item.ref) }));
        onChanged(await api<IndexOverview>(`${base}/items/${item.id}/check`, { method: "POST" }));
      }
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
      setStep("");
    }
  };

  const render = (ref: string, depth: number, seen: string[]) => {
    const level = levels[ref];
    if (!level) return <ProgressIndicator active step={t(mcp && depth === 0 ? "src.browse.preparing" : "src.browse.loading")} />;
    if (level.error) return <Alert>{level.error}</Alert>;
    if (!level.nodes?.length) {
      if (depth === 0) return <p className="py-1 text-sm text-muted">{t("src.browse.empty")}</p>;
      // pusta gałąź zostaje w drzewie: wcięta pod swoim elementem, na wysokości jego nazwy
      return (
        <p className="py-1 text-xs italic text-muted" style={{ paddingLeft: `${Math.min(depth, MAX_INDENT) * 1.25 + 2}rem` }}>
          {t("src.browse.leaf")}
        </p>
      );
    }
    return (
      <ul aria-label={depth === 0 ? t("src.browse") : undefined}>
        {level.nodes.map((node) => {
          const Icon = ICONS[node.kind] ?? FileText;
          // strony WWW linkują w kółko: pozycji ze ścieżki nad sobą nie rozwijamy ponownie
          const expandable = node.expandable && !seen.includes(node.ref);
          const expanded = expandable && open.includes(node.ref);
          const inside = expandable ? below(node.ref) : 0;
          return (
            <li key={node.ref} aria-label={node.title}>
              <div className="flex items-center gap-2 py-1" style={{ paddingLeft: `${Math.min(depth, MAX_INDENT) * 1.25}rem` }}>
                {expandable ? (
                  <button
                    type="button"
                    aria-expanded={expanded}
                    aria-label={`${t(expanded ? "card.collapse" : "card.expand")}: ${node.title}`}
                    onClick={() => toggle(node.ref)}
                    className="grid h-6 w-6 shrink-0 place-items-center rounded text-muted hover:bg-raised hover:text-text"
                  >
                    {expanded ? <ChevronDown size={14} aria-hidden /> : <ChevronRight size={14} aria-hidden />}
                  </button>
                ) : (
                  <span className="w-6 shrink-0" />
                )}
                {node.selectable && (
                  <Switch
                    ariaLabel={t("src.browse.pick", { name: node.title })}
                    checked={node.added || chosen.includes(node.ref)}
                    disabled={node.added || busy}
                    onChange={(on) => {
                      setChosen(on ? [...chosen, node.ref] : chosen.filter((x) => x !== node.ref));
                      if (on) setTrails((all) => ({ ...all, [node.ref]: seen }));
                    }}
                  />
                )}
                <Icon size={14} aria-hidden className="shrink-0 text-muted" />
                <span className="min-w-0 break-words text-sm">{node.title}</span>
                {node.added && <span className="text-xs text-muted">{t("src.browse.added")}</span>}
                {inside > 0 && <span className="text-xs font-medium text-accent">{t("src.browse.below", { count: inside })}</span>}
              </div>
              {expanded && render(node.ref, depth + 1, [...seen, node.ref])}
            </li>
          );
        })}
      </ul>
    );
  };

  const root = levels[ROOT];
  const found = root?.nodes?.length ?? 0;
  return (
    <div className="space-y-3">
      {error && <Alert>{error}</Alert>}
      {kind === "dir" && <p className="text-xs text-muted">{t(wholeDirectory(kind, items) ? "src.browse.whole_now" : "src.browse.dir_hint")}</p>}
      {root && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs text-muted">{root.nodes ? t("src.browse.found", { count: found }) : ""}</span>
          <Button variant="ghost" disabled={busy} onClick={refresh}>
            <RefreshCw size={14} aria-hidden />
            {t("src.browse.refresh")}
          </Button>
        </div>
      )}
      {render(ROOT, 0, [])}
      <ProgressIndicator active={!!step} step={step} />
      {found > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          {hierarchical ? <Switch label={t("src.links.children")} checked={children} onChange={setChildren} /> : <span />}
          <Button busy={busy} disabled={!chosen.length} onClick={() => void add(chosen)}>
            {t("src.browse.add", { count: chosen.length })}
          </Button>
        </div>
      )}
      {mcp && root && found === 0 && (
        // serwer, który nie pozwala listować: zostaje wskazanie elementów wprost
        <div className="space-y-2">
          <TextArea label={t("src.browse.manual")} rows={3} mono value={manual} onChange={setManual} />
          <Button busy={busy} disabled={!manual.trim()} onClick={() => void add(manual.split(/\s*\n\s*/).map((x) => x.trim()).filter(Boolean))}>
            {t("src.links.add")}
          </Button>
        </div>
      )}
    </div>
  );
}
