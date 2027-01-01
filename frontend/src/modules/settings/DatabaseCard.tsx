// SPDX-License-Identifier: LicenseRef-ABPM
import { ArrowRightLeft, Ban, Database, Download, PlugZap } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Alert, Button, Card, InfoTip, InputField, LinkButton, Page, ProgressIndicator, Segmented } from "@/modules/design_system";
import type { Credential } from "@/modules/services/credentialKinds";
import { CredentialPicker } from "@/modules/services/CredentialPicker";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

const SYSTEM = "/settings?tab=system";
const SCRIPT = "/api/database/init-script";
const POLL_MS = 1000;

interface Place {
  kind: "postgresql" | "sqlite";
  database: string;
  host?: string;
  port?: number;
  username?: string;
}

interface Move {
  state: "running" | "done" | "failed" | "cancelled";
  stage: "create" | "schema" | "wait" | "copy" | "switch";
  mode: Mode;
  rows: number;
  total: number;
  waiting_runs: number;
  orphans: Record<string, number>;
  error: string | null;
}

interface State {
  current: Place;
  chosen: boolean;
  switched_at: string | null;
  previous: Place | null;
  move: Move | null;
  version: string | null;
  bytes: number | null;
}

type Mode = "move" | "switch";
type Kind = "postgresql" | "sqlite" | "previous";
type Ssl = "require" | "verify-full" | "disable";

interface Found {
  target: Place;
  state: "missing" | "empty" | "xbpm" | "newer" | "foreign" | "current";
  version: string | null;
  contents: { users: number; processes: number; records: number } | null;
  problems: string[];
  data_problems: string[];
}

const placeText = (p: Place) => (p.kind === "sqlite" ? p.database : `${p.host}:${p.port}/${p.database}`);
const baseName = (p: Place) => p.database.split(/[\\/]/).at(-1) ?? p.database;

function useDatabase() {
  const [state, setState] = useState<State | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => api<State>("/database").then((s) => (setState(s), setError(null)), (e: unknown) => setError(humanMessage(e))), []);
  useEffect(() => void load(), [load]);
  return { state, error, load };
}

/** Ustawienia, System: na jakiej bazie pracuje sama aplikacja. Widzi ją tylko administrator. */
export function DatabaseCard() {
  const t = useT();
  const { state, error } = useDatabase();
  const rows: [string, string][] = !state
    ? []
    : [
        [t("db.engine"), state.version ?? ""],
        [t(state.current.kind === "sqlite" ? "db.file" : "db.address"), placeText(state.current)],
        ...(state.current.username ? [[t("db.user"), state.current.username] as [string, string]] : []),
        ...(state.bytes ? [[t("db.size"), `${(state.bytes / 1024 / 1024).toLocaleString(undefined, { maximumFractionDigits: 1 })} MB`] as [string, string]] : []),
        ...(state.switched_at ? [[t("db.since"), new Date(state.switched_at).toLocaleString()] as [string, string]] : []),
        ...(state.previous ? [[t("db.previous"), placeText(state.previous)] as [string, string]] : []),
      ];
  return (
    <Card title={t("db.title")} icon={Database} collapseKey="settings-database">
      <ProgressIndicator active={!state && !error} />
      {error && <Alert>{error}</Alert>}
      {state && (
        <>
          <dl className="grid gap-x-4 gap-y-1 text-sm sm:grid-cols-[10rem_1fr]">
            {rows.map(([label, value]) => (
              <div key={label} className="contents">
                <dt className="text-muted">{label}</dt>
                <dd className="min-w-0 break-all">{value}</dd>
              </div>
            ))}
          </dl>
          <div className="flex flex-wrap items-center gap-2">
            <LinkButton to={`${SYSTEM}&database=change`}>
              <ArrowRightLeft size={14} aria-hidden />
              {t("db.change")}
            </LinkButton>
            <a href={SCRIPT} download className="inline-flex items-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium text-muted hover:bg-raised hover:text-text">
              <Download size={14} aria-hidden />
              {t("db.script")}
            </a>
            <InfoTip text={t("db.script.info")} label={`${t("info.more")}: ${t("db.script")}`} />
          </div>
        </>
      )}
    </Card>
  );
}

/** Podwidok zmiany bazy: dokąd, sprawdzenie, co z danymi, postęp. */
export function DatabasePage() {
  const t = useT();
  const { state, error: loadError, load } = useDatabase();
  const [kind, setKind] = useState<Kind>("postgresql");
  const [host, setHost] = useState("");
  const [port, setPort] = useState("5432");
  const [name, setName] = useState("xbpm");
  const [file, setFile] = useState("xbpm.db");
  const [credential, setCredential] = useState<Credential | null>(null);
  const [ssl, setSsl] = useState<Ssl>("require");
  const [found, setFound] = useState<Found | null>(null);
  const [mode, setMode] = useState<Mode>("move");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [move, setMove] = useState<Move | null>(null);
  const followed = useRef(false);

  // przenoszenie zaczęte wcześniej (albo w innej karcie) widać od razu po wejściu
  useEffect(() => {
    if (state?.move?.state === "running") setMove(state.move);
  }, [state]);

  const running = move?.state === "running";
  useEffect(() => {
    if (!running) return;
    followed.current = true;
    // chwilowy błąd w trakcie przełączania nic nie znaczy, następne pytanie trafi już do nowej bazy
    const id = setInterval(() => void api<Move | null>("/database/move").then((m) => m && setMove(m), () => undefined), POLL_MS);
    return () => clearInterval(id);
  }, [running]);
  useEffect(() => {
    if (!followed.current || running) return;
    followed.current = false;
    setFound(null);
    void load();
  }, [running, load]);

  // każda zmiana adresu unieważnia wynik sprawdzenia
  const edit =
    <T,>(set: (v: T) => void) =>
    (v: T) => {
      set(v);
      setFound(null);
      setError(null);
      setConfirm("");
    };
  const body = kind === "previous" ? { kind } : kind === "sqlite" ? { kind, database: file.trim() } : { kind, host: host.trim(), port: Number.parseInt(port, 10) || 5432, database: name.trim(), credential_id: credential?.id ?? null, ssl };

  const check = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setMove(null);
    setFound(null);
    try {
      const r = await api<Found>("/database/check", { method: "POST", body });
      setFound(r);
      setMode(r.state === "current" || kind === "previous" ? "switch" : "move");
    } catch (err) {
      setError(humanMessage(err));
    } finally {
      setBusy(false);
    }
  };
  const start = async () => {
    setBusy(true);
    setError(null);
    try {
      setMove(await api<Move>("/database/move", { method: "POST", body: { ...body, mode, confirm } }));
    } catch (err) {
      setError(humanMessage(err));
    } finally {
      setBusy(false);
    }
  };
  const cancel = () => void api("/database/move", { method: "DELETE" }).catch((e: unknown) => setError(humanMessage(e)));

  const usable = found && found.problems.length === 0 && found.state !== "foreign" && found.state !== "newer";
  const blockedData = mode === "move" && (found?.data_problems.length ?? 0) > 0;
  const needsName = mode === "move" && found?.state === "xbpm";
  const fresh = found?.state === "missing" || found?.state === "empty";
  const kinds: Kind[] = state?.previous ? ["postgresql", "sqlite", "previous"] : ["postgresql", "sqlite"];
  const orphans = Object.values(move?.orphans ?? {}).reduce((a, b) => a + b, 0);

  return (
    <Page title={t("db.change")} crumbs={[{ label: t("nav.settings"), to: SYSTEM }]}>
      {loadError && !running && <Alert>{loadError}</Alert>}
      <ProgressIndicator active={!state && !loadError} />
      {state && !running && (
        <Card title={t("db.target")} icon={Database} collapseKey="database-target">
          <form onSubmit={(e) => void check(e)} noValidate className="space-y-4">
            <p className="text-sm text-muted">
              {t("db.now")}: <span className="break-all">{placeText(state.current)}</span>
            </p>
            <div className="flex flex-col items-start gap-1">
              <span aria-hidden className="text-sm font-medium">
                {t("db.kind")}
              </span>
              <Segmented<Kind> label={t("db.kind")} value={kind} onChange={edit(setKind)} options={kinds.map((value) => ({ value, label: t(`db.kind.${value}`) }))} />
            </div>
            {kind === "postgresql" && (
              <>
                <InputField label={t("db.host")} value={host} onChange={edit(setHost)} />
                <InputField label={t("db.port")} type="number" value={port} onChange={edit(setPort)} />
                <InputField label={t("db.name")} value={name} onChange={edit(setName)} />
                <CredentialPicker label={t("db.credential")} value={credential?.id ?? null} creds={credential ? [credential] : []} kinds={["basic"]} onChange={(id, picked) => edit(setCredential)(id ? (picked ?? null) : null)} />
                <div className="flex flex-col items-start gap-1">
                  <span aria-hidden className="text-sm font-medium">
                    {t("db.ssl")}
                  </span>
                  <Segmented<Ssl> label={t("db.ssl")} value={ssl} onChange={edit(setSsl)} options={(["require", "verify-full", "disable"] as const).map((value) => ({ value, label: t(`db.ssl.${value}`) }))} />
                </div>
              </>
            )}
            {kind === "sqlite" && <InputField label={t("db.filename")} info={t("db.filename.info")} value={file} onChange={edit(setFile)} />}
            {kind === "previous" && state.previous && <p className="break-all text-sm">{placeText(state.previous)}</p>}
            <Button type="submit" disabled={busy}>
              <PlugZap size={14} aria-hidden />
              {t("db.check")}
            </Button>
            <ProgressIndicator active={busy && !found} step={t("db.checking")} />
          </form>
        </Card>
      )}
      {error && <Alert>{error}</Alert>}

      {found && !running && (
        <Card title={t("db.found")} icon={PlugZap} collapseKey="database-found">
          {found.version && <p className="text-sm text-muted">{found.version}</p>}
          {found.problems.length === 0 && <p className="text-sm">{t(`db.state.${found.state}`, { users: found.contents?.users ?? 0, processes: found.contents?.processes ?? 0, records: found.contents?.records ?? 0 })}</p>}
          {found.problems.map((p) => (
            <Alert key={p}>{t(`db.problem.${p}`)}</Alert>
          ))}
          {usable && (
            <>
              {found.state !== "current" && (
                <div className="flex flex-col items-start gap-1">
                  <span aria-hidden className="text-sm font-medium">
                    {t("db.mode")}
                  </span>
                  <Segmented<Mode> label={t("db.mode")} value={mode} onChange={setMode} options={(["move", "switch"] as const).map((value) => ({ value, label: t(`db.mode.${value}`) }))} />
                </div>
              )}
              <p className="text-sm text-muted">{t(mode === "move" ? "db.note.move" : `db.note.switch.${fresh ? "empty" : found.state}`)}</p>
              {blockedData && (
                <div role="alert" className="text-sm text-danger">
                  <p>{t("db.data_problems")}</p>
                  <ul className="list-disc pl-5">
                    {found.data_problems.map((p) => (
                      <li key={p} className="break-all">
                        {p}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {needsName && <InputField label={t("db.confirm", { name: baseName(found.target) })} value={confirm} onChange={setConfirm} />}
              <Button variant="primary" busy={busy} disabled={blockedData || (needsName && confirm.trim() !== baseName(found.target))} onClick={() => void start()}>
                <ArrowRightLeft size={14} aria-hidden />
                {t(`db.start.${mode}`)}
              </Button>
            </>
          )}
        </Card>
      )}

      {move && (
        <Card title={t("db.progress")} icon={ArrowRightLeft} collapseKey="database-progress">
          <ProgressIndicator active={running} step={t(`db.stage.${move.stage}`, { n: move.waiting_runs, rows: move.rows.toLocaleString(), total: move.total.toLocaleString() })} />
          {running && move.stage === "copy" && move.total > 0 && <progress className="h-2 w-full accent-accent" aria-label={t("db.progress")} value={move.rows} max={move.total} />}
          {running && move.stage !== "switch" && (
            <Button onClick={cancel}>
              <Ban size={14} aria-hidden />
              {t("db.cancel")}
            </Button>
          )}
          {move.state === "done" && (
            <p role="status" className="text-sm text-success">
              {t(`db.done.${move.mode}`, { rows: move.rows.toLocaleString() })}
            </p>
          )}
          {move.state === "done" && orphans > 0 && <p className="text-sm text-warning">{t("db.orphans", { n: orphans })}</p>}
          {(move.state === "failed" || move.state === "cancelled") && (
            <Alert>
              {move.error} {t("db.failed")}
            </Alert>
          )}
        </Card>
      )}
    </Page>
  );
}
