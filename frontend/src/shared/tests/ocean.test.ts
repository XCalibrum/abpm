// SPDX-License-Identifier: LicenseRef-ABPM
import { DAY, DUSK, mixPalette, rgba, seeded, waterlineY } from "../ocean";

describe("ocean: pory dnia i ruch bez stanu", () => {
  it("przejście dzień → zmierzch zaczyna i kończy się dokładnie na palecie", () => {
    expect(mixPalette(DAY, DUSK, 0)).toBe(DAY);
    expect(mixPalette(DAY, DUSK, 1)).toBe(DUSK);
    const half = mixPalette(DAY, DUSK, 0.5);
    expect(half.sunX).toBeCloseTo((DAY.sunX + DUSK.sunX) / 2);
    expect(half.skyTop).toMatch(/^#[0-9a-f]{6}$/);
  });

  it("losowość jest powtarzalna, więc klatki się nie rwą", () => {
    expect(seeded(7)).toBe(seeded(7));
    expect(seeded(7)).not.toBe(seeded(8));
    expect(seeded(3)).toBeGreaterThanOrEqual(0);
    expect(seeded(3)).toBeLessThan(1);
    expect(waterlineY(120, 300, 5)).toBe(waterlineY(120, 300, 5));
    expect(Math.abs(waterlineY(120, 300, 5) - 300)).toBeLessThan(10);
  });

  it("kolor z przezroczystością", () => {
    expect(rgba("#ff8000", 0.5)).toBe("rgba(255,128,0,0.5)");
  });
});
