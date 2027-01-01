// SPDX-License-Identifier: LicenseRef-ABPM

import { indentCode, newlineCode, toLines, type CodeEdit, type CodeSuggestions, type CodeToken } from "@/modules/design_system";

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

const TOKEN = /("""[\s\S]*?(?:"""|$)|'''[\s\S]*?(?:'''|$)|"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?)|(#[^\n]*)|([A-Za-z_]\w*)|(\d+(?:\.\d+)?)|([\s\S])/g;

function* tokens(code: string): Generator<CodeToken> {
  for (const [text, str, comment, word, number] of code.matchAll(TOKEN)) {
    yield { text, kind: str ? "string" : comment ? "comment" : number ? "number" : word && KEYWORDS.includes(word) ? "keyword" : "plain" };
  }
}

/** Kod pocięty na linie, a linie na kolorowane kawałki. */
export const highlight = (code: string): CodeToken[][] => toLines(tokens(code));

/** Podpowiedzi przy kursorze. ``forced`` (Ctrl+spacja) pokazuje je także bez wpisanego początku słowa. */
export function suggest(code: string, caret: number, inputs: string[], forced = false): CodeSuggestions {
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

/** Enter: nowa linia z tym samym wcięciem, po dwukropku o poziom głębiej. */
export const newline = (code: string, from: number, to: number): CodeEdit => newlineCode(code, from, to, /:$/);

export const indent = (code: string, from: number, to: number, out: boolean): CodeEdit => indentCode(code, from, to, out);
