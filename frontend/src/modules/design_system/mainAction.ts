// SPDX-License-Identifier: LicenseRef-ABPM
import type { LucideIcon } from "lucide-react";
import { createContext } from "react";

/** Główna akcja elementu listy (np. „Uruchom” procesu): wyróżniony przycisk na kafelku i w tabeli. */
export interface MainAction {
  /** krótki napis przycisku */
  text: string;
  /** nazwa elementu w dostępnej nazwie przycisku („Uruchom: nazwa”) */
  name?: string;
  /** cała dostępna nazwa, gdy inna niż „napis: nazwa” */
  label?: string;
  icon: LucideIcon;
  /** przejście do widoku albo `onClick` */
  to?: string;
  onClick?: () => void;
  disabled?: boolean;
  title?: string;
}

/** Łączy `TileActions` z kafelkiem: zgłasza edycję i wie, czy ołówek u góry jest jeszcze potrzebny. */
export const MainActionContext = createContext<{ to?: string; own: boolean; register: (to: string, name: string) => void } | null>(null);
