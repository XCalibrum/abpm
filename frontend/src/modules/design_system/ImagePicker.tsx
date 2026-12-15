// SPDX-License-Identifier: LicenseRef-ABPM
import { Check, ImagePlus, Pencil, Trash2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { Button } from "./Button";
import { ConfirmDialog } from "./ConfirmDialog";
import { imageUrl } from "./ImageView";
import { InputField } from "./InputField";
import { Modal } from "./Modal";

export interface LibraryImage {
  id: string;
  name: string;
  width: number;
  height: number;
  version: number;
}

const PAGE = 12;

/** Okno biblioteki zdjęć: szukanie, strony, wgranie nowego, zmiana nazwy i usunięcie. Wybór zdjęcia zamyka okno. */
export function ImagePicker({ onClose, onPick, current }: { onClose: () => void; onPick: (image: LibraryImage) => void; current?: string }) {
  const t = useT();
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<{ items: LibraryImage[]; total: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [renaming, setRenaming] = useState<{ id: string; name: string } | null>(null);
  const [removing, setRemoving] = useState<LibraryImage | null>(null);
  const [reload, setReload] = useState(0);
  const file = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    api<{ items: LibraryImage[]; total: number }>(`/images?${new URLSearchParams({ q, limit: String(PAGE), offset: String(offset) })}`, { signal: ctrl.signal }).then(
      (r) => {
        setData(r);
        setError(null);
      },
      (e: unknown) => {
        if ((e as Error).name !== "AbortError") setError(humanMessage(e));
      },
    );
    return () => ctrl.abort();
  }, [q, offset, reload]);

  const search = useCallback((v: string) => {
    setQ(v);
    setOffset(0);
  }, []);

  const upload = async (f: File | undefined) => {
    if (!f) return;
    setBusy(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("file", f);
      const made = await api<LibraryImage>("/images", { method: "POST", body: form });
      onPick(made);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
      if (file.current) file.current.value = "";
    }
  };
  const rename = async () => {
    if (!renaming?.name.trim()) return;
    try {
      await api(`/images/${renaming.id}`, { method: "PATCH", body: { name: renaming.name } });
      setRenaming(null);
      setReload((n) => n + 1);
    } catch (e) {
      setError(humanMessage(e));
    }
  };
  const remove = async () => {
    if (!removing) return;
    try {
      await api(`/images/${removing.id}`, { method: "DELETE" });
      setRemoving(null);
      setReload((n) => n + 1);
    } catch (e) {
      setRemoving(null);
      setError(humanMessage(e));
    }
  };

  const total = data?.total ?? 0;
  return (
    <Modal open onOpenChange={(open) => !open && onClose()} title={t("image.library")} icon={ImagePlus}>
      <div className="space-y-4">
        <div className="flex flex-wrap items-end gap-3">
          <InputField label={t("image.search")} value={q} onChange={search} className="min-w-48 flex-1" />
          <input ref={file} type="file" accept="image/png,image/jpeg,image/webp,image/gif" aria-label={t("image.file")} className="sr-only" onChange={(e) => void upload(e.target.files?.[0])} />
          <Button variant="primary" busy={busy} onClick={() => file.current?.click()}>
            <ImagePlus size={14} aria-hidden /> {t("image.upload")}
          </Button>
        </div>
        {error && (
          <p role="alert" className="text-xs text-danger">
            {error}
          </p>
        )}
        {data && data.items.length === 0 && <p className="text-sm text-muted">{q ? t("image.none_found") : t("image.empty")}</p>}
        {data && data.items.length > 0 && (
          <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
            {data.items.map((img) => (
              <li key={img.id} className="flex flex-col overflow-hidden rounded-lg border border-border bg-surface">
                <button type="button" onClick={() => onPick(img)} aria-label={t("image.use", { name: img.name })} aria-pressed={img.id === current} className="relative block aspect-square bg-raised hover:ring-2 hover:ring-accent/60 focus-visible:ring-2 focus-visible:ring-accent/60">
                  <img src={imageUrl(img.id, img.version)} alt="" loading="lazy" className="h-full w-full object-contain" />
                  {img.id === current && <Check size={16} aria-hidden className="absolute right-1 top-1 rounded-full bg-accent p-0.5 text-bg" />}
                </button>
                <div className="space-y-1 p-2">
                  {renaming?.id === img.id ? (
                    <input
                      ref={(el) => el?.focus()}
                      aria-label={t("image.rename")}
                      value={renaming.name}
                      onChange={(e) => setRenaming({ id: img.id, name: e.target.value })}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") void rename();
                        if (e.key === "Escape") setRenaming(null);
                      }}
                      onBlur={() => void rename()}
                      className="w-full rounded border border-border bg-bg px-1.5 py-0.5 text-xs"
                    />
                  ) : (
                    <p className="truncate text-xs font-medium" title={img.name}>
                      {img.name}
                    </p>
                  )}
                  <div className="flex items-center justify-between text-[11px] text-muted">
                    <span>{img.width > 0 ? `${img.width} × ${img.height}` : ""}</span>
                    <span className="flex gap-0.5">
                      <button type="button" aria-label={t("image.rename_named", { name: img.name })} onClick={() => setRenaming({ id: img.id, name: img.name })} className="grid h-6 w-6 place-items-center rounded hover:bg-raised hover:text-text">
                        <Pencil size={12} aria-hidden />
                      </button>
                      <button type="button" aria-label={t("image.delete_named", { name: img.name })} onClick={() => setRemoving(img)} className="grid h-6 w-6 place-items-center rounded hover:bg-raised hover:text-danger">
                        <Trash2 size={12} aria-hidden />
                      </button>
                    </span>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
        {total > PAGE && (
          <div className="flex items-center justify-between text-xs text-muted">
            <Button variant="ghost" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
              {t("image.prev")}
            </Button>
            <span>{t("picker.range", { from: offset + 1, to: offset + (data?.items.length ?? 0), total })}</span>
            <Button variant="ghost" disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>
              {t("image.next")}
            </Button>
          </div>
        )}
      </div>
      <ConfirmDialog open={!!removing} onOpenChange={(open) => !open && setRemoving(null)} title={t("image.delete_title")} message={t("image.delete_message", { name: removing?.name ?? "" })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </Modal>
  );
}
