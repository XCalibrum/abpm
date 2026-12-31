// SPDX-License-Identifier: LicenseRef-ABPM
import { Download, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Alert, Button, buttonClass, Card, ConfirmDialog, folderChain, folderPath, Page, ShareButton, useFolders } from "@/modules/design_system";
import { useAccess } from "@/modules/shell";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { downloadHref, formatSize, previewHref, type LibraryFile } from "./model";

/** Plik biblioteki: podgląd (obraz albo początek tekstu), dane o pochodzeniu, pobranie, udostępnienie, usunięcie (przenosi się przeciąganiem na liście). */
export function LibraryFilePage() {
  const t = useT();
  const navigate = useNavigate();
  const { fileId = "" } = useParams();
  const { allows } = useAccess();
  const canManage = allows("library.manage");
  const { folders } = useFolders("library");
  const [file, setFile] = useState<LibraryFile | null>(null);
  const [text, setText] = useState<{ text: string; truncated: boolean } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [removing, setRemoving] = useState(false);

  const load = useCallback(
    () =>
      api<LibraryFile>(`/library/files/${fileId}`).then(
        (f) => {
          setFile(f);
          setError(null);
        },
        (e: unknown) => setError(humanMessage(e)),
      ),
    [fileId],
  );
  useEffect(() => {
    void load();
  }, [load]);
  useEffect(() => {
    setText(null);
    if (!file?.text) return;
    void api<{ text: string; truncated: boolean }>(`/library/files/${file.id}/text`).then(setText, () => setText(null));
  }, [file?.id, file?.text]);

  const remove = async () => {
    try {
      await api(`/library/files/${fileId}`, { method: "DELETE" });
      navigate(file?.folder_id ? `/library?folder=${file.folder_id}` : "/library", { replace: true });
    } catch (e) {
      setRemoving(false);
      setError(humanMessage(e));
    }
  };

  if (!file) return <Page title={t("nav.library")} crumbs={[{ label: t("nav.library"), to: "/library" }]}>{error ? <Alert>{error}</Alert> : null}</Page>;

  const chain = file.mine ? folderChain(folders, file.folder_id) : [];
  const crumbs = [{ label: t("nav.library"), to: "/library" }, ...chain.map((f) => ({ label: f.name, to: `/library?folder=${f.id}` }))];
  const own = file.mine && canManage;
  const actions = (
    <>
      <a href={downloadHref(file.id)} className={buttonClass("primary")}>
        <Download size={14} aria-hidden />
        {t("library.download")}
      </a>
      {own && (
        <>
          <ShareButton kind="library_file" id={file.id} name={file.name} visibility={file.visibility} onChanged={load} />
          <Button variant="ghost" aria-label={`${t("common.delete")}: ${file.name}`} title={t("common.delete")} onClick={() => setRemoving(true)}>
            <Trash2 size={14} aria-hidden />
          </Button>
        </>
      )}
    </>
  );
  const rows: [string, React.ReactNode][] = [
    [t("library.size"), formatSize(file.size)],
    [t("library.source"), t(`library.source.${file.source}`)],
    ...(file.agent_name ? ([[t("library.col.agent"), file.agent_name]] as [string, React.ReactNode][]) : []),
    [t("library.created"), new Date(file.created_at).toLocaleString("pl-PL", { dateStyle: "short", timeStyle: "short" })],
    ...(file.mine ? ([[t("library.folder"), folderPath(folders, file.folder_id) || t("library.move_root")]] as [string, React.ReactNode][]) : []),
    ...(file.run_id && file.mine ? ([[t("library.source_run"), <Link key="run" to={`/runs/${file.run_id}`} className="text-accent hover:underline">{file.run_id.slice(0, 8)}</Link>]] as [string, React.ReactNode][]) : []),
  ];

  return (
    <Page title={file.name} crumbs={crumbs} actions={actions}>
      {error && <Alert>{error}</Alert>}
      {!file.mine && <p className="text-sm text-muted">{t("library.not_yours")}</p>}
      <Card>
        {file.image ? (
          <img src={previewHref(file.id)} alt={file.name} className="max-h-[32rem] max-w-full rounded-md border border-border bg-white object-contain" />
        ) : file.text && text ? (
          <>
            <pre className="max-h-[32rem] overflow-y-auto overflow-x-hidden whitespace-pre-wrap break-words rounded-md bg-raised p-3 text-xs">{text.text}</pre>
            {text.truncated && <p className="text-xs text-muted">{t("library.preview.truncated")}</p>}
          </>
        ) : (
          !file.text && <p className="text-sm text-muted">{t("library.preview.none")}</p>
        )}
      </Card>
      <Card>
        <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[max-content_1fr]">
          {rows.map(([label, value]) => (
            <div key={label} className="contents">
              <dt className="text-muted">{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </Card>
      <ConfirmDialog open={removing} onOpenChange={setRemoving} title={t("library.delete_title")} message={t("library.delete_confirm", { name: file.name })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </Page>
  );
}
