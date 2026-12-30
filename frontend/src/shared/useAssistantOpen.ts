// SPDX-License-Identifier: LicenseRef-ABPM
import { useSyncExternalStore } from "react";

const subscribe = (changed: () => void) => {
  const observer = new MutationObserver(changed);
  observer.observe(document.body, { attributes: true, attributeFilter: ["data-assistant"] });
  return () => observer.disconnect();
};

/** Czy z prawej jest wysunięty czat z agentem (`AssistantPanel` zaznacza to na `body`). */
export function useAssistantOpen(): boolean {
  return useSyncExternalStore(subscribe, () => document.body.dataset.assistant === "open");
}
