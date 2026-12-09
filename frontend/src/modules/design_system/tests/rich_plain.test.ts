// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import { plainChars } from "../RichTextField";

describe("plainChars", () => {
  it("przywraca znaki zakodowane przez serializer", () => {
    expect(plainChars("https://a.test/x\\_y\\_z?a=1&amp;b=2")).toBe("https://a.test/x_y_z?a=1&b=2");
    expect(plainChars("kwota &lt; 5 i &gt; 2 {{pole\\_a}}")).toBe("kwota < 5 i > 2 {{pole_a}}");
  });

  it("nie rusza kodu ani tego, co przy odczycie zmieniłoby znaczenie", () => {
    for (const md of ["`a &amp; b\\_c`", "```\nx &lt; y\n```", "&gt; to nie cytat", "&amp;lt;", "a\\_ \\_b"]) {
      expect(plainChars(md)).toBe(md);
    }
    expect(plainChars("&lt;br&gt; tekst")).toBe("&lt;br> tekst");
  });
});
