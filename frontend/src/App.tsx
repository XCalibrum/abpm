// SPDX-License-Identifier: LicenseRef-ABPM
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AddonPage, PublicAddonPage } from "@/modules/addons";
import { AgentPage } from "@/modules/agents/AgentPage";
import { AgentChildCreatePage, AgentCreatePage, AgentsPage } from "@/modules/agents/AgentsPage";
import { KnowledgeFormPage, KnowledgePage, SkillFormPage, SkillsPage } from "@/modules/agents/LibraryPages";
import { SeasonLayer } from "@/modules/shell/SeasonLayer";
import { KnowledgeFilePage, SourceDocumentPage, RelationFormPage, RelationsSearchPage } from "@/modules/sources";
import { ChatPage } from "@/modules/chat/ChatPage";
import { ConversationsRoute } from "@/modules/chat/ChatHistory";
import { SubRunPage } from "@/modules/chat/SubRunPage";
import { ErrorBoundary, FolderFormPage } from "@/modules/design_system";
import { PoolFormPage } from "@/modules/process_editor/PoolFormPage";
import { CheckpointFormPage } from "@/modules/process_editor/CheckpointFormPage";
import { ProcessEditorPage } from "@/modules/process_editor/ProcessEditorPage";
import { ProcessChannelsPage } from "@/modules/process_editor/ProcessChannelsPage";
import { ProcessCreatePage, ProcessesPage } from "@/modules/process_editor/ProcessesPage";
import { ProcessInputsPage, ProcessPropertiesPage, ProcessStartPage } from "@/modules/process_editor/ProcessFormPages";
import { LiveDetailPage } from "@/modules/live";
import { ActivityPage, ForeignControlPage, ResultPage, ResultsPage, RunPage, RunsPage, RunStartPage, TaskGroupPage, TasksPage, UsagePage } from "@/modules/runs";
import { ProcessHistoryPage, ProcessPublishPage, ProcessVersionPreviewPage } from "@/modules/process_editor/VersionPages";
import { AutonomyPage } from "@/modules/process_editor/AutonomyPage";
import { CompilerPage } from "@/modules/process_editor/CompilerPage";
import { DoctorPage } from "@/modules/process_editor/DoctorPage";
import { StepFormPage } from "@/modules/process_editor/StepFormPage";
import { TemplatePage } from "@/modules/form_library/TemplatePage";
import { TemplatesPage } from "@/modules/form_library/TemplatesPage";
import { StepFormBuilderPage } from "@/modules/process_editor/StepFormBuilderPage";
import { CredentialFormPage, CredentialsPage } from "@/modules/services/CredentialsPage";
import { McpCatalogPage } from "@/modules/services/McpCatalogPage";
import { McpImportPage } from "@/modules/services/McpImportPage";
import { McpPackagePage } from "@/modules/services/McpPackagePage";
import { PortalCatalogPage, PortalPackPage } from "@/modules/services/McpPortalPage";
import { McpPage, McpServerFormPage } from "@/modules/services/McpPage";
import { AbpmToolsPage, AbpmToolsetPage } from "@/modules/services/AbpmToolsPages";
import { PackageBuilderPage } from "@/modules/sharing/PackageBuilderPage";
import { PackageEditPage } from "@/modules/sharing/PackageEditPage";
import { PackagePage } from "@/modules/sharing/PackagePage";
import { SharingPage } from "@/modules/sharing/SharingPage";
import { OperationTryPage } from "@/modules/services/OperationTryPage";
import { ServiceOperationFormPage } from "@/modules/services/ServiceOperationFormPage";
import { ServiceDetailPage } from "@/modules/services/ServiceDetailPage";
import { ServicesPage } from "@/modules/services/ServicesPage";
import { BrokerServicePage } from "@/modules/services/BrokerPages";
import { ConnectorServicePage } from "@/modules/services/ConnectorServicePage";
import { ServiceWizardPage } from "@/modules/services/ServiceWizard";
import { SettingsPage } from "@/modules/settings/SettingsPage";
import { ResourceVersionPage } from "@/modules/design_system";
import { PageEditorPage } from "@/modules/pages/PageEditor";
import { PageViewPage } from "@/modules/pages/PageView";
import { PageRecordPage } from "@/modules/pages/RecordPage";
import { PageRunPage } from "@/modules/pages/RunPage";
import { PublicPagePage } from "@/modules/pages/PublicPage";
import { KioskPage } from "@/modules/pages/KioskPage";
import { PageDevicePage, PageDevicesPage } from "@/modules/pages/Devices";
import { PagesPage, PageSharePage } from "@/modules/pages/PagesPage";
import { ObjectDataPage, RecordFormPage } from "@/modules/objects/ObjectDataPage";
import { ViewFormPage } from "@/modules/objects/ViewFormPage";
import { RecordLayoutPage } from "@/modules/objects/RecordLayoutPage";
import { RelatedFormPage } from "@/modules/objects/RelatedFormPage";
import { FieldFlowPage, FieldValuesPage, RecordTypesPage } from "@/modules/objects/FieldRulesPages";
import { ValidationRulePage } from "@/modules/objects/ValidationRulePage";
import { QuickActionFormPage } from "@/modules/objects/QuickActionFormPage";
import { RecordTriggerFormPage } from "@/modules/objects/RecordTriggerFormPage";
import { ExternalObjectPage } from "@/modules/objects/ExternalObjectPage";
import { ObjectFormPage, ObjectsPage } from "@/modules/objects/ObjectsPage";
import { TriggerEventsPage } from "@/modules/triggers/TriggerEvents";
import { GuestGroupPage } from "@/modules/guests/GroupPage";
import { GuestsConfigPage } from "@/modules/guests/GuestsConfigPage";
import { GuestsPage } from "@/modules/guests/GuestsPanel";
import { PeopleNewPage, PersonPage } from "@/modules/guests/PersonPages";
import { PublicFormPage } from "@/modules/triggers/PublicFormPage";
import { TriggerFormPage, TriggerHookPage, TriggerTestPage, TriggersPage } from "@/modules/triggers/TriggersPage";
import { GuidePage } from "@/modules/guides/GuidePage";
import { GuidesPage } from "@/modules/guides/GuidesPage";
import { LibraryFilePage } from "@/modules/library/LibraryFilePage";
import { LibraryPage } from "@/modules/library/LibraryPage";
import { ConsentPage } from "@/modules/ext_apps";
import { MissingLinkPage, PendingLinkPage } from "@/modules/links";
import { MySettingsPage } from "@/modules/shell/MySettingsPage";
import { AppShell, AuthGate, Home, ServerGuard, useAccess } from "@/modules/shell";
import { SetPasswordPage } from "@/modules/users/SetPasswordPage";
import { PasswordPage, SetUserPasswordPage, UserCreatePage, UserPage } from "@/modules/users/UserPages";
import { GroupPage } from "@/modules/users/GroupPages";
import { RoleCreatePage, RolePage } from "@/modules/users/RolePages";
import { UsersPage } from "@/modules/users/UsersPage";

/** Dawne adresy Zatoki i Kolejki zadań: teraz widok Dziennika na żywo (parametry, np. `demo=1`, przechodzą dalej). */
function LogRedirect({ sea }: { sea?: boolean }) {
  const params = new URLSearchParams(useLocation().search);
  if (sea || params.get("view") === "live") params.set("view", "sea");
  else if (params.get("view") === "sea") params.set("view", "list");
  const query = params.toString();
  return <Navigate to={query ? `/log?${query}` : "/log"} replace />;
}

/** Lista przewodników: „Nowy” i import tylko dla autorów, wykonywać może każdy. */
function GuidesRoute() {
  const { allows } = useAccess();
  return <GuidesPage canManage={allows("guide.manage")} />;
}

export function App() {
  return (
    <ServerGuard>
    <SeasonLayer />
    <AuthGate>
      <ErrorBoundary>
      <Routes>
        <Route path="public/password" element={<SetPasswordPage />} />
        <Route path="public/form/:token" element={<PublicFormPage />} />
        <Route path="public/page/:token" element={<PublicPagePage />} />
        <Route path="public/page/:token/:pageId" element={<PublicPagePage />} />
        <Route path="public/x/:addonId/:token" element={<PublicAddonPage />} />
        <Route path="kiosk/:kid" element={<KioskPage />} />
        <Route path="kiosk/:kid/:pageId" element={<KioskPage />} />
        <Route path="oauth/authorize" element={<ConsentPage />} />
        <Route element={<AppShell />}>
          <Route index element={<Home />} />
          <Route path="addons/:addonId/*" element={<AddonPage />} />
          <Route path="processes" element={<ProcessesPage />} />
          <Route path="processes/new" element={<ProcessCreatePage />} />
          <Route path="processes/:processId" element={<ProcessEditorPage />} />
          <Route path="processes/:processId/doctor" element={<DoctorPage />} />
          <Route path="processes/:processId/autonomy" element={<AutonomyPage />} />
          <Route path="processes/:processId/compiler" element={<CompilerPage />} />
          <Route path="processes/:processId/publish" element={<ProcessPublishPage />} />
          <Route path="processes/:processId/history" element={<ProcessHistoryPage />} />
          <Route path="processes/:processId/versions/:version" element={<ProcessVersionPreviewPage />} />
          <Route path="processes/:processId/properties" element={<ProcessPropertiesPage />} />
          <Route path="processes/:processId/start" element={<ProcessStartPage />} />
          <Route path="processes/:processId/inputs" element={<ProcessInputsPage />} />
          <Route path="processes/:processId/channels" element={<ProcessChannelsPage />} />
          <Route path="processes/:processId/pools/:poolId" element={<PoolFormPage />} />
          <Route path="processes/:processId/checkpoints/:checkpointId" element={<CheckpointFormPage />} />
          <Route path="processes/:processId/steps/:stepId" element={<StepFormPage />} />
          <Route path="processes/:processId/steps/:stepId/form" element={<StepFormBuilderPage />} />
          <Route path="runs" element={<RunsPage />} />
          <Route path="runs/foreign" element={<ForeignControlPage />} />
          <Route path="log" element={<ActivityPage />} />
          <Route path="usage" element={<UsagePage />} />
          <Route path="queue" element={<LogRedirect />} />
          <Route path="repairs" element={<Navigate to="/runs" replace />} />
          <Route path="live" element={<LogRedirect sea />} />
          <Route path="live/run/:runId" element={<LiveDetailPage kind="run" />} />
          <Route path="live/agent/:agentId" element={<LiveDetailPage kind="agent" />} />
          <Route path="runs/new" element={<RunStartPage />} />
          <Route path="runs/:runId" element={<RunPage />} />
          <Route path="tasks" element={<TasksPage />} />
          <Route path="tasks/together/:groupKey" element={<TaskGroupPage />} />
          <Route path="tasks/results" element={<ResultsPage />} />
          <Route path="tasks/results/folders/new" element={<FolderFormPage base="/tasks/results" scope="results" titleKey="tasks.tab.results" />} />
          <Route path="tasks/results/folders/:folderId" element={<FolderFormPage base="/tasks/results" scope="results" titleKey="tasks.tab.results" />} />
          <Route path="tasks/results/:resultId" element={<ResultPage />} />
          <Route path="agents" element={<AgentsPage />} />
          <Route path="agents/new" element={<AgentCreatePage />} />
          <Route path="agents/folders/new" element={<FolderFormPage base="/agents" scope="agents" titleKey="nav.agents" />} />
          <Route path="agents/folders/:folderId" element={<FolderFormPage base="/agents" scope="agents" titleKey="nav.agents" />} />
          <Route path="processes/folders/new" element={<FolderFormPage base="/processes" scope="processes" titleKey="nav.processes" />} />
          <Route path="processes/folders/:folderId" element={<FolderFormPage base="/processes" scope="processes" titleKey="nav.processes" />} />
          <Route path="config/skills/folders/new" element={<FolderFormPage base="/config/skills" scope="skills" titleKey="nav.skills" />} />
          <Route path="config/skills/folders/:folderId" element={<FolderFormPage base="/config/skills" scope="skills" titleKey="nav.skills" />} />
          <Route path="config/knowledge/folders/new" element={<FolderFormPage base="/config/knowledge" scope="knowledge" titleKey="nav.knowledge" />} />
          <Route path="config/knowledge/folders/:folderId" element={<FolderFormPage base="/config/knowledge" scope="knowledge" titleKey="nav.knowledge" />} />
          <Route path="agents/:agentId" element={<AgentPage />} />
          <Route path="agents/:agentId/child/new" element={<AgentChildCreatePage />} />
          <Route path="agents/:agentId/chat" element={<ChatPage />} />
          <Route path="agents/:agentId/chat/:conversationId" element={<ChatPage />} />
          <Route path="agents/:agentId/chat/:conversationId/sub/:runId" element={<SubRunPage />} />
          <Route path="agents/:agentId/chats" element={<ConversationsRoute />} />
          <Route path="config/skills" element={<SkillsPage />} />
          <Route path="config/skills/:skillId" element={<SkillFormPage />} />
          <Route path="config/knowledge" element={<KnowledgePage />} />
          <Route path="config/knowledge/:itemId" element={<KnowledgeFormPage />} />
          <Route path="config/knowledge/relations" element={<RelationsSearchPage />} />
          <Route path="config/knowledge/:itemId/relations/new" element={<RelationFormPage />} />
          <Route path="config/knowledge/:itemId/relations/:relationId" element={<RelationFormPage />} />
          <Route path="config/knowledge/:itemId/documents/:docId" element={<SourceDocumentPage />} />
          <Route path="config/knowledge/:itemId/files/:fileId" element={<KnowledgeFilePage />} />
          <Route path="config/services" element={<ServicesPage />} />
          <Route path="config/services/folders/new" element={<FolderFormPage base="/config/services" scope="services" titleKey="nav.services" />} />
          <Route path="config/services/folders/:folderId" element={<FolderFormPage base="/config/services" scope="services" titleKey="nav.services" />} />
          <Route path="config/credentials/folders/new" element={<FolderFormPage base="/config/credentials" scope="credentials" titleKey="nav.credentials" />} />
          <Route path="config/credentials/folders/:folderId" element={<FolderFormPage base="/config/credentials" scope="credentials" titleKey="nav.credentials" />} />
          <Route path="config/mcp/folders/new" element={<FolderFormPage base="/config/mcp" scope="mcp" titleKey="nav.mcp" />} />
          <Route path="config/mcp/folders/:folderId" element={<FolderFormPage base="/config/mcp" scope="mcp" titleKey="nav.mcp" />} />
          <Route path="config/services/new" element={<ServiceWizardPage />} />
          <Route path="config/services/new-broker" element={<BrokerServicePage />} />
          <Route path="config/services/new-system" element={<ConnectorServicePage />} />
          <Route path="config/services/:serviceId" element={<ServiceDetailPage />} />
          <Route path="config/services/:serviceId/operations/new" element={<ServiceOperationFormPage />} />
          <Route path="config/services/:serviceId/operations/:operation/edit" element={<ServiceOperationFormPage />} />
          <Route path="config/services/:serviceId/operations/:operation" element={<OperationTryPage />} />
          <Route path="config/credentials" element={<CredentialsPage />} />
          <Route path="config/credentials/:credentialId" element={<CredentialFormPage />} />
          <Route path="config/sharing" element={<SharingPage />} />
          <Route path="config/sharing/catalog" element={<PortalCatalogPage />} />
          <Route path="config/sharing/catalog/:slug" element={<PortalPackPage />} />
          <Route path="config/sharing/new" element={<PackageBuilderPage />} />
          <Route path="config/sharing/:packageId/edit" element={<PackageEditPage />} />
          <Route path="config/sharing/:packageId" element={<PackagePage />} />
          <Route path="config/guests" element={<GuestsConfigPage />} />
          <Route path="config/guests/people/new" element={<PeopleNewPage />} />
          <Route path="config/guests/people/:personId" element={<PersonPage />} />
          <Route path="config/guests/groups/new" element={<GuestGroupPage />} />
          <Route path="config/guests/groups/:groupId" element={<GuestGroupPage />} />
          <Route path="config/users" element={<UsersPage />} />
          <Route path="config/users/new" element={<UserCreatePage />} />
          <Route path="config/users/:userId" element={<UserPage />} />
          <Route path="config/users/roles/new" element={<RoleCreatePage />} />
          <Route path="config/users/roles/:roleKey" element={<RolePage />} />
          <Route path="config/groups" element={<Navigate to="/config/users?tab=groups" replace />} />
          <Route path="config/users/groups/new" element={<GroupPage />} />
          <Route path="config/users/groups/:groupId" element={<GroupPage />} />
          <Route path="config/users/:userId/password" element={<SetUserPasswordPage />} />
          <Route path="account/settings" element={<MySettingsPage />} />
          <Route path="account/password" element={<PasswordPage />} />
          <Route path="guides" element={<GuidesRoute />} />
          <Route path="guides/new" element={<GuidePage />} />
          <Route path="guides/:guideId" element={<GuidePage />} />
          <Route path="guides/folders/new" element={<FolderFormPage base="/guides" scope="guides" titleKey="nav.guides" />} />
          <Route path="guides/folders/:folderId" element={<FolderFormPage base="/guides" scope="guides" titleKey="nav.guides" />} />
          <Route path="library" element={<LibraryPage />} />
          <Route path="library/folders/new" element={<FolderFormPage base="/library" scope="library" titleKey="nav.library" />} />
          <Route path="library/folders/:folderId" element={<FolderFormPage base="/library" scope="library" titleKey="nav.library" />} />
          <Route path="library/:fileId" element={<LibraryFilePage />} />
          <Route path="forms" element={<TemplatesPage />} />
          <Route path="forms/new" element={<TemplatePage />} />
          <Route path="forms/:templateId" element={<TemplatePage />} />
          <Route path="forms/folders/new" element={<FolderFormPage base="/forms" scope="forms" titleKey="nav.forms" />} />
          <Route path="forms/folders/:folderId" element={<FolderFormPage base="/forms" scope="forms" titleKey="nav.forms" />} />
          <Route path="pages" element={<PagesPage />} />
          <Route path="pages/:pageId" element={<PageViewPage />} />
          <Route path="pages/:pageId/records/:componentId/:recordId" element={<PageRecordPage />} />
            <Route path="pages/:pageId/run/:componentId" element={<PageRunPage />} />
          <Route path="config/pages" element={<PagesPage config />} />
          <Route path="config/pages/new" element={<PageEditorPage />} />
          <Route path="config/pages/:pageId" element={<PageEditorPage />} />
          <Route path="config/pages/:pageId/share" element={<PageSharePage />} />
          <Route path="config/objects" element={<ObjectsPage />} />
          <Route path="config/objects/folders/new" element={<FolderFormPage base="/config/objects" scope="objects" titleKey="nav.objects" />} />
          <Route path="config/objects/folders/:folderId" element={<FolderFormPage base="/config/objects" scope="objects" titleKey="nav.objects" />} />
          <Route path="config/pages/folders/new" element={<FolderFormPage base="/config/pages" scope="pages" titleKey="nav.pages_config" />} />
          <Route path="config/pages/folders/:folderId" element={<FolderFormPage base="/config/pages" scope="pages" titleKey="nav.pages_config" />} />
          <Route path="config/triggers/folders/new" element={<FolderFormPage base="/config/triggers" scope="triggers" titleKey="nav.triggers" />} />
          <Route path="config/triggers/folders/:folderId" element={<FolderFormPage base="/config/triggers" scope="triggers" titleKey="nav.triggers" />} />
          <Route path="config/objects/:objectId/publish" element={<ResourceVersionPage kind="publish" param="objectId" apiPrefix="/objects" uiPrefix="/config/objects" listLabelKey="nav.objects" listTo="/config/objects" />} />
          <Route path="config/objects/:objectId/history" element={<ResourceVersionPage kind="history" param="objectId" apiPrefix="/objects" uiPrefix="/config/objects" listLabelKey="nav.objects" listTo="/config/objects" />} />
          <Route path="config/pages/:pageId/publish" element={<ResourceVersionPage kind="publish" param="pageId" apiPrefix="/pages" uiPrefix="/config/pages" listLabelKey="nav.pages_config" listTo="/config/pages" />} />
          <Route path="config/pages/:pageId/history" element={<ResourceVersionPage kind="history" param="pageId" apiPrefix="/pages" uiPrefix="/config/pages" listLabelKey="nav.pages_config" listTo="/config/pages" />} />
          <Route path="config/objects/new-external" element={<ExternalObjectPage />} />
          <Route path="config/objects/:objectId" element={<ObjectFormPage />} />
          <Route path="config/objects/:objectId/data" element={<ObjectDataPage />} />
          <Route path="config/objects/:objectId/data/:recordId" element={<RecordFormPage />} />
          <Route path="config/objects/:objectId/views/:viewId" element={<ViewFormPage />} />
          <Route path="config/objects/:objectId/layouts/:layoutKey" element={<RecordLayoutPage />} />
          <Route path="config/objects/:objectId/related/:relatedId" element={<RelatedFormPage />} />
          <Route path="config/objects/:objectId/fields/:fieldKey/flow" element={<FieldFlowPage />} />
          <Route path="config/objects/:objectId/fields/:fieldKey/values" element={<FieldValuesPage />} />
          <Route path="config/objects/:objectId/types" element={<RecordTypesPage />} />
          <Route path="config/objects/:objectId/rules/:ruleKey" element={<ValidationRulePage />} />
          <Route path="config/objects/:objectId/quick-actions/:actionId" element={<QuickActionFormPage />} />
          <Route path="config/objects/:objectId/record-triggers/:triggerId" element={<RecordTriggerFormPage />} />
          <Route path="config/triggers" element={<TriggersPage />} />
          <Route path="config/triggers/:serviceId" element={<TriggerFormPage />} />
          <Route path="config/triggers/:serviceId/guests" element={<GuestsPage />} />
          <Route path="config/triggers/:serviceId/devices" element={<PageDevicesPage />} />
          <Route path="config/triggers/:serviceId/devices/new" element={<PageDevicePage />} />
          <Route path="config/triggers/:serviceId/devices/:deviceId" element={<PageDevicePage />} />
          <Route path="config/triggers/:serviceId/hook" element={<TriggerHookPage />} />
          <Route path="config/triggers/:serviceId/events" element={<TriggerEventsPage />} />
          <Route path="config/triggers/:serviceId/test" element={<TriggerTestPage />} />
          <Route path="config/mcp" element={<McpPage />} />
          <Route path="config/mcp/abpm" element={<AbpmToolsPage />} />
          <Route path="config/mcp/abpm/:toolsetId" element={<AbpmToolsetPage />} />
          <Route path="config/mcp/import" element={<McpImportPage />} />
          <Route path="config/mcp/catalog" element={<McpCatalogPage />} />
          <Route path="config/mcp/catalog/:slug" element={<McpPackagePage />} />
          <Route path="config/mcp/:serverId" element={<McpServerFormPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="__pending" element={<PendingLinkPage />} />
          <Route path="__missing" element={<MissingLinkPage />} />
          <Route path="*" element={<Home />} />
        </Route>
      </Routes>
      </ErrorBoundary>
    </AuthGate>
    </ServerGuard>
  );
}
