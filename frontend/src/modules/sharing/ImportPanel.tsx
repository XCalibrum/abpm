// SPDX-License-Identifier: LicenseRef-ABPM
import { AlertTriangle, Check, MessageSquare, Minus, X } from "lucide-react";
import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { Alert, Button, Card, FileImportButton, LinkButton } from "@/modules/design_system";
import { api, ApiError, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { DiveStage } from "./DiveStage";
import { KIND_META, isKind, type ImportResult, type Inspected } from "./sharingApi";

type Phase = "pick" | "preview" | "running" | "result";

/** Komunikat z powodami (np. „Element „X” ma rodzaj, którego ta wersja nie zna”), nie samo „Popraw plik paczki”. */
function reasons(e: unknown): string {
  if (e instanceof ApiError && e.issues.length) return [humanMessage(e), ...e.issues.map((i) => i.message)].join(" ");
  return humanMessage(e);
}

/** Import paczki: plik, podgląd tego, co powstanie, scena skoków i wynik dla każdego elementu. */
export function ImportPanel({ pack, cancelTo }: { pack?: Record<string, unknown>; cancelTo?: string } = {}) {
  const t = useT();
  const [phase, setPhase] = useState<Phase>("pick");
  const [file, setFile] = useState<Record<string, unknown> | null>(null);
  const [preview, setPreview] = useState<Inspected | null>(null);
  const [results, setResults] = useState<ImportResult[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const reset = () => {
    setPhase("pick");
    setFile(null);
    setPreview(null);
    setResults(null);
    setError(null);
  };
  const onLoad = async (data: Record<string, unknown>) => {
    setError(null);
    try {
      const inspected = await api<Inspected>("/transfer/packages/inspect", { method: "POST", body: data });
      setFile(data);
      setPreview(inspected);
      setPhase("preview");
    } catch (e) {
      setError(reasons(e));
    }
  };
  const location = useLocation();
  const fromPortal = pack ?? (location.state as { pack?: Record<string, unknown> } | null)?.pack;
  useEffect(() => {
    if (fromPortal) void onLoad(fromPortal);
    // paczka z portalu wchodzi do podglądu raz, po przejściu z listy
  }, [fromPortal]);
  const run = async () => {
    if (!file) return;
    setError(null);
    setBusy(true);
    setPhase("running");
    try {
      const r = await api<{ results: ImportResult[] }>("/transfer/packages/import", { method: "POST", body: file });
      setResults(r.results);
    } catch (e) {
      setError(reasons(e));
      setPhase("preview");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      {error && <Alert>{error}</Alert>}
      {phase === "pick" && (
        <Card title={t("sharing.import.title")}>
          <p className="mb-3 text-sm text-muted">{t("sharing.import.hint")}</p>
          <FileImportButton onLoad={(d) => void onLoad(d)} onError={(key) => setError(t(key))}>
            {t("sharing.import.choose")}
          </FileImportButton>
          <LinkButton to="/config/sharing/catalog" variant="secondary" className="ml-2">
            {t("mcpcat.pick_ready_packs")}
          </LinkButton>
        </Card>
      )}
      {phase === "preview" && preview && (
        <Card
          title={preview.name || t("sharing.import.title")}
          actions={
            <>
              {cancelTo ? (
                <LinkButton to={cancelTo}>{t("common.cancel")}</LinkButton>
              ) : (
                <Button variant="ghost" onClick={reset}>
                  {t("sharing.import.other")}
                </Button>
              )}
              <Button variant="primary" onClick={() => void run()} disabled={!preview.items.some((i) => i.status === "new" && i.allowed)}>
                {t(cancelTo ? "portal.install" : "sharing.import.run")}
              </Button>
            </>
          }
        >
          {preview.description && <p className="mb-3 text-sm text-muted">{preview.description}</p>}
          {!preview.items.some((i) => i.status === "new" && i.allowed) && <p className="mb-3 text-sm text-muted">{t("sharing.import.nothing")}</p>}
          <ul className="divide-y divide-border">
            {preview.items.map((it, i) => (
              <li key={i} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-sm">
                <KindMark kind={it.kind} />
                <span className="min-w-0 flex-1 truncate">{it.name}</span>
                {!!it.comments && (
                  <span className="flex shrink-0 items-center gap-1 text-xs text-muted" title={t("sharing.with_comments")}>
                    <MessageSquare size={11} aria-hidden />
                    {it.comments}
                  </span>
                )}
                <span className={cn("shrink-0 text-xs", it.status === "new" && it.allowed ? "text-green-700" : "text-muted")}>{!it.allowed ? t("sharing.status.denied") : it.status === "new" ? t("sharing.status.new") : t("sharing.status.exists")}</span>
                {it.command && (
                  <p className="flex basis-full items-start gap-2 text-xs text-warning">
                    <AlertTriangle size={12} className="mt-0.5 shrink-0" aria-hidden />
                    <span className="min-w-0">
                      {t("sharing.import.command")} <code className="break-all font-mono text-text">{it.command}</code>
                    </span>
                  </p>
                )}
              </li>
            ))}
          </ul>
          {preview.missing.length > 0 && (
            <div role="alert" className="mt-3 flex gap-2 rounded-md border border-warning/50 bg-warning/10 px-3 py-2 text-sm">
              <AlertTriangle size={16} className="mt-0.5 shrink-0 text-warning" aria-hidden />
              <div>
                <p className="font-medium">{t("sharing.import.missing")}</p>
                <ul className="list-disc pl-5">
                  {preview.missing.map((m, i) => (
                    <li key={i}>{`${t(`sharing.kind.${isKind(m.kind) || m.kind === "credential" ? m.kind : "other"}`)}: ${m.name}`}</li>
                  ))}
                </ul>
              </div>
            </div>
          )}
        </Card>
      )}
      {phase === "running" && preview && (
        <Card title={preview.name || t("sharing.import.title")}>
          <DiveStage mode="unpack" items={preview.items.map((i) => ({ kind: i.kind, name: i.name, status: results?.find((r) => r.kind === i.kind && r.name === i.name)?.status }))} finished={!busy && results !== null} onDone={() => setPhase("result")} />
        </Card>
      )}
      {phase === "result" && results && <ResultCard results={results} onAgain={reset} />}
    </>
  );
}

function KindMark({ kind }: { kind: keyof typeof KIND_META }) {
  const t = useT();
  const Icon = KIND_META[kind].icon;
  return (
    <span className="grid h-7 w-7 shrink-0 place-items-center rounded-md bg-accent/10 text-accent" title={t(`sharing.kind.${kind}`)}>
      <Icon size={15} aria-hidden />
      <span className="sr-only">{t(`sharing.kind.${kind}`)}</span>
    </span>
  );
}

function ResultCard({ results, onAgain }: { results: ImportResult[]; onAgain: () => void }) {
  const t = useT();
  const count = (s: ImportResult["status"]) => results.filter((r) => r.status === s).length;
  return (
    <Card
      title={t("sharing.result.title")}
      actions={
        <Button variant="secondary" onClick={onAgain}>
          {t("sharing.result.again")}
        </Button>
      }
    >
      <p className="mb-3 text-sm" role="status">
        {t("sharing.result.summary", { created: count("created"), skipped: count("skipped"), failed: count("failed") })}
      </p>
      <ul className="divide-y divide-border">
        {results.map((r, i) => (
          <li key={i} className="flex items-start gap-3 py-2 text-sm">
            <KindMark kind={r.kind} />
            <span className="min-w-0 flex-1">
              <span className="block truncate">{r.name}</span>
              {r.message && <span className={cn("block text-xs", r.status === "failed" ? "text-danger" : "text-muted")}>{r.message}</span>}
            </span>
            <span className={cn("flex shrink-0 items-center gap-1 text-xs", r.status === "created" ? "text-green-700" : r.status === "failed" ? "text-danger" : "text-muted")}>
              {r.status === "created" ? <Check size={14} aria-hidden /> : r.status === "failed" ? <X size={14} aria-hidden /> : <Minus size={14} aria-hidden />}
              {t(`sharing.result.${r.status}`)}
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}
