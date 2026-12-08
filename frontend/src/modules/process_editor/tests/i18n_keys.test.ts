// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";

import { hasKey, t } from "../../../shared/i18n";
import { STEP_KINDS } from "../processApi";

describe("klucze tłumaczeń rodzajów kroków", () => {
  it.each(STEP_KINDS)("rodzaj %s ma nazwę i podtytuł w palecie (nie surowy klucz)", (kind) => {
    for (const key of [`process.kind.${kind}`, `process.palette.who.${kind}`]) {
      expect(hasKey(key), key).toBe(true);
      expect(t(key)).not.toMatch(/^[a-z_]+\.[a-z_.]+$/);
    }
  });
});
