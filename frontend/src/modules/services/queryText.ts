// SPDX-License-Identifier: LicenseRef-ABPM
import { indentCode, newlineCode, toLines, type CodeEdit, type CodeSuggestions, type CodeToken } from "@/modules/design_system";
import type { QueryLanguage } from "./connectors";

/** Kolory, podpowiedzi i wcięcia zapytań. O poprawności decyduje serwer, tu jest tylko wygląd. */

const SQL = (
  "SELECT FROM WHERE AND OR NOT NULL IS IN LIKE BETWEEN EXISTS AS JOIN LEFT RIGHT INNER OUTER FULL CROSS ON USING GROUP BY HAVING ORDER ASC DESC LIMIT OFFSET FETCH FIRST NEXT ROWS ROW ONLY TOP DISTINCT UNION ALL " +
  "INTERSECT EXCEPT INSERT INTO VALUES UPDATE SET DELETE MERGE WHEN MATCHED THEN CASE ELSE END WITH RETURNING OVER PARTITION COUNT SUM AVG MIN MAX COALESCE CAST LOWER UPPER TRIM ROUND TRUE FALSE"
).split(" ");
const SQL_WORDS = new Set(SQL);
const STEP = "  ";

const TOKENS: Record<QueryLanguage, RegExp> = {
  // napis, komentarz, parametr, słowo, liczba
  sql: /('(?:''|[^'])*'?)|(--[^\n]*|\/\*[\s\S]*?(?:\*\/|$))|(?<![:\w\])"'`]):([A-Za-z_]\w*)|([A-Za-z_]\w*)|(\d+(?:\.\d+)?)|[\s\S]/g,
  json: /("(?:\\.|[^"\\\n])*"?)|($^)|\{\{\s*(\w+)\s*\}\}|(true|false|null)\b|(-?\d+(?:\.\d+)?)|[\s\S]/g,
  command: /("(?:\\.|[^"\\\n])*"?|'[^'\n]*'?)|($^)|\{\{\s*(\w+)\s*\}\}|([A-Za-z_][\w.]*)|(\d+(?:\.\d+)?)|[\s\S]/g,
};

function* tokens(code: string, language: QueryLanguage): Generator<CodeToken> {
  for (const m of code.matchAll(TOKENS[language])) {
    const [text, str, comment, param, word, number] = m;
    const rest = code.slice((m.index ?? 0) + text.length);
    let kind: CodeToken["kind"] = str ? "string" : comment ? "comment" : param ? "param" : number ? "number" : "plain";
    if (str && language !== "sql" && /\{\{\s*\w+\s*\}\}/.test(str)) kind = "param";
    else if (str && language === "json" && /^\s*:/.test(rest)) kind = "keyword";
    if (word && (language === "json" || (language === "sql" ? SQL_WORDS.has(word.toUpperCase()) : !code.slice(0, m.index).trim()))) kind = "keyword";
    yield { text, kind };
  }
}

export const highlightQuery = (code: string, language: QueryLanguage): CodeToken[][] => toLines(tokens(code, language));

/** Słowa języka, nazwy tabel i kolumn oraz słowa już użyte w treści. */
export function suggestQuery(code: string, caret: number, language: QueryLanguage, words: string[], forced = false): CodeSuggestions {
  const typed = /[$A-Za-z_\u00c0-\u024f][\w$.\u00c0-\u024f]*$/.exec(code.slice(0, caret))?.[0] ?? "";
  const none = { from: caret, items: [] };
  if (!typed && !forced) return none;
  const line = code.slice(code.lastIndexOf("\n", caret - 1) + 1, caret);
  if (language === "sql" && (/--/.test(line) || (line.split("'").length - 1) % 2)) return none;
  const own = (code.slice(0, caret - typed.length) + code.slice(caret)).match(/[$A-Za-z_\u00c0-\u024f][\w$\u00c0-\u024f]{2,}/g) ?? [];
  const low = typed.toLowerCase();
  const all = [...new Set([...words, ...(language === "sql" ? SQL : []), ...own])];
  const items = all.filter((w) => w.toLowerCase().startsWith(low) && w.toLowerCase() !== low);
  return { from: caret - typed.length, items: items.slice(0, 40) };
}

export const indentQuery = (code: string, from: number, to: number, out: boolean): CodeEdit => indentCode(code, from, to, out, STEP);
export const newlineQuery = (code: string, from: number, to: number): CodeEdit => newlineCode(code, from, to, /[[{(]$/, STEP);
