// SPDX-License-Identifier: LicenseRef-ABPM
import { Trash2 } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Button, Card, ChoiceList, InputField, GROUP_SOURCE, InfoTip, PickerDialog, PickerField, ProgressIndicator, Segmented, TextArea, ToggleList, type PickerSource } from "@/modules/design_system";
import { useRoleLabels, useRoleSource } from "@/modules/users/roles";
import { api, humanMessage } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { namesPreview } from "@/shared/namesPreview";
import { FILE_GROUPS, OWN_CATEGORIES, type CategoryDimension, type CategoryValue, type KnowledgeConfig, type McpServerInfo } from "./sourcesApi";

type Change = (patch: Partial<KnowledgeConfig>) => void;

const MCP_SOURCE: PickerSource<McpServerInfo> = { path: "/mcp/servers", toItem: (s) => ({ id: s.id, label: s.name }) };

const SERVICE_SOURCE: PickerSource<ServiceRow> = { path: "/mcp/tools/services", folderScope: "services", toItem: (s) => ({ id: s.id, label: s.name, folder_id: s.folder_id }) };

interface ServiceRow {
  id: string;
  name: string;
  folder_id?: string | null;
}

/** Operacje usługi w kształcie narzędzi serwera MCP (nazwa narzędzia = operacja, bez wariantów środowisk). */
async function serviceServer(id: string): Promise<McpServerInfo | null> {
  const [found, tools] = await Promise.all([
    api<{ items: ServiceRow[] }>(`/mcp/tools/services?ids=${encodeURIComponent(id)}`),
    api<{ items: { operation: string; title: string; read_only: boolean; environment?: string }[] }>(`/mcp/tools?service_id=${encodeURIComponent(id)}`),
  ]);
  const row = found.items.find((s) => s.id === id);
  return row ? { id, name: row.name, tools: tools.items.filter((x) => !x.environment).map((x) => ({ name: x.operation, description: x.title, read_only: x.read_only })) } : null;
}

type Access = "credential" | "mcp" | "service";

const toggled = (list: string[], key: string, on: boolean) => (on ? [...list.filter((x) => x !== key), key] : list.filter((x) => x !== key));

/**
 * Dostęp do adresu: poświadczenie (pole przekazane przez formularz), serwer MCP albo usługa zewnętrzna z wyborem
 * narzędzi odczytu (identyfikator usługi trafia w to samo pole co serwer). Przez MCP nie zakładamy, jaki system jest po drugiej stronie.
 */
export function AddressAccessFields({ config, onChange, credential, onUseMcp }: { config: KnowledgeConfig; onChange: Change; credential: ReactNode; onUseMcp: () => void }) {
  const t = useT();
  const [mode, setMode] = useState<Access>(config.mcp_server_id ? "mcp" : "credential");
  const [servers, setServers] = useState<McpServerInfo[] | null>(null);
  const [service, setService] = useState<McpServerInfo | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [picking, setPicking] = useState(false);
  useEffect(() => {
    const id = config.mcp_server_id;
    if (!id) return;
    let live = true;
    setLoading(true);
    // identyfikator, który nie jest serwerem MCP, to usługa
    api<{ items: McpServerInfo[] }>(`/mcp/servers?ids=${encodeURIComponent(id)}`)
      .then(async (page) => {
        const found = page.items.some((s) => s.id === id) ? null : await serviceServer(id);
        if (!live) return;
        setService(found);
        setMode(found ? "service" : "mcp");
      })
      .catch((e: unknown) => live && setError(humanMessage(e)))
      .finally(() => live && setLoading(false));
    return () => {
      live = false;
    };
  }, [config.mcp_server_id]);
  useEffect(() => {
    if (mode !== "mcp") return;
    api<{ items: McpServerInfo[] }>("/mcp/servers?limit=100").then(
      (page) => setServers(page.items),
      (e: unknown) => setError(humanMessage(e)),
    );
  }, [mode]);
  const server = mode === "service" ? (service?.id === config.mcp_server_id ? service : undefined) : servers?.find((s) => s.id === config.mcp_server_id);
  const choose = (mcp_server_id: string) => {
    if (mcp_server_id !== config.mcp_server_id) onChange({ mcp_server_id, mcp_tools: [], recipe: null });
    setPicking(false);
  };
  const picker = (label: string, pick: string, info: string) => (
    <div className="space-y-1">
      <div className="flex items-center gap-1">
        <p className="text-sm font-medium">{label}</p>
        <InfoTip text={info} label={`${t("info.more")}: ${label}`} />
      </div>
      <Button aria-label={`${t("choice.choose")}: ${label}`} onClick={() => setPicking(true)} className="h-auto max-w-full justify-start text-left">
        <span className="min-w-0 whitespace-normal break-words">{server?.name ?? pick}</span>
      </Button>
    </div>
  );
  return (
    <>
      <Segmented<Access>
        showLabel
        label={t("src.access")}
        value={mode}
        onChange={(next) => {
          setMode(next);
          setError("");
          // wybrany serwer nie jest usługą i odwrotnie, więc zmiana rodzaju czyści wybór
          if (config.mcp_server_id) onChange({ mcp_server_id: "", mcp_tools: [], recipe: null });
          if (next !== "credential") onUseMcp();
        }}
        options={[
          { value: "credential", label: t("src.access.credential") },
          { value: "mcp", label: t("src.access.mcp") },
          { value: "service", label: t("src.access.service") },
        ]}
      />
      {mode === "credential" ? (
        credential
      ) : (
        <>
          {error && <p className="text-sm text-danger">{error}</p>}
          {loading && <ProgressIndicator active />}
          {mode === "mcp" && servers?.length === 0 && <p className="text-sm text-muted">{t("src.mcp.none")}</p>}
          {mode === "mcp" && servers && servers.length > 0 && (
            <>
              {picker(t("src.mcp.server"), t("src.mcp.pick"), t("src.mcp.restrictions"))}
              <PickerDialog
                open={picking}
                onOpenChange={setPicking}
                title={t("src.mcp.server")}
                source={MCP_SOURCE}
                render={(rows) => <ChoiceList label={t("src.mcp.server")} value={config.mcp_server_id} choices={rows.map((s) => ({ value: s.id, label: s.name }))} onChange={choose} />}
              />
            </>
          )}
          {mode === "service" && (
            <>
              {picker(t("src.service"), t("src.service.pick"), t("src.service.restrictions"))}
              <PickerDialog
                open={picking}
                onOpenChange={setPicking}
                title={t("src.service")}
                source={SERVICE_SOURCE}
                render={(rows) => <ChoiceList label={t("src.service")} value={config.mcp_server_id} choices={rows.map((s) => ({ value: s.id, label: s.name }))} onChange={choose} />}
              />
            </>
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
          {config.mcp_server_id && (
            <TextArea label={t("src.hint")} info={t("src.hint.info")} rows={4} value={config.agent_hint ?? ""} placeholder={t("src.hint.placeholder")} onChange={(agent_hint) => onChange({ agent_hint, recipe: null })} />
          )}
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
  const roleLabel = useRoleLabels();
  const roleSource = useRoleSource();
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
      <Card
        title={t("src.audience")}
        info={t("src.audience.info")}
        initialCollapsed
        summary={users.length + roles.length + groups.length ? namesPreview(t, [...roles.map(roleLabel), ...groupNames, ...userNames], 4) : t("src.audience.all")}
      >
        <div className="space-y-3">
          <p className="text-sm font-medium">{t("src.audience.roles")}</p>
          <PickerField
            modalOnly
            label={t("src.audience.roles")}
            source={roleSource}
            value={roles}
            onChange={(next) => onChange({ audience: { users, groups, roles: next } })}
            empty={null}
            addLabel={t("picker.add")}
          />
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
