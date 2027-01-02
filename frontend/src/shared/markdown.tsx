// SPDX-License-Identifier: LicenseRef-ABPM
import { Fragment, useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useInRouterContext } from "react-router-dom";

/**
 * Bezpieczny, mały renderer Markdown dla odpowiedzi agentów (bez `innerHTML`):
 * nagłówki, akapity, listy, tabele `| a | b |`, bloki kodu, **pogrubienie**, `kod`, [link](adres), gołe adresy
 * i obrazy `![opis](/api/artifacts/id/preview)` albo `![opis](/api/files/id)` (obraz spoza XBPM staje się zwykłym
 * linkiem). Adres `/api/…` w zwykłym linku to pobranie pliku, nie ekran aplikacji.
 * Linki http(s) otwierają się w nowej karcie bez dostępu do okna XBPM, a odnośniki do ekranów XBPM
 * (`[nazwa](/agents/id)`, adres od jednego ukośnika) prowadzą wewnątrz aplikacji.
 */

// adres wewnętrzny zaczyna się od jednego ukośnika; „//” i „/\” przeglądarka czyta jako inny serwer (otwarte przekierowanie)
// obraz `![opis](adres)`: tylko podgląd wyniku agenta (`/api/artifacts/<id>/preview`) i plik z XBPM (`/api/files/<id>`,
// np. z narzędzia dodatku) jest wstawiany jako <img>;
// obraz z internetu zostaje linkiem, bo automatyczne pobranie cudzego adresu pozwalałoby wyciec dane (np. z wstrzykniętego polecenia)
// nazwa pliku z katalogu roboczego (`![wykres](wykres.png)`, `[raport](raport.pdf)`) działa tylko, gdy czat zna wyniki uruchomienia
const INLINE = /(!\[[^\]]*\]\((?:\/api\/artifacts\/[\w-]+\/preview|\/api\/files\/[\w-]+|https?:\/\/[^)\s\\]+|[\w.][^)\s\\:]*)\)|\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\((?:(?:https?:\/\/|\/(?![/\\]))[^)\s\\]+|[\w.][^)\s\\:]*)\)|https?:\/\/[^\s<>"'`)\]\\]+)/g;

/** Plik wyniku uruchomienia, do którego agent może się odwołać nazwą lub ścieżką z katalogu roboczego. */
export type ResultFile = { id: string; name: string; location: string };

const IMAGE_FILE = /\.(png|jpe?g|gif|webp|svg)$/i;

function findFile(files: ResultFile[], ref: string): ResultFile | undefined {
  const path = ref.replace(/^\.\//, "");
  return files.find((f) => f.location === path) ?? files.find((f) => f.name === path);
}

function link(href: string, label: string, key: number) {
  const clean = href.replace(/[.,;:!?]+$/, "");
  return (
    <a key={key} href={clean} target="_blank" rel="noopener noreferrer" className="break-all link">
      {label === href ? clean : label}
    </a>
  );
}

function InternalLink({ to, label }: { to: string; label: string }) {
  const inRouter = useInRouterContext();
  const cls = "link";
  return inRouter ? (
    <Link to={to} className={cls}>
      {label}
    </Link>
  ) : (
    <a href={to} className={cls}>
      {label}
    </a>
  );
}

export function inline(text: string, files: ResultFile[] = []): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  let key = 0;
  for (const m of text.matchAll(INLINE)) {
    const token = m[0];
    const at = m.index ?? 0;
    if (at > last) out.push(text.slice(last, at));
    if (token.startsWith("![")) {
      const close = token.indexOf("](");
      const alt = token.slice(2, close);
      const src = token.slice(close + 2, -1);
      const file = /^(https?:|\/)/.test(src) ? undefined : findFile(files, src);
      const img = (href: string) => <img key={key++} src={href} alt={alt} className="my-1 max-h-96 max-w-full rounded-md border border-border bg-white object-contain" />;
      if (src.startsWith("/")) out.push(img(src));
      else if (file && IMAGE_FILE.test(file.name)) out.push(img(`/api/artifacts/${file.id}/preview`));
      else if (file) out.push(<a key={key++} href={`/api/artifacts/${file.id}/download`} className="link">{alt || file.name}</a>);
      else if (/^https?:/.test(src)) out.push(link(src, alt || src, key++));
      else out.push(alt || src);
    } else if (token.startsWith("**")) out.push(<strong key={key++}>{token.slice(2, -2)}</strong>);
    else if (token.startsWith("`")) out.push(<code key={key++} className="rounded bg-raised px-1 font-mono text-[0.85em]">{token.slice(1, -1)}</code>);
    else if (token.startsWith("[")) {
      const close = token.indexOf("](");
      const href = token.slice(close + 2, -1);
      const label = token.slice(1, close);
      if (href.startsWith("/api/files/")) out.push(<a key={key++} href={href} className="link">{label}</a>);
      else if (href.startsWith("/")) out.push(<InternalLink key={key++} to={href} label={label} />);
      else if (/^https?:/.test(href)) out.push(link(href, label, key++));
      else {
        const file = findFile(files, href);
        out.push(file ? <a key={key++} href={`/api/artifacts/${file.id}/download`} className="link">{label}</a> : label);
      }
    } else {
      out.push(link(token, token, key++));
      const trailing = token.match(/[.,;:!?]+$/)?.[0];
      if (trailing) out.push(trailing);
    }
    last = at + token.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

/** Komórki wiersza tabeli: `|` rozdziela, `\|` i `|` wewnątrz `kodu` to zwykły znak. */
function cells(line: string): string[] {
  const parts = line.trim().match(/(?:\\\||`[^`]*`|[^|])+|\|/g) ?? [];
  const out = [""];
  for (const part of parts) {
    if (part === "|") out.push("");
    else out[out.length - 1] += part.replace(/\\\|/g, "|");
  }
  // skrajne kreski wiersza nie tworzą pustych kolumn
  if (parts[0] === "|") out.shift();
  if (parts.length > 1 && parts[parts.length - 1] === "|") out.pop();
  return out.map((c) => c.trim());
}

const ALIGN = { left: "text-left", center: "text-center", right: "text-right" };

/** Wyrównanie kolumn, jeśli od wiersza `i` zaczyna się tabela (nagłówek i linia `|---|:--:|`), inaczej null. */
function tableStart(lines: string[], i: number): (keyof typeof ALIGN)[] | null {
  const head = lines[i] ?? "";
  const rule = (lines[i + 1] ?? "").trim();
  if (!head.includes("|") || !rule.includes("|")) return null;
  const marks = cells(rule);
  if (!marks.every((m) => /^:?-+:?$/.test(m)) || marks.length !== cells(head).length) return null;
  return marks.map((m) => (!m.endsWith(":") ? "left" : m.startsWith(":") ? "center" : "right"));
}

/** Tabela z odpowiedzi agenta. Gdy na kolumnę brakuje miejsca, wiersze zamieniają się w karty (bez przewijania w poziomie). */
function MdTable({ head, rows, align, files }: { head: string[]; rows: string[][]; align: (keyof typeof ALIGN)[]; files: ResultFile[] }) {
  const box = useRef<HTMLDivElement>(null);
  const [cards, setCards] = useState(false);
  useEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const watch = new ResizeObserver(() => setCards(el.clientWidth > 0 && el.clientWidth < head.length * 100));
    watch.observe(el);
    return () => watch.disconnect();
  }, [head.length]);
  // długi ciąg bez spacji (adres, identyfikator) może się łamać w dowolnym miejscu, zwykłe słowa zostają całe
  const wrap = (c: string) => (cards || /\S{25}/.test(c) ? "[overflow-wrap:anywhere]" : "break-words");
  return (
    <div ref={box}>
      <table className={cards ? "block w-full" : "w-full border-collapse"}>
        <thead className={cards ? "hidden" : "bg-raised"}>
          <tr>
            {head.map((c, j) => (
              <th key={j} className={`border border-border px-2 py-1 align-top font-semibold ${ALIGN[align[j] ?? "left"]} ${wrap(c)}`}>
                {inline(c, files)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className={cards ? "block space-y-2" : undefined}>
          {rows.map((row, r) => (
            <tr key={r} className={cards ? "block rounded-md border border-border py-1" : undefined}>
              {head.map((label, j) => (
                <td
                  key={j}
                  data-label={label.replace(/\*\*|`/g, "")}
                  className={`${cards ? "block px-2 py-0.5 before:block before:text-xs before:text-muted before:content-[attr(data-label)]" : `border border-border px-2 py-1 align-top ${ALIGN[align[j] ?? "left"]}`} ${wrap(row[j] ?? "")}`}
                >
                  {inline(row[j] ?? "", files)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Markdown({ text, files = [] }: { text: string; files?: ResultFile[] }) {
  const blocks: ReactNode[] = [];
  const lines = text.replace(/\r\n/g, "\n").split("\n");
  let i = 0;
  let key = 0;
  while (i < lines.length) {
    const line = lines[i] ?? "";
    if (line.startsWith("```")) {
      const code: string[] = [];
      i += 1;
      while (i < lines.length && !(lines[i] ?? "").startsWith("```")) code.push(lines[i++] ?? "");
      i += 1;
      blocks.push(
        <pre key={key++} className="overflow-x-hidden whitespace-pre-wrap break-words rounded-md bg-raised p-2 font-mono text-xs">
          {code.join("\n")}
        </pre>,
      );
      continue;
    }
    const heading = line.match(/^(#{1,4})\s+(.*)$/);
    if (heading) {
      blocks.push(
        <p key={key++} className="font-semibold">
          {inline(heading[2] ?? "", files)}
        </p>,
      );
      i += 1;
      continue;
    }
    const bullet = /^\s*[-*]\s+/;
    const numbered = /^\s*\d+[.)]\s+/;
    if (bullet.test(line) || numbered.test(line)) {
      const ordered = numbered.test(line);
      const items: string[] = [];
      while (i < lines.length && (ordered ? numbered : bullet).test(lines[i] ?? "")) items.push((lines[i++] ?? "").replace(ordered ? numbered : bullet, ""));
      const List = ordered ? "ol" : "ul";
      blocks.push(
        <List key={key++} className={ordered ? "list-decimal space-y-0.5 pl-5" : "list-disc space-y-0.5 pl-5"}>
          {items.map((item, j) => (
            <li key={j}>{inline(item, files)}</li>
          ))}
        </List>,
      );
      continue;
    }
    if (!line.trim()) {
      i += 1;
      continue;
    }
    const align = tableStart(lines, i);
    if (align) {
      const head = cells(line);
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length && (lines[i] ?? "").includes("|")) rows.push(cells(lines[i++] ?? ""));
      blocks.push(<MdTable key={key++} head={head} rows={rows} align={align} files={files} />);
      continue;
    }
    const para: string[] = [];
    while (i < lines.length && (lines[i] ?? "").trim() && !/^(#{1,4}\s|```|\s*[-*]\s|\s*\d+[.)]\s)/.test(lines[i] ?? "") && !tableStart(lines, i)) para.push(lines[i++] ?? "");
    blocks.push(
      <p key={key++} className="break-words">
        {para.map((p, j) => (
          <Fragment key={j}>
            {j > 0 && <br />}
            {inline(p, files)}
          </Fragment>
        ))}
      </p>,
    );
  }
  return <div className="space-y-2 text-sm leading-relaxed">{blocks}</div>;
}
