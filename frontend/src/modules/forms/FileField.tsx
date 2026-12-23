// SPDX-License-Identifier: LicenseRef-ABPM
import { FileText, Trash2, Upload } from "lucide-react";
import { useId, useRef, useState } from "react";
import { Button } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

/** Wartość pola „Plik”: opis pliku z magazynu (bajty pod `/api/files/{id}`). */
export interface FileRef {
  id: string;
  name: string;
  content_type: string;
  size: number;
}

/** typy pokazywane jako obraz (zgodnie z backendem: SVG tylko do pobrania) */
const PREVIEW = ["image/png", "image/jpeg", "image/gif", "image/webp", "image/bmp", "image/avif"];

export const fileUrl = (f: FileRef, download = false) => `/api/files/${f.id}${download ? "?download=true" : ""}`;
export const isPreviewable = (f: FileRef) => PREVIEW.includes(f.content_type);

function sizeText(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** Plik w tabeli rekordów i w podglądzie: miniatura obrazu albo nazwa z ikoną (otwiera plik w nowej karcie). */
export function FileValue({ file, large = false }: { file: FileRef; large?: boolean }) {
  const t = useT();
  const preview = isPreviewable(file);
  return (
    <a
      href={fileUrl(file, !preview && file.content_type !== "application/pdf")}
      target="_blank"
      rel="noreferrer"
      aria-label={t("obj.file.open", { name: file.name })}
      title={`${file.name} (${sizeText(file.size)})`}
      className="inline-flex max-w-full items-center gap-2 link"
    >
      {preview ? (
        <img
          src={fileUrl(file)}
          alt={file.name}
          loading="lazy"
          className={large ? "max-h-64 max-w-full rounded-md border border-border object-contain" : "h-10 w-10 rounded border border-border object-cover"}
        />
      ) : (
        <>
          <FileText size={14} aria-hidden className="shrink-0" />
          <span className="truncate">{file.name}</span>
        </>
      )}
    </a>
  );
}

/** Pole „Plik” w formularzu rekordu: podgląd, wybór pliku (od razu wysyłany do magazynu) i usunięcie. */
export function FileFieldInput({ label, required, value, error, onChange }: { label: string; required: boolean; value: FileRef | null; error?: string; onChange: (v: FileRef | null) => void }) {
  const t = useT();
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const upload = async (file: File | undefined) => {
    if (!file) return;
    setBusy(true);
    setProblem(null);
    try {
      const form = new FormData();
      form.append("file", file);
      onChange(await api<FileRef>("/files", { method: "POST", body: form }));
    } catch (e) {
      setProblem(humanMessage(e));
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  };
  const message = problem ?? error;
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium">
        {label}
        {required && <span className="text-danger"> *</span>}
      </label>
      {value && (
        <div className="flex flex-wrap items-end gap-3">
          <FileValue file={value} large />
          {!isPreviewable(value) && <span className="text-xs text-muted">{sizeText(value.size)}</span>}
        </div>
      )}
      <div className="flex flex-wrap gap-2">
        <input id={id} ref={input} type="file" className="sr-only" onChange={(e) => void upload(e.target.files?.[0])} />
        <Button onClick={() => input.current?.click()} disabled={busy}>
          <Upload size={14} aria-hidden />
          {busy ? t("obj.file.uploading") : value ? t("obj.file.replace") : t("obj.file.choose")}
        </Button>
        {value && (
          <Button variant="ghost" onClick={() => onChange(null)} disabled={busy} aria-label={t("obj.file.remove")}>
            <Trash2 size={14} aria-hidden />
          </Button>
        )}
      </div>
      {message && <p className="text-sm text-danger">{message}</p>}
    </div>
  );
}
