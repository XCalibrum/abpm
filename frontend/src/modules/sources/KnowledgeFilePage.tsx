// SPDX-License-Identifier: LicenseRef-ABPM
import { Download, RotateCcw, Trash2, Upload } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Alert, Button, Card, ConfirmDialog, Page, TextField, useReadOnly } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { FILE_ACCEPT, fileMeta } from "./FilesCard";
import { fileContentUrl, sizeText, when, type KnowledgeFileDetail } from "./sourcesApi";

const KNOWLEDGE = "/config/knowledge";

/** Podwidok pliku wiedzy: podgląd (PDF i obraz w przeglądarce, reszta jako wyciągnięty tekst), opis, wersje i podmiana. */
export function KnowledgeFilePage() {
  const t = useT();
  const navigate = useNavigate();
  const { itemId = "", fileId = "" } = useParams();
  const base = `/knowledge/${itemId}/files/${fileId}`;
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<KnowledgeFileDetail | null>(null);
  const [allowed, setCanEdit] = useState(false);
  const readOnly = useReadOnly();
  const canEdit = allowed && !readOnly;
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [removing, setRemoving] = useState(false);

  const load = useCallback(() => api<KnowledgeFileDetail>(base).then(setFile, (e: unknown) => setError(humanMessage(e))), [base]);
  useEffect(() => {
    void load();
    api<{ can_edit?: boolean }>(`/knowledge/${itemId}`).then(
      (k) => setCanEdit(k.can_edit !== false),
      () => setCanEdit(false),
    );
  }, [load, itemId]);

  const run = async (key: string, work: () => Promise<unknown>) => {
    setBusy(key);
    setError("");
    try {
      await work();
      await load();
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy("");
    }
  };
  const replace = (picked: File | undefined) => {
    if (!picked) return;
    const form = new FormData();
    form.append("file", picked);
    void run("replace", () => api(`${base}/content`, { method: "PUT", body: form })).finally(() => {
      if (input.current) input.current.value = "";
    });
  };
  const remove = async () => {
    setRemoving(false);
    setBusy("delete");
    try {
      await api(base, { method: "DELETE" });
      navigate(`${KNOWLEDGE}/${itemId}`, { replace: true });
    } catch (e) {
      setError(humanMessage(e));
      setBusy("");
    }
  };

  const version = file?.versions.find((v) => v.current);
  const url = file ? fileContentUrl(itemId, file.id, { version: version?.id }) : "";
  return (
    <Page
      title={file?.name ?? "…"}
      crumbs={[
        { label: t("nav.knowledge"), to: KNOWLEDGE },
        { label: file?.knowledge_title ?? "…", to: `${KNOWLEDGE}/${itemId}` },
      ]}
      actions={
        file && (
          <>
            {canEdit && (
              <Button variant="ghost" aria-label={t("kfiles.remove_one", { name: file.name })} disabled={!!busy} onClick={() => setRemoving(true)}>
                <Trash2 size={16} aria-hidden />
              </Button>
            )}
            <a href={fileContentUrl(itemId, file.id, { download: true })} className="link inline-flex items-center gap-1 text-sm">
              <Download size={14} aria-hidden />
              {t("kfiles.download")}
            </a>
            {canEdit && (
              <>
                <input ref={input} type="file" accept={FILE_ACCEPT} className="sr-only" aria-label={t("kfiles.replace")} onChange={(e) => replace(e.target.files?.[0])} />
                <Button variant="primary" busy={busy === "replace"} disabled={!!busy} onClick={() => input.current?.click()}>
                  <Upload size={14} aria-hidden />
                  {t("kfiles.replace")}
                </Button>
              </>
            )}
          </>
        )
      }
    >
      {error && <Alert>{error}</Alert>}
      {file && (
        <>
          <p className="break-words text-xs text-muted">{fileMeta(t, file)}</p>
          {file.warning && <p className="break-words text-sm text-danger">{file.warning}</p>}
          {canEdit ? (
            <TextField
              label={t("kfiles.description")}
              info={t("kfiles.description.info")}
              rows={3}
              value={file.description}
              onCommit={(description) => void run("describe", () => api(base, { method: "PATCH", body: { description } }))}
            />
          ) : (
            file.description && <p className="whitespace-pre-wrap break-words text-sm">{file.description}</p>
          )}
          <Card title={t("kfiles.preview")} collapseKey="kfiles.preview">
            {file.group === "image" && file.inline ? (
              <img src={url} alt={file.description || file.name} className="max-h-[70vh] max-w-full rounded-md border border-border object-contain" />
            ) : file.content_type === "application/pdf" ? (
              <iframe title={t("kfiles.preview_of", { name: file.name })} src={url} className="h-[75vh] w-full rounded-md border border-border bg-white" />
            ) : file.text ? (
              <pre className="max-h-[70vh] overflow-y-auto overflow-x-hidden whitespace-pre-wrap break-words rounded-md bg-raised p-3 text-sm">{file.text}</pre>
            ) : (
              <p className="text-sm text-muted">{t("kfiles.no_preview")}</p>
            )}
            {file.text_truncated && <p className="mt-2 text-xs text-muted">{t("kfiles.truncated")}</p>}
          </Card>
          {file.content_type === "application/pdf" && file.text && (
            <Card title={t("kfiles.text")} collapseKey="kfiles.text" initialCollapsed>
              <pre className="max-h-[60vh] overflow-y-auto overflow-x-hidden whitespace-pre-wrap break-words text-sm">{file.text}</pre>
            </Card>
          )}
          <Card title={t("kfiles.versions")} collapseKey="kfiles.versions" summary={String(file.versions.length)}>
            <ul aria-label={t("kfiles.versions")} className="divide-y divide-border">
              {file.versions.map((v) => (
                <li key={v.id} aria-label={t("kfiles.version", { number: v.number })} className="flex flex-wrap items-center gap-2 py-2 text-sm">
                  <span className="font-medium">{t("kfiles.version", { number: v.number })}</span>
                  <span className="min-w-0 flex-1 break-all text-xs text-muted">{[v.name, sizeText(v.size), when(v.created_at), v.current ? t("kfiles.current") : ""].filter(Boolean).join(" · ")}</span>
                  <a href={fileContentUrl(itemId, file.id, { version: v.id, download: true })} aria-label={t("kfiles.download_version", { number: v.number })} className="rounded-md p-2 text-muted hover:text-text">
                    <Download size={14} aria-hidden />
                  </a>
                  {canEdit && !v.current && (
                    <Button variant="ghost" busy={busy === v.id} disabled={!!busy} onClick={() => void run(v.id, () => api(`${base}/versions/${v.id}/restore`, { method: "POST" }))}>
                      <RotateCcw size={14} aria-hidden />
                      {t("kfiles.restore")}
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          </Card>
        </>
      )}
      <ConfirmDialog
        open={removing}
        onOpenChange={setRemoving}
        title={t("kfiles.remove_title")}
        message={t("kfiles.remove_confirm", { name: file?.name ?? "" })}
        confirmLabel={t("common.delete")}
        onConfirm={() => void remove()}
      />
    </Page>
  );
}
