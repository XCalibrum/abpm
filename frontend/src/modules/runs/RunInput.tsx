// SPDX-License-Identifier: LicenseRef-ABPM
import { Markdown } from "@/shared/markdown";

type Part = { kind: "text" | "table" | "json"; body: string };

const TABLE = /```abpm-table[ \t]*\r?\n([\s\S]*?)```/g;
const EVENT = /(^|\n)(Zdarzenie [^\n]*:)\s*\n\s*([[{][\s\S]*)$/;

/** Dane wejściowe przebiegu: tekst z blokami tabel i JSON zdarzenia rozbity na części do czytelnego pokazania. */
export function splitInput(input: string): Part[] {
  let text = input;
  const parts: Part[] = [];
  const event = EVENT.exec(text);
  let json = "";
  if (event) {
    text = text.slice(0, event.index) + `${event[1]}${event[2]}`;
    try {
      json = JSON.stringify(JSON.parse(event[3] ?? ""), null, 2);
    } catch {
      json = (event[3] ?? "").trim();
    }
  }
  let last = 0;
  for (const m of text.matchAll(TABLE)) {
    const before = text.slice(last, m.index).replace(/(\n[ \t]+\d+\.[^\n]*)+\s*$/, "\n");
    if (before.trim()) parts.push({ kind: "text", body: before });
    parts.push({ kind: "table", body: m[1] ?? "" });
    last = (m.index ?? 0) + m[0].length;
  }
  const rest = text.slice(last);
  if (rest.trim()) parts.push({ kind: "text", body: rest });
  if (json) parts.push({ kind: "json", body: json });
  return parts;
}

function RowsTable({ body }: { body: string }) {
  let rows: Record<string, unknown>[] = [];
  try {
    const parsed: unknown = JSON.parse(body);
    if (Array.isArray(parsed)) rows = parsed.filter((r): r is Record<string, unknown> => typeof r === "object" && r !== null);
  } catch {
    return <pre className="whitespace-pre-wrap break-words rounded bg-raised p-2 font-mono text-xs">{body}</pre>;
  }
  const cols = [...new Set(rows.flatMap((r) => Object.keys(r)))];
  if (!cols.length) return <p className="text-xs text-muted">brak</p>;
  return (
    <div className="my-2 overflow-hidden rounded border border-border">
      <table className="w-full table-fixed break-words text-sm">
        <thead className="bg-raised text-left text-xs text-muted">
          <tr>{cols.map((c) => <th key={c} className="px-2 py-1 font-medium">{c}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-t border-border">
              {cols.map((c) => <td key={c} className="px-2 py-1">{String(r[c] ?? "")}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function RunInput({ text }: { text: string }) {
  return (
    <div>
      {splitInput(text).map((p, i) =>
        p.kind === "table" ? (
          <RowsTable key={i} body={p.body} />
        ) : p.kind === "json" ? (
          <pre key={i} className="mt-2 whitespace-pre-wrap break-words rounded bg-raised p-2 font-mono text-xs">{p.body}</pre>
        ) : (
          <Markdown key={i} text={p.body} />
        ),
      )}
    </div>
  );
}
