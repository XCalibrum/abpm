// SPDX-License-Identifier: LicenseRef-ABPM
import { Download, IdCard, ListOrdered, Play, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Alert, AutoSaveStatus, Button, Card, ConfirmDialog, InputField, LinkButton, Modal, Page, RichTextView, ShareButton, Switch, useAutoSave } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { GuideFlow } from "./GuideFlow";
import { KIND_ICON, PromptPreview, type DraftStep } from "./StepEditor";
import { setActiveGuide, type Guide, type GuideStep, type MenuOption, type StepKind } from "./model";


const draftOf = (step: GuideStep, uid: string): DraftStep => ({
  uid,
  id: step.id,
  kind: step.kind,
  title: step.title,
  text: step.text,
  menu: step.menu ?? "",
  item_id: step.item_id ?? null,
  item_name: step.item_name ?? "",
  on_record: step.on_record ?? false,
  record_id: step.record_id ?? null,
  record_name: step.record_name ?? "",
  agent_id: step.agent_id ?? null,
  agent_name: step.agent_name ?? "",
  prompt: step.prompt ?? "",
  show_comments: step.show_comments ?? false,
  listen: step.listen ?? false,
  route: step.route ?? "",
});

/** Krok w postaci wysyłanej do serwera: tylko pola, których używa rodzaj kroku. */
const payload = (s: DraftStep) => ({
  id: s.id,
  kind: s.kind,
  title: s.title.trim(),
  text: s.text,
  ...(s.kind === "present" ? { menu: s.menu, route: s.menu ? "" : s.route, ...(s.menu && s.item_id ? { item_id: s.item_id, item_name: s.item_name } : {}) } : s.kind !== "talk" ? { menu: s.menu } : {}),
  ...(s.kind !== "talk" && s.on_record ? { on_record: true, item_id: s.item_id, item_name: s.item_name, ...(s.kind === "verify" ? { record_id: s.record_id, record_name: s.record_name } : {}) } : s.kind === "verify" ? { item_id: s.item_id, item_name: s.item_name } : {}),
  ...(s.kind === "talk" ? { agent_id: s.agent_id, prompt: s.prompt } : {}),
  ...(s.kind === "verify" && s.show_comments ? { show_comments: true } : {}),
  ...(s.kind === "present" && s.listen ? { listen: true } : {}),
});

/** Czego brakuje w kroku (klucze tekstów); pusta lista, gdy krok jest kompletny. */
const gaps = (s: DraftStep): string[] =>
  [
    !s.title.trim() && "guides.gap.title",
    s.kind !== "talk" && s.kind !== "present" && !s.menu && "guides.gap.menu",
    s.kind === "present" && !s.text.replace(/<[^>]*>/g, "").trim() && "guides.gap.text",
    (s.kind === "verify" || (s.kind === "create" && s.on_record)) && s.menu && !s.item_id && "guides.gap.item",
    s.kind === "verify" && s.on_record && s.item_id && !s.record_id && "guides.gap.record",
    s.kind === "talk" && !s.agent_id && "guides.gap.agent",
  ].filter((x): x is string => Boolean(x));

function ReadOnlySteps({ guide }: { guide: Guide }) {
  const t = useT();
  return (
    <>
      {guide.steps.map((s, i) => {
        const Icon = KIND_ICON[s.kind];
        return (
          <Card key={s.id}>
            <h2 className="flex items-center gap-2 text-sm font-semibold">
              <Icon size={16} aria-hidden className="text-accent" />
              {`${i + 1}. ${t(`guides.kind.${s.kind}`)}: ${s.title}`}
            </h2>
            {s.text && <RichTextView value={s.text} />}
            {s.kind === "talk" && s.prompt && <PromptPreview text={s.prompt} />}
          </Card>
        );
      })}
    </>
  );
}

function Editor({ guide }: { guide: Guide | null }) {
  const t = useT();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  // co pominął import pliku (przekazane przez listę przewodników, która po imporcie otwiera ten ekran)
  const importNotes = (useLocation().state as { importNotes?: string[] } | null)?.importNotes ?? [];
  const folder = params.get("folder");
  const back = guide?.folder_id || folder ? `/guides?folder=${guide?.folder_id ?? folder}` : "/guides";
  const counter = useRef(0);
  const uid = () => `s${(counter.current += 1)}`;
  const [name, setName] = useState(guide?.name ?? "");
  const [description, setDescription] = useState(guide?.description ?? "");
  const [sharedProgress, setSharedProgress] = useState(guide?.shared_progress ?? false);
  const [steps, setSteps] = useState<DraftStep[]>(() => (guide?.steps ?? []).map((s) => draftOf(s, uid())));
  const [menus, setMenus] = useState<MenuOption[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const readOnly = guide ? !guide.can_edit : false;
  // braki w krokach: przy tworzeniu potwierdza się je w oknie, przy edycji widać je nad krokami; brak nazwy blokuje zapis
  const missing = steps.flatMap((s, i) => gaps(s).map((key) => t("guides.gap.step", { n: i + 1, what: t(key) })));
  const [confirming, setConfirming] = useState(false);

  useEffect(() => {
    if (!readOnly) api<{ items: MenuOption[] }>("/guides/menus").then((r) => setMenus(r.items), (e: unknown) => setError(humanMessage(e)));
  }, [readOnly]);

  const blank = (kind: StepKind): DraftStep => ({ uid: uid(), id: "", kind, title: "", text: "", menu: "", item_id: null, item_name: "", on_record: false, record_id: null, record_name: "", agent_id: null, agent_name: "", prompt: "", show_comments: false, listen: false, route: "" });

  const run = async (action: () => Promise<unknown>, to: string) => {
    setBusy(true);
    setError(null);
    try {
      await action();
      navigate(to, { replace: true });
    } catch (e) {
      setError(humanMessage(e));
      setBusy(false);
    }
  };

  const data = { name: name.trim(), description, visibility: guide?.visibility ?? "private", shared_progress: sharedProgress, steps: steps.map(payload) };
  // identyfikatory nadane nowym krokom: kolejny zapis nie może zakładać ich od nowa
  const made_ids = useRef(new Map<string, string>());
  const update = async () => {
    if (!guide || !data.name) return false;
    const sent = steps.map((s) => s.uid);
    setError(null);
    try {
      const saved = await api<Guide>(`/guides/${guide.id}?lenient=true`, { method: "PUT", body: { ...data, steps: steps.map((s) => payload({ ...s, id: s.id || (made_ids.current.get(s.uid) ?? "") })) } });
      sent.forEach((key, i) => {
        const id = saved?.steps?.[i]?.id;
        if (id) made_ids.current.set(key, id);
      });
      return true;
    } catch (e) {
      setError(humanMessage(e));
      return false;
    }
  };
  const auto = useAutoSave(guide && !readOnly ? data : null, update);

  const create = () =>
    run(async () => {
      const made = await api<Guide>("/guides?lenient=true", { method: "POST", body: data });
      if (folder) await api(`/guides/${made.id}/meta`, { method: "PATCH", body: { folder_id: folder } });
    }, back);

  const start = async () => {
    if (!guide) return;
    try {
      await auto.flush();
      await api(`/guides/${guide.id}/start`, { method: "POST" });
      setActiveGuide(guide.id);
      navigate("/");
    } catch (e) {
      setError(humanMessage(e));
    }
  };

  return (
    <Page
      className="max-w-none"
      comments={guide ? { kind: "guide", id: guide.id } : undefined}
      title={guide ? name.trim() || guide.name : t("guides.new")}
      crumbs={[{ label: t("nav.guides"), to: back }]}
      actions={
        <>
          {guide && (
            <Button onClick={() => void start()} disabled={steps.length === 0}>
              <Play size={14} aria-hidden />
              {t("guides.start")}
            </Button>
          )}
          {guide && (
            <a href={`/api/guides/${guide.id}/export`} download={`${guide.name}.json`} className="inline-flex items-center justify-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium text-muted hover:bg-raised hover:text-text">
              <Download size={14} aria-hidden />
              {t("transfer.export")}
            </a>
          )}
          {guide && !readOnly && <ShareButton kind="guide" id={guide.id} name={guide.name} visibility={guide.visibility} onChanged={() => navigate(0)} />}
          {guide && !readOnly && (
            <Button variant="ghost" aria-label={t("common.delete")} title={t("common.delete")} onClick={() => setDeleting(true)}>
              <Trash2 size={14} aria-hidden />
            </Button>
          )}
          {guide ? (
            <AutoSaveStatus state={auto.state} onRetry={() => void auto.flush()} />
          ) : (
            <>
              <LinkButton to={back} replace variant="ghost">
                {t("common.cancel")}
              </LinkButton>
              <Button variant="primary" busy={busy} onClick={() => (!name.trim() || missing.length > 0 ? setConfirming(true) : void create())}>
                {t("agent.create")}
              </Button>
            </>
          )}
        </>
      }
    >
      {error && <Alert>{error}</Alert>}
      {importNotes.map((note) => (
        <p key={note} role="status" className="rounded-md border border-warning/50 bg-warning/10 px-3 py-2 text-sm">
          {note}
        </p>
      ))}
      <Modal open={confirming} onOpenChange={setConfirming} title={name.trim() ? t("guides.gap.title_modal") : t("guides.gap.name_required")}>
        <div className="space-y-3">
          {!name.trim() && <p className="text-sm">{t("guides.gap.name")}</p>}
          {missing.length > 0 && (
            <>
              <p className="text-sm">{t("guides.gap.intro")}</p>
              <ul className="list-disc space-y-1 pl-5 text-sm">
                {missing.map((m) => (
                  <li key={m}>{m}</li>
                ))}
              </ul>
              {name.trim() && <p className="text-sm text-muted">{t("guides.gap.ask")}</p>}
            </>
          )}
          <div className="flex flex-wrap justify-end gap-2">
            <Button onClick={() => setConfirming(false)}>{t("guides.gap.back")}</Button>
            {name.trim() && (
              <Button
                variant="primary"
                busy={busy}
                onClick={() => {
                  setConfirming(false);
                  void create();
                }}
              >
                {t("guides.gap.save_anyway")}
              </Button>
            )}
          </div>
        </div>
      </Modal>
      {readOnly && guide ? (
        <>
          {guide.description && <p className="text-sm text-muted">{guide.description}</p>}
          <Card title={t("guides.section.steps")} icon={ListOrdered} collapseKey="guide.steps">
            <ReadOnlySteps guide={guide} />
          </Card>
        </>
      ) : (
        <>
          <Card title={t("guides.section.basics")} icon={IdCard} collapseKey="guide.basics" invalid={guide && !name.trim() ? [t("guides.gap.name")] : undefined}>
            <InputField label={t("guides.name")} translateRef={guide ? `guide:${guide.id}:name` : undefined} value={name} onChange={setName} required />
            <InputField label={t("guides.description")} translateRef={guide ? `guide:${guide.id}:description` : undefined} value={description} onChange={setDescription} />
            <Switch checked={sharedProgress} onChange={setSharedProgress} label={t("guides.shared_progress")} />
            <p className="text-xs text-muted">{t(sharedProgress ? "guides.shared_progress_on" : "guides.shared_progress_off")}</p>
          </Card>
          <Card title={t("guides.section.steps")} icon={ListOrdered} collapseKey="guide.steps">
            {guide && missing.length > 0 && (
              <div className="text-sm text-warning">
                <p>{t("guides.gap.intro")}</p>
                <ul className="list-disc pl-5">
                  {missing.map((text) => (
                    <li key={text}>{text}</li>
                  ))}
                </ul>
              </div>
            )}
            <GuideFlow guideId={guide?.id} steps={steps} menus={menus} onChange={setSteps} newUid={blank} />
          </Card>
        </>
      )}
      {guide && (
        <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={t("guides.delete_title")} message={t("guides.delete_confirm", { name: guide.name })} confirmLabel={t("common.delete")} onConfirm={() => run(() => api(`/guides/${guide.id}`, { method: "DELETE" }), back)} />
      )}
    </Page>
  );
}

/** `/guides/new` i `/guides/:guideId`: nazwa, kroki Utwórz, Zweryfikuj i Rozmawiaj. Cudzy publiczny przewodnik tylko do odczytu. */
export function GuidePage() {
  const { guideId } = useParams();
  const [guide, setGuide] = useState<Guide | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!guideId) return;
    setGuide(null);
    api<Guide>(`/guides/${guideId}`).then(setGuide, (e: unknown) => setError(humanMessage(e)));
  }, [guideId]);
  if (error) return <Alert>{error}</Alert>;
  if (guideId && guide?.id !== guideId) return null;
  return <Editor key={guideId ?? "new"} guide={guideId ? guide : null} />;
}
