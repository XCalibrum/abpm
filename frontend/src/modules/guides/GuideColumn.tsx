// SPDX-License-Identifier: LicenseRef-ABPM
import { CheckCircle2, ChevronUp, Circle, Compass, RotateCcw, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { RichTextView } from "@/modules/design_system";
import { api } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useLocalized } from "@/shared/fieldTranslations";
import { LocalizedText } from "@/shared/LocalizedText";
import { useT } from "@/shared/i18n";
import { useAssistantOpen } from "@/shared/useAssistantOpen";
import { showSpotlight } from "@/shared/spotlight";
import { useMediaQuery } from "@/shared/useMediaQuery";
import { KIND_ICON, PromptPreview } from "./StepEditor";
import { setActiveGuide, showPresented, stepTarget, useActiveGuide, type Guide, type GuideStep, type Progress } from "./model";

/** Od tej szerokości kolumna stoi obok treści, poniżej jest zwijanym panelem przy dolnej krawędzi. */
const WIDE_QUERY = "(min-width: 1100px)";
/** Od tej szerokości kolumna mieści się obok czatu z agentem, poniżej staje nad nim. */
const BESIDE_CHAT_QUERY = "(min-width: 1280px)";
const POLL_MS = 4000;
const TOAST_MS = 4500;
const CLOSE_AFTER_MS = 1800;

function Step({ guideId, step: original, index, done, current, onOpen, onToggle }: { guideId: string; step: GuideStep; index: number; done: boolean; current: boolean; onOpen: (shown: GuideStep) => void; onToggle: () => void }) {
  const t = useT();
  const title = useLocalized(`guide:${guideId}:s:${original.id}:title`, original.title);
  const text = useLocalized(`guide:${guideId}:s:${original.id}:text`, original.text);
  const step = { ...original, title, text };
  const Icon = KIND_ICON[step.kind];
  const target = stepTarget(step);
  return (
    <li className={cn("rounded-lg border p-2.5", done ? "border-border bg-raised/40" : current ? "border-accent/60 bg-accent/5" : "border-border")}>
      <div className="flex items-start gap-2">
        <button
          type="button"
          onClick={onToggle}
          aria-pressed={done}
          aria-label={`${t(done ? "guides.unmark" : "guides.mark_done")}: ${step.title}`}
          title={t(done ? "guides.unmark" : "guides.mark_done")}
          className={cn("mt-0.5 shrink-0 rounded-full", done ? "text-accent hover:text-muted" : "text-muted hover:text-accent")}
        >
          {done ? <CheckCircle2 size={18} aria-hidden /> : <Circle size={18} aria-hidden />}
        </button>
        <div className="min-w-0 flex-1">
          <button type="button" disabled={!target && step.kind !== "present"} onClick={() => onOpen(step)} className="block w-full text-left enabled:hover:underline disabled:cursor-default">
            <span className="flex items-center gap-1 text-[11px] font-semibold uppercase tracking-wide text-muted">
              <Icon size={12} aria-hidden />
              {`${index + 1}. ${t(`guides.kind.${step.kind}`)}`}
              {step.menu_label_key && step.kind !== "talk" ? `: ${t(step.menu_label_key)}` : ""}
            </span>
            <span className={cn("block break-words text-sm font-medium", done && "text-muted line-through")}>{step.title}</span>
          </button>
          {step.kind === "verify" && step.item_name && <p className="mt-0.5 break-words text-xs text-muted">{step.item_name}</p>}
          {step.kind === "talk" && step.agent_name && <p className="mt-0.5 break-words text-xs text-muted">{step.agent_name}</p>}
          {step.missing && <p className="mt-1 text-xs text-danger">{t("guides.missing")}</p>}
          {step.kind === "present" && step.item_name && <p className="mt-0.5 break-words text-xs text-muted">{step.item_name}</p>}
          {!done && step.kind !== "present" && step.text && <RichTextView value={step.text} />}
          {!done && step.kind === "talk" && step.prompt && (
            <div className="mt-1.5 space-y-1">
              <PromptPreview text={step.prompt} />
              <p className="text-xs text-muted">{t("guides.prompt_hint")}</p>
            </div>
          )}
        </div>
      </div>
    </li>
  );
}

function Column({ id, onFinished }: { id: string; onFinished: (name: string) => void }) {
  const t = useT();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const wide = useMediaQuery(WIDE_QUERY);
  const besideChat = useMediaQuery(BESIDE_CHAT_QUERY);
  const chat = useAssistantOpen();
  const [open, setOpen] = useState(false);
  const [guide, setGuide] = useState<Guide | null>(null);
  const [progress, setProgress] = useState<Progress | null>(null);
  const finished = useRef(false);

  const refresh = useCallback(
    () =>
      api<Progress>(`/guides/${id}/progress`).then(setProgress, () => setActiveGuide(null)),
    [id],
  );
  useEffect(() => {
    api<Guide>(`/guides/${id}`).then(setGuide, () => setActiveGuide(null));
  }, [id]);
  // kroki zrobione w aplikacji zaznaczają się same: odpytujemy cyklicznie i po każdej zmianie ekranu
  useEffect(() => {
    void refresh();
    const timer = setInterval(() => void refresh(), POLL_MS);
    return () => clearInterval(timer);
  }, [refresh, pathname]);
  useEffect(() => {
    if (progress?.status === "done" && guide && !finished.current) {
      finished.current = true;
      onFinished(guide.name);
    }
  }, [progress?.status, guide, onFinished]);

  if (!guide || !progress) return null;
  const done = new Set(progress.done);
  const first = guide.steps.find((s) => !done.has(s.id))?.id;
  const body = (
    <>
      <div className="flex items-start gap-2 border-b border-border p-3">
        <Compass size={18} aria-hidden className="mt-0.5 shrink-0 text-accent" />
        <div className="min-w-0 flex-1">
          <h2 className="break-words text-sm font-semibold"><LocalizedText refKey={`guide:${id}:name`} fallback={guide.name} /></h2>
          <p className="text-xs text-muted">{t("guides.steps_done", { done: progress.done.length, total: progress.total })}</p>
          <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-raised" aria-hidden>
            <div className="h-full rounded-full bg-accent transition-[width]" style={{ width: `${progress.total ? (100 * progress.done.length) / progress.total : 0}%` }} />
          </div>
        </div>
        <button
          type="button"
          className="rounded p-1 text-muted hover:bg-raised hover:text-text"
          aria-label={t("guides.reset")}
          title={t("guides.reset")}
          onClick={() => void api<Progress>(`/guides/${id}/reset`, { method: "POST" }).then(() => api<Progress>(`/guides/${id}/start`, { method: "POST" })).then(setProgress)}
        >
          <RotateCcw size={14} aria-hidden />
        </button>
        <button type="button" className="rounded p-1 text-muted hover:bg-raised hover:text-text" aria-label={t("guides.close")} title={t("guides.close")} onClick={() => setActiveGuide(null)}>
          <X size={14} aria-hidden />
        </button>
      </div>
      <ol className="flex-1 space-y-2 overflow-y-auto overflow-x-hidden p-3">
        {guide.steps.map((s, i) => (
          <Step
            key={s.id}
            guideId={id}
            step={s}
            index={i}
            done={done.has(s.id)}
            current={s.id === first}
            onOpen={(shown) => {
              const target = stepTarget(s);
              if (s.kind === "present") showPresented({ guideId: id, stepId: s.id, title: shown.title, text: shown.text, listen: s.listen });
              if (!target) return;
              const pointed = s.kind === "present" && !s.missing && s.item_id;
              showSpotlight(pointed ? { base: target.to, id: s.item_id!, name: s.item_name ?? "" } : null);
              setOpen(false);
              navigate(target.to, target.state ? { state: target.state } : undefined);
            }}
            onToggle={() => void api<Progress>(`/guides/${id}/steps/${s.id}/done`, { method: done.has(s.id) ? "DELETE" : "POST" }).then(setProgress)}
          />
        ))}
      </ol>
    </>
  );
  // czat z agentem leży na prawej krawędzi: przewodnik ma być widoczny razem z nim (index.css)
  if (chat && !besideChat) {
    return (
      <aside aria-label={t("guides.column")} data-guide-dock="top" className="fixed right-0 top-0 z-[51] flex h-[40vh] w-full flex-col border-b border-l border-border bg-surface shadow-xl sm:w-[26rem]">
        {body}
      </aside>
    );
  }
  if (wide) {
    return (
      <aside aria-label={t("guides.column")} data-guide-dock="side" className={cn("flex w-80 shrink-0 flex-col border-l border-border bg-surface transition-[margin] duration-300 ease-out", chat && "mr-[26rem]")}>
        {body}
      </aside>
    );
  }
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="fixed bottom-3 right-3 z-30 flex items-center gap-2 rounded-full border border-accent/50 bg-surface px-3 py-1.5 text-sm font-medium shadow-lg"
      >
        <Compass size={14} aria-hidden className="text-accent" />
        {t("guides.steps_done", { done: progress.done.length, total: progress.total })}
        <ChevronUp size={14} aria-hidden className={cn(open && "rotate-180")} />
      </button>
      {open && (
        <aside aria-label={t("guides.column")} className="fixed inset-x-2 bottom-14 z-30 flex max-h-[65vh] flex-col rounded-xl border border-border bg-surface shadow-xl">
          {body}
        </aside>
      )}
    </>
  );
}

/**
 * Trzecia kolumna z krokami aktywnego przewodnika. Zamykasz ją sam, a po wykonaniu ostatniego kroku
 * pokazuje się toast i kolumna chowa się po chwili.
 */
export function GuideColumn() {
  const t = useT();
  const id = useActiveGuide();
  const [toast, setToast] = useState<string | null>(null);
  const timers = useRef<number[]>([]);
  useEffect(() => () => timers.current.forEach((x) => window.clearTimeout(x)), []);
  const onFinished = useCallback((name: string) => {
    setToast(name);
    timers.current.push(window.setTimeout(() => setActiveGuide(null), CLOSE_AFTER_MS), window.setTimeout(() => setToast(null), TOAST_MS));
  }, []);
  return (
    <>
      {id && <Column key={id} id={id} onFinished={onFinished} />}
      {toast && (
        <div role="status" className="fixed bottom-6 left-1/2 z-50 flex -translate-x-1/2 items-center gap-2 rounded-xl border border-accent/50 bg-surface px-4 py-3 text-sm font-medium shadow-xl animate-fade-in">
          <CheckCircle2 size={18} aria-hidden className="text-accent" />
          {t("guides.finished", { name: toast })}
        </div>
      )}
    </>
  );
}
