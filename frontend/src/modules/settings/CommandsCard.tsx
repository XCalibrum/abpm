// SPDX-License-Identifier: LicenseRef-ABPM
import { FolderOpen, Plus, SquareTerminal } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Alert, Button, Card, ConfirmDialog, FormPage, InputField, Switch, TextArea } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { ProgramBrowser } from "./ProgramBrowser";

export interface CommandParam {
  name: string;
  description: string;
  pattern: string;
  choices: string[];
  required: boolean;
  default: string;
}

export interface LocalCommand {
  id: string;
  name: string;
  description: string;
  executable: string;
  args: string[];
  params: CommandParam[];
  cwd: string;
  timeout_s: number;
  max_output_kb: number;
  env: Record<string, string>;
  enabled: boolean;
}

interface TestResult {
  exit_code: number | null;
  output: string;
  duration_ms: number;
  timed_out: boolean;
  truncated: boolean;
}

const BASE = "/settings?tab=system";
const EMPTY: LocalCommand = { id: "", name: "", description: "", executable: "", args: [], params: [], cwd: "", timeout_s: 60, max_output_kb: 64, env: {}, enabled: true };

const lines = (text: string) => text.split("\n").map((l) => l.trim()).filter(Boolean);
const envText = (env: Record<string, string>) => Object.entries(env).map(([k, v]) => `${k}=${v}`).join("\n");
const parseEnv = (text: string) => Object.fromEntries(lines(text).map((l) => [l.slice(0, Math.max(l.indexOf("="), 0)).trim(), l.slice(l.indexOf("=") + 1)]));
/** parametr w jednej linii: nazwa | opis | wzorzec albo wartości po przecinku (choices:a,b) | opcjonalny */
const paramLine = (p: CommandParam) => [p.name, p.description, p.choices.length ? `choices:${p.choices.join(",")}` : p.pattern, p.required ? "" : "optional"].join(" | ").replace(/( \| )+$/, "");
const parseParams = (text: string): CommandParam[] =>
  lines(text).map((line) => {
    const [name = "", description = "", rule = "", flag = ""] = line.split("|").map((x) => x.trim());
    const choices = rule.startsWith("choices:") ? rule.slice(8).split(",").map((c) => c.trim()).filter(Boolean) : [];
    return { name, description, pattern: choices.length ? "" : rule, choices, required: flag !== "optional", default: "" };
  });

/** Lista komend lokalnych w Ustawienia → System (tylko administrator). Edycja to podwidok z breadcrumbem. */
export function CommandsCard({ onOpen }: { onOpen: (id: string) => void }) {
  const t = useT();
  const [items, setItems] = useState<LocalCommand[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<{ items: LocalCommand[] }>("/local-commands?limit=200").then((r) => setItems(r.items), (e: unknown) => setError(humanMessage(e)));
  }, []);
  return (
    <Card
      title={t("commands.title")}
      icon={SquareTerminal}
      info={t("commands.hint")}
      collapseKey="settings-commands"
      actions={
        <Button onClick={() => onOpen("new")}>
          <Plus className="h-4 w-4" aria-hidden /> {t("commands.new")}
        </Button>
      }
    >
      {error && <Alert>{error}</Alert>}
      {items?.length === 0 && <p className="text-sm text-muted">{t("commands.empty")}</p>}
      <ul className="flex flex-col gap-1">
        {items?.map((c) => (
          <li key={c.id}>
            <button type="button" onClick={() => onOpen(c.id)} className="flex w-full flex-wrap items-baseline justify-between gap-2 rounded-md px-2 py-1.5 text-left hover:bg-raised">
              <span className="text-sm font-medium">{c.name}</span>
              {!c.enabled && <span className="text-xs text-muted">({t("commands.off")})</span>}
            </button>
          </li>
        ))}
      </ul>
    </Card>
  );
}

/** Dodawanie i zmiana komendy lokalnej (`?tab=system&command=<id|new>`), z próbnym uruchomieniem. */
export function CommandFormPage({ commandId, onDone }: { commandId: string; onDone: () => void }) {
  const t = useT();
  const creating = commandId === "new";
  const [draft, setDraft] = useState<LocalCommand>(EMPTY);
  const [argsText, setArgsText] = useState("");
  const [paramsText, setParamsText] = useState("");
  const [envTextValue, setEnvText] = useState("");
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [values, setValues] = useState<Record<string, string>>({});
  const [result, setResult] = useState<TestResult | null>(null);
  const [testing, setTesting] = useState(false);
  const [browsing, setBrowsing] = useState(false);

  const load = useCallback(async () => {
    if (creating) return;
    try {
      const r = await api<{ items: LocalCommand[] }>(`/local-commands?ids=${encodeURIComponent(commandId)}`);
      const c = r.items[0];
      if (!c) return setErrors([t("commands.missing")]);
      setDraft(c);
      setArgsText(c.args.join("\n"));
      setParamsText(c.params.map(paramLine).join("\n"));
      setEnvText(envText(c.env));
    } catch (e) {
      setErrors([humanMessage(e)]);
    }
  }, [commandId, creating, t]);
  useEffect(() => {
    void load();
  }, [load]);

  const body = () => ({ ...draft, args: lines(argsText), params: parseParams(paramsText), env: parseEnv(envTextValue) });
  const save = async () => {
    setBusy(true);
    setErrors([]);
    try {
      await api(creating ? "/local-commands" : `/local-commands/${commandId}`, { method: creating ? "POST" : "PUT", body: body() });
      if (creating) onDone();
      return true;
    } catch (e) {
      setErrors([humanMessage(e)]);
      return false;
    } finally {
      setBusy(false);
    }
  };
  const remove = async () => {
    try {
      await api(`/local-commands/${commandId}`, { method: "DELETE" });
      onDone();
    } catch (e) {
      setErrors([humanMessage(e)]);
      setConfirm(false);
    }
  };
  const test = async () => {
    setTesting(true);
    setResult(null);
    setErrors([]);
    try {
      setResult(await api<TestResult>(`/local-commands/${commandId}/test`, { method: "POST", body: { params: values } }));
    } catch (e) {
      setErrors([humanMessage(e)]);
    } finally {
      setTesting(false);
    }
  };
  const set = <K extends keyof LocalCommand>(key: K, value: LocalCommand[K]) => setDraft({ ...draft, [key]: value });

  return (
    <FormPage
      title={creating ? t("commands.new") : draft.name || commandId}
      crumbs={[{ label: t("nav.settings"), to: BASE }]}
      cancelTo={BASE}
      onSubmit={save}
      autoSave={creating ? undefined : draft.id === commandId ? [draft, argsText, paramsText, envTextValue] : null}
      submitLabel={creating ? t("agent.create") : undefined}
      busy={busy}
      errors={errors}
      extraActions={
        creating ? undefined : (
          <Button variant="danger" onClick={() => setConfirm(true)}>
            {t("common.delete")}
          </Button>
        )
      }
      cardTitle={t("commands.definition")}
      collapseKey="command-definition"
      below={
        creating ? undefined : (
          <Card title={t("commands.test")} icon={SquareTerminal} collapseKey="command-test">
            <p className="text-xs text-muted">{t("commands.test.hint")}</p>
            {draft.params.map((p) => (
              <InputField key={p.name} label={p.name} placeholder={p.description} value={values[p.name] ?? ""} onChange={(v) => setValues({ ...values, [p.name]: v })} />
            ))}
            <div>
              <Button onClick={() => void test()} busy={testing}>
                {t("commands.test.run")}
              </Button>
            </div>
            {result && (
              <div className="flex flex-col gap-1">
                <p className="text-xs text-muted">{result.timed_out ? t("commands.test.timeout") : t("commands.test.exit", { code: String(result.exit_code), ms: String(result.duration_ms) })}</p>
                <pre className="max-h-80 overflow-y-auto overflow-x-hidden whitespace-pre-wrap break-words rounded-md border border-border bg-raised p-2 text-xs">{result.output}</pre>
              </div>
            )}
          </Card>
        )
      }
    >
      <Switch checked={draft.enabled} onChange={(v) => set("enabled", v)} label={t("commands.enabled")} />
      <InputField label={t("commands.id")} value={draft.id} onChange={(v) => set("id", v.trim())} placeholder="sf_org_list" className={creating ? "" : "pointer-events-none opacity-60"} />
      <InputField label={t("commands.name")} value={draft.name} onChange={(v) => set("name", v)} />
      <TextArea label={t("commands.description")} value={draft.description} onChange={(v) => set("description", v)} rows={2} />
      <div className="flex items-end gap-2">
        <InputField label={t("commands.executable")} value={draft.executable} onChange={(v) => set("executable", v)} placeholder="sf" className="min-w-0 flex-1" />
        <Button onClick={() => setBrowsing(true)}>
          <FolderOpen className="h-4 w-4" aria-hidden /> {t("commands.browse")}
        </Button>
      </div>
      <TextArea label={t("commands.args")} value={argsText} onChange={setArgsText} rows={3} mono placeholder={"org\nlist"} />
      <Card title={t("commands.params")} collapseKey="command-params">
        <TextArea label={t("commands.params")} value={paramsText} onChange={setParamsText} rows={3} mono placeholder="alias | Alias organizacji | [a-zA-Z0-9_-]{1,40} | optional" />
        <p className="text-xs text-muted">{t("commands.params.hint")}</p>
      </Card>
      <Card title={t("commands.run_settings")} collapseKey="command-run">
        <InputField label={t("commands.cwd")} value={draft.cwd} onChange={(v) => set("cwd", v)} />
        <div className="grid gap-3 sm:grid-cols-2">
          <InputField type="number" label={t("commands.timeout")} value={String(draft.timeout_s)} onChange={(v) => set("timeout_s", Number.parseInt(v, 10) || 60)} min={1} max={600} />
          <InputField type="number" label={t("commands.max_output")} value={String(draft.max_output_kb)} onChange={(v) => set("max_output_kb", Number.parseInt(v, 10) || 64)} min={1} max={1024} />
        </div>
        <TextArea label={t("commands.env")} value={envTextValue} onChange={setEnvText} rows={2} mono placeholder="SF_USE_PROGRESS_BAR=false" />
        <p className="text-xs text-muted">{t("commands.env.hint")}</p>
      </Card>
      <ProgramBrowser open={browsing} onOpenChange={setBrowsing} current={draft.executable} onPick={(path) => setDraft((d) => ({ ...d, executable: path }))} />
      <ConfirmDialog open={confirm} onOpenChange={setConfirm} title={t("commands.delete.title")} message={t("commands.delete.message")} confirmLabel={t("common.delete")} onConfirm={remove} />
    </FormPage>
  );
}
