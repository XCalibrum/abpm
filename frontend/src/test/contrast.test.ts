// SPDX-License-Identifier: LicenseRef-ABPM
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

/** Kontrast tokenów kolorów (WCAG 2.1): tekst ≥ 4.5:1, elementy interfejsu (obramowania pól) ≥ 3:1. */
const css = readFileSync(resolve(process.cwd(), "src/index.css"), "utf-8");
/** Tokeny jednego motywu: tylko blok `:root` albo `:root.dark` (lokalne nadpisania, np. `.login-paper`, nie są motywem). */
function themeBlock(selector: string): string {
  // blok motywu może dzielić reguły z podglądem (`:root,` + `.preview-light`)
  const start = css.search(new RegExp(`^${selector.replace(/\./g, "\\.")}\\s*[,{]`, "m"));
  return css.slice(start, css.indexOf("}", start));
}
function themeTokens(selector: string): Record<string, number[]> {
  const block = themeBlock(selector);
  const out: Record<string, number[]> = {};
  for (const m of block.matchAll(/--([a-z]+):\s*(\d+)\s+(\d+)\s+(\d+);/g)) out[m[1] as string] = [Number(m[2]), Number(m[3]), Number(m[4])];
  return out;
}
const THEMES = [["jasny", themeTokens(":root")], ["ciemny", themeTokens(":root.dark")]] as const;

function luminance([r, g, b]: number[]): number {
  const lin = (c: number) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * lin(r as number) + 0.7152 * lin(g as number) + 0.0722 * lin(b as number);
}

function ratio(tokens: Record<string, number[]>, a: string, b: string): number {
  const [x, y] = [luminance(tokens[a] as number[]), luminance(tokens[b] as number[])];
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}

describe.each(THEMES)("kontrast tokenów, motyw %s", (_, tokens) => {
  const TEXT = ["text", "muted", "accent", "danger", "success", "warning"];
  const SURFACES = ["bg", "surface", "raised"];

  it.each(TEXT.flatMap((fg) => SURFACES.map((bg) => [fg, bg])))("tekst %s na %s ≥ 4.5:1", (fg, bg) => {
    expect(ratio(tokens, fg as string, bg as string)).toBeGreaterThanOrEqual(4.5);
  });

  it.each([["field", "bg"], ["field", "surface"], ["field", "raised"]])("obramowanie %s na %s ≥ 3:1", (fg, bg) => {
    expect(ratio(tokens, fg as string, bg as string)).toBeGreaterThanOrEqual(3);
  });

  it("tekst przycisku głównego (bg na accent) ≥ 4.5:1", () => {
    expect(ratio(tokens, "bg", "accent")).toBeGreaterThanOrEqual(4.5);
  });
});

/** Rodzaje bloczków na płótnie procesu (`--kind-*`): ikona, pasek i napis w obu motywach ≥ 4.5:1 na surface i raised. */
describe("kontrast kolorów rodzajów bloczków", () => {
  const theme = (block: string) => {
    const out: Record<string, number[]> = {};
    for (const m of block.matchAll(/--([a-z-]+):\s*(\d+)\s+(\d+)\s+(\d+);/g)) out[m[1] as string] = [Number(m[2]), Number(m[3]), Number(m[4])];
    return out;
  };
  // tylko bloki motywów, bez lokalnych nadpisań dalej w pliku (np. karta logowania ma własne jasne kolory)
  const [light, dark] = [themeBlock(":root"), themeBlock(":root.dark")];
  const KINDS = ["agent", "form", "object", "publish", "sub", "event", "gate", "wait", "end"];
  it.each([["jasny", theme(light)], ["ciemny", theme(dark)]] as const)("motyw %s", (_, tk) => {
    const r = (a: number[], b: number[]) => {
      const [x, y] = [luminance(a), luminance(b)];
      return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
    };
    for (const k of KINDS) {
      const fg = tk[`kind-${k}`];
      expect(fg, k).toBeDefined();
      for (const bg of ["surface", "raised"]) expect(r(fg as number[], tk[bg] as number[]), `${k} na ${bg}`).toBeGreaterThanOrEqual(4.5);
      // napis „Start” na kółku zdarzenia: tło strony na kolorze rodzaju
      expect(r(tk.bg as number[], fg as number[]), `bg na ${k}`).toBeGreaterThanOrEqual(4.5);
    }
  });
});
