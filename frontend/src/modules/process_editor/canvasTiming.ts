// SPDX-License-Identifier: LicenseRef-ABPM
/** Czasy i modele nakładane na schemat w podglądzie przebiegu. Liczy je moduł `runs`, schemat tylko pokazuje. */

export interface StepTime {
  ms: number;
  /** ile razy krok się wykonał (pętla, poprawki) */
  rounds: number;
  /** w wybranej chwili czeka na człowieka albo zdarzenie */
  waiting: boolean;
  /** czas człowieka (zadanie, akceptacja) */
  human: boolean;
  /** krok obejmuje inne (Rozdziel, Pętla), więc nie porównuje się go z pozostałymi */
  container: boolean;
}

export interface CanvasTiming {
  steps: Record<string, StepTime>;
  /** przerwa na przewodzie (ms) */
  edges: Record<string, number>;
  /** modele, które pracowały w puli */
  pools: Record<string, string[]>;
  /** czas najdłuższego kroku: miara paska udziału */
  longest: number;
  format: (ms: number) => string;
  waited: (ms: number) => string;
}

export interface StepTimeView {
  text: string;
  /** 0..1 względem najdłuższego kroku, `null` = bez paska */
  share: number | null;
  waiting: boolean;
  human: boolean;
}

/** Czas karty kroku; zwinięta grupa pokazuje sumę swoich kroków. */
export function stepTime(timing: CanvasTiming, ids: string[]): StepTimeView | undefined {
  const found = ids.flatMap((id) => (timing.steps[id] ? [timing.steps[id]!] : []));
  if (!found.length) return undefined;
  const ms = found.reduce((n, s) => n + s.ms, 0);
  const rounds = Math.max(...found.map((s) => s.rounds));
  const share = found.some((s) => s.container) || !timing.longest ? null : Math.min(1, ms / timing.longest);
  return { text: rounds > 1 ? `${timing.format(ms)} · ×${rounds}` : timing.format(ms), share, waiting: found.some((s) => s.waiting), human: found.some((s) => s.human) };
}
