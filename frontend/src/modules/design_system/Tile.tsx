// SPDX-License-Identifier: LicenseRef-ABPM
import { PencilLine, type LucideIcon } from "lucide-react";
import { useState, type DragEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { cn } from "@/shared/cn";
import { useLocalized } from "@/shared/fieldTranslations";
import { useT } from "@/shared/i18n";
import { AuthorLine, type AuditInfo } from "./AuthorLine";
import { useElementIcon, type IconOwner } from "./elementIcons";
import type { VersionState } from "./VersionKit";

/** Lista elementów jako siatka kafelków (każda zakładka tak samo): w wierszu kafelki mają równą wysokość. */
export function TileGrid({ label, children }: { label: string; children: ReactNode }) {
  return (
    <ul aria-label={label} className="grid grid-cols-[repeat(auto-fill,minmax(25.5rem,1fr))] gap-[1.125rem]">
      {children}
    </ul>
  );
}

/** Ikona kafelka, ten sam rozmiar co awatar agenta. `of`: element z własną ikoną (obraz, nieco większy od ikony domyślnej). */
export function TileIcon({ icon: Icon, of }: { icon: LucideIcon; of?: IconOwner }) {
  const url = useElementIcon(of);
  if (url) return <img src={url} alt="" className="h-[4.5rem] w-[4.5rem] shrink-0 rounded-xl bg-accent/10 object-cover" />;
  return (
    <span className="grid h-[3.75rem] w-[3.75rem] shrink-0 place-items-center rounded-xl bg-accent/10 text-accent">
      <Icon size={30} aria-hidden />
    </span>
  );
}

/** Element przeciągany między kafelkami (np. agent albo folder) — przenoszenie do folderu. */
export interface DragItem {
  kind: string;
  id: string;
}
const DRAG_TYPE = "application/x-abpm-item";

/** Przeciąganie kafelków: ``item`` — co ten kafelek niesie; ``onDropItem`` — kafelek przyjmuje upuszczone elementy. */
export interface TileDnd {
  item?: DragItem;
  onDropItem?: (item: DragItem) => void;
}

/**
 * Kafelek: znak (ikona/awatar), nazwa, podtytuł, metadane na dole.
 * Wysokość jest tylko minimalna: metadane i podpisy autorów zawijają się i rozpychają kafelek, nigdy nie są ucinane.
 * Przyciski akcji mają własny pas u góry, treść zajmuje całą szerokość.
 * Wielokropek dostaje jedynie bardzo długi podtytuł (ponad 6 linii, pełna treść w `title`).
 * `variant="folder"` — kafelek folderu: kreskowana ramka i tło płycej szare, żeby na pierwszy rzut oka
 * odróżniał się od elementów (AGENT-COMMON §7: katalog bez wyjaśnień).
 * `version` (element z publikacją): nieopublikowany ma kreskowany cały kafelek, opublikowany ze zmianami w szkicu
 * tylko górny pas, w obu przypadkach z plakietką. Opublikowany bez zmian dostaje numer wersji w metadanych.
 */
export function Tile({ to, mark, title, subtitle: rawSubtitle, subtitleRef, meta, action, dnd, audit, variant = "item", markTop = false, version, metaStacked = false }: { to: string; mark: ReactNode; title: ReactNode; subtitle?: string; /** odnośnik tłumaczenia opisu (`page:<id>:description`): opis w języku widoku */ subtitleRef?: string; meta?: ReactNode[]; action?: ReactNode; dnd?: TileDnd; /** twórca i edytujący: dwa wiersze pod metadanymi */ audit?: AuditInfo; /** wygląd kafelka: element (domyślnie) albo folder */ variant?: "item" | "folder"; /** ikona w osobnym wierszu u góry; nazwa i opis na pełnej szerokości */ markTop?: boolean; /** stan publikacji elementu */ version?: VersionState; /** każda pozycja metadanych w osobnym wierszu (zamiast jednej zawijanej linii) */ metaStacked?: boolean }) {
  const t = useT();
  const subtitle = useLocalized(subtitleRef, rawSubtitle ?? "") || rawSubtitle;
  const [over, setOver] = useState(false);
  const publication = !version ? null : version.published_version === null ? "unpublished" : version.has_unpublished_changes ? "draft" : "clean";
  const marked = publication === "unpublished" || publication === "draft";
  const items = publication === "clean" ? [...(meta ?? []), `v${version?.published_version}`] : (meta ?? []);
  const onDragStart = (e: DragEvent) => {
    if (!dnd?.item) return;
    e.dataTransfer.setData(DRAG_TYPE, JSON.stringify(dnd.item));
    e.dataTransfer.effectAllowed = "move";
  };
  const onDragOver = (e: DragEvent) => {
    if (!dnd?.onDropItem) return;
    e.preventDefault();
    setOver(true);
  };
  const onDrop = (e: DragEvent) => {
    setOver(false);
    if (!dnd?.onDropItem) return;
    e.preventDefault();
    try {
      const item = JSON.parse(e.dataTransfer.getData(DRAG_TYPE)) as DragItem;
      if (item.id !== dnd.item?.id) dnd.onDropItem(item);
    } catch {
      /* upuszczono coś, co nie jest elementem XBPM */
    }
  };
  return (
    <li className="relative flex flex-col" draggable={!!dnd?.item} onDragStart={onDragStart} onDragOver={onDragOver} onDragLeave={() => setOver(false)} onDrop={onDrop}>
      <Link to={to} draggable={false} className={cn("relative flex flex-1 flex-col rounded-xl border p-6 transition-colors hover:border-accent/60", variant === "folder" ? "border-dashed bg-raised" : "border-border bg-surface", audit?.created_at ? "min-h-[19.5rem]" : "min-h-[16.5rem]", (action || marked) && "pt-12", publication === "unpublished" && "tile-unpublished border-dashed !border-warning/50", publication === "draft" && "tile-draft", over && "!border-accent bg-accent/5 ring-2 ring-accent/40")}>
        <span className={cn("flex min-w-0 gap-[1.125rem]", markTop ? "flex-col" : "items-start")}>
          {mark}
          <span className={cn("min-w-0", markTop ? "w-full" : "flex-1")}>
            <span className="block break-words text-xl font-medium leading-snug">{title}</span>
            <span className="line-clamp-6 break-words text-sm text-muted" title={subtitle}>{subtitle || " "}</span>
          </span>
        </span>
        {items.length > 0 && (
          <span className={cn("mt-auto flex min-h-[3rem] py-2 text-sm text-muted", metaStacked ? "flex-col items-start justify-center gap-y-1" : "flex-wrap content-center items-center gap-x-4 gap-y-1")}>
            {items.map((m, i) => (
              <span key={i} className="flex min-w-0 max-w-full items-center gap-1.5 break-words">
                {m}
              </span>
            ))}
          </span>
        )}
        {audit?.created_at && (
          <>
            {items.length === 0 && <span className="flex-1" />}
            <AuthorLine audit={audit} />
          </>
        )}
        {marked && (
          <span className="absolute left-3 top-3 flex items-center gap-1.5 rounded-full border border-warning/60 bg-surface px-2.5 py-0.5 text-xs font-medium text-warning">
            <PencilLine size={12} aria-hidden />
            {publication === "unpublished" ? t("version.tile.unpublished") : `v${version?.published_version} · ${t("version.tile.draft")}`}
          </span>
        )}
      </Link>
      {action && <span className="absolute right-2.5 top-2.5">{action}</span>}
    </li>
  );
}
