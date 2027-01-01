// SPDX-License-Identifier: LicenseRef-ABPM
/** Kanban: kolumny ze statusów. Karty przeciąga się myszą, a dotykiem i z klawiatury przenosi przyciskiem. */
import { ArrowRightLeft } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Alert, Button, ChoiceList, LoadingOver, Modal, ProgressIndicator } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { CardLines, CardTitle, loadMore, type AppProps, type CardItem } from "./Gallery";
import { RECORD_PARAM } from "./pagesApi";
import { useData } from "./useData";
import { usePageApi } from "./pageApi";

interface Column {
  key: string;
  label: string;
  items: CardItem[];
  total: number;
}
const NONE = "__none__";

export function Kanban({ pageId, c, params, target, version, onChanged }: AppProps & { onChanged: () => void }) {
  const t = useT();
  const pages = usePageApi();
  const base = pages.base(pageId);
  const { data, error, refreshing } = useData<{ columns: Column[]; movable: boolean }>(pageId, c.id, params, true, 0, "", version);
  const [columns, setColumns] = useState<Column[]>([]);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [moving, setMoving] = useState<{ item: CardItem; from: string } | null>(null);
  const [over, setOver] = useState<string | null>(null);
  const dragged = useRef<{ item: CardItem; from: string } | null>(null);
  useEffect(() => {
    if (data) setColumns(data.columns);
  }, [data]);
  if (error) return <Alert>{error}</Alert>;
  if (!data) return <ProgressIndicator active step={t("pages.loading")} />;
  const name = (col: Column) => col.label || t("pages.kanban.no_status");

  const move = async (item: CardItem, from: string, to: string) => {
    if (from === to || to === NONE) return;
    setBusy(true);
    setProblem(null);
    const before = columns;
    // karta od razu trafia do nowej kolumny, przy błędzie wraca
    setColumns(columns.map((col) => (col.key === from ? { ...col, items: col.items.filter((i) => i.id !== item.id), total: col.total - 1 } : col.key === to ? { ...col, items: [item, ...col.items], total: col.total + 1 } : col)));
    try {
      const q = Object.keys(params).length ? `?params=${encodeURIComponent(JSON.stringify(params))}` : "";
      await api(`${base}/components/${c.id}/cards/${item.id}${q}`, { method: "PUT", body: { to } });
      onChanged();
    } catch (e) {
      setColumns(before);
      setProblem(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const more = async (col: Column) => {
    setBusy(true);
    try {
      const next = await loadMore(base, c, params, col.items.length, col.key);
      setColumns((all) => all.map((x) => (x.key === col.key ? { ...x, total: next.total, items: [...x.items, ...next.items.filter((n) => !x.items.some((i) => i.id === n.id))] } : x)));
    } catch (e) {
      setProblem(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-2">
      {problem && <Alert>{problem}</Alert>}
      <LoadingOver active={refreshing} step={t("pages.loading")} className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,13rem),1fr))] items-start gap-3">
        {columns.map((col) => (
          <section
            key={col.key}
            aria-label={name(col)}
            className={cn("xp-kanban-column min-w-0 space-y-2 rounded-lg border-2 border-dashed p-2", over === col.key ? "border-accent bg-accent/10" : "border-border bg-raised/40")}
            onDragOver={(e) => {
              if (!dragged.current || col.key === NONE) return;
              e.preventDefault();
              setOver(col.key);
            }}
            onDragLeave={(e) => {
              if (!e.currentTarget.contains(e.relatedTarget as Node)) setOver((o) => (o === col.key ? null : o));
            }}
            onDrop={(e) => {
              e.preventDefault();
              const card = dragged.current;
              dragged.current = null;
              setOver(null);
              if (card) void move(card.item, card.from, col.key);
            }}
          >
            <h3 className="flex items-baseline justify-between gap-2 text-sm font-semibold">
              <span className="min-w-0 break-words">{name(col)}</span>
              <span className="text-xs font-normal text-muted">{col.total}</span>
            </h3>
            <ul className="space-y-2">
              {col.items.map((item) => (
                <li
                  key={item.id}
                  draggable={data.movable}
                  onDragStart={(e) => {
                    e.dataTransfer.setData("text/plain", item.id);
                    e.dataTransfer.effectAllowed = "move";
                    dragged.current = { item, from: col.key };
                  }}
                  onDragEnd={() => {
                    dragged.current = null;
                    setOver(null);
                  }}
                  className={cn("xp-tile flex items-start gap-1 rounded-md border border-border bg-surface p-2 shadow-sm", data.movable && "cursor-grab")}
                >
                  <div className="min-w-0 flex-1">
                    <CardTitle item={item} to={target ? pages.link(target, { ...params, [RECORD_PARAM]: item.id }) : undefined} />
                    <CardLines item={item} />
                  </div>
                  {data.movable && (
                    <Button variant="ghost" aria-label={t("pages.kanban.move_card", { name: item.title })} title={t("pages.kanban.move")} onClick={() => setMoving({ item, from: col.key })}>
                      <ArrowRightLeft size={14} aria-hidden />
                    </Button>
                  )}
                </li>
              ))}
            </ul>
            {col.items.length < col.total && (
              <Button className="w-full justify-center text-xs" onClick={() => void more(col)}>
                {t("pages.kanban.more", { n: col.total - col.items.length })}
              </Button>
            )}
          </section>
        ))}
      </LoadingOver>
      <ProgressIndicator active={busy} />
      {moving && (
        <Modal open onOpenChange={(o) => !o && setMoving(null)} title={t("pages.kanban.move_card", { name: moving.item.title })}>
          <ChoiceList
            label={t("pages.kanban.move")}
            value={moving.from}
            choices={columns.filter((col) => col.key !== NONE).map((col) => ({ value: col.key, label: name(col) }))}
            onChange={(to) => {
              const card = moving;
              setMoving(null);
              void move(card.item, card.from, to);
            }}
          />
        </Modal>
      )}
    </div>
  );
}
