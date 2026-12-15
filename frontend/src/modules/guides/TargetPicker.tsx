// SPDX-License-Identifier: LicenseRef-ABPM
import { ChevronRight, Folder, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { Alert, Button, Modal } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import type { Browse } from "./model";

const PAGE = 50;

/**
 * Okno wyboru elementu pozycji menu: foldery bieżącego poziomu (z drogą powrotną), szukanie we wszystkich folderach
 * i stronicowanie. Dane mogą urosnąć, więc nigdy nie ma tu listy wszystkiego naraz.
 */
export function TargetPicker({ menu, objectId, title, onPick, onClose }: { menu: string; /** wybór rekordu tego obiektu zamiast elementu pozycji menu */ objectId?: string; title: string; onPick: (item: { id: string; name: string }) => void; onClose: () => void }) {
  const t = useT();
  const [folder, setFolder] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [limit, setLimit] = useState(PAGE);
  const [data, setData] = useState<Browse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let stale = false;
    const params = new URLSearchParams({ limit: String(limit) });
    if (folder) params.set("folder_id", folder);
    if (q.trim()) params.set("q", q.trim());
    api<Browse>(`/guides/targets/${objectId ? `objects/${objectId}/records` : menu}?${params}`).then(
      (r) => !stale && (setData(r), setError(null)),
      (e: unknown) => !stale && setError(humanMessage(e)),
    );
    return () => {
      stale = true;
    };
  }, [menu, objectId, folder, q, limit]);

  const go = (id: string | null) => {
    setFolder(id);
    setLimit(PAGE);
  };

  return (
    <Modal open onOpenChange={(open) => !open && onClose()} title={title}>
      <div className="space-y-3">
        <label className="flex items-center gap-2 rounded-md border border-field bg-surface px-3 py-1.5 text-sm">
          <Search size={14} aria-hidden className="text-muted" />
          <span className="sr-only">{t("guides.pick.search")}</span>
          <input
            type="search"
            value={q}
            placeholder={t("guides.pick.search")}
            onChange={(e) => {
              setQ(e.target.value);
              setLimit(PAGE);
            }}
            className="min-w-0 flex-1 bg-transparent outline-none"
          />
        </label>
        {error && <Alert>{error}</Alert>}
        {!q.trim() && (data?.path.length ?? 0) > 0 && (
          <nav aria-label={t("common.breadcrumb")} className="flex flex-wrap items-center gap-1 text-xs text-muted">
            <button type="button" className="hover:text-text" onClick={() => go(null)}>
              {t("guides.pick.root")}
            </button>
            {data?.path.map((p) => (
              <span key={p.id} className="flex items-center gap-1">
                <ChevronRight size={12} aria-hidden />
                <button type="button" className="hover:text-text" onClick={() => go(p.id)}>
                  {p.name}
                </button>
              </span>
            ))}
          </nav>
        )}
        <ul className="divide-y divide-border rounded-md border border-border">
          {data?.folders.map((f) => (
            <li key={f.id}>
              <button type="button" className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-raised" onClick={() => go(f.id)}>
                <Folder size={14} aria-hidden className="text-muted" />
                <span className="min-w-0 flex-1 truncate">{f.name}</span>
                <ChevronRight size={14} aria-hidden className="text-muted" />
              </button>
            </li>
          ))}
          {data?.items.map((i) => (
            <li key={i.id}>
              <button type="button" className="w-full px-3 py-2 text-left text-sm hover:bg-accent/10" onClick={() => onPick(i)}>
                <span className="block truncate">{i.name}</span>
              </button>
            </li>
          ))}
          {data && data.folders.length === 0 && data.items.length === 0 && <li className="px-3 py-3 text-sm text-muted">{t("guides.pick.empty")}</li>}
        </ul>
        {data && data.items.length < data.total && (
          <Button variant="ghost" onClick={() => setLimit((n) => n + PAGE)}>
            {t("guides.pick.more", { shown: data.items.length, total: data.total })}
          </Button>
        )}
      </div>
    </Modal>
  );
}
