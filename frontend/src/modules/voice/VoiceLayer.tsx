// SPDX-License-Identifier: LicenseRef-ABPM
import { Mic, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Button } from "@/modules/design_system";
import { humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { VOICE_CHANGED, transcribe, voiceStatus, type VoiceStatus } from "./api";
import { dictationField, insertText } from "./field";
import { record, type Recording } from "./recorder";

const SIZE = 28;
const BARS = 9;

interface Spot {
  host: HTMLElement;
  style: React.CSSProperties;
}

/** Miejsce mikrofonu: w rogu pola. W oknie dialogowym przycisk trafia do okna, inaczej klik by je zamknął. */
function spotOf(field: HTMLElement): Spot {
  const dialog = field.closest<HTMLElement>('[role="dialog"]');
  const box = field.getBoundingClientRect();
  const origin = dialog?.getBoundingClientRect();
  const single = field instanceof HTMLInputElement;
  const top = single ? box.top + (box.height - SIZE) / 2 : box.bottom - SIZE - 4;
  return {
    host: dialog ?? document.body,
    style: { position: dialog ? "absolute" : "fixed", left: box.right - SIZE - 4 - (origin?.left ?? 0), top: top - (origin?.top ?? 0), width: SIZE, height: SIZE },
  };
}

type Phase = { name: "idle" } | { name: "listening" } | { name: "thinking" } | { name: "problem"; message: string };

/**
 * XBPM Voice: gdy dodatek jest zainstalowany, przy polu z kursorem pojawia się mikrofon. Dyktowana treść trafia
 * w miejsce kursora. Koniec: przycisk „Gotowe” albo chwila ciszy.
 */
export function VoiceLayer() {
  const t = useT();
  const [status, setStatus] = useState<VoiceStatus | null>(null);
  const [field, setField] = useState<HTMLElement | null>(null);
  const [spot, setSpot] = useState<Spot | null>(null);
  const [phase, setPhase] = useState<Phase>({ name: "idle" });
  const [levels, setLevels] = useState<number[]>(() => Array<number>(BARS).fill(0));
  const recording = useRef<Recording | null>(null);
  const target = useRef<HTMLElement | null>(null);
  const request = useRef<AbortController | null>(null);
  const busy = phase.name !== "idle";

  useEffect(() => {
    const load = () => void voiceStatus().then(setStatus, () => setStatus(null));
    load();
    window.addEventListener(VOICE_CHANGED, load);
    return () => window.removeEventListener(VOICE_CHANGED, load);
  }, []);

  const installed = status?.installed === true;
  const available = installed && typeof navigator.mediaDevices?.getUserMedia === "function";

  useEffect(() => {
    if (!available) return;
    const focusIn = (e: FocusEvent) => setField(dictationField(e.target));
    const focusOut = () => setTimeout(() => setField(dictationField(document.activeElement)), 0);
    document.addEventListener("focusin", focusIn);
    document.addEventListener("focusout", focusOut);
    setField(dictationField(document.activeElement));
    return () => {
      document.removeEventListener("focusin", focusIn);
      document.removeEventListener("focusout", focusOut);
    };
  }, [available]);

  // pole rośnie przy pisaniu i jeździ przy przewijaniu: mikrofon idzie za nim
  const anchor = busy ? target.current : field;
  useEffect(() => {
    if (!anchor) {
      setSpot(null);
      return;
    }
    const place = () => setSpot(spotOf(anchor));
    place();
    window.addEventListener("scroll", place, true);
    window.addEventListener("resize", place);
    anchor.addEventListener("input", place);
    return () => {
      window.removeEventListener("scroll", place, true);
      window.removeEventListener("resize", place);
      anchor.removeEventListener("input", place);
    };
  }, [anchor]);

  const stopAll = useCallback(() => {
    recording.current?.cancel();
    recording.current = null;
    request.current?.abort();
    request.current = null;
  }, []);
  useEffect(() => stopAll, [stopAll]);

  const cancel = useCallback(() => {
    stopAll();
    setPhase({ name: "idle" });
    target.current?.focus();
  }, [stopAll]);

  const finish = useCallback(async () => {
    const current = recording.current;
    if (!current) return;
    recording.current = null;
    setPhase({ name: "thinking" });
    const abort = new AbortController();
    request.current = abort;
    try {
      const text = await transcribe(await current.stop(), abort.signal);
      if (abort.signal.aborted) return;
      if (!text) setPhase({ name: "problem", message: t("voice.nothing") });
      else {
        const done = target.current && insertText(target.current, text);
        setPhase(done ? { name: "idle" } : { name: "problem", message: t("voice.lost", { text }) });
      }
    } catch (e) {
      if (!abort.signal.aborted) setPhase({ name: "problem", message: humanMessage(e) });
    }
  }, [t]);

  const start = async () => {
    if (!field || !status) return;
    target.current = field;
    setLevels(Array<number>(BARS).fill(0));
    setPhase({ name: "listening" });
    try {
      recording.current = await record({
        maxSeconds: status.max_seconds,
        onLevel: (level) => setLevels((prev) => [...prev.slice(1), level]),
        onEnd: (ending) => {
          if (ending === "nothing") {
            stopAll();
            setPhase({ name: "problem", message: t("voice.nothing") });
          } else void finish();
        },
      });
    } catch {
      setPhase({ name: "problem", message: t("voice.denied") });
    }
  };

  useEffect(() => {
    if (!busy) return;
    const key = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.stopPropagation(); // Esc kończy słuchanie, nie zamyka okna pod spodem
      cancel();
    };
    window.addEventListener("keydown", key, true);
    return () => window.removeEventListener("keydown", key, true);
  }, [busy, cancel]);

  if (!available || !spot) return null;
  const keep = (e: React.MouseEvent) => e.preventDefault(); // kursor zostaje w polu
  return createPortal(
    <>
      {!busy && (
        <button
          type="button"
          aria-label={t("voice.start")}
          title={t("voice.start")}
          style={spot.style}
          onMouseDown={keep}
          onClick={() => void start()}
          className="pointer-events-auto z-50 grid place-items-center rounded-full border border-border bg-surface text-muted shadow-glow hover:text-accent"
        >
          <Mic size={14} aria-hidden />
        </button>
      )}
      {busy && (
        // eslint-disable-next-line jsx-a11y/no-noninteractive-element-interactions -- klik w panel nie zabiera kursora
        <div
          role="status"
          onMouseDown={keep}
          className={`pointer-events-auto ${spot.host === document.body ? "fixed" : "absolute"} bottom-4 left-1/2 z-[60] flex w-[min(420px,92%)] -translate-x-1/2 flex-col items-center gap-3 rounded-2xl border border-accent/60 bg-surface p-4 shadow-glow animate-fade-in`}
        >
          {phase.name === "listening" && (
            <div aria-hidden className="flex h-12 items-center gap-1.5">
              {levels.map((level, i) => (
                <span key={i} className="w-2 rounded-full bg-accent transition-[height] duration-100" style={{ height: `${Math.min(100, 12 + level * 700)}%` }} />
              ))}
            </div>
          )}
          <p className="text-center text-sm">{phase.name === "listening" ? t("voice.listening") : phase.name === "thinking" ? t("voice.thinking") : phase.name === "problem" ? phase.message : ""}</p>
          <div className="flex gap-2">
            {phase.name === "listening" && (
              <Button type="button" onClick={() => void finish()}>
                {t("voice.done")}
              </Button>
            )}
            <Button type="button" variant="ghost" onClick={cancel}>
              <X size={14} aria-hidden />
              {phase.name === "problem" ? t("common.close") : t("common.cancel")}
            </Button>
          </div>
        </div>
      )}
    </>,
    spot.host,
  );
}
