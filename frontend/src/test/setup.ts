// SPDX-License-Identifier: LicenseRef-ABPM
import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach, vi } from "vitest";

import { resetFilterState } from "../shared/filterState";
import { setLocale } from "../shared/i18n";

// jsdom melda navigator.language = "en-US"; testy asserują polskie teksty, więc wymuszamy PL.
setLocale("pl");

// pełny przebieg obciąża wszystkie rdzenie: domyślna sekunda oczekiwania dawała losowe porażki
configure({ asyncUtilTimeout: 5000 });

// Edytor WYSIWYG (ProseMirror) mierzy zaznaczenie — jsdom nie ma układu, więc wymiary są zerowe.
const emptyRects = () => Object.assign([] as DOMRect[], { item: () => null }) as unknown as DOMRectList;
const zeroRect = () => ({ x: 0, y: 0, top: 0, left: 0, right: 0, bottom: 0, width: 0, height: 0, toJSON: () => ({}) }) as DOMRect;
for (const proto of [Range.prototype, Text.prototype] as { getClientRects?: () => DOMRectList; getBoundingClientRect?: () => DOMRect }[]) {
  proto.getClientRects ??= emptyRects;
  proto.getBoundingClientRect ??= zeroRect;
}
document.elementFromPoint ??= () => null;

afterEach(() => {
  vi.useRealTimers();
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  sessionStorage.clear();
  localStorage.clear();
  resetFilterState();
});
