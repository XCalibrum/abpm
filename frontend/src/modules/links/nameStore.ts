// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Nazwy elementów znane w tej karcie przeglądarki (tylko w pamięci). Prośby o nazwy z jednej chwili idą jedną paczką
 * (`GET /api/links`). Czego serwer nie pokaże (brak dostępu), zostaje w adresie jako pełny identyfikator.
 */
import { api, ApiError } from "@/shared/api";
import type { Kind } from "./routes";
import { slug, type Names, type PendingRef, type Ref } from "./translate";

export interface Item {
  id: string;
  kind: Kind;
  name: string;
  short: string;
  editable: boolean;
  parents: Record<string, string>;
}

const BATCH = 50;
const RETRY_MS = [500, 1000, 2000, 4000, 8000];

const key = (kind: Kind, id: string) => `${kind}:${id}`;

export class NameStore implements Names {
  private items = new Map<string, Item>();
  /** skrót (albo identyfikator) → pełny identyfikator; nie znika przy odświeżaniu nazw, żeby stare adresy działały */
  private ids = new Map<string, string>();
  private stale = new Set<string>();
  private hidden = new Set<string>();
  private failures = new Set<string>();
  private queue = new Set<string>();
  private busy = new Set<string>();
  private user: string | undefined;
  private owner: string | undefined;
  private listeners = new Set<() => void>();
  private scheduled = false;
  private revision = 0;

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };

  version = () => this.revision;

  private changed() {
    this.revision += 1;
    this.listeners.forEach((l) => l());
  }

  segment(kind: Kind, id: string): string | null {
    const item = this.items.get(key(kind, id));
    if (!item) return null;
    const name = slug(item.name);
    return name ? `${name}-${item.short}` : item.short;
  }

  editable(kind: Kind, id: string) {
    return this.items.get(key(kind, id))?.editable;
  }

  parent(kind: Kind, id: string, param: string) {
    return this.items.get(key(kind, id))?.parents[param];
  }

  id(kind: Kind, ref: string) {
    return this.ids.get(key(kind, ref));
  }

  /** Kto pyta: nazwy innej osoby nie zostają w pamięci. */
  setUser(userId: string | undefined) {
    this.user = userId;
    if (userId && this.owner && this.owner !== userId) {
      this.items.clear();
      this.ids.clear();
      this.stale.clear();
      this.hidden.clear();
      this.failures.clear();
      this.changed();
    }
    if (userId) this.owner = userId;
    this.schedule();
  }

  /** Adres chce nazwę elementu (wołane w trakcie renderu, więc samo niczego nie zmienia). */
  want = ({ kind, id }: Ref) => {
    const k = key(kind, id);
    if (this.busy.has(k) || this.hidden.has(k) || (this.items.has(k) && !this.stale.has(k))) return;
    this.queue.add(k);
    this.schedule();
  };

  /** Po zapisie nazwy mogły się zmienić: przy następnej okazji pytamy jeszcze raz. */
  markStale() {
    this.items.forEach((_, k) => this.stale.add(k));
    this.hidden.clear();
  }

  private schedule() {
    if (this.scheduled || !this.user || this.queue.size === 0) return;
    this.scheduled = true;
    setTimeout(() => void this.flush(), 0);
  }

  private async flush() {
    this.scheduled = false;
    if (!this.user) return;
    const batch = [...this.queue].slice(0, BATCH);
    batch.forEach((k) => {
      this.queue.delete(k);
      this.busy.add(k);
    });
    try {
      const query = batch.map((k) => `ref=${encodeURIComponent(k)}`).join("&");
      const { items } = await api<{ items: Record<string, Item> }>(`/links?${query}`);
      let changed = false;
      for (const k of batch) {
        this.stale.delete(k);
        const item = items?.[k];
        if (item) changed = this.learn(item) || changed;
        else {
          this.hidden.add(k);
          changed = this.items.delete(k) || changed;
        }
      }
      if (changed) this.changed();
    } catch {
      /* adres z pełnym identyfikatorem działa bez nazwy */
    } finally {
      batch.forEach((k) => this.busy.delete(k));
      this.schedule();
    }
  }

  private learn(item: Item, ref?: string): boolean {
    const k = key(item.kind, item.id);
    const before = JSON.stringify(this.items.get(k));
    this.items.set(k, item);
    this.ids.set(key(item.kind, item.short), item.id);
    this.ids.set(key(item.kind, item.id), item.id);
    if (ref) this.ids.set(key(item.kind, ref), item.id);
    return before !== JSON.stringify(item);
  }

  failed({ kind, ref }: PendingRef) {
    return this.failures.has(key(kind, ref));
  }

  forgetFailures() {
    if (this.failures.size === 0) return;
    this.failures.clear();
    this.changed();
  }

  /** Rozwiązuje skrót z adresu. 404 = nie ma takiej strony, inne błędy = ponawiamy. Zwraca funkcję przerywającą. */
  resolve({ kind, ref }: PendingRef): () => void {
    let stopped = false;
    let timer: number | undefined;
    const load = (attempt: number) => {
      api<Item>(`/links/${kind}/${ref}`).then(
        (item) => {
          if (stopped) return;
          this.learn(item, ref);
          this.changed();
        },
        (e: unknown) => {
          if (stopped) return;
          if (e instanceof ApiError && e.status === 404) {
            this.failures.add(key(kind, ref));
            this.changed();
          } else if (!(e instanceof ApiError && e.status === 401)) {
            timer = window.setTimeout(() => load(attempt + 1), RETRY_MS[Math.min(attempt, RETRY_MS.length - 1)]);
          }
        },
      );
    };
    load(0);
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }
}
