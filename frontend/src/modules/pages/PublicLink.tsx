// SPDX-License-Identifier: LicenseRef-ABPM
/** Link publiczny strony (`/config/pages/:pageId/public`): właściciel wybiera, co widzi i może zrobić gość. */
import { Copy, ExternalLink, RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Alert, Button, Card, ConfirmDialog, FormPage, ProgressIndicator, Switch, TextArea } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { PackageCard } from "./PackageCard";

export interface PublicComponent {
  id: string;
  type: string;
  title: string;
  object: string;
  static: boolean;
  blocked: string;
  sees: string[];
  dropped: string[];
  actions: string[];
  fp: string;
  on: boolean;
  on_actions: string[];
  changed: boolean;
}
export interface PublicPageState {
  id: string;
  name: string;
  depth: number;
  published: boolean;
  included: boolean;
  components: PublicComponent[];
}
export interface Publication {
  enabled: boolean;
  login_required: boolean;
  external: boolean;
  origins: string[];
  path: string | null;
  bridge: boolean;
  bridge_url?: string;
  pages: PublicPageState[];
}
/** wybór właściciela: strony udostępnione, elementy pokazywane i włączone działania (`strona/element`) */
interface Choice {
  pages: Record<string, boolean>;
  shown: Record<string, boolean>;
  actions: Record<string, string[]>;
}

const readable = (c: PublicComponent) => !c.blocked && !c.static;

/** Stan z serwera. Za pierwszym razem zaznaczone jest samo pokazywanie, działania trzeba włączyć świadomie. */
export function choiceOf(state: Publication): Choice {
  const out: Choice = { pages: {}, shown: {}, actions: {} };
  state.pages.forEach((p, i) => {
    out.pages[p.id] = i === 0 || p.included;
    for (const c of p.components.filter(readable)) {
      const key = `${p.id}/${c.id}`;
      out.shown[key] = p.included ? c.on : !state.path && !c.changed;
      out.actions[key] = c.on ? c.on_actions : [];
    }
  });
  return out;
}

/** Zgoda do zapisu: tylko udostępnione strony i zaznaczone elementy, z postacią, którą właściciel widział. */
export function grantsOf(state: Publication, choice: Choice) {
  return Object.fromEntries(
    state.pages
      .filter((p) => choice.pages[p.id])
      .map((p) => [p.id, Object.fromEntries(p.components.filter((c) => (c.static ? !c.blocked : readable(c) && choice.shown[`${p.id}/${c.id}`]) && p.published).map((c) => [c.id, { fp: c.fp, actions: choice.actions[`${p.id}/${c.id}`] ?? [] }]))]),
  );
}

export function embedCode(url: string, name: string): string {
  const title = name.replace(/[&<>"]/g, (ch) => `&#${ch.charCodeAt(0)};`);
  return `<iframe src="${url}" title="${title}" style="width:100%;height:800px;border:0" loading="lazy"></iframe>`;
}

function CopyRow({ label, value }: { label: string; value: string }) {
  const t = useT();
  const [copied, setCopied] = useState(false);
  return (
    <div className="space-y-1">
      <span className="block text-sm text-muted">{label}</span>
      <div className="flex flex-wrap items-start gap-2">
        <code aria-label={label} className="min-w-0 flex-1 basis-64 break-all rounded-md border border-border bg-raised px-3 py-2 text-xs">
          {value}
        </code>
        <Button
          aria-label={`${t("pages.public.copy")}: ${label}`}
          onClick={() => {
            void navigator.clipboard?.writeText(value).then(() => setCopied(true));
          }}
        >
          <Copy size={14} aria-hidden />
          {copied ? t("pages.public.copied") : t("pages.public.copy")}
        </Button>
      </div>
    </div>
  );
}

export function PagePublicPage() {
  const t = useT();
  const { pageId = "" } = useParams();
  const [state, setState] = useState<Publication | null>(null);
  const [choice, setChoice] = useState<Choice>({ pages: {}, shown: {}, actions: {} });
  const [enabled, setEnabled] = useState(false);
  const [login, setLogin] = useState(false);
  const [external, setExternal] = useState(false);
  const [origins, setOrigins] = useState("");
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [asking, setAsking] = useState<"save" | "rotate" | null>(null);

  const take = (next: Publication) => {
    setState(next);
    setChoice(choiceOf(next));
    setEnabled(next.enabled);
    setLogin(next.login_required);
    setExternal(next.external);
    setOrigins(next.origins.join("\n"));
  };
  const load = () => api<Publication>(`/pages/${pageId}/public`).then(take, (e: unknown) => setErrors([humanMessage(e)]));
  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pageId]);

  const run = async (request: () => Promise<Publication>) => {
    setBusy(true);
    setSaved(false);
    setErrors([]);
    try {
      take(await request());
      setSaved(true);
    } catch (e) {
      setErrors([humanMessage(e)]);
    } finally {
      setBusy(false);
      setAsking(null);
    }
  };
  const save = () =>
    run(() =>
      api<Publication>(`/pages/${pageId}/public`, {
        method: "PUT",
        body: { enabled, login_required: login, external, origins: origins.split(/[\s,]+/).filter(Boolean), pages: grantsOf(state as Publication, choice) },
      }),
    );

  const root = state?.pages[0];
  const label = (c: PublicComponent) => c.title || t(`pages.type.${c.type}`);
  /** zdania o tym, co gość dostanie przy obecnym wyborze */
  const summary = (state?.pages ?? [])
    .filter((p) => choice.pages[p.id])
    .flatMap((p) =>
      p.components
        .filter((c) => !c.blocked && (c.static || choice.shown[`${p.id}/${c.id}`]))
        .flatMap((c) => {
          if (c.static) return [];
          const on = choice.actions[`${p.id}/${c.id}`] ?? [];
          const what = t("pages.public.sum_sees", { page: p.name, name: label(c), object: c.object, fields: c.sees.join(", ") });
          const writes = on.map((a) => t(`pages.public.sum_${a}`, { page: p.name, name: label(c), object: c.object, fields: c.sees.join(", ") }));
          // formularz bez włączonego działania nie pokazuje się wcale
          return c.type === "form" ? writes : [what, ...writes];
        }),
    );
  const url = state?.path ? `${window.location.origin}${state.path}` : "";

  const toggleAction = (key: string, action: string, on: boolean) => setChoice((c) => ({ ...c, actions: { ...c.actions, [key]: on ? [...(c.actions[key] ?? []), action] : (c.actions[key] ?? []).filter((a) => a !== action) } }));

  return (
    <FormPage
      title={t("pages.public.title")}
      crumbs={[
        { label: t("nav.pages_config"), to: "/config/pages" },
        { label: root?.name ?? "…", to: `/config/pages/${pageId}` },
      ]}
      cancelTo={`/config/pages/${pageId}`}
      onSubmit={() => (enabled ? setAsking("save") : void save())}
      busy={busy}
      errors={errors}
    >
      {!state && !errors.length && <ProgressIndicator active step={t("pages.loading")} />}
      {saved && <p role="status" className="text-sm text-success">{t("pages.public.saved")}</p>}
      {state && root && (
        <>
          <Card title={t("pages.public.link_section")} collapseKey="page.public.link">
            <div className="space-y-3">
              {!root.published && <Alert>{t("pages.public.unpublished")}</Alert>}
              <Switch checked={enabled} onChange={setEnabled} label={t("pages.public.enabled")} />
              <Switch checked={login} onChange={setLogin} label={t("pages.public.login")} info={t("pages.public.login_hint")} />
              {state.bridge && <Switch checked={external} onChange={setExternal} label={t("pages.public.external")} info={t("pages.public.external_hint")} />}
              {url && state.enabled && (
                <>
                  <CopyRow label={t("pages.public.url")} value={url} />
                  <div className="flex flex-wrap gap-2">
                    <a href={url} target="_blank" rel="noopener noreferrer" className="link inline-flex items-center gap-1 text-sm">
                      <ExternalLink size={14} aria-hidden />
                      {t("pages.public.open")}
                    </a>
                    <Button variant="ghost" onClick={() => setAsking("rotate")}>
                      <RefreshCw size={14} aria-hidden />
                      {t("pages.public.rotate")}
                    </Button>
                  </div>
                </>
              )}
            </div>
          </Card>
          {state.pages.map((p, i) => (
            <Card key={p.id} title={t(i === 0 ? "pages.public.page" : "pages.public.subpage", { name: p.name })} collapseKey={`page.public.p.${p.id}`}>
              <div className="space-y-3">
                {i > 0 && <Switch checked={!!choice.pages[p.id]} onChange={(on) => setChoice((c) => ({ ...c, pages: { ...c.pages, [p.id]: on } }))} label={t("pages.public.include")} ariaLabel={`${t("pages.public.include")}: ${p.name}`} />}
                {!p.published && <p className="text-sm text-muted">{t("pages.public.unpublished")}</p>}
                {choice.pages[p.id] && (
                  <ul className="divide-y divide-border">
                    {p.components.map((c) => {
                      const key = `${p.id}/${c.id}`;
                      return (
                        <li key={c.id} className="space-y-1.5 py-2">
                          <p className="break-words text-sm font-semibold">
                            {label(c)}
                            {c.object && <span className="font-normal text-muted"> ({c.object})</span>}
                          </p>
                          {c.blocked ? (
                            <p className="text-sm text-muted">
                              {t("pages.public.hidden")} {c.blocked}
                            </p>
                          ) : c.static ? (
                            <>
                              {!!state.path && !c.on && <p className="text-sm text-warning">{t("pages.public.static_new")}</p>}
                              <p className="text-sm text-muted">{t("pages.public.static")}</p>
                            </>
                          ) : (
                            <>
                              {c.changed && <p className="text-sm text-warning">{t("pages.public.changed")}</p>}
                              <Switch checked={!!choice.shown[key]} onChange={(on) => setChoice((x) => ({ ...x, shown: { ...x.shown, [key]: on } }))} label={t("pages.public.show")} ariaLabel={`${t("pages.public.show")}: ${label(c)}`} />
                              <p className="break-words text-xs text-muted">{t("pages.public.sees", { fields: c.sees.join(", ") })}</p>
                              {c.dropped.length > 0 && <p className="break-words text-xs text-muted">{t("pages.public.dropped", { fields: c.dropped.join(", ") })}</p>}
                              {choice.shown[key] && c.actions.map((a) => <Switch key={a} checked={(choice.actions[key] ?? []).includes(a)} onChange={(on) => toggleAction(key, a, on)} label={t(`pages.public.can_${a}`)} ariaLabel={`${t(`pages.public.can_${a}`)}: ${label(c)}`} />)}
                            </>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                )}
              </div>
            </Card>
          ))}
          <Card title={t("pages.public.summary")} collapseKey="page.public.summary">
            {summary.length ? (
              <ul className="list-disc space-y-1 pl-5 text-sm">
                {summary.map((line, i) => (
                  <li key={i} className="break-words">
                    {line}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted">{t("pages.public.sum_nothing")}</p>
            )}
          </Card>
          <Card title={t("pages.public.frame")} collapseKey="page.public.frame">
            <div className="space-y-3">
              <TextArea label={t("pages.public.origins")} value={origins} onChange={setOrigins} rows={3} placeholder="https://firma.pl" />
              <p className="text-xs text-muted">{t("pages.public.origins_hint")}</p>
              {url && state.enabled && state.origins.length > 0 && <CopyRow label={t("pages.public.code")} value={embedCode(url, root.name)} />}
            </div>
          </Card>
          <PackageCard key={state.path ?? ""} state={state} name={root.name} />
        </>
      )}
      <ConfirmDialog open={asking === "save"} onOpenChange={(o) => !o && setAsking(null)} title={t("pages.public.confirm_title")} message={`${t(login ? "pages.public.confirm_login" : "pages.public.confirm")} ${summary.length ? summary.join(" ") : t("pages.public.sum_nothing")}`} confirmLabel={t("pages.public.confirm_ok")} onConfirm={save} />
      <ConfirmDialog open={asking === "rotate"} onOpenChange={(o) => !o && setAsking(null)} title={t("pages.public.rotate")} message={t("pages.public.rotate_confirm")} confirmLabel={t("pages.public.rotate")} onConfirm={() => run(() => api<Publication>(`/pages/${pageId}/public/rotate`, { method: "POST" }))} />
    </FormPage>
  );
}
