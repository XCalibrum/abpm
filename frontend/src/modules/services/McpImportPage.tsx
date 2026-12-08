// SPDX-License-Identifier: LicenseRef-ABPM
import { AlertTriangle, Globe, KeyRound, Terminal } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Card, FileImportButton, FormPage, InputField, Segmented, Switch, TextArea } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";

type Action = "create" | "skip" | "replace" | "rename";

export interface PreviewItem {
  index: number;
  name: string;
  transport: "stdio" | "http";
  command: string | null;
  args: string[];
  url: string | null;
  env_names: string[];
  missing_env: string[];
  credential: { status: "new" | "existing" | "missing"; name: string; id?: string } | null;
  conflict_id: string | null;
  warnings: string[];
  error: string | null;
}

interface Preview {
  items: PreviewItem[];
  warnings: string[];
}

interface ImportResult {
  created: string[];
  replaced: string[];
  skipped: string[];
  missing: Record<string, string[]>;
}

interface Choice {
  selected: boolean;
  action: Action;
  env: Record<string, string>;
}

const BASE = "/config/mcp";

/**
 * Import serwerów MCP (podwidok `/config/mcp/import`): wklejony albo wczytany plik `mcpServers`, podgląd bez zapisu,
 * wybór akcji przy kolizji nazw, uzupełnienie brakujących wartości i zatwierdzenie poleceń stdio.
 */
export function McpImportPage() {
  const t = useT();
  const [text, setText] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [choices, setChoices] = useState<Record<number, Choice>>({});
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  const [result, setResult] = useState<ImportResult | null>(null);

  const check = async (source = text) => {
    setBusy(true);
    setErrors([]);
    try {
      const p = await api<Preview>("/mcp/servers/import/preview", { method: "POST", body: { text: source } });
      setPreview(p);
      setChoices(Object.fromEntries(p.items.map((i) => [i.index, { selected: !i.error, action: i.conflict_id ? "skip" : "create", env: {} }])));
      setConfirm(false);
    } catch (e) {
      setPreview(null);
      setErrors([humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };

  const update = (index: number, patch: Partial<Choice>) => setChoices((c) => ({ ...c, [index]: { ...c[index]!, ...patch } }));
  const chosen = (preview?.items ?? []).filter((i) => choices[i.index]?.selected && choices[i.index]?.action !== "skip");
  const commands = chosen.filter((i) => i.transport === "stdio");

  const submit = async () => {
    if (!preview) return check();
    setBusy(true);
    setErrors([]);
    try {
      const body = {
        text,
        confirm_commands: confirm,
        choices: preview.items
          .filter((i) => choices[i.index]?.selected)
          .map((i) => ({ index: i.index, action: choices[i.index]!.action, env: choices[i.index]!.env })),
      };
      setResult(await api<ImportResult>("/mcp/servers/import", { method: "POST", body }));
    } catch (e) {
      setErrors([humanMessage(e)]);
    } finally {
      setBusy(false);
    }
  };

  if (result) {
    const missing = Object.entries(result.missing);
    return (
      <FormPage title={t("mcp.import")} crumbs={[{ label: t("nav.mcp"), to: BASE }]} cancelTo={BASE} onSubmit={() => setResult(null)} submitLabel={t("mcp.import.again")}>
        <div className="space-y-2 text-sm" data-testid="mcp-import-result">
          {result.created.length > 0 && <p>{t("mcp.import.created", { names: result.created.join(", ") })}</p>}
          {result.replaced.length > 0 && <p>{t("mcp.import.replaced", { names: result.replaced.join(", ") })}</p>}
          {result.skipped.length > 0 && <p className="text-muted">{t("mcp.import.skipped", { names: result.skipped.join(", ") })}</p>}
          {missing.map(([name, gaps]) => (
            <p key={name} className="flex items-center gap-1.5 text-warning">
              <AlertTriangle size={14} aria-hidden />
              {t("mcp.import.fill", { name, values: gaps.join(", ") })}
            </p>
          ))}
          <Link to={BASE} className="link">
            {t("mcp.import.to_list")}
          </Link>
        </div>
      </FormPage>
    );
  }

  return (
    <FormPage
      title={t("mcp.import")}
      crumbs={[{ label: t("nav.mcp"), to: BASE }]}
      cancelTo={BASE}
      onSubmit={submit}
      busy={busy}
      errors={errors}
      submitLabel={preview ? t("transfer.import") : t("mcp.import.check")}
      extraActions={
        <FileImportButton
          onLoad={(data) => {
            const source = JSON.stringify(data, null, 2);
            setText(source);
            void check(source);
          }}
          onError={(key) => setErrors([t(key)])}
        >
          {t("mcp.import.file")}
        </FileImportButton>
      }
      below={
        preview && (
          <div className="space-y-3" data-testid="mcp-import-preview">
            {preview.warnings.map((w) => (
              <p key={w} className="text-sm text-muted">
                {w}
              </p>
            ))}
            {preview.items.map((item) => (
              <PreviewRow key={item.index} item={item} choice={choices[item.index]!} onChange={(patch) => update(item.index, patch)} />
            ))}
            {commands.length > 0 && (
              <Card>
                <p className="text-sm">{t("mcp.import.commands")}</p>
                <ul className="space-y-1">
                  {commands.map((i) => (
                    <li key={i.index} className="break-all font-mono text-xs">
                      {[i.command, ...i.args].join(" ")}
                    </li>
                  ))}
                </ul>
                <Switch checked={confirm} onChange={setConfirm} label={t("mcp.import.confirm")} />
              </Card>
            )}
          </div>
        )
      }
    >
      <TextArea
        label={t("mcp.import.text")}
        value={text}
        onChange={(v) => {
          setText(v);
          setPreview(null);
        }}
        rows={8}
        mono
        placeholder={'{ "mcpServers": { … } }'}
      />
    </FormPage>
  );
}

function PreviewRow({ item, choice, onChange }: { item: PreviewItem; choice: Choice; onChange: (patch: Partial<Choice>) => void }) {
  const t = useT();
  const target = item.transport === "stdio" ? [item.command, ...item.args].join(" ") : item.url;
  return (
    <Card>
      <div className="flex items-center gap-2" data-testid={`mcp-import-${item.name}`}>
        <Switch checked={choice.selected} disabled={!!item.error} onChange={(selected) => onChange({ selected })} label={item.name} />
        {item.transport === "stdio" ? <Terminal size={14} aria-hidden className="text-muted" /> : <Globe size={14} aria-hidden className="text-muted" />}
      </div>
      <p className="break-all font-mono text-xs text-muted">{target}</p>
      {item.error && <Alert>{item.error}</Alert>}
      {item.conflict_id && choice.selected && (
        <Segmented<Action>
          label={t("mcp.import.conflict", { name: item.name })}
          value={choice.action}
          onChange={(action) => onChange({ action })}
          options={[
            { value: "skip", label: t("mcp.import.skip") },
            { value: "replace", label: t("mcp.import.replace") },
            { value: "rename", label: t("mcp.import.rename") },
          ]}
        />
      )}
      {item.conflict_id && <p className="text-xs text-muted">{t("mcp.import.exists")}</p>}
      {item.credential && (
        <p className="flex items-center gap-1.5 text-xs text-muted">
          <KeyRound size={12} aria-hidden />
          {t(`mcp.import.cred.${item.credential.status}`, { name: item.credential.name })}
        </p>
      )}
      {choice.selected &&
        choice.action !== "skip" &&
        item.missing_env.map((key) => (
          <InputField key={key} type="password" label={key} value={choice.env[key] ?? ""} onChange={(v) => onChange({ env: { ...choice.env, [key]: v } })} placeholder={t("mcp.import.missing")} />
        ))}
      {item.warnings.map((w) => (
        <p key={w} className="text-xs text-muted">
          {w}
        </p>
      ))}
    </Card>
  );
}
