// SPDX-License-Identifier: LicenseRef-ABPM
import { ArrowUp, File, Folder, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { Alert, Button, Modal, ProgressIndicator } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

interface Entry {
  name: string;
  path: string;
  dir: boolean;
}

interface Listing {
  folder: string;
  parent: string | null;
  total: number;
  items: Entry[];
}

const PAGE = 50;

/** Folder, w którym leży wskazany już program (nazwa z PATH = start od dysków). */
const folderOf = (path: string) => {
  const cut = Math.max(path.lastIndexOf("/"), path.lastIndexOf("\\"));
  if (cut < 0) return "";
  const folder = path.slice(0, cut);
  return folder === "" || folder.endsWith(":") ? `${folder}${path[cut]}` : folder;
};

/** Okno wyboru programu z dysku serwera: foldery i programy, z szukaniem i stronami. */
export function ProgramBrowser({ open, onOpenChange, current, onPick }: { open: boolean; onOpenChange: (open: boolean) => void; current: string; onPick: (path: string) => void }) {
  const t = useT();
  return (
    <Modal open={open} onOpenChange={onOpenChange} title={t("commands.browse.title")}>
      <Listing
        start={folderOf(current)}
        onPick={(path) => {
          onPick(path);
          onOpenChange(false);
        }}
      />
    </Modal>
  );
}

function Listing({ start, onPick }: { start: string; onPick: (path: string) => void }) {
  const t = useT();
  const [folder, setFolder] = useState(start);
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<Listing | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const ctrl = new AbortController();
    setLoading(true);
    setError(null);
    const params = new URLSearchParams({ folder, q, limit: String(PAGE), offset: String(offset) });
    api<Listing>(`/local-commands/browse?${params}`, { signal: ctrl.signal }).then(
      (r) => {
        setData(r);
        setLoading(false);
      },
      (e: unknown) => {
        if ((e as Error).name === "AbortError") return;
        setLoading(false);
        // program z pola może wskazywać folder, którego już nie ma: wtedy start od dysków
        if (folder && folder === start) return setFolder("");
        setError(humanMessage(e));
      },
    );
    return () => ctrl.abort();
  }, [folder, start, q, offset]);

  const go = (next: string) => {
    setFolder(next);
    setQ("");
    setOffset(0);
  };
  const parent = data?.parent ?? null;

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <Button variant="ghost" disabled={parent === null} onClick={() => go(parent ?? "")} aria-label={t("commands.browse.up")}>
          <ArrowUp size={14} aria-hidden />
        </Button>
        <span className="min-w-0 break-all text-sm">{folder || t("commands.browse.drives")}</span>
      </div>
      <label className="flex items-center gap-2 rounded-md border border-border px-2 py-1.5">
        <Search size={14} aria-hidden className="text-muted" />
        <input
          aria-label={t("picker.search")}
          placeholder={t("picker.search")}
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setOffset(0);
          }}
          className="min-w-0 flex-1 bg-transparent text-sm outline-none"
        />
      </label>
      <ProgressIndicator active={loading} />
      {error && <Alert>{error}</Alert>}
      {data && !error && data.total === 0 && <p className="text-sm text-muted">{t("picker.no_results")}</p>}
      {!error && (
        <ul className="flex flex-col">
          {data?.items.map((e) => (
            <li key={e.path}>
              <button type="button" onClick={() => (e.dir ? go(e.path) : onPick(e.path))} className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-raised">
                {e.dir ? <Folder size={14} aria-hidden className="shrink-0 text-muted" /> : <File size={14} aria-hidden className="shrink-0 text-accent" />}
                <span className="min-w-0 break-all">{e.name}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {data && data.total > PAGE && (
        <div className="flex items-center justify-between gap-2 text-xs text-muted">
          <Button variant="ghost" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
            {t("commands.browse.prev")}
          </Button>
          <span>{t("picker.range", { from: offset + 1, to: offset + data.items.length, total: data.total })}</span>
          <Button variant="ghost" disabled={offset + PAGE >= data.total} onClick={() => setOffset(offset + PAGE)}>
            {t("commands.browse.next")}
          </Button>
        </div>
      )}
    </div>
  );
}
