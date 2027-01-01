// SPDX-License-Identifier: LicenseRef-ABPM

/** Wspólne dla edytorów kodu: kolorowane kawałki, podpowiedzi i zmiany tekstu. */

export interface CodeToken {
  text: string;
  kind: "keyword" | "string" | "comment" | "number" | "param" | "plain";
}

export interface CodeSuggestions {
  /** od którego znaku wstawić wybraną pozycję (do kursora) */
  from: number;
  items: string[];
}

export interface CodeEdit {
  from: number;
  to: number;
  insert: string;
}

export interface CodeProblem {
  message: string;
  line?: number | null;
  column?: number | null;
  end_column?: number | null;
  severity?: "error" | "warning";
}

/** Kawałki kodu ułożone w linie. Napis albo komentarz może ciągnąć się przez kilka linii. */
export function toLines(tokens: Iterable<CodeToken>): CodeToken[][] {
  const lines: CodeToken[][] = [[]];
  for (const { text, kind } of tokens) {
    text.split("\n").forEach((part, i) => {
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

/** Tab i Shift+Tab: spacje w miejscu kursora albo wcięcie wszystkich zaznaczonych linii. */
export function indentCode(code: string, from: number, to: number, out: boolean, step = "    "): CodeEdit {
  const start = code.lastIndexOf("\n", from - 1) + 1;
  if (!out && !code.slice(from, to).includes("\n")) return { from, to, insert: step.slice((from - start) % step.length) };
  const end = code.indexOf("\n", to);
  const stop = end < 0 ? code.length : end;
  const lines = code.slice(start, stop).split("\n");
  const cut = new RegExp(`^ {1,${step.length}}`);
  return { from: start, to: stop, insert: lines.map((l) => (out ? l.replace(cut, "") : step + l)).join("\n") };
}

/** Enter: nowa linia z tym samym wcięciem, po znaku otwierającym o poziom głębiej. */
export function newlineCode(code: string, from: number, to: number, opens: RegExp, step = "    "): CodeEdit {
  const line = code.slice(code.lastIndexOf("\n", from - 1) + 1, from);
  const indent = /^ */.exec(line)![0];
  return { from, to, insert: `\n${indent}${opens.test(line.trimEnd()) ? step : ""}` };
}
