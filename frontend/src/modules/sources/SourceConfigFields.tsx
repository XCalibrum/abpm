// SPDX-License-Identifier: LicenseRef-ABPM
import { Trash2 } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Button, Card, ChoiceList, InputField, GROUP_SOURCE, PickerDialog, PickerField, Segmented, ToggleList, type PickerSource } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { namesPreview } from "@/shared/namesPreview";
import { FILE_GROUPS, OWN_CATEGORIES, type CategoryDimension, type CategoryValue, type KnowledgeConfig, type KnowledgeOptions, type McpServerInfo } from "./sourcesApi";

type Change = (patch: Partial<KnowledgeConfig>) => void;

const MCP_SOURCE: PickerSource<McpServerInfo> = { path: "/mcp/servers", toItem: (s) => ({ id: s.id, label: s.name }) };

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
  const [picking, setPicking] = useState(false);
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
          } else onChange({ mcp_server_id: "", mcp_tools: [], recipe: null });
        }}
        options={[
          { value: "credential", label: t("src.access.credential") },
          { value: "mcp", label: t("src.access.mcp") },
        ]}
      />
      {mode === "credential" ? (
        credential
      ) : (
        <>
          {error && <p className="text-sm text-danger">{error}</p>}
          {servers?.length === 0 && <p className="text-sm text-muted">{t("src.mcp.none")}</p>}
          {servers && servers.length > 0 && (
            <div className="space-y-1">
              <p className="text-sm font-medium">{t("src.mcp.server")}</p>
              <Button aria-label={`${t("choice.choose")}: ${t("src.mcp.server")}`} onClick={() => setPicking(true)} className="h-auto max-w-full justify-start text-left">
                <span className="min-w-0 whitespace-normal break-words">{server?.name ?? t("src.mcp.pick")}</span>
              </Button>
              <PickerDialog
                open={picking}
                onOpenChange={setPicking}
                title={t("src.mcp.server")}
                source={MCP_SOURCE}
                render={(rows) => (
                  <ChoiceList
                    label={t("src.mcp.server")}
                    value={config.mcp_server_id}
                    choices={rows.map((s) => ({ value: s.id, label: s.name }))}
                    onChange={(mcp_server_id) => {
                      if (mcp_server_id !== config.mcp_server_id) onChange({ mcp_server_id, mcp_tools: [], recipe: null });
                      setPicking(false);
                    }}
                  />
                )}
              />
            </div>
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

const USERS: PickerSource<{ id: string; name: string }> = {
  path: "/knowledge-options/users",
  toItem: (u) => ({ id: u.id, label: u.name }),
};

/** Nazwy wybranych odbiorców do podsumowania zwiniętej karty. */
function useNames(path: string, ids: string[]) {
  const [names, setNames] = useState<Record<string, string>>({});
  const missing = ids.filter((id) => !(id in names)).join(",");
  useEffect(() => {
    if (!missing) return;
    api<{ items: { id: string; name: string }[] }>(`${path}?ids=${encodeURIComponent(missing)}&limit=200`).then(
      (page) => setNames((all) => ({ ...all, ...Object.fromEntries(page.items.map((u) => [u.id, u.name])) })),
      () => undefined,
    );
  }, [missing]);
  return ids.map((id) => names[id] ?? id);
}

/** Ustawienia indeksu: częstość sprawdzania, odbiorcy treści i kategorie. */
/** Limity plików źródła „Pliki”: największy plik i przyjmowane rodzaje (serwer sprawdza typ po zawartości). */
export function FileLimitsFields({ config, onChange }: { config: KnowledgeConfig; onChange: Change }) {
  const t = useT();
  const types = config.file_types ?? FILE_GROUPS;
  return (
    <Card title={t("kfiles.limits.title")} initialCollapsed summary={t("kfiles.limits.summary", { mb: config.max_file_mb ?? 20, count: types.length })}>
      <div className="space-y-3">
        <InputField
          label={t("kfiles.max_mb")}
          type="number"
          min={1}
          max={100}
          value={String(config.max_file_mb ?? 20)}
          onChange={(v) => onChange({ max_file_mb: Number(v) })}
        />
        <ToggleList
          label={t("kfiles.types")}
          items={FILE_GROUPS.map((g) => ({ key: g, label: t(`kfiles.group.${g}`), checked: types.includes(g) }))}
          onToggle={(key, on) => onChange({ file_types: FILE_GROUPS.filter((g) => (g === key ? on : types.includes(g))) })}
        />
      </div>
    </Card>
  );
}

export function IndexSettingsFields({ config, onChange, checks = true }: { config: KnowledgeConfig; onChange: Change; /** źródło samo sprawdza zmiany (pliki wgrywa człowiek, więc nie) */ checks?: boolean }) {
  const t = useT();
  const [options, setOptions] = useState<KnowledgeOptions | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api<KnowledgeOptions>("/knowledge-options").then(setOptions, (e: unknown) => setError(humanMessage(e)));
  }, []);
  const { users, roles } = config.audience;
  const groups = config.audience.groups ?? [];
  const userNames = useNames(USERS.path, users);
  const groupNames = useNames(GROUP_SOURCE.path, groups);
  const own = config.categories.find((d) => d.key === OWN_CATEGORIES);
  const setOwn = (values: CategoryValue[]) => {
    const rest = config.categories.filter((d) => d.key !== OWN_CATEGORIES);
    const mine: CategoryDimension = { key: OWN_CATEGORIES, label: t("src.categories"), level: "section", multi: true, values };
    onChange({ categories: values.length ? [mine, ...rest] : rest });
  };
  return (
    <>
      {checks && (
        <InputField
          label={t("src.check_minutes")}
          type="number"
          min={5}
          max={10080}
          value={String(config.check_minutes || "")}
          onChange={(v) => onChange({ check_minutes: Number(v) })}
        />
      )}
      {error && <p className="text-sm text-danger">{error}</p>}
      <Card
        title={t("src.audience")}
        initialCollapsed
        summary={users.length + roles.length + groups.length ? namesPreview(t, [...roles.map((r) => t(`role.${r}`)), ...groupNames, ...userNames], 4) : t("src.audience.all")}
      >
        <div className="space-y-3">
          <p className="text-sm font-medium">{t("src.audience.roles")}</p>
          {options && (
            <ToggleList
              label={t("src.audience.roles")}
              items={options.roles.map((role) => ({ key: role, label: t(`role.${role}`), checked: roles.includes(role) }))}
              onToggle={(role, on) => onChange({ audience: { users, groups, roles: toggled(roles, role, on) } })}
            />
          )}
          <p className="text-sm font-medium">{t("src.audience.groups")}</p>
          <PickerField
            modalOnly
            label={t("src.audience.groups")}
            source={GROUP_SOURCE}
            value={groups}
            onChange={(next) => onChange({ audience: { roles, users, groups: next } })}
            empty={null}
            addLabel={t("picker.add")}
          />
          <p className="text-sm font-medium">{t("src.audience.users")}</p>
          <PickerField
            modalOnly
            label={t("src.audience.users")}
            source={USERS}
            value={users}
            onChange={(next) => onChange({ audience: { roles, groups, users: next } })}
            empty={null}
            addLabel={t("picker.add")}
          />
        </div>
      </Card>
      <Card title={t("src.categories")} info={t("src.categories.info")} initialCollapsed summary={own?.values.map((v) => v.value).join(", ") || t("src.categories.none")}>
        <OwnCategories values={own?.values ?? []} onChange={setOwn} />
      </Card>
    </>
  );
}
