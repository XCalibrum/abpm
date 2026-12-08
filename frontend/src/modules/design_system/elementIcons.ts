// SPDX-License-Identifier: LicenseRef-ABPM
import { useSyncExternalStore } from "react";
import { api } from "@/shared/api";

/** Element, który może mieć własną ikonę: rodzaj (np. `agent`, `service`) i id. */
export interface IconOwner {
  kind: string;
  id: string;
}

/** Kadr zapisany przy ikonie: przesunięcie środka obrazu (ułamek boku ramki), powiększenie, obrót i tło. */
export interface IconCrop {
  x: number;
  y: number;
  zoom: number;
  rotate: 0 | 90 | 180 | 270;
  background: IconBackground;
}
export type IconBackground = "none" | "light" | "dark";

export const DEFAULT_CROP: IconCrop = { x: 0, y: 0, zoom: 1, rotate: 0, background: "none" };

// Jedna mapa wersji na całą aplikację: `rodzaj:id` → znacznik zmiany. Adres obrazu zawiera wersję,
// więc przeglądarka trzyma obraz w pamięci podręcznej, a po zmianie pobiera nowy.
let versions: Record<string, number> = {};
let loading: Promise<void> | null = null;
let loaded = false;
const listeners = new Set<() => void>();

function emit() {
  for (const l of listeners) l();
}

/** Wczytuje mapę ikon (raz, chyba że `force`). Błąd sieci zostawia ikony domyślne. */
export function loadIcons(force = false): Promise<void> {
  if (loading && !force) return loading;
  if (loaded && !force) return Promise.resolve();
  loading = api<Record<string, number>>("/icons")
    .then((v) => {
      versions = v ?? {};
      loaded = true;
      emit();
    })
    .catch(() => {
      // bez mapy kafelki pokazują ikony domyślne, kolejna próba dopiero przy wymuszeniu
      loaded = true;
    })
    .finally(() => {
      loading = null;
    });
  return loading;
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  if (!loaded) void loadIcons();
  return () => listeners.delete(listener);
}

const keyOf = (o: IconOwner) => `${o.kind}:${o.id}`;

export function iconUrl(o: IconOwner, version: number): string {
  return `/api/icons/${encodeURIComponent(o.kind)}/${encodeURIComponent(o.id)}?v=${version}`;
}

/** Adres własnej ikony elementu albo `null` (wtedy ikona domyślna). */
export function useElementIcon(owner: IconOwner | null | undefined): string | null {
  const version = useSyncExternalStore(
    subscribe,
    () => (owner ? versions[keyOf(owner)] : undefined),
    () => undefined,
  );
  return owner && version ? iconUrl(owner, version) : null;
}

/** Po zapisie albo usunięciu: od razu nowa wersja w mapie (bez czekania na ponowne wczytanie). */
export function setIconVersion(owner: IconOwner, version: number | null) {
  const next = { ...versions };
  if (version) next[keyOf(owner)] = version;
  else delete next[keyOf(owner)];
  versions = next;
  emit();
}

/** Tylko testy: czysty stan magazynu. */
export function resetIconsForTests(initial: Record<string, number> = {}, isLoaded = true) {
  versions = initial;
  loaded = isLoaded;
  loading = null;
  emit();
}
