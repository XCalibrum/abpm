// SPDX-License-Identifier: LicenseRef-ABPM

/** Czyste operacje na kodzie kroku „Skrypt”: kolorowanie, podpowiedzi i wcięcia. */

const KEYWORDS = ["def", "return", "if", "elif", "else", "for", "in", "not", "and", "or", "break", "continue", "pass", "lambda", "True", "False", "None"];
const BUILTINS = [
  "abs", "all", "any", "bool", "dict", "dir", "enumerate", "fail", "float", "getattr", "hasattr", "hash", "int",
  "json.decode", "json.encode", "len", "list", "max", "min", "print", "range", "repr", "reversed", "round", "sorted",
  "str", "tuple", "type", "zip",
];
/** metody słowników, list i napisów, po kropce */
const METHODS = [
  "append", "clear", "count", "elems", "endswith", "extend", "find", "format", "get", "index", "insert", "isdigit", "items",
  "join", "keys", "lower", "lstrip", "partition", "pop", "popitem", "remove", "replace", "rfind", "rsplit", "rstrip",
  "setdefault", "split", "splitlines", "startswith", "strip", "title", "update", "upper", "values",
];
const INDENT = "    ";

export interface Token {
  text: string;
  kind: "keyword" | "string" | "comment" | "number" | "plain";
}

const TOKEN = /("""[\s\S]*?(?:"""|$)|'''[\s\S]*?(?:'''|$)|"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?)|(#[^\n]*)|([A-Za-z_]\w*)|(\d+(?:\.\d+)?)|([\s\S])/g;

/** Kod pocięty na linie, a linie na kolorowane kawałki (napis może ciągnąć się przez kilka linii). */
export function highlight(code: string): Token[][] {
  const lines: Token[][] = [[]];
  for (const [, str, comment, word, number, other] of code.matchAll(TOKEN)) {
    const kind: Token["kind"] = str ? "string" : comment ? "comment" : number ? "number" : word && KEYWORDS.includes(word) ? "keyword" : "plain";
    (str ?? comment ?? word ?? number ?? other ?? "").split("\n").forEach((part, i) => {
      if (i) lines.push([]);
      const line = lines[lines.length - 1]!;
      const last = line[line.length - 1];
      if (!part) return;
      if (last && last.kind === kind) last.text += part;
      else line.push({ text: part, kind });
    });
  }
  return lines;
}

export interface Suggestions {
  /** od którego znaku wstawić wybraną pozycję (do kursora) */
  from: number;
  items: string[];
}

/** Podpowiedzi przy kursorze. ``forced`` (Ctrl+spacja) pokazuje je także bez wpisanego początku słowa. */
export function suggest(code: string, caret: number, inputs: string[], forced = false): Suggestions {
  const before = code.slice(0, caret);
  const line = before.slice(before.lastIndexOf("\n") + 1);
  const key = /\bdata(?:\[|\.get\()(["']?)([\w]*)$/.exec(line);
  if (key) {
    const [, quote = "", typed = ""] = key;
    const items = inputs.filter((n) => n.startsWith(typed) && !(quote && n === typed)).map((n) => (quote ? n : `"${n}"`));
    return { from: caret - typed.length, items };
  }
  if (/^[^"']*#/.test(line) || (line.split('"').length - 1) % 2 || (line.split("'").length - 1) % 2) return { from: caret, items: [] };
  const word = /[A-Za-z_][\w.]*$/.exec(line)?.[0] ?? "";
  const dot = word.lastIndexOf(".");
  if (dot >= 0 && !word.startsWith("json.")) {
    const typed = word.slice(dot + 1);
    return { from: caret - typed.length, items: METHODS.filter((m) => m.startsWith(typed) && m !== typed) };
  }
  if (!word && !forced) return { from: caret, items: [] };
  const own = (code.slice(0, caret - word.length) + code.slice(caret)).match(/[A-Za-z_]\w{2,}/g) ?? [];
  const all = [...new Set([...KEYWORDS, ...BUILTINS, "data", ...own])];
  return { from: caret - word.length, items: all.filter((w) => w.startsWith(word) && w !== word).sort().slice(0, 50) };
}

export interface Edit {
  from: number;
  to: number;
  insert: string;
}

/** Enter: nowa linia z tym samym wcięciem, po dwukropku o poziom głębiej. */
export function newline(code: string, from: number, to: number): Edit {
  const line = code.slice(code.lastIndexOf("\n", from - 1) + 1, from);
  const indent = /^ */.exec(line)![0];
  return { from, to, insert: `\n${indent}${line.trimEnd().endsWith(":") ? INDENT : ""}` };
}

/** Tab i Shift+Tab: spacje w miejscu kursora albo wcięcie wszystkich zaznaczonych linii. */
export function indent(code: string, from: number, to: number, out: boolean): Edit {
  const start = code.lastIndexOf("\n", from - 1) + 1;
  if (!out && !code.slice(from, to).includes("\n")) return { from, to, insert: INDENT.slice((from - start) % 4) };
  const end = code.indexOf("\n", to);
  const stop = end < 0 ? code.length : end;
  const lines = code.slice(start, stop).split("\n");
  return { from: start, to: stop, insert: lines.map((l) => (out ? l.replace(/^ {1,4}/, "") : INDENT + l)).join("\n") };
}
