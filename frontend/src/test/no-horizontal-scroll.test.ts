// SPDX-License-Identifier: LicenseRef-ABPM
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { describe, expect, it } from "vitest";

/**
 * Bramka M68 (zakaz poziomych pasków przewijania, docs/AGENT-COMMON.md §7): w kodzie źródłowym nie może pojawić się
 * `overflow-x-auto|scroll`, `overflow-auto|scroll` (obejmuje oś X) ani odpowiednik w CSS / stylu inline / DOM; każde
 * `overflow-y-auto|scroll` ma w tym samym `className` `overflow-x-hidden`; każdy `<pre>` zawija tekst.
 * Szeroką treść przesuwa się przez `EdgePanner`/`PanScroll` (`overflow-x-hidden` + strefy), tabele zamieniają się w karty,
 * bloki kodu zawijają (`whitespace-pre-wrap break-words`); przewijanie pionowe: `overflow-y-auto overflow-x-hidden`.
 *
 * Wyjątek wymaga wpisu poniżej z uzasadnieniem (ścieżka względem `src/`, z ukośnikami `/`).
 */
const ALLOWLIST: Record<string, string> = {
  // "modules/przyklad/Plik.tsx": "powód: ...",
};

/** Wprost zakazane: klasy, CSS, styl inline i API DOM, także `overlay`. */
const FORBIDDEN = new RegExp(
  [
    String.raw`overflow-x-(?:auto|scroll|overlay)`,
    String.raw`(?<![\w-])overflow-(?:auto|scroll|overlay)(?![\w-])`,
    String.raw`overflow(?:-x)?\s*:\s*(?:auto|scroll|overlay)`,
    String.raw`overflowX?\s*[:=]\s*["'](?:auto|scroll|overlay)["']`,
    String.raw`\.style\.overflowX?\s*=\s*["'](?:auto|scroll|overlay)`,
    String.raw`setProperty\(\s*["']overflow(?:-x)?["']\s*,\s*["'](?:auto|scroll|overlay)`,
  ].join("|"),
);

/** `overflow-y-auto|scroll` wymusza w CSS `overflow-x:auto` — wymagane `overflow-x-hidden` (lub `overflow-hidden`) w tym samym literale. */
const Y_SCROLL = /overflow-y-(?:auto|scroll)/g;
const X_CLOSED = /overflow-x-hidden|overflow-hidden|overflow-x-clip/;

/** Zwraca literał tekstowy (w cudzysłowach lub backtickach) obejmujący pozycję `index`. */
function literalAt(src: string, index: number): string {
  const q = Math.max(src.lastIndexOf('"', index), src.lastIndexOf("'", index), src.lastIndexOf("`", index));
  const end = src.indexOf(src[q] ?? '"', index);
  return src.slice(q + 1, end < 0 ? src.length : end);
}

export function yScrollWithoutXClosed(src: string): string[] {
  return [...src.matchAll(Y_SCROLL)].map((m) => literalAt(src, m.index ?? 0)).filter((lit) => !X_CLOSED.test(lit));
}

/** Każdy `<pre>` ma zawijać tekst: `whitespace-pre-wrap` i `break-words|break-all` (inaczej wąski ekran = poziomy pasek). */
export function preWithoutWrap(src: string): string[] {
  return [...src.matchAll(/<pre\b[^>]*>/g)].map((m) => m[0]).filter((tag) => !(tag.includes("whitespace-pre-wrap") && /break-(?:words|all)/.test(tag)));
}

const SRC = join(__dirname, "..");

function walk(dir: string, out: string[] = []): string[] {
  for (const name of readdirSync(dir)) {
    const full = join(dir, name);
    if (statSync(full).isDirectory()) {
      if (name === "tests" || name === "node_modules" || name === "test") continue;
      walk(full, out);
    } else if (/\.(tsx?|css)$/.test(name) && !/\.test\.tsx?$/.test(name)) out.push(full);
  }
  return out;
}

describe("zakaz poziomego przewijania (M68)", () => {
  const files = walk(SRC).map((f) => ({ file: f, rel: relative(SRC, f).split(sep).join("/") }));

  it("w kodzie nie ma overflow-x-auto/scroll ani overflow-auto/scroll poza listą wyjątków", () => {
    const offenders = files
      .filter(({ file, rel }) => !(rel in ALLOWLIST) && FORBIDDEN.test(readFileSync(file, "utf8")))
      .map(({ rel }) => rel);
    expect(offenders, "użyj EdgePanner/PanScroll, kart lub zawijania; wyjątek dopisz do ALLOWLIST z powodem").toEqual([]);
  });

  it("overflow-y-auto/scroll zawsze razem z overflow-x-hidden w tym samym className", () => {
    const offenders = files.filter(({ file, rel }) => !(rel in ALLOWLIST) && yScrollWithoutXClosed(readFileSync(file, "utf8")).length > 0).map(({ rel }) => rel);
    expect(offenders, "dopisz overflow-x-hidden obok overflow-y-auto (CSS inaczej wymusza poziomy pasek)").toEqual([]);
  });

  it("każdy <pre> zawija tekst (whitespace-pre-wrap + break-words)", () => {
    const offenders = files.filter(({ file }) => preWithoutWrap(readFileSync(file, "utf8")).length > 0).map(({ rel }) => rel);
    expect(offenders).toEqual([]);
  });

  it("lista wyjątków nie zawiera wpisów nieaktualnych ani bez uzasadnienia", () => {
    for (const [rel, reason] of Object.entries(ALLOWLIST)) {
      expect(reason.length, rel).toBeGreaterThan(10);
      const hit = files.find((f) => f.rel === rel);
      expect(hit, `${rel} nie istnieje`).toBeDefined();
      expect(FORBIDDEN.test(readFileSync(hit!.file, "utf8")), `${rel} już nie wymaga wyjątku`).toBe(true);
    }
  });

  it("wykrywa zakazane wzorce (test negatywny samych reguł)", () => {
    const bad = [
      'className="overflow-x-auto"',
      "overflow-auto p-6",
      "overflow-scroll",
      "overflow-x-overlay",
      "overflow-x: scroll;",
      "overflow: auto",
      "overflow: overlay",
      'style={{ overflowX: "auto" }}',
      'style={{ overflow: "scroll" }}',
      'el.style.overflowX = "scroll"',
      "el.style.overflow = 'auto'",
      "el.style.setProperty('overflow-x', 'auto')",
      'node.style.setProperty("overflow", "scroll")',
    ];
    for (const code of bad) expect(FORBIDDEN.test(code), code).toBe(true);
    const ok = ["overflow-x-hidden", "overflow-y-auto overflow-x-hidden", "overflow-hidden", "overflow: hidden", 'style={{ overflowX: "hidden" }}', "overflow-visible"];
    for (const code of ok) expect(FORBIDDEN.test(code), code).toBe(false);
    expect(yScrollWithoutXClosed('<div className="max-h-40 overflow-y-auto p-2">')).toHaveLength(1);
    expect(yScrollWithoutXClosed("<div className={cn('overflow-y-scroll', x && 'overflow-x-hidden')}>")).toHaveLength(1);
    expect(yScrollWithoutXClosed('<div className="overflow-y-auto overflow-x-hidden">')).toHaveLength(0);
    expect(yScrollWithoutXClosed('<div className="overflow-hidden overflow-y-auto">')).toHaveLength(0);
    expect(preWithoutWrap("<pre>{x}</pre>")).toHaveLength(1);
    expect(preWithoutWrap('<pre className="whitespace-pre font-mono">')).toHaveLength(1);
    expect(preWithoutWrap('<pre className="whitespace-pre-wrap font-mono">')).toHaveLength(1);
    expect(preWithoutWrap('<pre className="whitespace-pre-wrap break-words font-mono">')).toHaveLength(0);
  });
});
