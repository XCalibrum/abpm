// SPDX-License-Identifier: LicenseRef-ABPM
import { Download, FileImage, FileText, Trash2, Upload } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type DragEvent } from "react";
import { Link } from "react-router-dom";
import { Alert, Button, Card, ConfirmDialog, InputField, Pagination, usePageSize, useReadOnly } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { fileContentUrl, sizeText, type KnowledgeFile, type KnowledgeFilePage, type UploadResult } from "./sourcesApi";
import { useFilterState } from "@/shared/filterState";

const KNOWLEDGE = "/config/knowledge";

/** Wybór plików z dysku: wiele naraz, akceptowane rozszerzenia jako podpowiedź (typ i tak sprawdza serwer). */
export const FILE_ACCEPT = ".pdf,.docx,.doc,.png,.jpg,.jpeg,.webp,.gif,.bmp,.txt,.md,.markdown,.csv,.json,.yaml,.yml,.xml,.html,.htm,.rst,.adoc,.log";

export function fileMeta(t: ReturnType<typeof useT>, f: KnowledgeFile): string {
  return [
    f.kind.toUpperCase(),
    sizeText(f.size),
    f.pages ? t("kfiles.pages", { count: f.pages }) : "",
    f.width && f.height ? `${f.width}×${f.height} px` : "",
    f.version > 1 ? t("kfiles.version", { number: f.version }) : "",
  ]
    .filter(Boolean)
    .join(" · ");
}

/**
 * Pliki źródła wiedzy: przeciągnij i upuść (wiele plików), lista z szukaniem i stronami, pobranie i usunięcie.
 * Podgląd, opis, wersje i podmiana są w podwidoku pliku.
 */
export function FilesCard({ knowledgeId, canEdit: allowed = true, onChanged }: { knowledgeId: string; canEdit?: boolean; onChanged: () => void }) {
  const readOnly = useReadOnly();
  const canEdit = allowed && !readOnly;
  const t = useT();
  const base = `/knowledge/${knowledgeId}/files`;
  const input = useRef<HTMLInputElement>(null);
  const [q, setQ] = useFilterState("files.query", "");
  const [page, setPage] = useState(1);
  const [size, setSize] = usePageSize("rows");
  const [data, setData] = useState<KnowledgeFilePage | null>(null);
  const [error, setError] = useState("");
  const [rejected, setRejected] = useState<UploadResult["errors"]>([]);
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const [removing, setRemoving] = useState<KnowledgeFile | null>(null);

  const load = useCallback(
    () =>
      api<KnowledgeFilePage>(`${base}?q=${encodeURIComponent(q)}&limit=${size}&offset=${(page - 1) * size}`).then(
        (next) => {
          setData(next);
          setError("");
        },
        (e: unknown) => setError(humanMessage(e)),
      ),
    [base, q, page, size],
  );
  useEffect(() => {
    void load();
  }, [load]);

  const upload = async (files: File[]) => {
    if (!files.length || busy) return;
    setBusy(true);
    setError("");
    setRejected([]);
    try {
      const form = new FormData();
      for (const file of files) form.append("files", file);
      const result = await api<UploadResult>(base, { method: "POST", body: form });
      setRejected(result.errors);
      await load();
      onChanged();
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  };
  const drop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    if (canEdit) void upload(Array.from(e.dataTransfer.files));
  };
  const remove = async (file: KnowledgeFile) => {
    setError("");
    try {
      await api(`${base}/${file.id}`, { method: "DELETE" });
      await load();
      onChanged();
    } catch (e) {
      setError(humanMessage(e));
    }
  };

  const limits = data?.limits;
  return (
    <Card title={t("kfiles.title")} collapseKey="src.files" summary={data ? String(data.total) : undefined}>
      <div className="space-y-3">
        {canEdit && (
          <div
            role="group"
            aria-label={t("kfiles.drop")}
            onDragOver={(e) => {
              e.preventDefault();
              setOver(true);
            }}
            onDragLeave={() => setOver(false)}
            onDrop={drop}
            className={cn(
              "flex flex-col items-center gap-2 rounded-lg border-2 border-dashed px-4 py-6 text-center text-sm",
              over ? "border-accent bg-accent/10" : "border-border bg-raised",
            )}
          >
            <Upload size={20} aria-hidden className="text-muted" />
            <p>{t("kfiles.drop")}</p>
            <input ref={input} type="file" multiple accept={FILE_ACCEPT} className="sr-only" aria-label={t("kfiles.choose")} onChange={(e) => void upload(Array.from(e.target.files ?? []))} />
            <Button busy={busy} onClick={() => input.current?.click()}>
              {t("kfiles.choose")}
            </Button>
            {limits && (
              <p className="text-xs text-muted">
                {t("kfiles.limits", { mb: limits.max_file_mb, types: limits.file_types.map((g) => t(`kfiles.group.${g}`)).join(", ") })}
              </p>
            )}
          </div>
        )}
        {error && <Alert>{error}</Alert>}
        {rejected.length > 0 && (
          <Alert>
            <ul className="space-y-1">
              {rejected.map((r, i) => (
                <li key={`${r.name}-${i}`} className="break-words">
                  {r.message}
                </li>
              ))}
            </ul>
          </Alert>
        )}
        {(data?.total ?? 0) > 0 || q ? (
          <InputField
            label={t("kfiles.search")}
            value={q}
            onChange={(value) => {
              setQ(value);
              setPage(1);
            }}
          />
        ) : null}
        {data && data.items.length === 0 && <p className="text-sm text-muted">{t(q ? "kfiles.none_found" : "kfiles.empty")}</p>}
        {data && data.items.length > 0 && (
          <ul aria-label={t("kfiles.title")} className="divide-y divide-border">
            {data.items.map((f) => {
              const Icon = f.group === "image" ? FileImage : FileText;
              return (
                <li key={f.id} aria-label={f.name} className="flex items-start gap-2 py-2">
                  <Icon size={16} aria-hidden className="mt-0.5 shrink-0 text-accent" />
                  <div className="min-w-0 flex-1">
                    <Link to={`${KNOWLEDGE}/${knowledgeId}/files/${f.id}`} className="link break-all text-sm font-medium">
                      {f.name}
                    </Link>
                    <p className="break-words text-xs text-muted">{fileMeta(t, f)}</p>
                    {f.description && <p className="break-words text-xs">{f.description}</p>}
                    {f.warning && <p className="break-words text-xs text-danger">{f.warning}</p>}
                  </div>
                  <a href={fileContentUrl(knowledgeId, f.id, { download: true })} aria-label={t("kfiles.download_one", { name: f.name })} className="rounded-md p-2 text-muted hover:text-text">
                    <Download size={14} aria-hidden />
                  </a>
                  {canEdit && (
                    <Button variant="ghost" aria-label={t("kfiles.remove_one", { name: f.name })} onClick={() => setRemoving(f)}>
                      <Trash2 size={14} aria-hidden />
                    </Button>
                  )}
                </li>
              );
            })}
          </ul>
        )}
        {data && <Pagination kind="rows" page={page} size={size} total={data.total} onPage={setPage} onSize={(s) => (setSize(s), setPage(1))} />}
      </div>
      <ConfirmDialog
        open={!!removing}
        onOpenChange={(open) => !open && setRemoving(null)}
        title={t("kfiles.remove_title")}
        message={t("kfiles.remove_confirm", { name: removing?.name ?? "" })}
        confirmLabel={t("common.delete")}
        onConfirm={() => {
          const file = removing;
          setRemoving(null);
          if (file) void remove(file);
        }}
      />
    </Card>
  );
}
