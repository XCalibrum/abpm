// SPDX-License-Identifier: LicenseRef-ABPM
import { Check, Loader2, Minus, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { Button } from "@/modules/design_system";
import { LoginOctopus } from "@/modules/shell/LoginOctopus";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { KIND_META, type ImportStatus, type SharingKind } from "./sharingApi";
import "./dive.css";

export interface DiveItem {
  kind: SharingKind;
  name: string;
  /** wynik elementu (import): pokazany znaczkiem w wodzie, gdy skoki się skończą */
  status?: ImportStatus;
}

/** Tyle ośmiornic mieści się na pomoście, kolejne elementy są tylko doliczone w podpisie. */
const MAX_OCTOPUSES = 10;
const JUMP_MS = 1000;
/** Cała seria skoków trwa najwyżej tyle (przy wielu elementach skaczą gęściej). */
const SERIES_MS = 3200;

const reducedMotion = () => typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * Scena ładowania paczki: ośmiornice stoją na pomoście i po kolei wskakują do wody, każda w barwie i z własnym
 * skokiem zależnym od rodzaju elementu (agent robi łuk, skill salto, wiedza płaski brzuch, obiekt „bombę”).
 * Scena nie blokuje: „Pomiń” kończy ją od razu. `finished` mówi, że serwer skończył pracę. Gdy skoki się skończą
 * i praca też, wołane jest `onDone` (dokładnie raz).
 */
export function DiveStage({ items, mode, finished, onDone }: { items: DiveItem[]; mode: "pack" | "unpack"; finished: boolean; onDone: () => void }) {
  const t = useT();
  const shown = useMemo(() => items.slice(0, MAX_OCTOPUSES), [items]);
  const hasStatus = items.some((i) => i.status);
  const count = shown.length;
  const extra = items.length - count;
  const step = shown.length > 1 ? Math.min(450, Math.max(140, (SERIES_MS - JUMP_MS) / (shown.length - 1))) : 0;
  const total = (shown.length - 1) * step + JUMP_MS + 250;
  const [ended, setEnded] = useState(false);
  const [current, setCurrent] = useState(0);
  const called = useRef(false);
  const doneRef = useRef(onDone);
  doneRef.current = onDone;

  useEffect(() => {
    const quick = reducedMotion();
    const timers = [window.setTimeout(() => setEnded(true), quick ? 400 : total)];
    if (!quick) for (let i = 0; i < count; i++) timers.push(window.setTimeout(() => setCurrent(i), i * step));
    return () => timers.forEach(window.clearTimeout);
  }, [count, step, total]);

  useEffect(() => {
    if (!ended || !finished || called.current) return;
    // chwila na obejrzenie znaczków wyniku w wodzie, zanim scena ustąpi miejsca wynikowi
    const id = window.setTimeout(() => {
      called.current = true;
      doneRef.current();
    }, reducedMotion() ? 0 : hasStatus ? 1200 : 450);
    return () => window.clearTimeout(id);
  }, [ended, finished, hasStatus]);

  const here = shown[Math.min(current, shown.length - 1)];
  const caption = ended ? (finished ? t("sharing.dive.done") : t("sharing.dive.wait")) : t(mode === "pack" ? "sharing.dive.pack" : "sharing.dive.unpack", { name: here?.name ?? "", n: Math.min(current + 1, items.length), total: items.length });
  const lane = (i: number) => `${6 + (i + 0.5) * (80 / Math.max(shown.length, 1))}%`;

  return (
    <div className="space-y-2" data-testid="dive-stage">
      <div className="dive-sea relative h-52 overflow-hidden rounded-xl border border-border">
        {shown.map((it, i) => {
          const meta = KIND_META[it.kind];
          const delay = i * step;
          const Icon = meta.icon;
          return (
            <div key={`${it.kind}:${i}`} className="absolute" style={{ left: lane(i), top: "calc(62% - 74px)", width: 62 }}>
              <div className={cn("dive-jumper relative", `dive-${meta.jump}`)} style={{ "--dive-ms": `${JUMP_MS}ms`, "--dive-delay": `${delay}ms` } as CSSProperties}>
                <span className="absolute -top-3 left-1/2 z-10 grid h-6 w-6 -translate-x-1/2 place-items-center rounded-full border border-border bg-surface shadow" style={{ color: `hsl(${meta.hue} 55% 40%)` }}>
                  <Icon size={14} aria-hidden />
                </span>
                <LoginOctopus mood="idle" hue={meta.hue} still className="octo-small h-10 w-16" />
              </div>
              <span className="dive-splash absolute left-1/2 top-[74px] h-3 w-10 -translate-x-1/2 rounded-full border-2 border-white/80" style={{ "--splash-delay": `${delay + JUMP_MS * 0.7}ms` } as CSSProperties} aria-hidden />
            </div>
          );
        })}
        <div className="dive-water pointer-events-none absolute inset-x-0 bottom-0 h-[38%]" aria-hidden>
          <svg className="dive-wave absolute -top-2 left-0 h-3 w-[200%]" viewBox="0 0 400 12" preserveAspectRatio="none">
            <path d="M0 6 Q 25 0 50 6 T 100 6 T 150 6 T 200 6 T 250 6 T 300 6 T 350 6 T 400 6 V12 H0 Z" fill="rgb(14 116 144 / 0.55)" />
          </svg>
        </div>
        {ended &&
          shown.map((it, i) =>
            it.status ? (
              <span
                key={`m${i}`}
                title={it.name}
                className={cn("dive-mark absolute bottom-3 z-10 grid h-6 w-6 place-items-center rounded-full text-white shadow", it.status === "created" ? "bg-green-600" : it.status === "skipped" ? "bg-slate-500" : "bg-red-600")}
                style={{ left: `calc(${lane(i)} + 18px)`, "--mark-delay": `${i * 60}ms` } as CSSProperties}
              >
                {it.status === "created" ? <Check size={14} aria-hidden /> : it.status === "skipped" ? <Minus size={14} aria-hidden /> : <X size={14} aria-hidden />}
              </span>
            ) : null,
          )}
        {extra > 0 && <span className="absolute right-2 top-2 rounded-full bg-surface/90 px-2 py-0.5 text-xs text-muted shadow">{t("sharing.dive.more", { count: extra })}</span>}
      </div>
      <div className="flex min-h-8 items-center justify-between gap-3 text-sm">
        <p role="status" aria-live="polite" className="flex min-w-0 items-center gap-2 text-muted">
          {(!ended || !finished) && <Loader2 size={14} className="shrink-0 animate-spin text-accent" aria-hidden />}
          <span className="truncate">{caption}</span>
        </p>
        {!ended && (
          <Button variant="ghost" onClick={() => setEnded(true)}>
            {t("sharing.dive.skip")}
          </Button>
        )}
      </div>
    </div>
  );
}
