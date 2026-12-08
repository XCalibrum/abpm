// SPDX-License-Identifier: LicenseRef-ABPM
import type { LucideIcon } from "lucide-react";
import { useState, type DragEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { cn } from "@/shared/cn";
import { AuthorLine, type AuditInfo } from "./AuthorLine";
import { useElementIcon, type IconOwner } from "./elementIcons";

/** Lista elementów jako siatka kafelków o identycznych wymiarach (każda zakładka tak samo). */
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
/** Wolne miejsce z prawej strony kafelka na przyciski akcji (nazwa nigdy pod nimi). */
const ACTION_PAD = { 1: "pr-[4.5rem]", 2: "pr-[6.75rem]", 3: "pr-[10.5rem]", 4: "pr-[11rem]" } as const;
const DRAG_TYPE = "application/x-abpm-item";

/** Przeciąganie kafelków: ``item`` — co ten kafelek niesie; ``onDropItem`` — kafelek przyjmuje upuszczone elementy. */
export interface TileDnd {
  item?: DragItem;
  onDropItem?: (item: DragItem) => void;
}

/**
 * Kafelek: znak (ikona/awatar), nazwa, jedna linia podtytułu, metadane na dole.
 * Stała wysokość z miejscem na dwie linie metadanych, by nie przycinać zawiniętej treści.
 * `variant="folder"` — kafelek folderu: kreskowana ramka i tło płycej szare, żeby na pierwszy rzut oka
 * odróżniał się od elementów (AGENT-COMMON §7: katalog bez wyjaśnień).
 */
export function Tile({ to, mark, title, subtitle, meta, action, actionCount = 1, dnd, audit, variant = "item", markTop = false }: { to: string; mark: ReactNode; title: string; subtitle?: string; meta?: ReactNode[]; action?: ReactNode; /** ile przycisków w `action` — tyle miejsca nad nazwą zostaje wolne */ actionCount?: 1 | 2 | 3 | 4; dnd?: TileDnd; /** twórca i edytujący: dwa wiersze pod metadanymi */ audit?: AuditInfo; /** wygląd kafelka: element (domyślnie) albo folder */ variant?: "item" | "folder"; /** ikona w osobnym wierszu u góry; nazwa i opis na pełnej szerokości */ markTop?: boolean }) {
  const [over, setOver] = useState(false);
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
    <li className="relative" draggable={!!dnd?.item} onDragStart={onDragStart} onDragOver={onDragOver} onDragLeave={() => setOver(false)} onDrop={onDrop}>
      <Link to={to} draggable={false} className={cn("flex flex-col rounded-xl border p-6 transition-colors hover:border-accent/60", variant === "folder" ? "border-dashed bg-raised" : "border-border bg-surface", audit?.created_at ? "h-[19.5rem]" : "h-[16.5rem]", action && ACTION_PAD[actionCount], over && "!border-accent bg-accent/5 ring-2 ring-accent/40")}>
        <span className={cn("flex min-w-0 gap-[1.125rem]", markTop ? "flex-col" : "items-start")}>
          {mark}
          <span className={cn("min-w-0", markTop ? "w-full" : "flex-1")}>
            <span className="block break-words text-xl font-medium leading-snug">{title}</span>
            <span className="line-clamp-2 text-sm text-muted">{subtitle || " "}</span>
          </span>
        </span>
        {meta && meta.length > 0 && (
          <span className="mt-auto flex h-[3rem] flex-wrap items-center gap-x-4 gap-y-1 overflow-hidden text-sm text-muted">
            {meta.map((m, i) => (
              <span key={i} className="flex items-center gap-1.5 whitespace-nowrap">
                {m}
              </span>
            ))}
          </span>
        )}
        {audit?.created_at && (
          <>
            {!(meta && meta.length > 0) && <span className="flex-1" />}
            <AuthorLine audit={audit} />
          </>
        )}
      </Link>
      {action && <span className="absolute right-2.5 top-2.5">{action}</span>}
    </li>
  );
}
