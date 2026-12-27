// SPDX-License-Identifier: LicenseRef-ABPM
/** Lista dodatków: jedna wspólna kopia dla menu, Ustawień i ekranu dodatku. */
import { useEffect, useSyncExternalStore } from "react";
import { api } from "@/shared/api";

export type Texts = Record<string, string>;

export interface AddonMenu {
  label: string;
  /** adres pozycji menu, pod którą dodatek się pojawia (np. `/config/mcp`) */
  after?: string;
  permission?: string;
  /** `false`: pozycja na tym samym poziomie co sąsiednie (domyślnie wcięta pod `after`) */
  nested?: boolean;
  /** nazwa ikony z `ADDON_ICONS` w `shell/nav.ts` */
  icon?: string;
}

export interface Addon {
  id: string;
  name: string;
  version: string;
  description: Texts;
  menu?: AddonMenu | null;
  web: string;
  layer?: boolean;
  /** dodatek daje zdarzenia: nazwa źródła na ekranie nowej usługi wyzwalającej (np. „Urządzenie”) */
  triggers?: Texts | null;
}

export interface AvailableAddon {
  id: string;
  name: string;
  description: Texts;
  homepage: string;
}

export interface AddonList {
  installed: Addon[];
  available: AvailableAddon[];
}

const EMPTY: AddonList = { installed: [], available: [] };
let state = EMPTY;
let requested = false;
const listeners = new Set<() => void>();

export async function refreshAddons(): Promise<void> {
  requested = true;
  const data = await api<Partial<AddonList>>("/addons");
  state = { installed: data.installed ?? [], available: data.available ?? [] };
  listeners.forEach((f) => f());
}

export function resetAddons(): void {
  state = EMPTY;
  requested = false;
}

const subscribe = (f: () => void) => {
  listeners.add(f);
  return () => void listeners.delete(f);
};

export function useAddons(): AddonList {
  useEffect(() => {
    // bez dodatków (albo bez dostępu) menu zostaje zwykłe
    if (!requested) void refreshAddons().catch(() => undefined);
  }, []);
  return useSyncExternalStore(subscribe, () => state);
}
