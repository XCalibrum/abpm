// SPDX-License-Identifier: LicenseRef-ABPM
import { Download, Play, Plus, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Alert, Button, Card, ConfirmDialog, InputField, LinkButton, Page, RichTextView, Switch } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { KIND_ICON, PromptPreview, StepEditor, type DraftStep } from "./StepEditor";
import { setActiveGuide, type Guide, type GuideStep, type MenuOption, type StepKind } from "./model";

const KINDS: StepKind[] = ["create", "verify", "talk"];

const draftOf = (step: GuideStep, uid: string): DraftStep => ({
  uid,
  id: step.id,
  kind: step.kind,
  title: step.title,
  text: step.text,
  menu: step.menu ?? "",
  item_id: step.item_id ?? null,
  item_name: step.item_name ?? "",
  agent_id: step.agent_id ?? null,
  agent_name: step.agent_name ?? "",
  prompt: step.prompt ?? "",
});

/** Krok w postaci wysyłanej do serwera: tylko pola, których używa rodzaj kroku. */
const payload = (s: DraftStep) => ({
  id: s.id,
  kind: s.kind,
  title: s.title.trim(),
  text: s.text,
  ...(s.kind !== "talk" ? { menu: s.menu } : {}),
  ...(s.kind === "verify" ? { item_id: s.item_id, item_name: s.item_name } : {}),
  ...(s.kind === "talk" ? { agent_id: s.agent_id, prompt: s.prompt } : {}),
});

const incomplete = (s: DraftStep) => !s.title.trim() || (s.kind !== "talk" && !s.menu) || (s.kind === "verify" && !s.item_id) || (s.kind === "talk" && !s.agent_id);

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
  const folder = params.get("folder");
  const back = guide?.folder_id || folder ? `/guides?folder=${guide?.folder_id ?? folder}` : "/guides";
  const counter = useRef(0);
  const uid = () => `s${(counter.current += 1)}`;
  const [name, setName] = useState(guide?.name ?? "");
  const [description, setDescription] = useState(guide?.description ?? "");
  const [shared, setShared] = useState(guide?.visibility === "public");
  const [steps, setSteps] = useState<DraftStep[]>(() => (guide?.steps ?? []).map((s) => draftOf(s, uid())));
  const [menus, setMenus] = useState<MenuOption[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const readOnly = guide ? !guide.can_edit : false;
  const invalid = !name.trim() || steps.some(incomplete);

  useEffect(() => {
    if (!readOnly) api<{ items: MenuOption[] }>("/guides/menus").then((r) => setMenus(r.items), (e: unknown) => setError(humanMessage(e)));
  }, [readOnly]);

  const add = (kind: StepKind) => setSteps((all) => [...all, { uid: uid(), id: "", kind, title: "", text: "", menu: "", item_id: null, item_name: "", agent_id: null, agent_name: "", prompt: "" }]);
  const move = (i: number, by: -1 | 1) =>
    setSteps((all) => {
      const next = [...all];
      const [step] = next.splice(i, 1);
      if (step) next.splice(i + by, 0, step);
      return next;
    });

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

  const save = () =>
    run(async () => {
      const data = { name: name.trim(), description, visibility: shared ? "public" : "private", steps: steps.map(payload) };
      if (guide) return api(`/guides/${guide.id}`, { method: "PUT", body: data });
      const made = await api<Guide>("/guides", { method: "POST", body: data });
      if (folder) await api(`/guides/${made.id}/meta`, { method: "PATCH", body: { folder_id: folder } });
    }, back);

  const start = async () => {
    if (!guide) return;
    try {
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
      title={guide ? guide.name : t("guides.new")}
      crumbs={[{ label: t("nav.guides"), to: back }]}
      actions={
        <>
          {guide && (
            <Button onClick={() => void start()} disabled={guide.steps.length === 0}>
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
          {guide && !readOnly && (
            <Button variant="ghost" aria-label={t("common.delete")} title={t("common.delete")} onClick={() => setDeleting(true)}>
              <Trash2 size={14} aria-hidden />
            </Button>
          )}
          <LinkButton to={back} replace variant="ghost">
            {t("common.cancel")}
          </LinkButton>
          {!readOnly && (
            <Button variant="primary" busy={busy} disabled={invalid} onClick={() => void save()}>
              {t("common.save")}
            </Button>
          )}
        </>
      }
    >
      {error && <Alert>{error}</Alert>}
      {readOnly && guide ? (
        <>
          {guide.description && <p className="text-sm text-muted">{guide.description}</p>}
          <ReadOnlySteps guide={guide} />
        </>
      ) : (
        <>
          <Card>
            <InputField label={t("guides.name")} value={name} onChange={setName} required />
            <InputField label={t("guides.description")} value={description} onChange={setDescription} />
            <Switch checked={shared} onChange={setShared} label={t("guides.share")} />
          </Card>
          {steps.map((s, i) => (
            <StepEditor key={s.uid} step={s} index={i} count={steps.length} menus={menus} onChange={(next) => setSteps((all) => all.map((x) => (x.uid === s.uid ? next : x)))} onMove={(by) => move(i, by)} onRemove={() => setSteps((all) => all.filter((x) => x.uid !== s.uid))} />
          ))}
          <Card>
            <p className="text-sm text-muted">{steps.length === 0 ? t("guides.no_steps") : t("guides.add_step")}</p>
            <div className="flex flex-wrap gap-2">
              {KINDS.map((kind) => (
                <Button key={kind} onClick={() => add(kind)} disabled={steps.length >= 50}>
                  <Plus size={14} aria-hidden />
                  {t(`guides.kind.${kind}`)}
                </Button>
              ))}
            </div>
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
