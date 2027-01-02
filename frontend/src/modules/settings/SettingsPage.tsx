// SPDX-License-Identifier: LicenseRef-ABPM
import { useAssistantList } from "@/shared/assistantList";
import { outline } from "@/shared/outline";
import { readChatSea, readEffects, saveChatSea, saveEffects } from "@/modules/live";
import { readOctopusVariant, saveOctopusVariant } from "@/modules/agents/useAgentActivity";
import { Bot, Cloud, Puzzle, SlidersHorizontal, Workflow, Cpu, Globe, Languages, LogIn, Mail, Monitor, MousePointer2, Moon, Palette, Server, Sun, Terminal, Zap } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { Alert, Card, ChoiceField, InfoTip, Page, RichTextField, Segmented, Switch, Tabs, TextField, type TabItem, EntityFilter } from "@/modules/design_system";
import { processSource } from "@/modules/process_editor/processApi";
import { AdvancedOnly, readLoginShips, saveLoginShips, useAdvancedView, useCurrentUser } from "@/modules/shell";
import { CANVAS_DIRECTIONS, CANVAS_KEY, CANVAS_STYLES, DIRECTION_KEY, isCanvasDirection, isCanvasStyle, LOOK_KEY, themePhoto, pagePhoto, canvasPhoto, hasPagePhoto, setCanvasDirection, setCanvasStyle, setLook, setSystemPageLook, isLook, LOOKS, type CanvasDirection, type CanvasStyle, type Look } from "@/shared/look";
import { PHOTO_READY } from "@/shared/photoMeta";
import { isSeason, SEASON_KEY, SEASONS, setSeason, type Season } from "@/shared/season";
import { api } from "@/shared/api";
import { useT } from "@/shared/i18n";
import { PAGE_LOOK_KEY, PAGE_LOOKS, toPageLook } from "@/shared/pageLooks";
import { setThemeDefault, THEME_KEY, type ThemePreference } from "@/shared/theme";
import { KEYS, useSettings } from "./api";
import { KnowledgeAgentCard } from "./KnowledgeAgentCard";
import { LimitsCard } from "./LimitsCard";
import { ClaudePane, CopilotPane, CursorPane, OpenAiPane } from "./RuntimeTabs";
import { AbpmDataCard } from "./AbpmDataCard";
import { AboutCard } from "./AboutCard";
import { AutostartCard } from "./AutostartCard";
import { AiModelsCard } from "./AiModelsCard";
import { DatabaseCard, DatabasePage } from "./DatabaseCard";
import { DomainLoginCard } from "./DomainLoginCard";
import { ApiClientFormPage, ApiClientsCard } from "./ApiClientsCard";
import { ExtAppsCard } from "./ExtAppsCard";
import { CommandFormPage, CommandsCard } from "./CommandsCard";
import { CanvasPreview } from "./CanvasPreview";
import { LogoCard } from "./LogoCard";
import { LookPreview } from "./LookPreview";
import { OptimizationTab } from "./OptimizationTab";
import { AddLanguagePage, LanguagesTab } from "./LanguagesTab";
import { LogsCard } from "./LogsCard";
import { MailCard } from "./MailCard";
import { isTemplate, MailDesignCards, MailTemplatePage, MailTemplatesCard } from "./MailDesignCards";
import { PacksCard } from "./PacksCard";
import { AddonsTab } from "@/modules/addons";

function Row({ label, info, children }: { label: string; info?: string; children: ReactNode }) {
  const t = useT();
  return (
    <div className="flex flex-col items-start gap-1">
      <span className="flex items-center gap-1 text-sm font-medium">
        {label}
        {info && <InfoTip text={info} label={`${t("info.more")}: ${label}`} />}
      </span>
      {children}
    </div>
  );
}

const PROCESS_SOURCE = processSource();

interface Health {
  status: string;
  version: string;
  checks: Record<string, string>;
}

type Tab = "cli" | "processes" | "optimization" | "login" | "mail" | "languages" | "addons" | "system";
const TABS: Tab[] = ["cli", "processes", "optimization", "login", "mail", "languages", "addons", "system"];
type CliTab = "claude" | "copilot" | "cursor" | "openai";
const CLI_TABS: CliTab[] = ["claude", "copilot", "cursor", "openai"];
type MailTab = "account" | "templates";
const MAIL_TABS: MailTab[] = ["account", "templates"];

export function SettingsPage() {
  const t = useT();
  const { advanced, setAdvanced } = useAdvancedView();
  const [octopus, setOctopus] = useState(readOctopusVariant);
  const [loginShips, setLoginShips] = useState(readLoginShips);
  const userId = useCurrentUser().user?.id;
  const [chatSea, setChatSea] = useState(() => readChatSea(userId));
  const [liveEffects, setLiveEffects] = useState(readEffects);
  const { items, loadError, errors, save } = useSettings();
  const season: Season = isSeason(items[SEASON_KEY]?.value) ? (items[SEASON_KEY]?.value as Season) : "none";
  const theme: ThemePreference = ["light", "dark", "system"].includes(String(items[THEME_KEY]?.value)) ? (items[THEME_KEY]?.value as ThemePreference) : "light";
  const lookValue = items[LOOK_KEY]?.value;
  const look: Look = isLook(lookValue) ? lookValue : "sea";
  const canvasValue = items[CANVAS_KEY]?.value;
  const canvasStyle: CanvasStyle = isCanvasStyle(canvasValue) ? canvasValue : "standard";
  const directionValue = items[DIRECTION_KEY]?.value;
  const direction: CanvasDirection = isCanvasDirection(directionValue) ? directionValue : "vertical";
  const [params, setParams] = useSearchParams();
  const photoSwitch = (flag: typeof themePhoto, label: string) => (
    <Switch key={flag.key} checked={items[flag.key]?.value === true} onChange={(on) => void save(flag.key, on).then((ok) => ok && flag.set(on))} label={t(label)} info={t("settings.look.photo.info")} />
  );
  const [health, setHealth] = useState<Health | null>(null);
  useEffect(() => {
    api<Health>("/health").then(setHealth, () => setHealth(null));
  }, []);

  const { can, user } = useCurrentUser();
  // logowanie i poczta (linki do haseł) decydują, kto dostaje konto: tylko dla zarządzających użytkownikami
  const manageUsers = can("user.manage");
  // stare adresy ?tab=claude|copilot|cursor|openai wskazują podzakładkę zakładki CLI, ?tab=general to dziś System
  const legacy = CLI_TABS.find((c) => c === params.get("tab"));
  const requested = legacy ? "cli" : params.get("tab") === "general" ? "system" : params.get("tab");
  const cliTab: CliTab = legacy ?? CLI_TABS.find((c) => c === params.get("cli")) ?? "claude";
  const gated: Partial<Record<Tab, boolean>> = { login: manageUsers, mail: manageUsers, languages: can("settings.manage") };
  const tab: Tab = TABS.includes(requested as Tab) && gated[requested as Tab] !== false ? (requested as Tab) : "cli";
  const commandId = tab === "system" && can("command.manage") ? params.get("command") : null;
  const apiClientId = tab === "system" && can("settings.manage") ? params.get("api_client") : null;
  // baza to wszystkie dane naraz: tylko rola administratora, nie samo prawo do ustawień
  const admin = user?.roles?.includes("administrator") ?? false;
  const databaseOpen = tab === "system" && admin && params.get("database") === "change";
  const mailTab: MailTab = params.get("mail") === "templates" ? "templates" : "account";
  const openTemplate = tab === "mail" && isTemplate(params.get("template")) ? params.get("template") : null;
  const tabs: TabItem<Tab>[] = [
    { value: "cli", label: t("settings.tab.cli"), icon: Terminal },
    { value: "processes", label: t("settings.tab.processes"), icon: Workflow },
    { value: "optimization", label: t("settings.tab.optimization"), icon: Zap },
    ...(manageUsers
      ? [
          { value: "login" as const, label: t("settings.tab.login"), icon: LogIn },
          { value: "mail" as const, label: t("settings.tab.mail"), icon: Mail },
        ]
      : []),
    ...(can("settings.manage") ? [{ value: "languages" as const, label: t("langs.tab"), icon: Languages }] : []),
    { value: "addons", label: t("addons.tab"), icon: Puzzle },
    { value: "system", label: t("settings.system"), icon: Server },
  ];

  // czat na ekranie widzi sekcje i listy otwartej zakładki, przełącza zakładki, ale ustawień nie zmienia
  useAssistantList(
    apiClientId || commandId || openTemplate || databaseOpen || (tab === "languages" && params.get("lang") === "new")
      ? null
      : {
          params: [
            { key: "tab", label: t("view.param.tab"), value: tab, options: tabs.map((x) => ({ value: x.value, label: String(x.label) })), set: (v: string) => setParams(v === "cli" ? {} : { tab: v }, { replace: true }) },
            tab === "cli" && { key: "cli", label: "CLI", value: cliTab, options: CLI_TABS.map((c) => ({ value: c, label: c })), set: (v: string) => setParams({ cli: v }, { replace: true }) },
            tab === "mail" && { key: "mail", label: t("settings.tab.mail"), value: mailTab, options: MAIL_TABS.map((m) => ({ value: m, label: t(`mail.sub.${m}`) })), set: (v: string) => setParams({ tab: "mail", mail: v }, { replace: true }) },
          ],
          outline: () => outline(),
        },
  );
  const pane = { items, errors, save };
  const num = (key: string) => String(items[key]?.value ?? "");
  const saveInt = (key: string) => (value: string) => void save(key, Number.parseInt(value, 10));

  if (apiClientId) return <ApiClientFormPage clientId={apiClientId} onCreated={(id) => setParams({ tab: "system", api_client: id }, { replace: true })} />;
  if (databaseOpen) return <DatabasePage />;
  if (commandId) return <CommandFormPage commandId={commandId} onDone={() => setParams({ tab: "system" })} />;
  if (tab === "languages" && params.get("lang") === "new") return <AddLanguagePage />;
  if (isTemplate(openTemplate)) return <MailTemplatePage template={openTemplate} />;

  return (
    <Page title={t("nav.settings")}>
      {loadError && <Alert>{loadError}</Alert>}
      <Tabs label={t("nav.settings")} value={tab} items={tabs} onChange={(next) => setParams(next === "cli" ? {} : { tab: next }, { replace: true })} />

      {tab === "processes" && (
        <>
          <Card title={t("settings.canvas")} icon={Palette} collapseKey="settings-canvas">
            <div className="grid gap-6 lg:grid-cols-2">
            <div className="min-w-0 space-y-4">
              <Row label={t("settings.canvas.style")}>
                <Segmented<CanvasStyle>
                  label={t("settings.canvas.style")}
                  value={canvasStyle}
                  onChange={(v) => void save(CANVAS_KEY, v).then((ok) => ok && setCanvasStyle(v))}
                  options={CANVAS_STYLES.map((value) => ({ value, label: t(`settings.canvas.${value}`) }))}
                />
              </Row>
              {PHOTO_READY.canvas.includes(canvasStyle) && photoSwitch(canvasPhoto, "settings.canvas_photo")}
              <Row label={t("settings.canvas.direction")}>
                <Segmented<CanvasDirection>
                  label={t("settings.canvas.direction")}
                  value={direction}
                  onChange={(v) => void save(DIRECTION_KEY, v).then((ok) => ok && setCanvasDirection(v))}
                  options={CANVAS_DIRECTIONS.map((value) => ({ value, label: t(`settings.canvas.${value}`) }))}
                />
              </Row>
              {(errors[CANVAS_KEY] ?? errors[DIRECTION_KEY]) && <p className="text-xs text-danger">{errors[CANVAS_KEY] ?? errors[DIRECTION_KEY]}</p>}
            </div>
            <CanvasPreview />
            </div>
          </Card>
          <Card title={t("settings.agents")} icon={Bot} collapseKey="settings-agents">
            <Switch checked={items[KEYS.liveAgentLog]?.value !== false} onChange={(v) => void save(KEYS.liveAgentLog, v)} label={t("settings.live_agent_log")} />
            <Switch checked={octopus === "ships"} onChange={(on) => { const v = on ? "ships" : "arms"; saveOctopusVariant(v); setOctopus(v); }} label={t("settings.octopus_ships")} />
            <Switch checked={chatSea} onChange={(on) => { saveChatSea(on, userId); setChatSea(on); }} label={t("settings.chat_sea")} />
            <Switch checked={liveEffects} onChange={(on) => { saveEffects(on); setLiveEffects(on); }} label={t("settings.live_effects")} />
            {errors[KEYS.liveAgentLog] && <p className="text-xs text-danger">{errors[KEYS.liveAgentLog]}</p>}
            <Switch checked={items[KEYS.resultsAiDigest]?.value !== false} onChange={(v) => void save(KEYS.resultsAiDigest, v)} label={t("settings.results_ai_digest")} />
            {errors[KEYS.resultsAiDigest] && <p className="text-xs text-danger">{errors[KEYS.resultsAiDigest]}</p>}
            <RichTextField minRows={4} label={t("settings.graphics_style")} value={String(items[KEYS.graphicsStyle]?.value ?? "")} onCommit={(v) => void save(KEYS.graphicsStyle, v.trim())} error={errors[KEYS.graphicsStyle]} info={t("settings.graphics_style.hint")} />
            <AdvancedOnly>
              <div className="grid gap-3 sm:grid-cols-2">
                <TextField type="number" label={t("settings.max_parallel")} value={num(KEYS.maxParallel)} onCommit={saveInt(KEYS.maxParallel)} error={errors[KEYS.maxParallel]} />
                <TextField type="number" label={t("settings.max_parallel_branches")} value={num(KEYS.maxParallelBranches)} onCommit={saveInt(KEYS.maxParallelBranches)} error={errors[KEYS.maxParallelBranches]} />
                <TextField type="number" label={t("settings.timeout")} value={num(KEYS.timeout)} onCommit={saveInt(KEYS.timeout)} error={errors[KEYS.timeout]} />
              </div>
            </AdvancedOnly>
          </Card>
          <KnowledgeAgentCard {...pane} history={can("settings.manage")} />
          <Card title={t("process.section.config")} icon={SlidersHorizontal} collapseKey="settings-process-config">
            <Row label={t("immunity.barrier")} info={t("immunity.barrier.info")}>
              <Segmented
                label={t("immunity.barrier")}
                value={String(items[KEYS.barrier]?.value ?? "off")}
                onChange={(v) => void save(KEYS.barrier, v)}
                options={["off", "warn", "block"].map((value) => ({ value, label: t(`immunity.barrier.${value}`) }))}
              />
              {errors[KEYS.barrier] && <p className="text-xs text-danger">{errors[KEYS.barrier]}</p>}
            </Row>
            <div className="grid gap-3 sm:grid-cols-2 sm:items-end">
              <TextField type="number" label={t("settings.library_max_mb")} value={num(KEYS.libraryMaxMb)} onCommit={saveInt(KEYS.libraryMaxMb)} error={errors[KEYS.libraryMaxMb]} info={t("settings.library.hint")} />
              <TextField type="number" label={t("settings.library_days")} value={num(KEYS.libraryDays)} onCommit={saveInt(KEYS.libraryDays)} error={errors[KEYS.libraryDays]} />
            </div>
            {/* domyślny proces obsługi błędów: uruchamia się jako nowy przebieg, gdy krok zawiedzie bez własnej drogi błędu */}
            <Row label={t("settings.error_process")}>
              <EntityFilter label={t("settings.error_process")} source={PROCESS_SOURCE} value={String(items[KEYS.defaultErrorProcess]?.value ?? "")} onChange={(id) => void save(KEYS.defaultErrorProcess, id)} noneLabel={t("settings.error_process.none")} />
              {errors[KEYS.defaultErrorProcess] && <p className="text-xs text-danger">{errors[KEYS.defaultErrorProcess]}</p>}
            </Row>
          </Card>
        </>
      )}

      {tab === "optimization" && <OptimizationTab {...pane} />}

      {tab === "login" && (
        <>
          <DomainLoginCard authEnabled={user?.auth_enabled ?? false} />
        </>
      )}

      {tab === "mail" && (
        <>
          <Segmented<MailTab>
            label={t("settings.tab.mail")}
            value={mailTab}
            onChange={(next) => setParams(next === "account" ? { tab: "mail" } : { tab: "mail", mail: next }, { replace: true })}
            options={MAIL_TABS.map((value) => ({ value, label: t(`mail.sub.${value}`) }))}
          />
          {mailTab === "account" ? (
            <>
              <MailCard />
              <MailDesignCards />
            </>
          ) : (
            <MailTemplatesCard onOpen={(key) => setParams({ tab: "mail", mail: "templates", template: key })} />
          )}
        </>
      )}

      {tab === "languages" && <LanguagesTab />}

      {tab === "addons" && (
        <>
          <AddonsTab />
          {can("mcp.manage") && (
            <PacksCard enabled={items[KEYS.packsOnline]?.value === true} error={errors[KEYS.packsOnline]} onToggle={(v) => save(KEYS.packsOnline, v)} />
          )}
        </>
      )}

      {tab === "cli" && (
        <>
          <Segmented<CliTab>
            label={t("settings.tab.cli")}
            value={cliTab}
            onChange={(next) => setParams({ tab: "cli", cli: next }, { replace: true })}
            options={[
              { value: "claude", label: t("settings.cli.claude"), icon: Terminal },
              { value: "copilot", label: t("settings.cli.copilot"), icon: Cpu },
              { value: "cursor", label: t("settings.cli.cursor"), icon: MousePointer2 },
              { value: "openai", label: t("settings.openai"), icon: Cloud },
            ]}
          />
          {cliTab === "claude" && <ClaudePane {...pane} />}
          {cliTab === "copilot" && <CopilotPane {...pane} />}
          {cliTab === "cursor" && <CursorPane {...pane} />}
          {cliTab === "openai" && <OpenAiPane {...pane} />}
          <LimitsCard items={items} save={save} />
        </>
      )}

      {tab === "system" && (
        <>
          <Card title={t("settings.look")} icon={Palette} collapseKey="settings-look">
            <div className="grid gap-6 lg:grid-cols-2">
            <div className="min-w-0 space-y-4">
              <Row label={t("settings.theme_default")}>
                <Segmented<ThemePreference>
                  label={t("settings.theme_default")}
                  value={theme}
                  onChange={(p) => void save(THEME_KEY, p).then((ok) => ok && setThemeDefault(p))}
                  options={[
                    { value: "light", label: t("theme.light"), icon: Sun },
                    { value: "dark", label: t("theme.dark"), icon: Moon },
                    { value: "system", label: t("theme.system"), icon: Monitor },
                  ]}
                />
              </Row>
              <Row label={t("settings.look.style")}>
                <ChoiceField
                  label={t("settings.look.style")}
                  value={look}
                  onChange={(v) => isLook(v) && void save(LOOK_KEY, v).then((ok) => ok && setLook(v))}
                  choices={LOOKS.map((v) => ({ value: v, label: t(`settings.look.style.${v}`) }))}
                />
              </Row>
              <Row label={t("settings.page_style")}>
                <ChoiceField
                  label={t("settings.page_style")}
                  value={toPageLook(items[PAGE_LOOK_KEY]?.value)}
                  onChange={(v) => void save(PAGE_LOOK_KEY, v).then((ok) => ok && setSystemPageLook(toPageLook(v)))}
                  choices={PAGE_LOOKS.map((v) => ({ value: v, label: t(`pages.look.${v}`) }))}
                />
              </Row>
              <Row label={t("settings.season")}>
                <ChoiceField
                  label={t("settings.season")}
                  value={season}
                  onChange={(v) => isSeason(v) && void save(SEASON_KEY, v).then((ok) => ok && setSeason(v))}
                  choices={SEASONS.map((v) => ({ value: v, label: t(`settings.season.${v}`) }))}
                />
              </Row>
              {look === "sea" && <Switch checked={loginShips} onChange={(on) => { saveLoginShips(on); setLoginShips(on); }} label={t("settings.login_ships")} />}
              {PHOTO_READY.looks.includes(look) && photoSwitch(themePhoto, "settings.look.photo")}
              {hasPagePhoto(toPageLook(items[PAGE_LOOK_KEY]?.value), look) && photoSwitch(pagePhoto, "settings.page_photo")}
              <Switch checked={advanced} onChange={setAdvanced} label={t("shell.advanced")} info={t("shell.advanced.info")} />
            </div>
            <LookPreview theme={theme} pageLook={toPageLook(items[PAGE_LOOK_KEY]?.value)} />
            </div>
          </Card>
          {can("settings.manage") && <LogoCard current={String(items[KEYS.logo]?.value ?? "")} error={errors[KEYS.logo]} onSave={async (id) => void (await save(KEYS.logo, id))} />}
          <AutostartCard />
          {admin && <DatabaseCard />}
          <AboutCard>
            <AdvancedOnly>
              <Row label={t("settings.version")}>
                <span className="text-sm" data-testid="app-version">
                  {health?.version ?? "?"}
                </span>
              </Row>
              <Row label={t("settings.database")}>
                <span className="text-sm">{t(`settings.status.${health?.checks.database ?? "error"}`)}</span>
              </Row>
            </AdvancedOnly>
          </AboutCard>
          {/* konfiguracja dla administratora: tylko w widoku zaawansowanym */}
          <AdvancedOnly>
            <AiModelsCard {...pane} />
            <Card title={t("settings.bridge")} icon={Globe} collapseKey="settings-bridge">
              <Switch checked={items[KEYS.bridgeEnabled]?.value === true} onChange={(v) => void save(KEYS.bridgeEnabled, v)} label={t("settings.bridge.enabled")} />
              {errors[KEYS.bridgeEnabled] && <p className="text-xs text-danger">{errors[KEYS.bridgeEnabled]}</p>}
              {items[KEYS.bridgeEnabled]?.value === true && (
                <>
                  <TextField label={t("settings.bridge.url")} placeholder="https://hooks.firma.pl" value={String(items[KEYS.bridgeUrl]?.value ?? "")} onCommit={(v) => void save(KEYS.bridgeUrl, v.trim())} error={errors[KEYS.bridgeUrl]} />
                  <p className="text-xs text-muted">{t("settings.bridge.url.hint")}</p>
                </>
              )}
            </Card>
            <ExtAppsCard {...pane} />
            {can("settings.manage") && <ApiClientsCard {...pane} onOpen={(id) => setParams({ tab: "system", api_client: id })} />}
            {can("command.manage") && <CommandsCard onOpen={(id) => setParams({ tab: "system", command: id })} />}
            {can("settings.manage") && <LogsCard />}
            <AbpmDataCard model={String(items[KEYS.embeddingModel]?.value ?? "")} error={errors[KEYS.embeddingModel]} onModel={(v) => void save(KEYS.embeddingModel, v)} />
          </AdvancedOnly>
        </>
      )}
    </Page>
  );
}
