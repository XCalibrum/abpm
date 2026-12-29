// SPDX-License-Identifier: LicenseRef-ABPM
/** Przycisk na stronie: przejście na stronę (z parametrami), adres http(s) albo uruchomienie procesu. */
import { ExternalLink, Play } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Alert, Button, ConfirmDialog, ProgressIndicator } from "@/modules/design_system";
import type { Form } from "@/modules/forms";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { webUrl, type Component } from "./pagesApi";
import { usePageApi } from "./pageApi";

export interface ProcessAsk {
  process_id: string;
  name: string;
  description: string;
  form: Form | null;
}

export const processPath = (pageId: string, componentId: string, params: Record<string, string>) => {
  const q = Object.keys(params).length ? `?params=${encodeURIComponent(JSON.stringify(params))}` : "";
  return `/pages/${pageId}/components/${componentId}/process${q}`;
};

const LOOK = "xp-button inline-flex max-w-full items-center justify-center gap-2 rounded-md bg-accent px-4 py-2 text-sm font-semibold text-bg shadow-glow hover:bg-accent/90";

/** Wynik uruchomienia: komunikat i, gdy klikający może, odnośnik do przebiegu. */
export function Started({ name, runId }: { name: string; runId: string | null }) {
  const t = useT();
  return (
    <p role="status" className="text-sm text-success">
      {t("pages.button.started", { name })}{" "}
      {runId && (
        <Link to={`/runs/${runId}`} className="link">
          {t("pages.button.open_run")}
        </Link>
      )}
    </p>
  );
}

function RunButton({ pageId, c, params }: { pageId: string; c: Component; params: Record<string, string> }) {
  const t = useT();
  const navigate = useNavigate();
  const [ask, setAsk] = useState<ProcessAsk | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<{ name: string; runId: string | null } | null>(null);
  const click = async () => {
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      const found = await api<ProcessAsk>(processPath(pageId, c.id, params));
      // proces z polami do wypełnienia ma własny podwidok, bez pól wystarczy potwierdzenie
      if (found.form) {
        const q = Object.keys(params).length ? `?params=${encodeURIComponent(JSON.stringify(params))}` : "";
        navigate(`/pages/${pageId}/run/${c.id}${q}`);
      } else setAsk(found);
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const run = async () => {
    const name = ask?.name ?? "";
    setAsk(null);
    setBusy(true);
    try {
      const out = await api<{ run_id: string; can_open: boolean }>(processPath(pageId, c.id, params), { method: "POST", body: { values: {} } });
      setDone({ name, runId: out.can_open ? out.run_id : null });
    } catch (e) {
      setError(humanMessage(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="space-y-2">
      <Button variant="primary" busy={busy} onClick={() => void click()} className="xp-button h-auto max-w-full whitespace-normal">
        <Play size={14} aria-hidden className="shrink-0" />
        {c.title || t("pages.button.process")}
      </Button>
      <ProgressIndicator active={busy} />
      {error && <Alert>{error}</Alert>}
      {done && <Started name={done.name} runId={done.runId} />}
      <ConfirmDialog open={!!ask} onOpenChange={(o) => !o && setAsk(null)} title={t("pages.button.confirm_title")} message={t("pages.button.confirm", { name: ask?.name ?? "" })} confirmLabel={t("pages.button.process")} onConfirm={run} />
    </div>
  );
}

export function PageButton({ pageId, c, params, targets }: { pageId: string; c: Component; params: Record<string, string>; targets: Record<string, string> }) {
  const t = useT();
  const pages = usePageApi();
  if (c.action === "process") return <RunButton pageId={pageId} c={c} params={params} />;
  if (c.action === "url") {
    const url = c.url ?? "";
    if (!webUrl(url)) return <p className="text-sm text-muted">{t("pages.button.inactive")}</p>;
    return (
      <div>
        <a href={url} rel="noopener noreferrer" target={c.new_tab === false ? undefined : "_blank"} className={LOOK}>
          <span className="min-w-0 break-words">{c.title || t("pages.button.url")}</span>
          <ExternalLink size={14} aria-hidden className="shrink-0" />
        </a>
      </div>
    );
  }
  // strona niewidoczna dla oglądającego (albo usunięta): przycisk się nie pokazuje
  const target = c.open_page_id ?? "";
  if (!(target in targets)) return null;
  return (
    <div>
      <Link to={pages.link(target, c.pass_params === false ? {} : params)} className={LOOK}>
        <span className="min-w-0 break-words">{c.title || targets[target]}</span>
      </Link>
    </div>
  );
}
