// SPDX-License-Identifier: LicenseRef-ABPM
import { Download, Link2, MessageSquare, Pencil, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Alert, Button, Card, ConfirmDialog, Page, RichTextView, Editing } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { BASE, KINDS, KIND_META, downloadUrl, type PackageSummary } from "./sharingApi";

/** Zapisana paczka: zawartość pogrupowana po rodzajach, pobranie pliku w każdej chwili i usunięcie. */
export function PackagePage() {
  const t = useT();
  const nav = useNavigate();
  const { packageId = "" } = useParams();
  const [pkg, setPkg] = useState<PackageSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<PackageSummary>(`/transfer/packages/${packageId}`).then(setPkg, (e: unknown) => setError(humanMessage(e)));
  }, [packageId]);

  const remove = async () => {
    setBusy(true);
    try {
      await api(`/transfer/packages/${packageId}`, { method: "DELETE" });
      nav(BASE);
    } catch (e) {
      setConfirm(false);
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Page
      title={pkg?.name ?? t("nav.sharing")}
      crumbs={[{ label: t("nav.sharing"), to: BASE }]}
      actions={
        pkg && (
          <>
            <Editing><Button variant="ghost" onClick={() => nav(`${BASE}/${pkg.id}/edit`)}>
              <Pencil size={14} aria-hidden />
              {t("sharing.edit")}
            </Button></Editing>
            <Editing><Button variant="ghost" onClick={() => setConfirm(true)}>
              <Trash2 size={14} aria-hidden />
              {t("common.delete")}
            </Button></Editing>
            <a href={downloadUrl(pkg.id)} download className="inline-flex items-center justify-center gap-2 rounded-md bg-accent px-3 py-1.5 text-sm font-medium text-bg shadow-glow hover:bg-accent/90">
              <Download size={14} aria-hidden />
              {t("sharing.download")}
            </a>
          </>
        )
      }
    >
      {error && <Alert>{error}</Alert>}
      {pkg && (
        <>
          <Card title={t("sharing.builder.about")} collapseKey="sharing.about">
            {pkg.description && <div className="mb-2"><RichTextView value={pkg.description} /></div>}
            <p className="text-sm text-muted">{`${t("sharing.items_count", { count: pkg.items.length })} · ${new Date(pkg.created_at).toLocaleString()}`}</p>
          </Card>
          {KINDS.filter((k) => pkg.items.some((i) => i.kind === k)).map((k) => {
            const Icon = KIND_META[k].icon;
            return (
              <Card key={k} title={t(`sharing.kind.${k}`)} icon={Icon} collapseKey={`sharing.kind.${k}`}>
                <ul className="divide-y divide-border">
                  {pkg.items
                    .filter((i) => i.kind === k)
                    .map((i, n) => (
                      <li key={n} className="flex items-center gap-3 py-2 text-sm">
                        <span className="min-w-0 flex-1 truncate">{i.name}</span>
                        {!!i.comments && (
                          <span className="flex shrink-0 items-center gap-1 rounded-full bg-raised px-2 py-0.5 text-xs text-muted" title={t("sharing.with_comments")}>
                            <MessageSquare size={11} aria-hidden />
                            {i.comments}
                          </span>
                        )}
                        {i.dependency && (
                          <span className="flex shrink-0 items-center gap-1 rounded-full bg-raised px-2 py-0.5 text-xs text-muted">
                            <Link2 size={11} aria-hidden />
                            {t("sharing.dependency")}
                          </span>
                        )}
                      </li>
                    ))}
                </ul>
              </Card>
            );
          })}
        </>
      )}
      <ConfirmDialog open={confirm} onOpenChange={setConfirm} title={t("sharing.delete.title")} message={t("sharing.delete.message", { name: pkg?.name ?? "" })} confirmLabel={t("common.delete")} onConfirm={() => void remove()} busy={busy} />
    </Page>
  );
}
