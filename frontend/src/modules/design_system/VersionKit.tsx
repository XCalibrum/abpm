// SPDX-License-Identifier: LicenseRef-ABPM
import { History, Rocket, Undo2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, ApiError, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { Button, LinkButton } from "./Button";
import { Card } from "./Card";
import { ConfirmDialog } from "./ConfirmDialog";
import { EmptyState } from "./EmptyState";
import { FormPage } from "./FormPage";
import { Alert, Page } from "./Page";
import { TextArea } from "./TextArea";
import { useReadOnly } from "./readOnly";

/** Stan szkicu elementu z wersjami (obiekt, strona): dane z API `published_version` i `has_unpublished_changes`. */
export interface VersionState {
  published_version: number | null;
  has_unpublished_changes: boolean;
}

/** Jedno zdanie o stanie szkicu nad formularzem edytora. */
export function VersionStatus({ state }: { state: VersionState }) {
  const t = useT();
  const text =
    state.published_version === null
      ? t("version.state.unpublished")
      : state.has_unpublished_changes
        ? t("version.state.draft", { version: state.published_version })
        : t("version.state.clean", { version: state.published_version });
  return (
    <p className="text-sm text-muted" data-testid="version-state">
      {text}
    </p>
  );
}

/** Akcje wersji w nagłówku edytora: historia, odrzucenie szkicu (z potwierdzeniem) i „Opublikuj” (podwidok). */
export function VersionActions({ apiBase, uiBase, state, onChanged }: { apiBase: string; uiBase: string; state: VersionState; onChanged: (next: unknown) => void }) {
  const t = useT();
  const [discarding, setDiscarding] = useState(false);
  const readOnly = useReadOnly();
  const [error, setError] = useState<string | null>(null);
  const published = state.published_version !== null;
  const discard = async () => {
    try {
      onChanged(await api(`${apiBase}/discard-draft`, { method: "POST" }));
      setDiscarding(false);
    } catch (e) {
      setError(humanMessage(e));
      setDiscarding(false);
    }
  };
  return (
    <>
      <LinkButton to={`${uiBase}/history`} variant="ghost" aria-label={t("version.history")} title={t("version.history")}>
        <History size={14} aria-hidden />
      </LinkButton>
      {!readOnly && published && state.has_unpublished_changes && (
        <Button variant="ghost" aria-label={t("version.discard")} title={t("version.discard")} onClick={() => setDiscarding(true)}>
          <Undo2 size={14} aria-hidden />
        </Button>
      )}
      {!readOnly && (!published || state.has_unpublished_changes) && (
        <LinkButton to={`${uiBase}/publish`}>
          <Rocket size={14} aria-hidden />
          {t("version.publish")}
        </LinkButton>
      )}
      {error && <span role="alert" className="text-xs text-danger">{error}</span>}
      <ConfirmDialog open={discarding} onOpenChange={setDiscarding} title={t("version.discard_title")} message={t("version.discard_confirm")} confirmLabel={t("version.discard")} onConfirm={discard} />
    </>
  );
}

/** „Opublikuj” jako podwidok: notatka do wersji. `apiBase` = `/objects/:id`, `uiBase` = adres edytora, `label` = nazwa elementu w breadcrumbie. */
export function PublishPage({ listLabel, listTo, apiBase, uiBase }: { listLabel: string; listTo: string; apiBase: string; uiBase: string }) {
  const t = useT();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  const [state, setState] = useState<(VersionState & { name: string }) | null>(null);
  useEffect(() => {
    api<VersionState & { name: string }>(apiBase).then((s) => {
      setState(s);
      setName(s.name);
    }, (e: unknown) => setErrors([humanMessage(e)]));
  }, [apiBase]);
  if (!state) return errors.length ? <Alert>{errors.join(" ")}</Alert> : null;
  const submit = async () => {
    setBusy(true);
    try {
      await api(`${apiBase}/publish`, { method: "POST", body: { note } });
      navigate(uiBase, { replace: true });
    } catch (e) {
      setErrors(e instanceof ApiError && e.issues.length ? [e.message, ...e.issues.map((i) => i.message)] : [humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };
  return (
    <FormPage
      title={t("version.publish")}
      crumbs={[
        { label: listLabel, to: listTo },
        { label: name, to: uiBase },
      ]}
      cancelTo={uiBase}
      onSubmit={submit}
      submitLabel={t("version.publish")}
      busy={busy}
      errors={errors}
    >
      {!state.has_unpublished_changes && <p className="text-sm text-muted">{t("version.nothing")}</p>}
      <TextArea label={t("version.note")} value={note} onChange={setNote} rows={3} />
    </FormPage>
  );
}

interface VersionRow {
  version: number;
  note: string;
  created_at: string;
}

/** Historia wersji elementu: pionowa lista (numer, notatka, data) i „Przywróć do szkicu”. */
export function HistoryPage({ listLabel, listTo, apiBase, uiBase }: { listLabel: string; listTo: string; apiBase: string; uiBase: string }) {
  const t = useT();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [published, setPublished] = useState<number | null>(null);
  const [rows, setRows] = useState<VersionRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(async () => {
    try {
      const [item, v] = await Promise.all([api<{ name: string }>(apiBase), api<{ items: VersionRow[]; published_version: number | null }>(`${apiBase}/versions`)]);
      setName(item.name);
      setPublished(v.published_version);
      setRows(v.items);
    } catch (e) {
      setError(humanMessage(e));
    }
  }, [apiBase]);
  useEffect(() => {
    void load();
  }, [load]);
  const restore = async (version: number) => {
    try {
      await api(`${apiBase}/versions/${version}/restore`, { method: "POST" });
      navigate(uiBase);
    } catch (e) {
      setError(humanMessage(e));
    }
  };
  return (
    <Page
      title={t("version.history")}
      crumbs={[
        { label: listLabel, to: listTo },
        { label: name, to: uiBase },
      ]}
    >
      {error && <Alert>{error}</Alert>}
      {rows && rows.length === 0 && <EmptyState icon={History} text={t("version.empty")} />}
      {rows && rows.length > 0 && (
        <Card flush>
          <ul aria-label={t("version.history")} className="divide-y divide-border">
            {rows.map((v) => (
              <li key={v.version} className="space-y-1 px-4 py-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium">v{v.version}</span>
                  {v.version === published && <span className="rounded bg-success/15 px-1.5 py-0.5 text-xs text-success">{t("version.live")}</span>}
                  <span className="text-xs text-muted">{new Date(v.created_at).toLocaleString("pl-PL", { dateStyle: "short", timeStyle: "short" })}</span>
                  <Button variant="ghost" className="ml-auto" aria-label={`${t("version.restore")}: v${v.version}`} onClick={() => void restore(v.version)}>
                    {t("version.restore")}
                  </Button>
                </div>
                {v.note && <p className="break-words text-sm">{v.note}</p>}
              </li>
            ))}
          </ul>
        </Card>
      )}
    </Page>
  );
}

/** Wersje obiektu i strony jako trasy: parametr adresu → adresy API i edytora. */
export function ResourceVersionPage({ kind, param, apiPrefix, uiPrefix, listLabelKey, listTo }: { kind: "publish" | "history"; param: string; apiPrefix: string; uiPrefix: string; listLabelKey: string; listTo: string }) {
  const t = useT();
  const id = useParams()[param] ?? "";
  const props = { listLabel: t(listLabelKey), listTo, apiBase: `${apiPrefix}/${id}`, uiBase: `${uiPrefix}/${id}` };
  return kind === "publish" ? <PublishPage {...props} /> : <HistoryPage {...props} />;
}
