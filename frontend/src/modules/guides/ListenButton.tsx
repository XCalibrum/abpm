// SPDX-License-Identifier: LicenseRef-ABPM
import { Loader2, Square, Volume2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "@/shared/api";
import { useLocale, useT } from "@/shared/i18n";

type State = "hidden" | "idle" | "loading" | "playing" | "failed";

/**
 * Ikona odsłuchu w dymku kroku „Prezentuj”. Pokazuje się tylko, gdy serwer potwierdzi, że da się teraz przeczytać
 * tekst (dodatek z mową działa i jego serwer odpowiada). Nieudany odsłuch chowa ikonę i mówi dlaczego jej nie ma.
 * Rodzic daje `key` na krok, więc zmiana kroku albo zamknięcie dymka zatrzymuje nagranie.
 */
export function ListenButton({ guideId, stepId }: { guideId: string; stepId: string }) {
  const t = useT();
  const locale = useLocale();
  const url = `/guides/${guideId}/steps/${stepId}/listen?locale=${encodeURIComponent(locale)}`;
  const [state, setState] = useState<State>("hidden");
  const context = useRef<AudioContext | null>(null);
  const source = useRef<AudioBufferSourceNode | null>(null);
  const alive = useRef(true);
  /** każde zatrzymanie unieważnia nagranie, które dopiero się pobiera */
  const turn = useRef(0);

  const stop = () => {
    turn.current += 1;
    source.current?.stop();
    source.current = null;
  };

  useEffect(() => {
    alive.current = true;
    stop();
    setState("hidden");
    api<{ available: boolean }>(url).then(
      (r) => alive.current && setState(r.available ? "idle" : "hidden"),
      () => undefined,
    );
    return () => {
      alive.current = false;
      stop();
    };
  }, [url]);
  useEffect(() => () => void context.current?.close(), []);

  const play = async () => {
    stop();
    const mine = turn.current;
    const current = () => alive.current && mine === turn.current;
    setState("loading");
    try {
      // kontekst powstaje od razu po kliknięciu, inaczej przeglądarka go wstrzyma
      context.current ??= new AudioContext();
      await context.current.resume();
      const found = await api<{ audio: string }>(url, { method: "POST" });
      const bytes = Uint8Array.from(atob(found.audio), (c) => c.charCodeAt(0));
      const buffer = await context.current.decodeAudioData(bytes.buffer);
      if (!current()) return;
      const node = context.current.createBufferSource();
      node.buffer = buffer;
      node.connect(context.current.destination);
      node.onended = () => current() && setState("idle");
      node.start();
      source.current = node;
      setState("playing");
    } catch {
      if (current()) setState("failed");
    }
  };

  if (state === "hidden") return null;
  if (state === "failed")
    return (
      <p role="status" className="text-xs text-muted">
        {t("guides.listen.failed")}
      </p>
    );
  const Icon = state === "loading" ? Loader2 : state === "playing" ? Square : Volume2;
  const label = t(state === "playing" || state === "loading" ? "guides.listen.stop" : "guides.listen.play");
  return (
    <button
      type="button"
      className="rounded-md p-1 text-accent hover:bg-accent/10"
      aria-label={label}
      title={label}
      onClick={() => {
        if (state === "idle") return void play();
        stop();
        setState("idle");
      }}
    >
      <Icon size={18} aria-hidden className={state === "loading" ? "animate-spin" : undefined} />
    </button>
  );
}
