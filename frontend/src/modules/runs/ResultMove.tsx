// SPDX-License-Identifier: LicenseRef-ABPM
import { Folder, FolderInput } from "lucide-react";
import { useState } from "react";
import { folderPath, InputField, Modal, Button, type FolderItem } from "@/modules/design_system";
import { useT } from "@/shared/i18n";

const PAGE = 20;

/** Folder wyników jednego procesu (`label` = własna nazwa nadana przez człowieka). */
export type ProcessFolder = { name: string; label?: string; count: number; unread: number; last: string | null };

/** Cel przeniesienia: własny folder albo folder procesu. */
export interface MoveTarget {
  key: string;
  label: string;
  body: { folder_id?: string; process?: string };
}

export function moveTargets(custom: FolderItem[], processes: ProcessFolder[], empty: string): MoveTarget[] {
  return [
    ...custom.map((f) => ({ key: `f:${f.id}`, label: folderPath(custom, f.id), body: { folder_id: f.id } })),
    ...processes.map((p) => ({ key: `p:${p.name}`, label: p.label || p.name || empty, body: { process: p.name } })),
  ];
}

/** Przycisk „Przenieś” na kafelku wyniku: okno z szukaniem i stronami (działa też bez myszy i na dotyku). */
export function MoveButton({ name, targets, onMove, onBack }: { name: string; targets: MoveTarget[]; onMove: (target: MoveTarget) => void; /** powrót do folderu swojego procesu (tylko dla przeniesionych) */ onBack?: () => void }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  const needle = query.trim().toLocaleLowerCase("pl");
  const found = targets.filter((x) => x.label.toLocaleLowerCase("pl").includes(needle));
  const last = Math.max(0, Math.ceil(found.length / PAGE) - 1);
  const current = Math.min(page, last);
  const pick = (run: () => void) => {
    setOpen(false);
    run();
  };
  return (
    <>
      <Button
        variant="ghost"
        className="h-7 w-7 p-0"
        aria-label={`${t("results.move")}: ${name}`}
        title={t("results.move")}
        onClick={() => {
          setQuery("");
          setPage(0);
          setOpen(true);
        }}
      >
        <FolderInput size={14} aria-hidden />
      </Button>
      <Modal open={open} onOpenChange={setOpen} title={t("results.move_title", { name })} icon={FolderInput}>
        <div className="space-y-3">
          <InputField
            label={t("results.move_search")}
            value={query}
            onChange={(v) => {
              setQuery(v);
              setPage(0);
            }}
          />
          {onBack && (
            <Button variant="ghost" onClick={() => pick(onBack)}>
              {t("results.move_back")}
            </Button>
          )}
          {!found.length && <p className="text-sm text-muted">{t("results.move_none")}</p>}
          <ul>
            {found.slice(current * PAGE, (current + 1) * PAGE).map((x) => (
              <li key={x.key}>
                <button type="button" className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-raised" onClick={() => pick(() => onMove(x))}>
                  <Folder size={14} aria-hidden className="shrink-0 text-muted" />
                  <span className="truncate">{x.label}</span>
                </button>
              </li>
            ))}
          </ul>
          {last > 0 && (
            <div className="flex items-center justify-center gap-3 text-sm">
              <Button variant="ghost" disabled={current === 0} onClick={() => setPage(current - 1)}>
                {t("results.move_prev")}
              </Button>
              <span className="tabular-nums text-muted">
                {current + 1} / {last + 1}
              </span>
              <Button variant="ghost" disabled={current === last} onClick={() => setPage(current + 1)}>
                {t("results.move_next")}
              </Button>
            </div>
          )}
        </div>
      </Modal>
    </>
  );
}

/** Pas z folderami na dole ekranu, widoczny w trakcie przeciągania wyniku: upuszczenie przenosi. */
export function DropBar({ targets, onDrop }: { targets: MoveTarget[]; onDrop: (target: MoveTarget) => void }) {
  const t = useT();
  const [over, setOver] = useState("");
  return (
    <div role="group" aria-label={t("results.drop_here")} className="fixed inset-x-2 bottom-2 z-[55] max-h-[35vh] overflow-y-auto overflow-x-hidden rounded-xl border border-accent/60 bg-surface p-3 shadow-glow">
      <p className="mb-2 text-xs text-muted">{t("results.drop_here")}</p>
      <ul className="flex flex-wrap gap-2">
        {targets.map((x) => (
          <li
            key={x.key}
            onDragOver={(e) => {
              e.preventDefault();
              setOver(x.key);
            }}
            onDragLeave={() => setOver("")}
            onDrop={(e) => {
              e.preventDefault();
              onDrop(x);
            }}
            className={`flex items-center gap-2 rounded-lg border border-dashed px-3 py-2 text-sm ${over === x.key ? "border-accent bg-accent/10" : "border-border"}`}
          >
            <Folder size={14} aria-hidden />
            {x.label}
          </li>
        ))}
      </ul>
    </div>
  );
}
