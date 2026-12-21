// SPDX-License-Identifier: LicenseRef-ABPM
import { Fragment, type ReactNode } from "react";
import { Link, useInRouterContext } from "react-router-dom";

/**
 * Bezpieczny, mały renderer Markdown dla odpowiedzi agentów (bez `innerHTML`):
 * nagłówki, akapity, listy, bloki kodu, **pogrubienie**, `kod`, [link](adres), gołe adresy
 * i obrazy `![opis](/api/artifacts/id/preview)` (obraz spoza XBPM staje się zwykłym linkiem).
 * Linki http(s) otwierają się w nowej karcie bez dostępu do okna XBPM, a odnośniki do ekranów XBPM
 * (`[nazwa](/agents/id)`, adres od jednego ukośnika) prowadzą wewnątrz aplikacji.
 */

// adres wewnętrzny zaczyna się od jednego ukośnika; „//” i „/\” przeglądarka czyta jako inny serwer (otwarte przekierowanie)
// obraz `![opis](adres)`: tylko podgląd wyniku agenta (`/api/artifacts/<id>/preview`) jest wstawiany jako <img>;
// obraz z internetu zostaje linkiem, bo automatyczne pobranie cudzego adresu pozwalałoby wyciec dane (np. z wstrzykniętego polecenia)
const INLINE = /(!\[[^\]]*\]\((?:\/api\/artifacts\/[\w-]+\/preview|https?:\/\/[^)\s\\]+)\)|\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\((?:https?:\/\/|\/(?![/\\]))[^)\s\\]+\)|https?:\/\/[^\s<>"'`)\]\\]+)/g;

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

export function inline(text: string): ReactNode[] {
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
      out.push(
        src.startsWith("/") ? (
          <img key={key++} src={src} alt={alt} className="my-1 max-h-96 max-w-full rounded-md border border-border bg-white object-contain" />
        ) : (
          link(src, alt || src, key++)
        ),
      );
    } else if (token.startsWith("**")) out.push(<strong key={key++}>{token.slice(2, -2)}</strong>);
    else if (token.startsWith("`")) out.push(<code key={key++} className="rounded bg-raised px-1 font-mono text-[0.85em]">{token.slice(1, -1)}</code>);
    else if (token.startsWith("[")) {
      const close = token.indexOf("](");
      const href = token.slice(close + 2, -1);
      const label = token.slice(1, close);
      out.push(href.startsWith("/") ? <InternalLink key={key++} to={href} label={label} /> : link(href, label, key++));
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

export function Markdown({ text }: { text: string }) {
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
          {inline(heading[2] ?? "")}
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
            <li key={j}>{inline(item)}</li>
          ))}
        </List>,
      );
      continue;
    }
    if (!line.trim()) {
      i += 1;
      continue;
    }
    const para: string[] = [];
    while (i < lines.length && (lines[i] ?? "").trim() && !/^(#{1,4}\s|```|\s*[-*]\s|\s*\d+[.)]\s)/.test(lines[i] ?? "")) para.push(lines[i++] ?? "");
    blocks.push(
      <p key={key++} className="break-words">
        {para.map((p, j) => (
          <Fragment key={j}>
            {j > 0 && <br />}
            {inline(p)}
          </Fragment>
        ))}
      </p>,
    );
  }
  return <div className="space-y-2 text-sm leading-relaxed">{blocks}</div>;
}
