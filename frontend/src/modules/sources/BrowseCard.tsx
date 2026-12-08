// SPDX-License-Identifier: LicenseRef-ABPM
import { ChevronDown, ChevronRight, FileText, Folder, Library } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Alert, Button, Card, Switch } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { BrowseNode, IndexOverview, SourceItem } from "./sourcesApi";

const ICONS = { space: Library, folder: Folder, file: FileText, page: FileText };
const ROOT = "";
/** głębsze poziomy nie przesuwają się dalej w prawo */
const MAX_INDENT = 6;

type Level = { nodes?: BrowseNode[]; error?: string };

/** Drzewo źródła: rozwijanie poziomów i wybór elementów do listy pozycji. */
export function BrowseCard(props: { base: string; kind: string; hierarchical: boolean; mcp: boolean; itemsKey: string; onChanged: (next?: IndexOverview) => void; reload: () => Promise<void> }) {
  const t = useT();
  return (
    <Card title={t("src.browse")} initialCollapsed>
      <Tree {...props} />
    </Card>
  );
}

function Tree({ base, kind, hierarchical, mcp, itemsKey, onChanged, reload }: Parameters<typeof BrowseCard>[0]) {
  const t = useT();
  const [levels, setLevels] = useState<Record<string, Level>>({});
  const [open, setOpen] = useState<string[]>([]);
  const [chosen, setChosen] = useState<string[]>([]);
  const [children, setChildren] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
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

  const add = async () => {
    setBusy(true);
    setError("");
    try {
      const added = await api<{ items: SourceItem[] }>(`${base}/items`, { method: "POST", body: { refs: chosen, include_children: hierarchical && children } });
      setChosen([]);
      await reload();
      for (const item of added.items) onChanged(await api<IndexOverview>(`${base}/items/${item.id}/check`, { method: "POST" }));
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const render = (ref: string, depth: number, seen: string[]) => {
    const level = levels[ref];
    if (!level) return <p className="py-1 text-sm text-muted">{t(mcp && depth === 0 ? "src.browse.preparing" : "common.loading")}</p>;
    if (level.error) return <Alert>{level.error}</Alert>;
    if (!level.nodes?.length) return <p className="py-1 text-sm text-muted">{t("src.browse.empty")}</p>;
    return (
      <ul aria-label={depth === 0 ? t("src.browse") : undefined}>
        {level.nodes.map((node) => {
          const Icon = ICONS[node.kind] ?? FileText;
          // strony WWW linkują w kółko: pozycji ze ścieżki nad sobą nie rozwijamy ponownie
          const expandable = node.expandable && !seen.includes(node.ref);
          const expanded = expandable && open.includes(node.ref);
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
                    onChange={(on) => setChosen(on ? [...chosen, node.ref] : chosen.filter((x) => x !== node.ref))}
                  />
                )}
                <Icon size={14} aria-hidden className="shrink-0 text-muted" />
                <span className="min-w-0 break-words text-sm">{node.title}</span>
                {node.added && <span className="text-xs text-muted">{t("src.browse.added")}</span>}
              </div>
              {expanded && render(node.ref, depth + 1, [...seen, node.ref])}
            </li>
          );
        })}
      </ul>
    );
  };

  return (
    <div className="space-y-3">
      {error && <Alert>{error}</Alert>}
      {kind === "dir" && <p className="text-xs text-muted">{t("src.browse.dir_hint")}</p>}
      {render(ROOT, 0, [])}
      <div className="flex flex-wrap items-center justify-between gap-2">
        {hierarchical ? <Switch label={t("src.links.children")} checked={children} onChange={setChildren} /> : <span />}
        <Button busy={busy} disabled={!chosen.length} onClick={() => void add()}>
          {t("src.browse.add", { count: chosen.length })}
        </Button>
      </div>
    </div>
  );
}
