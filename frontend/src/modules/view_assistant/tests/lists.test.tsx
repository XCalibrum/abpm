// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Każda lista zgłasza czatowi na ekranie swój stan. Trasy bierzemy z `App.tsx`: nowa trasa musi trafić na listę
 * list (i przejść próbę zgłoszenia) albo pozostałych ekranów, inaczej test pada.
 */
import { render, waitFor } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import appSource from "@/App.tsx?raw";
import { AgentsPage } from "@/modules/agents/AgentsPage";
import { KnowledgePage, SkillsPage } from "@/modules/agents/LibraryPages";
import { ConversationsRoute } from "@/modules/chat/ChatHistory";
import { TemplatesPage } from "@/modules/form_library/TemplatesPage";
import { GuidesPage } from "@/modules/guides/GuidesPage";
import { LibraryPage } from "@/modules/library/LibraryPage";
import { ObjectDataPage } from "@/modules/objects/ObjectDataPage";
import { ObjectsPage } from "@/modules/objects/ObjectsPage";
import { PageDevicesPage } from "@/modules/pages/Devices";
import { PagesPage } from "@/modules/pages/PagesPage";
import { ProcessesPage } from "@/modules/process_editor/ProcessesPage";
import { ActivityPage, ForeignControlPage, ResultsPage, RunsPage, TasksPage, UsagePage } from "@/modules/runs";
import { CredentialsPage } from "@/modules/services/CredentialsPage";
import { McpCatalogPage } from "@/modules/services/McpCatalogPage";
import { McpPage } from "@/modules/services/McpPage";
import { PortalCatalogPage } from "@/modules/services/McpPortalPage";
import { ServicesPage } from "@/modules/services/ServicesPage";
import { AdvancedViewProvider, CurrentUserProvider } from "@/modules/shell";
import { SharingPage } from "@/modules/sharing/SharingPage";
import { RelationsSearchPage } from "@/modules/sources";
import { TriggerEventsPage } from "@/modules/triggers/TriggerEvents";
import { TriggersPage } from "@/modules/triggers/TriggersPage";
import { GuestsConfigPage } from "@/modules/guests/GuestsConfigPage";
import { GuestsPage } from "@/modules/guests/GuestsPanel";
import { UsersPage } from "@/modules/users/UsersPage";
import { currentView, snapshot } from "@/shared/assistantView";

interface ListRoute {
  /** `path` z `App.tsx` */
  route: string;
  element: ReactElement;
  url?: string;
}

/** nazwa komponentu trasy w `App.tsx` → listy, które pokazuje */
const LISTS: Record<string, ListRoute[]> = {
  ProcessesPage: [{ route: "processes", element: <ProcessesPage /> }],
  AgentsPage: [{ route: "agents", element: <AgentsPage /> }],
  SkillsPage: [{ route: "config/skills", element: <SkillsPage /> }],
  KnowledgePage: [{ route: "config/knowledge", element: <KnowledgePage /> }],
  ServicesPage: [{ route: "config/services", element: <ServicesPage /> }],
  CredentialsPage: [{ route: "config/credentials", element: <CredentialsPage /> }],
  McpPage: [{ route: "config/mcp", element: <McpPage /> }],
  ObjectsPage: [{ route: "config/objects", element: <ObjectsPage /> }],
  PagesPage: [
    { route: "pages", element: <PagesPage /> },
    { route: "config/pages", element: <PagesPage config /> },
  ],
  TriggersPage: [{ route: "config/triggers", element: <TriggersPage /> }],
  TemplatesPage: [{ route: "forms", element: <TemplatesPage /> }],
  GuidesRoute: [{ route: "guides", element: <GuidesPage /> }],
  LibraryPage: [{ route: "library", element: <LibraryPage /> }],
  RunsPage: [{ route: "runs", element: <RunsPage /> }],
  ForeignControlPage: [{ route: "runs/foreign", element: <ForeignControlPage /> }],
  ActivityPage: [{ route: "log", element: <ActivityPage /> }],
  UsagePage: [
    { route: "usage", element: <UsagePage /> },
    { route: "usage", element: <UsagePage />, url: "/usage?tab=calls" },
  ],
  TasksPage: [{ route: "tasks", element: <TasksPage /> }],
  ResultsPage: [{ route: "tasks/results", element: <ResultsPage /> }],
  ConversationsRoute: [{ route: "agents/:agentId/chats", element: <ConversationsRoute />, url: "/agents/a1/chats" }],
  UsersPage: [
    { route: "config/users", element: <UsersPage /> },
    { route: "config/users", element: <UsersPage />, url: "/config/users?tab=groups" },
    { route: "config/users", element: <UsersPage />, url: "/config/users?tab=roles" },
  ],
  SharingPage: [
    { route: "config/sharing", element: <SharingPage /> },
    { route: "config/sharing", element: <SharingPage />, url: "/config/sharing?tab=import" },
  ],
  McpCatalogPage: [{ route: "config/mcp/catalog", element: <McpCatalogPage /> }],
  PortalCatalogPage: [{ route: "config/sharing/catalog", element: <PortalCatalogPage /> }],
  TriggerEventsPage: [{ route: "config/triggers/:serviceId/events", element: <TriggerEventsPage />, url: "/config/triggers/s1/events" }],
  PageDevicesPage: [{ route: "config/triggers/:serviceId/devices", element: <PageDevicesPage />, url: "/config/triggers/s1/devices" }],
  RelationsSearchPage: [{ route: "config/knowledge/relations", element: <RelationsSearchPage /> }],
  GuestsPage: [{ route: "config/triggers/:serviceId/guests", element: <GuestsPage />, url: "/config/triggers/s1/guests" }],
  GuestsConfigPage: [
    { route: "config/guests", element: <GuestsConfigPage /> },
    { route: "config/guests", element: <GuestsConfigPage />, url: "/config/guests?tab=groups" },
  ],
  // lista rekordów zgłasza się własnym rodzajem (etap 1)
  ObjectDataPage: [{ route: "config/objects/:objectId/data", element: <ObjectDataPage />, url: "/config/objects/o1/data" }],
};

/** ekrany, które nie są listą (formularze, szczegóły, edytory, strony publiczne). Ich czas przyjdzie w etapie 3 */
const OTHERS = new Set(
  (
    "AbpmToolsPage AbpmToolsetPage AddonPage AgentChildCreatePage AgentCreatePage AgentPage AppShell AutonomyPage BrokerServicePage ChatPage CheckpointFormPage " +
    "CompilerPage ConnectorServicePage ConsentPage CredentialFormPage DoctorPage ExternalObjectPage FolderFormPage GroupPage GuestGroupPage GuidePage PeopleNewPage PersonPage Home KioskPage KnowledgeFilePage " +
    "KnowledgeFormPage LibraryFilePage LiveDetailPage LogRedirect McpImportPage McpPackagePage McpServerFormPage MissingLinkPage " +
    "MySettingsPage Navigate ObjectFormPage OperationTryPage PackageBuilderPage PackageEditPage PackagePage PageDevicePage " +
    "PageEditorPage PageRecordPage PageRunPage PageSharePage PageViewPage PasswordPage PendingLinkPage PoolFormPage PortalPackPage " +
    "ProcessChannelsPage ProcessCreatePage ProcessEditorPage ProcessHistoryPage ProcessInputsPage ProcessPropertiesPage " +
    "ProcessPublishPage ProcessStartPage ProcessVersionPreviewPage PublicFormPage PublicPagePage QuickActionFormPage RecordFormPage " +
    "RecordLayoutPage RecordTriggerFormPage RelatedFormPage RelationFormPage ResourceVersionPage ResultPage RoleCreatePage RolePage " +
    "PublicAddonPage RunPage RunStartPage ServiceDetailPage ServiceOperationFormPage ServiceWizardPage SetPasswordPage SetUserPasswordPage " +
    "SettingsPage SkillFormPage SourceDocumentPage StepFormBuilderPage StepFormPage SubRunPage TaskGroupPage TemplatePage " +
    "TriggerFormPage TriggerHookPage TriggerTestPage UserCreatePage UserPage ViewFormPage " +
    "FieldFlowPage FieldValuesPage RecordTypesPage ValidationRulePage"
  ).split(" "),
);

const ROUTES = [...appSource.matchAll(/<Route\s+(?:path="([^"]*)"|index)\s+element=\{<([A-Za-z]+)/g)].map((m) => ({ path: m[1] ?? "", element: m[2]! }));

/** jedna odpowiedź na wszystko: puste listy we wszystkich kształtach, których listy szukają */
const EMPTY = {
  permissions: ["*"],
  items: [], total: 0, letters: [], folders: [], folder_counts: {}, all_total: 0, unread: 0, processes: [], total_all: 0, statuses: [],
  providers: [], credential_kinds: {}, groups: {}, series: [], calls: 0, priced_calls: 0, running: [], queued: [], running_total: 0,
  queued_total: 0, limit: 1, config: {}, online: true, fields: [], name: "X", id: "o1", page: "Strona", published: true, consent: true, slug: "s", icon: "",
};

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      if (String(input).includes("/live/stream")) return new Promise<Response>(() => undefined);
      return new Response(JSON.stringify(EMPTY), { status: 200, headers: { "Content-Type": "application/json" } });
    }),
  );
});

describe("listy zgłaszają stan czatowi na ekranie", () => {
  it("każda trasa z App.tsx jest listą albo świadomie nią nie jest", () => {
    expect(ROUTES.length).toBeGreaterThan(100);
    const unknown = ROUTES.filter((r) => !(r.element in LISTS) && !OTHERS.has(r.element)).map((r) => `${r.path} ${r.element}`);
    expect(unknown).toEqual([]);
    // wpis na liście list odpowiada prawdziwej trasie
    for (const [element, cases] of Object.entries(LISTS))
      for (const c of cases) expect(ROUTES).toContainEqual({ path: c.route, element });
  });

  it.each(Object.values(LISTS).flat().map((c) => [c.url ?? `/${c.route}`, c] as const))("%s", async (url, c) => {
    const view = render(
      <MemoryRouter initialEntries={[url]}>
        <CurrentUserProvider>
          <AdvancedViewProvider>
            <Routes>
              <Route path={c.route} element={c.element} />
            </Routes>
          </AdvancedViewProvider>
        </CurrentUserProvider>
      </MemoryRouter>,
    );
    await waitFor(() => expect(currentView()).not.toBeNull(), { timeout: 3000 });
    const screen = snapshot(url);
    if (c.route.endsWith("/data")) expect(screen.kind).toBe("object_data");
    else {
      expect(screen.kind).toBe("list");
      const params = screen.state!.params as { key: string }[];
      expect(params.length).toBeGreaterThan(0);
      expect(new Set(params.map((p) => p.key)).size).toBe(params.length);
    }
    view.unmount();
    expect(currentView()).toBeNull();
  });
});

/** Nowa lista poza trasami (zakładka, karta) też ma się zgłosić albo trafić na listę wyjątków. */
describe("każdy plik z listą zgłasza ją czatowi", () => {
  const sources = import.meta.glob("/src/modules/**/*.tsx", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
  /** wspólne kontrolki, wybór w formularzu i karty na ekranach szczegółów */
  const CARDS = [
    "design_system/",
    "agents/SubAgentPicker",
    "runs/RepairCases",
    "runs/RunEffects",
    "runs/RunRewind",
    "runs/TaskGroups",
    "settings/",
    "guests/GroupPage",
    "sources/FilesCard",
    "sharing/PackageBuilderPage",
  ];

  it("bez wyjątków spoza tej listy", () => {
    const missing = Object.entries(sources)
      .filter(([path]) => !path.includes("/tests/") && !CARDS.some((c) => path.includes(`/modules/${c}`)))
      .filter(([, code]) => /<Pagination\b|<TileGrid\b|useClientList[(<]/.test(code) && !code.includes("useAssistantList(") && !code.includes("useAssistantView(") && !code.includes("<FolderView"))
      .map(([path]) => path);
    expect(missing).toEqual([]);
  });
});
