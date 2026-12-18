// SPDX-License-Identifier: LicenseRef-ABPM
import { useEffect, useState } from "react";
import { api } from "@/shared/api";
import type { AgentSpec } from "./agentsApi";

export const ACCESSORIES = ["none", "glasses", "hat", "headphones", "bowtie"] as const;
export const EYES = ["normal", "sleepy", "star"] as const;

export type OctopusAccessory = (typeof ACCESSORIES)[number];
export type OctopusEyes = (typeof EYES)[number];
export type Runtime = AgentSpec["runtime"];

/** Wygląd ośmiornicy ustawiany raz dla wykonawcy (CLI) i wspólny dla wszystkich jego agentów. */
export interface OctopusLook {
  accessory: OctopusAccessory;
  eyes: OctopusEyes;
}

export const DEFAULT_LOOK: OctopusLook = { accessory: "none", eyes: "normal" };
export const RUNTIME_LIST: Runtime[] = ["claude-cli", "copilot-cli", "cursor-cli", "openai-compatible"];

export type OctopusLooks = Record<Runtime, OctopusLook>;

export const lookKey = (runtime: Runtime, part: keyof OctopusLook) => `ui.octopus.${runtime}.${part}`;

const pick = <T extends string>(list: readonly T[], value: unknown, fallback: T): T => (list.includes(value as T) ? (value as T) : fallback);

/** Wygląd wykonawcy z listy ustawień (`/settings`); brak lub zła wartość to wygląd domyślny. */
export function looksFromSettings(items: { key: string; value: unknown }[]): OctopusLooks {
  const value = (key: string) => items.find((i) => i.key === key)?.value;
  const out = {} as OctopusLooks;
  for (const rt of RUNTIME_LIST) {
    out[rt] = { accessory: pick(ACCESSORIES, value(lookKey(rt, "accessory")), "none"), eyes: pick(EYES, value(lookKey(rt, "eyes")), "normal") };
  }
  return out;
}

export function lookOf(looks: Partial<OctopusLooks> | null | undefined, runtime: string | undefined): OctopusLook {
  return looks?.[runtime as Runtime] ?? DEFAULT_LOOK;
}

/** Wygląd ośmiornic wszystkich wykonawców, pobrany raz przy montowaniu (strona agenta, Zatoka, czat). */
export function useOctopusLooks(): OctopusLooks | null {
  const [looks, setLooks] = useState<OctopusLooks | null>(null);
  useEffect(() => {
    let alive = true;
    api<{ items: { key: string; value: unknown }[] }>("/settings").then(
      (r) => alive && setLooks(looksFromSettings(r.items)),
      () => undefined,
    );
    return () => {
      alive = false;
    };
  }, []);
  return looks;
}
