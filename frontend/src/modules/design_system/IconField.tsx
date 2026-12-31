// SPDX-License-Identifier: LicenseRef-ABPM
import { Crop, ImagePlus, Trash2 } from "lucide-react";
import { useEffect, useId, useRef, useState, type ClipboardEvent, type DragEvent, type ReactNode } from "react";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { t } from "@/shared/i18n";
import { Button } from "./Button";
import { DEFAULT_CROP, setIconVersion, useElementIcon, type IconCrop, type IconOwner } from "./elementIcons";
import { loadImage, renderIcon, type LoadedImage } from "./iconCrop";
import { ImageCropper } from "./ImageCropper";
import { useReadOnly } from "./readOnly";

const ACCEPT = "image/png,image/jpeg,image/webp,image/gif";

interface IconMeta {
  version: number;
  crop: Partial<IconCrop> | null;
}

const path = (o: IconOwner) => `/icons/${encodeURIComponent(o.kind)}/${encodeURIComponent(o.id)}`;

function imageFrom(items: DataTransferItemList | FileList | undefined | null): File | null {
  if (!items) return null;
  for (const item of Array.from(items as ArrayLike<DataTransferItem | File>)) {
    const file = item instanceof File ? item : item.kind === "file" ? item.getAsFile() : null;
    if (file && file.type.startsWith("image/")) return file;
  }
  return null;
}

/**
 * Własna ikona elementu: obraz z dysku (wybór, przeciągnięcie albo wklejenie ze schowka), wybór fragmentu
 * w edytorze i zapis jako mała ikona kafelka. Oryginał i kadr zostają na serwerze, więc „Przytnij” wraca
 * do edycji. Bez ikony element ma ikonę domyślną (`fallback`). Zapis od razu, niezależnie od formularza.
 */
export function IconField({ owner, fallback, label = t("icon.label"), className }: { owner: IconOwner; fallback: ReactNode; label?: string; className?: string }) {
  const labelId = useId();
  const url = useElementIcon(owner);
  const input = useRef<HTMLInputElement>(null);
  const [editing, setEditing] = useState<{ image: LoadedImage; crop: IconCrop } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [over, setOver] = useState(false);
  const readOnly = useReadOnly();

  // zwolnienie adresu podglądu po zamknięciu edytora
  useEffect(() => {
    const u = editing?.image.url;
    return () => {
      if (u) URL.revokeObjectURL(u);
    };
  }, [editing?.image.url]);

  const fail = (e: unknown) => setError(humanMessage(e));

  const open = async (blob: Blob, crop: IconCrop = DEFAULT_CROP) => {
    setError(null);
    setBusy(true);
    try {
      const image = await loadImage(blob);
      setEditing({ image, crop });
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  const reopen = async () => {
    setError(null);
    setBusy(true);
    try {
      const meta = await api<IconMeta | null>(`${path(owner)}/meta`);
      const res = await fetch(`/api${path(owner)}/source`);
      if (!res.ok) throw new Error("errors.generic");
      const blob = await res.blob();
      const image = await loadImage(blob);
      setEditing({ image, crop: { ...DEFAULT_CROP, ...(meta?.crop ?? {}) } });
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    if (!editing) return;
    setBusy(true);
    setError(null);
    try {
      const { image, crop } = editing;
      const icon = await renderIcon(image.img, image.width, image.height, crop);
      const form = new FormData();
      form.append("icon", icon, icon.type === "image/webp" ? "icon.webp" : "icon.png");
      form.append("source", image.blob, "source");
      form.append("crop", JSON.stringify(crop));
      const meta = await api<IconMeta>(path(owner), { method: "PUT", body: form });
      setIconVersion(owner, meta.version);
      setEditing(null);
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    setBusy(true);
    setError(null);
    try {
      await api(path(owner), { method: "DELETE" });
      setIconVersion(owner, null);
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  const onDrop = (e: DragEvent) => {
    setOver(false);
    const file = imageFrom(e.dataTransfer.files);
    if (!file) return;
    e.preventDefault();
    void open(file);
  };
  const onPaste = (e: ClipboardEvent) => {
    const file = imageFrom(e.clipboardData.items);
    if (!file) return;
    e.preventDefault();
    void open(file);
  };

  if (readOnly) return <div className={className}>{url ? <img src={url} alt="" className="h-[4.5rem] w-[4.5rem] rounded-xl bg-accent/10 object-cover" /> : fallback}</div>;

  return (
    <div
      role="group"
      aria-labelledby={labelId}
      className={cn("flex flex-col gap-2 rounded-lg", over && "ring-2 ring-accent/50", className)}
      onDragOver={(e) => {
        if (!Array.from(e.dataTransfer.types).includes("Files")) return;
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={onDrop}
      onPaste={onPaste}
    >
      <span id={labelId} className="text-sm text-muted">
        {label}
      </span>
      {editing ? (
        <>
          <ImageCropper image={editing.image} crop={editing.crop} onChange={(crop) => setEditing((cur) => (cur ? { ...cur, crop } : cur))} />
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => input.current?.click()} disabled={busy}>
              <ImagePlus size={16} aria-hidden />
              {t("icon.other_image")}
            </Button>
            <Button onClick={() => setEditing(null)} disabled={busy}>
              {t("common.cancel")}
            </Button>
            <Button variant="primary" onClick={() => void save()} busy={busy}>
              {t("icon.save")}
            </Button>
          </div>
        </>
      ) : (
        <div className="flex flex-wrap items-center gap-3">
          {url ? <img src={url} alt="" className="h-[4.5rem] w-[4.5rem] shrink-0 rounded-xl bg-accent/10 object-cover" /> : fallback}
          <Button onClick={() => input.current?.click()} busy={busy}>
            <ImagePlus size={16} aria-hidden />
            {t(url ? "icon.replace" : "icon.upload")}
          </Button>
          {url && (
            <>
              <Button onClick={() => void reopen()} disabled={busy}>
                <Crop size={16} aria-hidden />
                {t("icon.recrop")}
              </Button>
              <Button variant="ghost" onClick={() => void remove()} disabled={busy} aria-label={t("icon.remove")} title={t("icon.remove")}>
                <Trash2 size={16} aria-hidden />
              </Button>
            </>
          )}
        </div>
      )}
      {error && (
        <p role="alert" className="text-xs text-danger">
          {error}
        </p>
      )}
      <input
        ref={input}
        type="file"
        accept={ACCEPT}
        className="sr-only"
        tabIndex={-1}
        aria-hidden
        data-testid="icon-file"
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file) void open(file);
        }}
      />
    </div>
  );
}
