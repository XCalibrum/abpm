// SPDX-License-Identifier: LicenseRef-ABPM
import * as Dialog from "@radix-ui/react-dialog";
import { Hourglass, Sparkles, Undo2 } from "lucide-react";
import { createContext, useContext, useState, type ReactNode } from "react";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { ModalLayer } from "./modalLayer";

const Enabled = createContext(true);

/** Pola wewnątrz nie mają asystenta AI (np. strona publiczna dla osób bez konta, asystent wymaga logowania). */
export function NoAiAssist({ children }: { children: ReactNode }) {
  return <Enabled.Provider value={false}>{children}</Enabled.Provider>;
}

/**
 * Asystent AI pola tekstowego (wyjątek od zasady „bez okien”, AGENT-COMMON §7, D2): ikona w prawym górnym rogu pola
 * otwiera małe okno z jednym polem polecenia, Enter wysyła. W trakcie pole jest zablokowane z delikatnym loaderem,
 * a ikona to klepsydra. Wynik podmienia tekst pola, „Cofnij” przywraca poprzedni.
 * `format`: `markdown` dla edytora WYSIWYG (ten sam Markdown, który edytor zapisuje), `plain` dla zwykłego pola.
 */
export function AiAssist(props: AiAssistProps) {
  const enabled = useContext(Enabled);
  if (!enabled) return <div className={props.className}>{props.children(false, null)}</div>;
  return <Assist {...props} />;
}

/** Gotowa propozycja w oknie asystenta: jeden przycisk wysyła `instruction` razem z tłem z `getContext` (np. ustawienia sub-agenta). */
export interface AiSuggestion { label: string; instruction: string; getContext: () => Promise<string> | string }

interface AiAssistProps { label: string; value: string; format?: "plain" | "markdown"; suggestion?: AiSuggestion; /** pole samo umieszcza przycisk (np. w wierszu etykiety obok przełącznika) */ inline?: boolean; /** napis przy ikonie przycisku (w pasku akcji) */ triggerText?: string; /** własne wywołanie AI zamiast zwykłej poprawy tekstu (np. zapytanie do bazy) */ ask?: (instruction: string, text: string) => Promise<string>; /** co AI wie z góry, pod polem polecenia */ intro?: ReactNode; placeholder?: string; /** klasa układu pola (np. `flex-1`) trafia na opakowanie */ className?: string; onApply: (text: string) => void; children: (busy: boolean, trigger: ReactNode) => ReactNode }

function Assist({ label, value, format = "plain", suggestion, inline, triggerText, ask, intro, placeholder, className, onApply, children }: AiAssistProps) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [instruction, setInstruction] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [previous, setPrevious] = useState<string | null>(null);

  const send = async (preset?: AiSuggestion) => {
    const text = (preset ? preset.instruction : instruction).trim();
    if (text.length < 2 || busy) return;
    setOpen(false);
    setBusy(true);
    setError(null);
    const before = value;
    try {
      const context = preset ? await preset.getContext() : "";
      const answer = ask ? await ask(text, value) : (await api<{ text: string }>("/forms/assist-text", { method: "POST", body: { instruction: text, text: value, format, ...(context ? { context } : {}) } })).text;
      setPrevious(before);
      setInstruction("");
      onApply(answer);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const name = t("ai.assist.open", { name: label });
  const trigger = (
    <button
      type="button"
      aria-label={busy ? t("ai.assist.busy") : name}
      title={busy ? t("ai.assist.busy") : name}
      disabled={busy}
      onClick={() => setOpen(true)}
      className={`${triggerText ? "relative z-10 inline-flex shrink-0 items-center gap-2 px-3 py-1.5 text-sm font-medium" : inline ? "relative z-10 grid h-6 w-6 shrink-0 place-items-center" : "absolute right-1.5 top-0 grid h-6 w-6 place-items-center"} rounded-md text-muted hover:bg-accent/10 hover:text-accent disabled:cursor-wait`}
    >
      {busy ? <Hourglass size={14} aria-hidden className="animate-pulse motion-reduce:animate-none" /> : <Sparkles size={14} aria-hidden />}
      {triggerText}
    </button>
  );
  return (
    <div className={className ? `relative ${className}` : "relative"} aria-busy={busy || undefined}>
      {children(busy, inline ? trigger : null)}
      {busy && <div aria-hidden className="absolute inset-0 animate-pulse cursor-wait rounded-md bg-accent/5 motion-reduce:animate-none" />}
      {!inline && trigger}
      {(previous !== null || error) && (
        <div className="mt-1 flex flex-wrap items-center gap-2 text-xs">
          {error && <span role="alert" className="text-danger">{error}</span>}
          {previous !== null && !busy && (
            <button
              type="button"
              onClick={() => {
                onApply(previous);
                setPrevious(null);
              }}
              className="inline-flex items-center gap-1 rounded px-1 link"
            >
              <Undo2 size={12} aria-hidden />
              {t("ai.assist.undo")}
            </button>
          )}
        </div>
      )}
      <Dialog.Root open={open} onOpenChange={setOpen}>
        <Dialog.Portal>
          <ModalLayer>
            <Dialog.Overlay className="fixed inset-0 z-40 bg-black/40 animate-fade-in motion-reduce:animate-none" />
            <Dialog.Content aria-describedby={undefined} className="fixed left-1/2 top-[20vh] z-50 w-[min(32rem,92vw)] -translate-x-1/2 rounded-xl border border-border bg-surface p-4 shadow-glow animate-fade-in motion-reduce:animate-none">
              <Dialog.Title className="mb-2 flex items-center gap-2 text-sm font-semibold">
                <Sparkles size={14} aria-hidden className="text-accent" />
                {t("ai.assist.title", { name: label })}
              </Dialog.Title>
              {/* Radix ustawia fokus na pierwszym polu okna */}
              <input
                aria-label={t("ai.assist.instruction")}
                placeholder={placeholder ?? t("ai.assist.placeholder")}
                value={instruction}
                maxLength={1000}
                onChange={(e) => setInstruction(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    void send();
                  }
                }}
                className="w-full rounded-md border border-field bg-surface px-3 py-2 text-sm"
              />
              <p className="mt-1.5 text-xs text-muted">{t("ai.assist.enter")}</p>
              {intro}
              {suggestion && (
                <button type="button" onClick={() => void send(suggestion)} className="mt-3 inline-flex items-center gap-1.5 rounded-md border border-border px-3 py-1.5 text-sm hover:border-accent hover:text-accent">
                  <Sparkles size={14} aria-hidden />
                  {suggestion.label}
                </button>
              )}
            </Dialog.Content>
          </ModalLayer>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}
