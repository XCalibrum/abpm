// SPDX-License-Identifier: LicenseRef-ABPM
import { KIND_FIELDS } from "./credentialKinds";
import { textField, useAssistantForm } from "@/shared/assistantForm";
import { KeyRound, ShieldAlert, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Alert, Button, Card, ConfirmDialog, ExportLink, FolderView, FormPage, IconField, InputField, RelatedList, Tile, TileActions, TileIcon, Editing, useReadOnly } from "@/modules/design_system";
import { api, ApiError, humanMessage, type ApiIssue, type Page } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { namesPreview } from "@/shared/namesPreview";
import { CredentialForm, emptyDraft, toPayload, type CredentialDraft } from "./CredentialForm";
import { BROWSER_EDIT, KIND_ORDER, type Credential } from "./credentialKinds";
import { leaveTo } from "./leaveTo";

const BASE = "/config/credentials";

export function CredentialsPage() {
  const t = useT();
  return (
    <FolderView<Credential>
      base={BASE}
      scope="credentials"
      transfer="credential"
      title={t("nav.credentials")}
      emptyIcon={KeyRound}
      emptyText={t("empty.credentials")}
      searchLabel={t("cred.search")}
      kinds={{ of: (c) => c.kind, options: KIND_ORDER.map((k) => ({ value: k, label: t(`cred.kind.${k}`) })) }}
      toggles={[{ id: "needs_auth", label: t("cred.filter.needs_auth"), match: (c) => !c.has_secret || c.connected === false }]}
      newItem={{ to: `${BASE}/new`, label: t("cred.add") }}
      fetchItems={(scope) => api<Page<Credential>>(`/credentials?limit=100${scope === "all" ? "" : `&scope=${scope}`}`).then((r) => r.items)}
      idOf={(c) => c.id}
      nameOf={(c) => c.name}
      folderOf={(c) => c.folder_id}
      metaPath={(c) => `/credentials/${c.id}`}
      renderTile={(c, { dnd, reload, fail }) => (
        <Tile
          to={`${BASE}/${c.id}`}
          mark={<TileIcon icon={KeyRound} of={{ kind: "credential", id: c.id }} />}
          title={c.name}
          subtitle={t(`cred.kind.${c.kind}`)}
          dnd={dnd}
          audit={c}
          action={<TileActions sharing={{ visibility: c.visibility, path: `/credentials/${c.id}`, onChanged: reload }} editTo={`${BASE}/${c.id}`} name={c.name} deletePath={`/credentials/${c.id}`} deleteTitle={t("cred.delete_title")} deleteMessage={t("cred.delete_confirm", { name: c.name })} onDeleted={reload} onError={fail} />}
          metaStacked
          meta={[
            ...(c.has_secret && c.connected !== false
              ? []
              : [
                  <span key="auth" title={t("cred.needs_auth_hint")} className="inline-flex w-fit items-center gap-1.5 rounded-full border border-warning/60 px-2.5 py-0.5 text-xs font-medium text-warning">
                    <ShieldAlert size={12} aria-hidden />
                    {t("cred.needs_auth")}
                  </span>,
                ]),
            ...(c.used_by?.length
              ? [
                  <span key="count">{t("cred.used_count", { count: c.used_by.length })}</span>,
                  <span key="names" className="text-xs" title={c.used_by.slice(0, 20).join("\n")}>
                    {namesPreview(t, c.used_by, 3)}
                  </span>,
                ]
              : [<span key="usage">{t("cred.unused")}</span>]),
          ]}
        />
      )}
    />
  );
}

/** Dodanie (`/new`) albo zmiana poświadczenia — podwidok z breadcrumbem. */
export function CredentialFormPage() {
  const readOnly = useReadOnly();
  const t = useT();
  const { credentialId } = useParams();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const editing = credentialId !== undefined && credentialId !== "new";
  const [original, setOriginal] = useState<Credential | null>(null);
  const [draft, setDraft] = useState<CredentialDraft>(emptyDraft());
  const [issues, setIssues] = useState<ApiIssue[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [manual, setManual] = useState(false);
  const oauth = params.get("oauth");
  const browser = draft.kind === "oauth2_browser";
  const needsLogin = editing && browser && original !== null && !original.has_secret;
  /** Dane klienta wpisane w formularzu: zastępują zapisanego, puste zostawiają go bez zmian. */
  const clientValues = () => ({ client_id: (draft.values.client_id ?? "").trim(), client_secret: (draft.values.client_secret ?? "").trim() });
  const newClient = browser && editing && Boolean(clientValues().client_id || clientValues().client_secret);
  const login = async (path: string, body: Record<string, unknown>) => {
    const started = await api<{ authorize_url: string }>(path, { method: "POST", body: { origin: window.location.origin, ...body } });
    leaveTo(started.authorize_url);
  };

  useEffect(() => {
    if (!editing) return;
    api<Credential>(`/credentials/${credentialId}`).then(
      (c) => {
        setOriginal(c);
        setDraft({ name: c.name, kind: c.kind, values: { ...c.meta } });
      },
      (e: unknown) => setErrors([humanMessage(e)]),
    );
  }, [editing, credentialId]);

  const folder = params.get("folder") ?? original?.folder_id ?? null;
  const back = folder ? `${BASE}?folder=${folder}` : BASE;
  /** Adresy i zakresy zapisanego logowania: zapis tylko przy zmianie, sekret zostaje. */
  const saveBrowserMeta = async (cred: Credential) => {
    const edited = Object.fromEntries(BROWSER_EDIT.map((f) => [f.key, (draft.values[f.key] ?? "").trim()]).filter(([, v]) => v));
    const next: Record<string, string> = { ...cred.meta, ...edited };
    for (const f of BROWSER_EDIT) if (!edited[f.key]) delete next[f.key];
    if (BROWSER_EDIT.some((f) => (next[f.key] ?? "") !== (cred.meta[f.key] ?? ""))) await api(`/credentials/${cred.id}/secret`, { method: "PUT", body: { secret: {}, meta: next } });
  };
  const submit = async () => {
    setBusy(true);
    try {
      const { secret, meta } = toPayload(draft);
      if (!editing && browser) {
        const values = Object.fromEntries(Object.entries(draft.values).filter(([, v]) => v.trim()));
        await login("/credentials/oauth/start", { ...values, name: draft.name, folder_id: folder });
        return;
      }
      if (!editing) {
        const created = await api<Credential>("/credentials", { method: "POST", body: { name: draft.name, kind: draft.kind, secret, meta } });
        if (folder) await api(`/credentials/${created.id}/meta`, { method: "PATCH", body: { folder_id: folder } });
      } else if (original) {
        setErrors([]);
        setIssues([]);
        if (draft.name.trim() !== original.name) await api(`/credentials/${original.id}`, { method: "PATCH", body: { name: draft.name } });
        const metaKeys = new Set([...Object.keys(meta), ...Object.keys(original.meta)]);
        const metaChanged = [...metaKeys].some((k) => (meta[k] ?? "") !== (original.meta[k] ?? ""));
        if (browser) {
          await saveBrowserMeta(original);
          if (needsLogin || newClient) {
            await login(`/credentials/${original.id}/oauth/start`, clientValues());
            return;
          }
        } else if (draft.kind !== original.kind || Object.keys(secret).length > 0 || metaChanged) {
          await api(`/credentials/${original.id}/secret`, { method: "PUT", body: { secret, meta, kind: draft.kind } });
        }
        // zostajemy na ekranie: wpisany sekret znika z pól
        const fresh = await api<Credential>(`/credentials/${original.id}`);
        setOriginal(fresh);
        setDraft({ name: fresh.name, kind: fresh.kind, values: { ...fresh.meta } });
        return;
      }
      navigate(back, { replace: true });
    } catch (e) {
      if (e instanceof ApiError && ["credential.oauth_discovery", "credential.oauth_client_required"].includes(e.code)) setManual(true);
      setIssues(e instanceof ApiError ? e.issues : []);
      setErrors(e instanceof ApiError && e.issues.length ? [] : [humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };

  /** Nazwa zapisuje się sama. Sekret i to, co musi do niego pasować, idą razem po „Zmień”. */
  const saveName = async () => {
    if (!original) return false;
    try {
      await api(`/credentials/${original.id}`, { method: "PATCH", body: { name: draft.name } });
      setOriginal({ ...original, name: draft.name.trim() });
      setIssues([]);
      setErrors([]);
      return true;
    } catch (e) {
      setIssues(e instanceof ApiError ? e.issues : []);
      setErrors(e instanceof ApiError && e.issues.length ? [] : [humanMessage(e)]);
      return false;
    }
  };
  const configChanged = () => {
    if (!original) return false;
    if (draft.kind !== original.kind || needsLogin || newClient) return true;
    if (browser) return BROWSER_EDIT.some((f) => (draft.values[f.key] ?? "").trim() !== (original.meta[f.key] ?? ""));
    const { secret, meta } = toPayload(draft);
    return Object.keys(secret).length > 0 || [...new Set([...Object.keys(meta), ...Object.keys(original.meta)])].some((k) => (meta[k] ?? "") !== (original.meta[k] ?? ""));
  };

  const remove = async () => {
    if (!original) return;
    try {
      await api(`/credentials/${original.id}`, { method: "DELETE" });
      navigate(back, { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
      setDeleting(false);
    }
  };

  const disconnect = async () => {
    if (!original) return;
    try {
      setOriginal(await api<Credential>(`/credentials/${original.id}/oauth/disconnect`, { method: "POST" }));
      setErrors([]);
    } catch (e) {
      setErrors([humanMessage(e)]);
    }
  };

  const reconnect = async () => {
    if (!original) return;
    try {
      await saveBrowserMeta(original);
      await login(`/credentials/${original.id}/oauth/start`, clientValues());
    } catch (e) {
      setErrors([humanMessage(e)]);
    }
  };

  const title = editing ? (original?.name ?? "…") : t("cred.add");
  // formularz poświadczeń: same nazwy pól, agent ich nie czyta i nie wypełnia
  useAssistantForm({ fields: [textField("name", t("cred.name"), "", () => undefined, { secret: true }), ...(KIND_FIELDS[draft.kind] ?? []).map((f) => textField(f.key, t(f.labelKey), "", () => undefined, { secret: true }))] });
  return (
    <FormPage
      title={title}
      comments={editing && original ? { kind: "credential", id: original.id } : undefined}
      audit={original ?? undefined}
      crumbs={[{ label: t("nav.credentials"), to: BASE }]}
      cancelTo={back}
      sections
      onSubmit={editing ? saveName : submit}
      autoSave={editing ? (original && original.id === credentialId ? draft.name.trim() : null) : undefined}
      busy={busy}
      errors={errors}
      submitLabel={editing ? undefined : browser ? t("cred.oauth.connect") : t("agent.create")}
      below={
        editing && original && (
          <RelatedList
            label={t("library.used_by_names")}
            empty={t("cred.unused")}
            items={(original.used_by ?? []).map((u, i) => {
              const m = /^(.*?)\s*„(.*)”$/.exec(u);
              return { id: `${i}`, kind: m?.[1] || undefined, name: m?.[2] ?? u, to: original.used_to?.[i] ?? undefined };
            })}
          />
        )
      }
      extraActions={
        original && (
          <>
            <ExportLink kind="credential" id={original.id} name={original.name} />
            <Editing><Button variant="ghost" aria-label={t("cred.delete", { name: original.name })} onClick={() => setDeleting(true)}>
              <Trash2 size={14} aria-hidden />
            </Button></Editing>
          </>
        )
      }
    >
      {oauth === "connected" && <p role="status" className="text-sm">{t("cred.oauth.connected")}</p>}
      {original?.kind === "oauth2_browser" && original.connected === false && !oauth && <Alert>{t("cred.oauth.disconnected")}</Alert>}
      {oauth && oauth !== "connected" && <Alert>{t(`cred.oauth.${oauth}`)}</Alert>}
      {(!editing || original) && (
        <>
          <Card title={t("cred.section.basics")} collapseKey="credential.sections.basics">
            <div className="space-y-3">
              <InputField label={t("cred.name")} value={draft.name} onChange={(name) => setDraft({ ...draft, name })} required error={issues.find((i) => i.path === "name")?.message ?? null} />
              {editing && original && <IconField owner={{ kind: "credential", id: original.id }} fallback={<TileIcon icon={KeyRound} />} />}
            </div>
          </Card>
          <Card title={t("cred.section.config")} collapseKey="credential.sections.config">
            <div className="space-y-3">
              <CredentialForm showName={false} draft={draft} onChange={setDraft} issues={issues} editing={editing} originalKind={original?.kind} browserLogin manual={manual} onManualChange={setManual} needsLogin={needsLogin} />
              {!readOnly && editing && configChanged() && (
                <div>
                  <Button variant="primary" busy={busy} onClick={() => void submit()}>
                    {browser && needsLogin ? t("cred.oauth.connect") : newClient ? t("cred.oauth.save_reconnect") : t("cred.change")}
                  </Button>
                </div>
              )}
              {!readOnly && original?.kind === "oauth2_browser" && original.has_secret && !newClient && (
                <div className="flex flex-wrap gap-2">
                  <Button onClick={() => void reconnect()}>{t("cred.oauth.reconnect")}</Button>
                  {original.connected !== false && (
                    <Button variant="ghost" title={t("cred.oauth.disconnect_hint")} onClick={() => void disconnect()}>
                      {t("cred.oauth.disconnect")}
                    </Button>
                  )}
                </div>
              )}
            </div>
          </Card>
        </>
      )}
      <ConfirmDialog
        open={deleting}
        onOpenChange={setDeleting}
        title={t("cred.delete_title")}
        message={t("cred.delete_confirm", { name: original?.name ?? "" })}
        confirmLabel={t("common.delete")}
        onConfirm={remove}
      />
    </FormPage>
  );
}
