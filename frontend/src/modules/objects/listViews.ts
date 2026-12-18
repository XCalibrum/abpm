// SPDX-License-Identifier: LicenseRef-ABPM
/** Widoki list rekordów: typ z API i pamięć ostatnio wybranego widoku w przeglądarce. */
import type { FilterGroup } from "@/modules/design_system";
import { savedLocally } from "@/shared/saveStatus";

export interface ListView {
  id: string;
  name: string;
  columns: string[];
  filters: FilterGroup;
  run_action: boolean;
}

export const PAGE_SIZES = ["25", "50", "100"];

const read = (key: string): string => {
  try {
    return localStorage.getItem(key) ?? "";
  } catch {
    return "";
  }
};

const write = (key: string, value: string) => {
  try {
    localStorage.setItem(key, value);
    savedLocally();
  } catch {
    /* pamięć przeglądarki niedostępna: wybór tylko do odświeżenia */
  }
};

export const lastView = (objectId: string) => read(`abpm.listview.${objectId}`);
export const rememberView = (objectId: string, viewId: string) => write(`abpm.listview.${objectId}`, viewId);
export const pageSize = () => (PAGE_SIZES.includes(read("abpm.records.page_size")) ? read("abpm.records.page_size") : PAGE_SIZES[0]!);
export const rememberPageSize = (size: string) => write("abpm.records.page_size", size);
