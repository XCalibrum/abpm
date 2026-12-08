// SPDX-License-Identifier: LicenseRef-ABPM
import { Trash2 } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Button, Card, ChoiceField, InputField, Segmented, Switch, TextArea, ToggleList } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { OWN_CATEGORIES, type CategoryDimension, type CategoryValue, type KnowledgeConfig, type KnowledgeOptions, type McpServerInfo } from "./sourcesApi";

type Change = (patch: Partial<KnowledgeConfig>) => void;

const toggled = (list: string[], key: string, on: boolean) => (on ? [...list.filter((x) => x !== key), key] : list.filter((x) => x !== key));

/**
 * Dostęp do adresu: poświadczenie (pole przekazane przez formularz) albo serwer MCP z wyborem narzędzi odczytu.
 * Przez MCP nie zakładamy, jaki system jest po drugiej stronie.
 */
export function AddressAccessFields({ config, onChange, credential, onUseMcp }: { config: KnowledgeConfig; onChange: Change; credential: ReactNode; onUseMcp: () => void }) {
  const t = useT();
  const [mode, setMode] = useState<"credential" | "mcp">(config.mcp_server_id ? "mcp" : "credential");
  const [servers, setServers] = useState<McpServerInfo[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (config.mcp_server_id) setMode("mcp");
  }, [config.mcp_server_id]);
  useEffect(() => {
    if (mode !== "mcp") return;
    api<{ items: McpServerInfo[] }>("/mcp/servers?limit=100").then(
      (page) => setServers(page.items),
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [mode]);
  const server = servers?.find((s) => s.id === config.mcp_server_id);
  return (
    <>
      <Segmented<"credential" | "mcp">
        label={t("src.access")}
        value={mode}
        onChange={(next) => {
          setMode(next);
          if (next === "mcp") {
            onUseMcp();
            if (config.flavor) onChange({ flavor: "" });
          } else onChange({ mcp_server_id: "", mcp_tools: [], recipe: null });
        }}
        options={[
          { value: "credential", label: t("src.access.credential") },
          { value: "mcp", label: t("src.access.mcp") },
        ]}
      />
      {mode === "credential" ? (
        <>
          {credential}
          <Segmented<KnowledgeConfig["flavor"]>
            label={t("src.flavor")}
            value={config.flavor}
            onChange={(flavor) => onChange({ flavor })}
            options={[
              { value: "", label: t("src.flavor.page") },
              { value: "cloud", label: t("src.flavor.cloud") },
              { value: "datacenter", label: t("src.flavor.datacenter") },
            ]}
          />
          {config.flavor && <Switch label={t("src.include_restricted")} checked={config.include_restricted} onChange={(include_restricted) => onChange({ include_restricted })} />}
        </>
      ) : (
        <>
          {error && <p className="text-sm text-danger">{error}</p>}
          {servers?.length === 0 && <p className="text-sm text-muted">{t("src.mcp.none")}</p>}
          {servers && servers.length > 0 && (
            <ChoiceField
              label={t("src.mcp.server")}
              value={config.mcp_server_id || null}
              choices={servers.map((s) => ({ value: s.id, label: s.name }))}
              onChange={(mcp_server_id) => onChange({ mcp_server_id, mcp_tools: [], recipe: null })}
            />
          )}
          {server && (
            <Card title={t("src.mcp.tools")} info={t("src.mcp.tools_info")} collapseKey="src.mcp_tools" summary={config.mcp_tools.join(", ")}>
              <ToggleList
                label={t("src.mcp.tools")}
                items={server.tools.map((tool) => ({
                  key: tool.name,
                  label: tool.name,
                  detail: [tool.read_only ? t("src.mcp.read_only") : "", tool.description ?? ""].filter(Boolean).join(" · "),
                  checked: config.mcp_tools.includes(tool.name),
                }))}
                onToggle={(name, on) => onChange({ mcp_tools: toggled(config.mcp_tools, name, on), recipe: null })}
              />
            </Card>
          )}
          <p className="text-sm text-muted">{t("src.mcp.restrictions")}</p>
        </>
      )}
    </>
  );
}

/** Własne kategorie: nazwa i opcjonalny opis. Dodawanie nie wysyła formularza źródła. */
function OwnCategories({ values, onChange }: { values: CategoryValue[]; onChange: (next: CategoryValue[]) => void }) {
  const t = useT();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const taken = values.some((v) => v.value.toLowerCase() === name.trim().toLowerCase());
  const add = () => {
    if (!name.trim() || taken || values.length >= 30) return;
    onChange([...values, { value: name.trim(), ...(description.trim() ? { description: description.trim() } : {}) }]);
    setName("");
    setDescription("");
  };
  return (
    <>
      {values.length > 0 && (
        <ul aria-label={t("src.categories.own")} className="divide-y divide-border">
          {values.map((v) => (
            <li key={v.value} className="flex items-center gap-2 py-1">
              <span className="min-w-0 flex-1 break-words text-sm">
                <span className="font-medium">{v.value}</span>
                {v.description && <span className="text-muted"> · {v.description}</span>}
              </span>
              <Button variant="ghost" aria-label={t("src.categories.remove", { name: v.value })} onClick={() => onChange(values.filter((x) => x !== v))}>
                <Trash2 size={14} aria-hidden />
              </Button>
            </li>
          ))}
        </ul>
      )}
      <div
        role="presentation"
        className="flex flex-wrap items-end gap-2"
        onKeyDown={(e) => {
          if (e.key !== "Enter" || !(e.target instanceof HTMLInputElement)) return;
          e.preventDefault();
          add();
        }}
      >
        <InputField className="min-w-0 flex-1" label={t("src.categories.name")} value={name} onChange={setName} />
        <InputField className="min-w-0 flex-[2]" label={t("src.categories.description")} value={description} onChange={setDescription} />
        <Button disabled={!name.trim() || taken} onClick={add}>
          {t("src.categories.add")}
        </Button>
      </div>
    </>
  );
}

/** Ustawienia indeksu: częstość sprawdzania, odbiorcy treści i kategorie. */
export function IndexSettingsFields({ config, onChange, onInvalid }: { config: KnowledgeConfig; onChange: Change; onInvalid: (message: string) => void }) {
  const t = useT();
  const [options, setOptions] = useState<KnowledgeOptions | null>(null);
  const [error, setError] = useState("");
  const [json, setJson] = useState<string | null>(null);
  useEffect(() => {
    api<KnowledgeOptions>("/knowledge-options").then(setOptions, (e: unknown) => setError(humanMessage(e)));
  }, []);
  const { users, roles } = config.audience;
  const same = (a: CategoryDimension[], b: CategoryDimension[]) => a.map((d) => d.key).join() === b.map((d) => d.key).join();
  const own = config.categories.find((d) => d.key === OWN_CATEGORIES);
  const rest = config.categories.filter((d) => d.key !== OWN_CATEGORIES);
  const template = !rest.length ? "none" : (options?.templates.find((x) => same(x.dimensions, rest))?.key ?? "custom");
  const withOwn = (others: CategoryDimension[], mine: CategoryDimension | undefined) => (mine ? [mine, ...others] : others);
  const replace = (categories: CategoryDimension[]) => {
    setJson(null);
    onInvalid("");
    onChange({ categories });
  };
  const setOwn = (values: CategoryValue[]) =>
    replace(withOwn(rest, values.length ? { key: OWN_CATEGORIES, label: t("src.categories"), level: "section", multi: true, values } : undefined));
  const editJson = (text: string) => {
    setJson(text);
    try {
      const parsed: unknown = text.trim() ? JSON.parse(text) : [];
      if (!Array.isArray(parsed)) throw new Error("not a list");
      onChange({ categories: parsed as CategoryDimension[] });
      onInvalid("");
    } catch {
      onInvalid(t("src.categories.invalid"));
    }
  };
  return (
    <>
      <InputField
        label={t("src.check_minutes")}
        type="number"
        min={5}
        max={10080}
        value={String(config.check_minutes || "")}
        onChange={(v) => onChange({ check_minutes: Number(v) })}
      />
      {error && <p className="text-sm text-danger">{error}</p>}
      <Card
        title={t("src.audience")}
        initialCollapsed
        summary={users.length + roles.length ? [...roles, ...users.map((id) => options?.users.find((u) => u.id === id)?.name ?? id)].join(", ") : t("src.audience.all")}
      >
        {options && (
          <div className="space-y-3">
            <ToggleList
              label={t("src.audience.roles")}
              items={options.roles.map((role) => ({ key: role, label: role, checked: roles.includes(role) }))}
              onToggle={(role, on) => onChange({ audience: { users, roles: toggled(roles, role, on) } })}
            />
            <ToggleList
              label={t("src.audience.users")}
              items={options.users.map((u) => ({ key: u.id, label: u.name, checked: users.includes(u.id) }))}
              onToggle={(id, on) => onChange({ audience: { roles, users: toggled(users, id, on) } })}
            />
          </div>
        )}
      </Card>
      <Card title={t("src.categories")} info={t("src.categories.info")} initialCollapsed summary={[...(own?.values.map((v) => v.value) ?? []), ...rest.map((d) => d.label)].join(", ") || t("src.categories.none")}>
        <OwnCategories values={own?.values ?? []} onChange={setOwn} />
      </Card>
      <Card title={t("src.categories.advanced")} initialCollapsed summary={rest.map((d) => d.label).join(", ") || t("src.categories.none")}>
        <div className="space-y-3">
          {options && (
            <ChoiceField
              label={t("src.categories.template")}
              value={template}
              choices={[
                { value: "none", label: t("src.categories.none") },
                ...options.templates.map((x) => ({ value: x.key, label: x.label })),
                ...(template === "custom" ? [{ value: "custom", label: t("src.categories.custom") }] : []),
              ]}
              onChange={(key) => {
                if (key === "custom") return;
                replace(withOwn(options.templates.find((x) => x.key === key)?.dimensions ?? [], own));
              }}
            />
          )}
          <TextArea label={t("src.categories.json")} mono rows={8} value={json ?? (config.categories.length ? JSON.stringify(config.categories, null, 2) : "")} onChange={editJson} />
        </div>
      </Card>
    </>
  );
}
