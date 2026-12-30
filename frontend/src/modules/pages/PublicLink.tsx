// SPDX-License-Identifier: LicenseRef-ABPM
/** Usługa „Strona” (`/config/triggers/:serviceId`): „Włączona” (link publiczny działa), zgoda na to, co widzi i robi gość, lista adresów
 *  ramki, paczka i urządzenia. Do edytora stron prowadzi tylko odnośnik. */
import { Copy, ExternalLink, Globe, Plus, RefreshCw, Tablet, Trash2, Users, X } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Alert, Button, Card, ConfirmDialog, FormPage, IconField, InputField, LinkButton, Modal, ProgressIndicator, Segmented, Switch, TileIcon } from "@/modules/design_system";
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
  guest_required?: boolean;
  external: boolean;
  origins: string[];
  path: string | null;
  bridge: boolean;
  page_id?: string;
  /** adres XBPM dla paczki wskazany przez serwer, pusty = adres przeglądarki */
  package_address?: string;
  pages: PublicPageState[];
  /** ile tabletów ma strona: korzystają z wyboru elementów także przy dostępie tylko dla zalogowanych */
  devices?: number;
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

/** Ile elementów czeka na ponowne potwierdzenie: zmienionych od zgody i nowych treści wpisanych na stronie. */
export const staleCount = (state: Publication) => (state.path ? state.pages.filter((p) => p.included).flatMap((p) => p.components).filter((c) => c.changed || (c.static && !c.blocked && !c.on)).length : 0);

const ORIGIN = /^https?:\/\/[a-z0-9][a-z0-9.-]{0,250}(:\d{1,5})?$/i;

/** Lista adresów stron z ramką albo paczką: dodanie jednego w oknie, usunięcie pojedynczego. */
export function Origins({ value, onChange, label }: { value: string[]; onChange: (next: string[]) => void; /** nazwa listy, gdy to nie adresy ramki strony */ label?: string }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const [bad, setBad] = useState(false);
  const add = () => {
    const origin = draft.trim().replace(/\/+$/, "").toLowerCase();
    if (!ORIGIN.test(origin)) return setBad(true);
    if (!value.includes(origin)) onChange([...value, origin]);
    setOpen(false);
  };
  return (
    <div className="space-y-2">
      {value.length === 0 ? (
        <p className="text-sm text-muted">{t("pages.public.origins_empty")}</p>
      ) : (
        <ul aria-label={label ?? t("pages.public.origins")} className="divide-y divide-border">
          {value.map((origin) => (
            <li key={origin} className="flex items-center gap-2 py-1.5 text-sm">
              <span className="min-w-0 flex-1 break-all">{origin}</span>
              <Button variant="ghost" aria-label={t("picker.remove", { name: origin })} onClick={() => onChange(value.filter((o) => o !== origin))}>
                <X size={14} aria-hidden />
              </Button>
            </li>
          ))}
        </ul>
      )}
      <Button
        onClick={() => {
          setDraft("");
          setBad(false);
          setOpen(true);
        }}
      >
        <Plus size={14} aria-hidden />
        {t("pages.public.origin_add")}
      </Button>
      <Modal open={open} onOpenChange={setOpen} title={t("pages.public.origin_add")}>
        {/* Enter w polu dodaje adres. Bez <form>, bo okno w portalu wysłałoby też formularz usługi */}
        {/* eslint-disable-next-line jsx-a11y/no-static-element-interactions */}
        <div
          className="space-y-3"
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              add();
            }
          }}
        >
          <InputField
            label={t("pages.public.origin")}
            type="url"
            value={draft}
            onChange={(v) => {
              setDraft(v);
              setBad(false);
            }}
            placeholder="https://firma.pl"
            error={bad ? t("pages.public.origin_bad") : null}
          />
          <Button variant="primary" onClick={add} disabled={!draft.trim()}>
            {t("picker.add")}
          </Button>
        </div>
      </Modal>
    </div>
  );
}

export interface PageServiceInfo {
  id: string;
  name: string;
  page_id?: string | null;
}

export function PageServicePage({ service, back }: { service: PageServiceInfo; back: string }) {
  const t = useT();
  const navigate = useNavigate();
  const base = `/trigger-services/${service.id}`;
  const [name, setName] = useState(service.name);
  const [savedName, setSavedName] = useState(service.name);
  const [deleting, setDeleting] = useState(false);
  const [state, setState] = useState<Publication | null>(null);
  const [choice, setChoice] = useState<Choice>({ pages: {}, shown: {}, actions: {} });
  const [enabled, setEnabled] = useState(false);
  const [access, setAccess] = useState<"open" | "login" | "guest">("open");
  const [external, setExternal] = useState(false);
  const [origins, setOrigins] = useState<string[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [asking, setAsking] = useState<"save" | "rotate" | null>(null);

  const take = (next: Publication) => {
    setState(next);
    setChoice(choiceOf(next));
    setEnabled(next.enabled);
    setAccess(next.guest_required ? "guest" : next.login_required ? "login" : "open");
    setExternal(next.external);
    setOrigins(next.origins);
  };
  const load = () => api<Publication>(`${base}/public`).then(take, (e: unknown) => setErrors([humanMessage(e)]));
  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [base]);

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
  /** zalogowani oglądają stronę w XBPM według swoich uprawnień, więc wybór dla gości dotyczy wtedy tylko tabletów */
  const internal = access === "login";
  const choosing = !internal || (state?.devices ?? 0) > 0;
  const save = () =>
    run(async () => {
      if (name !== savedName) {
        await api(base, { method: "PUT", body: { name, event_name: "", enabled: true, config: {} } });
        setSavedName(name);
      }
      return api<Publication>(`${base}/public`, {
        method: "PUT",
        // ukryty wybór zostaje taki, jaki był zapisany, nic nie zaznacza się samo
        body: { enabled, login_required: internal, guest_required: access === "guest", external: !internal && external, origins, pages: choosing ? grantsOf(state as Publication, choice) : (state as Publication).path ? grantsOf(state as Publication, choiceOf(state as Publication)) : {} },
      });
    });
  const remove = async () => {
    try {
      await api(base, { method: "DELETE" });
      navigate(back, { replace: true });
    } catch (e) {
      setErrors([humanMessage(e)]);
      setDeleting(false);
    }
  };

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
      title={savedName}
      crumbs={[{ label: t("nav.triggers"), to: "/config/triggers" }]}
      cancelTo={back}
      onSubmit={() => (enabled && !internal ? setAsking("save") : void save())}
      busy={busy}
      errors={errors}
      extraActions={
        <Button variant="ghost" aria-label={t("trigger.delete")} onClick={() => setDeleting(true)}>
          <Trash2 size={14} aria-hidden />
        </Button>
      }
    >
      {state && root && (
        // jak w pozostałych usługach: „Włączona” w pierwszym wierszu, włączona usługa to działający link
        <div className="flex">
          <div className="flex !min-w-0 !flex-none items-center rounded-lg border border-border px-3 py-2">
            <Switch checked={enabled} onChange={setEnabled} label={t("trigger.enabled")} />
          </div>
        </div>
      )}
      {saved && <p role="status" className="text-sm text-success">{t("pages.public.saved")}</p>}
      <Card title={t("trigger.section.basics")} collapseKey="trigger.sections.basics">
        <div className="space-y-3">
          <InputField label={t("trigger.name")} value={name} onChange={setName} required />
          <IconField owner={{ kind: "trigger", id: service.id }} fallback={<TileIcon icon={Globe} />} />
        </div>
      </Card>
      {!state && !errors.length && <ProgressIndicator active step={t("pages.loading")} />}
      {state && root && (
        <Card title={t("trigger.section.config")} collapseKey="trigger.sections.config">
          <div className="space-y-3">
            {/* wybrane widać jak proces w formularzu, ale bez sekcji i wyboru: strony usługi nie da się podmienić */}
            <div className="space-y-1">
              <span className="block text-sm text-muted">{t("trigger.kind.page")}</span>
              <div className="flex items-center gap-1">
                <span className="inline-flex min-w-0 items-center gap-2 rounded-md border border-border bg-raised px-3 py-1.5 text-sm font-medium">
                  <Globe size={14} aria-hidden className="shrink-0" />
                  <span className="min-w-0 break-words">{root.name}</span>
                </span>
                <LinkButton to={`/config/pages/${service.page_id}`} variant="ghost" aria-label={t("trigger.page.open")} title={t("trigger.page.open")}>
                  <ExternalLink size={14} aria-hidden />
                </LinkButton>
              </div>
            </div>
            {choosing && staleCount(state) > 0 && <Alert>{t("pages.public.stale", { count: staleCount(state) })}</Alert>}
            {!root.published && <Alert>{t("pages.public.unpublished")}</Alert>}
            <div className="space-y-1">
              <span className="block text-sm text-muted" aria-hidden>
                {t("pages.public.access")}
              </span>
              <Segmented label={t("pages.public.access")} value={access} onChange={setAccess} options={(["open", "login", "guest"] as const).map((v) => ({ value: v, label: t(`pages.public.access.${v}`) }))} />
            </div>
            {internal && (
              <div className="flex flex-wrap items-center gap-2">
                <p className="text-sm text-muted">{t("pages.public.internal")}</p>
                <LinkButton to={`/config/pages/${service.page_id}/share`} variant="ghost">
                  <Users size={14} aria-hidden />
                  {t("pages.public.internal_shares")}
                </LinkButton>
              </div>
            )}
            {access === "guest" &&
              (state.guest_required ? (
                <LinkButton to={`/config/triggers/${service.id}/guests`}>{t("trigger.guests")}</LinkButton>
              ) : (
                <p className="text-xs text-muted">{t("trigger.guests.after_save")}</p>
              ))}
            {!internal && state.bridge && <Switch checked={external} onChange={setExternal} label={t("pages.public.external")} info={t("pages.public.external_hint")} />}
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
            {choosing && internal && <p className="text-sm text-muted">{t("pages.public.for_devices")}</p>}
          {choosing && state.pages.map((p, i) => (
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
            {choosing && <Card title={t("pages.public.summary")} collapseKey="page.public.summary">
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
            </Card>}
            {!internal && <Card title={t("pages.public.frame")} info={t("pages.public.origins_hint")} collapseKey="page.public.frame">
              <div className="space-y-3">
                <p className="text-sm text-muted">{t("pages.public.origins")}</p>
                <Origins value={origins} onChange={setOrigins} />
                {url && state.enabled && state.origins.length > 0 && <CopyRow label={t("pages.public.code")} value={embedCode(url, root.name)} />}
              </div>
            </Card>}
            {!internal && <PackageCard key={state.path ?? ""} state={state} name={root.name} />}
            <Card title={t("pages.devices.list")} info={t("pages.devices.consent_info")} collapseKey="page.public.devices">
              <LinkButton to={`/config/triggers/${service.id}/devices`} variant="ghost">
                <Tablet size={14} aria-hidden />
                {t("pages.devices.button")}
              </LinkButton>
            </Card>
          </div>
        </Card>
      )}
      <ConfirmDialog open={asking === "save"} onOpenChange={(o) => !o && setAsking(null)} title={t("pages.public.confirm_title")} message={`${t(access === "guest" ? "pages.public.confirm_guest" : "pages.public.confirm")} ${summary.length ? summary.join(" ") : t("pages.public.sum_nothing")}`} confirmLabel={t("pages.public.confirm_ok")} onConfirm={save} />
      <ConfirmDialog open={asking === "rotate"} onOpenChange={(o) => !o && setAsking(null)} title={t("pages.public.rotate")} message={t("pages.public.rotate_confirm")} confirmLabel={t("pages.public.rotate")} onConfirm={() => run(() => api<Publication>(`${base}/public/rotate`, { method: "POST" }))} />
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("trigger.delete_title")} message={t("pages.public.delete_confirm", { name: savedName })} confirmLabel={t("common.delete")} onConfirm={remove} />
    </FormPage>
  );
}
