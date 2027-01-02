// SPDX-License-Identifier: LicenseRef-ABPM
/**
 * Tabela adresów: ścieżka kanoniczna (ta z `App.tsx`) i jej zdanie po polsku i po angielsku. Każda trasa z `App.tsx`
 * musi być tutaj albo w `UNTRANSLATED` (pilnuje tego test). `:nazwa` to parametr, `kinds` mówi, czym jest
 * identyfikator: taki parametr w adresie dostaje nazwę elementu i skrót identyfikatora.
 */

/** Rodzaje elementów rozpoznawane przez serwer (`backend/modules/links`). */
export type Kind =
  | "agent" | "agent_run" | "conversation" | "credential" | "folder" | "form" | "group" | "guide" | "knowledge"
  | "library_file" | "mcp" | "object" | "package" | "page" | "process" | "process_run" | "quick_action" | "record"
  | "record_trigger" | "related" | "result" | "service" | "skill" | "trigger" | "user" | "view"
  /** element dodatku: `x.<dodatek>.<nazwa>` */
  | `x.${string}`;

export interface Sentences {
  pl: string;
  en: string;
}

export interface RouteEntry extends Sentences {
  route: string;
  kinds: Record<string, Kind>;
  /** gdy osoba nie może zmieniać elementu: „podgladam” zamiast „edytuje” */
  view?: Sentences;
  /** krótsze zdanie bez parametru nadrzędnego, gdy serwer powiedział, do czego element należy */
  compact?: Sentences & { view?: Sentences };
}

type Extra = Partial<Pick<RouteEntry, "kinds" | "view" | "compact">>;
const r = (route: string, pl: string, en: string, extra: Extra = {}): RouteEntry => ({ route, pl, en, kinds: {}, ...extra });
const s = (pl: string, en: string): Sentences => ({ pl, en });

/** Trasy bez zdania: publiczne i OAuth (adresy w wysłanych wiadomościach), dodatki, dawne przekierowania. */
export const UNTRANSLATED: readonly string[] = [
  "public/password",
  "public/form/:token",
  "public/page/:token",
  "public/page/:token/:pageId",
  "public/x/:addonId/:token",
  // kiosk: adres musi zostać w zakresie aplikacji zainstalowanej na tablecie
  "kiosk/:kid",
  "kiosk/:kid/:pageId",
  "oauth/authorize",
  "addons/:addonId/*",
  "queue",
  "repairs",
  "live",
  "config/groups",
  "__pending",
  "__missing",
  "*",
];

/** Słowo przed nazwą zakładki na końcu zdania. */
export const TAB_WORD: Sentences = { pl: "zakladka", en: "tab" };

/** Wartości `?tab=` (i podzakładek) jako słowa adresu. Wartość spoza tabeli trafia do adresu bez tłumaczenia. */
export const TABS: Record<string, Sentences> = {
  // zużycie
  process: s("proces", "process"),
  agent: s("agent", "agent"),
  user: s("uzytkownik", "user"),
  model: s("model", "model"),
  source: s("zrodlo", "source"),
  calls: s("wywolania", "calls"),
  // ustawienia
  processes: s("procesy", "processes"),
  optimization: s("optymalizacja", "optimization"),
  login: s("logowanie", "login"),
  mail: s("poczta", "mail"),
  languages: s("jezyki", "languages"),
  addons: s("dodatki", "addons"),
  system: s("system", "system"),
  general: s("ogolne", "general"),
  account: s("konto", "account"),
  templates: s("szablony", "templates"),
  // użytkownicy i goście
  users: s("uzytkownicy", "users"),
  groups: s("grupy", "groups"),
  roles: s("role", "roles"),
  people: s("osoby", "people"),
  settings: s("ustawienia", "settings"),
  // współdzielenie
  packages: s("paczki", "packages"),
  import: s("import", "import"),
};

/** Foldery: ta sama strona (nowy albo zmiana) w każdym drzewie zasobów. */
function folderRoutes(base: string, pl: string, en: string): RouteEntry[] {
  return [
    r(`${base}/folders/new`, `dodaje/folder-${pl}`, `adding/${en}-folder`),
    r(`${base}/folders/:folderId`, `edytuje/folder-${pl}/:folderId`, `editing/${en}-folder/:folderId`, { kinds: { folderId: "folder" } }),
  ];
}

/** Strona elementu obiektu: nowy (`sentinel`) albo istniejący. */
function objectPart(segment: string, param: string, kind: Kind, plNew: string, plOne: string, enOne: string, sentinel = "new"): RouteEntry[] {
  const base = `config/objects/:objectId/${segment}`;
  const object = { objectId: "object" as const };
  return [
    r(`${base}/${sentinel}`, `dodaje/${plNew}/w-obiekcie/:objectId`, `adding/${enOne}/in-object/:objectId`, { kinds: object }),
    r(`${base}/:${param}`, `edytuje/${plOne}/:${param}/w-obiekcie/:objectId`, `editing/${enOne}/:${param}/in-object/:objectId`, {
      kinds: { ...object, [param]: kind },
    }),
  ];
}

const PROCESS = { processId: "process" as const };
const AGENT = { agentId: "agent" as const };
const SERVICE = { serviceId: "service" as const };
const TRIGGER = { serviceId: "trigger" as const };
const OBJECT = { objectId: "object" as const };
const PAGE = { pageId: "page" as const };

export const ROUTES: readonly RouteEntry[] = [
  // dodatki: dalsze ekrany układa dodatek w tych kształtach (lista, nowy, element, widok elementu)
  r("addons/:addonId", "przegladam/dodatek/:addonId", "browsing/addon/:addonId"),
  r("addons/:addonId/new/:what", "dodaje/w-dodatku/:addonId/:what", "adding/in-addon/:addonId/:what"),
  r("addons/:addonId/:item", "edytuje/dodatek/:addonId/:item", "editing/addon/:addonId/:item"),
  r("addons/:addonId/:item/:view/:ref", "edytuje/dodatek/:addonId/:item/:view/:ref", "editing/addon/:addonId/:item/:view/:ref"),
  // piloty (dodatek Pilot): własne zdania, dosłowniejsze od ogólnych dla dodatków
  r("addons/pilot", "przegladam/piloty", "browsing/remotes"),
  r("addons/pilot/new/pilot", "dodaje/pilota", "adding/remote"),
  r("addons/pilot/:pilotId", "uzywam/pilota/:pilotId", "using/remote/:pilotId", { kinds: { pilotId: "x.pilot.pilot" } }),
  r("addons/pilot/:pilotId/edit", "edytuje/pilota/:pilotId", "editing/remote/:pilotId", { kinds: { pilotId: "x.pilot.pilot" } }),
  r("addons/pilot/:pilotId/edit/:elementId", "edytuje/przycisk/:elementId/pilota/:pilotId", "editing/button/:elementId/of-remote/:pilotId", { kinds: { pilotId: "x.pilot.pilot" } }),
  // testy wymagań (dodatek Tester)
  r("addons/tester", "przegladam/testy", "browsing/tests"),
  r("addons/tester/new/test", "dodaje/test", "adding/test"),
  r("addons/tester/machines/list", "przegladam/maszyny-testowe", "browsing/test-machines"),
  r("addons/tester/list/suites", "przegladam/zestawy-testow", "browsing/test-suites"),
  r("addons/tester/new/suite", "dodaje/zestaw-testow", "adding/test-suite"),
  r("addons/tester/suites/:suiteId", "edytuje/zestaw-testow/:suiteId", "editing/test-suite/:suiteId", { kinds: { suiteId: "x.tester.suite" } }),
  r("addons/tester/suites/:suiteId/run/:runId", "sprawdzam/przejscie/:runId/zestawu-testow/:suiteId", "checking/pass/:runId/of-test-suite/:suiteId", { kinds: { suiteId: "x.tester.suite" } }),
  r("addons/tester/:testId", "edytuje/test/:testId", "editing/test/:testId", { kinds: { testId: "x.tester.test" } }),
  r("addons/tester/:testId/point/:pointId", "edytuje/punkt/:pointId/testu/:testId", "editing/point/:pointId/of-test/:testId", { kinds: { testId: "x.tester.test" } }),
  r("addons/tester/:testId/run/:runId", "wykonuje/przejscie/:runId/testu/:testId", "running/pass/:runId/of-test/:testId", { kinds: { testId: "x.tester.test" } }),
  // procesy
  r("processes", "przegladam/procesy", "browsing/processes"),
  r("processes/new", "dodaje/proces", "adding/process"),
  r("processes/:processId", "edytuje/proces/:processId", "editing/process/:processId", {
    kinds: PROCESS,
    view: s("podgladam/proces/:processId", "viewing/process/:processId"),
  }),
  r("processes/:processId/doctor", "sprawdzam/proces/:processId", "checking/process/:processId", { kinds: PROCESS }),
  r("processes/:processId/compiler", "mierze/programy-w-procesie/:processId", "measuring/process-programs/:processId", { kinds: PROCESS }),
  r("processes/:processId/autonomy", "mierze/decyzje-w-procesie/:processId", "measuring/process-decisions/:processId", { kinds: PROCESS }),
  r("processes/:processId/publish", "publikuje/proces/:processId", "publishing/process/:processId", { kinds: PROCESS }),
  r("processes/:processId/history", "przegladam/historie-procesu/:processId", "browsing/process-history/:processId", { kinds: PROCESS }),
  r("processes/:processId/versions/:version", "podgladam/wersje/:version/procesu/:processId", "viewing/version/:version/of-process/:processId", { kinds: PROCESS }),
  r("processes/:processId/properties", "edytuje/wlasciwosci-procesu/:processId", "editing/process-properties/:processId", { kinds: PROCESS }),
  r("processes/:processId/start", "edytuje/start-procesu/:processId", "editing/process-start/:processId", { kinds: PROCESS }),
  r("processes/:processId/inputs", "edytuje/dane-wejsciowe-procesu/:processId", "editing/process-inputs/:processId", { kinds: PROCESS }),
  r("processes/:processId/channels", "edytuje/kanaly-procesu/:processId", "editing/process-channels/:processId", { kinds: PROCESS }),
  r("processes/:processId/pools/new", "dodaje/tor/w-procesie/:processId", "adding/lane/in-process/:processId", { kinds: PROCESS }),
  r("processes/:processId/pools/:poolId", "edytuje/tor/:poolId/procesu/:processId", "editing/lane/:poolId/of-process/:processId", { kinds: PROCESS }),
  r("processes/:processId/checkpoints/:checkpointId", "edytuje/punkt-kontrolny/:checkpointId/procesu/:processId", "editing/checkpoint/:checkpointId/of-process/:processId", { kinds: PROCESS }),
  r("processes/:processId/steps/:stepId", "edytuje/krok/:stepId/procesu/:processId", "editing/step/:stepId/of-process/:processId", { kinds: PROCESS }),
  r("processes/:processId/steps/:stepId/form", "edytuje/formularz-kroku/:stepId/procesu/:processId", "editing/step-form/:stepId/of-process/:processId", { kinds: PROCESS }),
  ...folderRoutes("processes", "procesow", "process"),

  // uruchomienia, zadania, dziennik
  r("runs", "przegladam/przebiegi", "browsing/runs"),
  r("runs/foreign", "przegladam/obce-dane", "browsing/foreign-data"),
  r("runs/new", "uruchamiam/proces", "running/process"),
  r("runs/:runId", "podgladam/przebieg/:runId", "viewing/run/:runId", { kinds: { runId: "process_run" } }),
  r("log", "przegladam/dziennik", "browsing/log"),
  r("usage", "przegladam/zuzycie", "browsing/usage"),
  r("live/run/:runId", "podgladam/przebieg-na-zywo/:runId", "viewing/live-run/:runId", { kinds: { runId: "agent_run" } }),
  r("live/agent/:agentId", "podgladam/agenta-na-zywo/:agentId", "viewing/live-agent/:agentId", { kinds: AGENT }),
  r("tasks", "przegladam/zadania", "browsing/tasks"),
  r("tasks/together/:groupKey", "wykonuje/zadania-razem/:groupKey", "answering/tasks-together/:groupKey"),
  r("tasks/results", "przegladam/wyniki-zadan", "browsing/task-results"),
  r("tasks/results/:resultId", "podgladam/wynik/:resultId", "viewing/result/:resultId", { kinds: { resultId: "result" } }),
  ...folderRoutes("tasks/results", "wynikow", "result"),

  // agenci i rozmowy
  r("agents", "przegladam/agentow", "browsing/agents"),
  r("agents/new", "dodaje/agenta", "adding/agent"),
  r("agents/:agentId", "edytuje/agenta/:agentId", "editing/agent/:agentId", { kinds: AGENT, view: s("podgladam/agenta/:agentId", "viewing/agent/:agentId") }),
  r("agents/:agentId/child/new", "dodaje/podagenta/agenta/:agentId", "adding/sub-agent/of-agent/:agentId", { kinds: AGENT }),
  r("agents/:agentId/chat", "rozmawiam/z-agentem/:agentId", "chatting/with-agent/:agentId", { kinds: AGENT }),
  r("agents/:agentId/chat/:conversationId", "rozmawiam/z-agentem/:agentId/rozmowa/:conversationId", "chatting/with-agent/:agentId/conversation/:conversationId", {
    kinds: { ...AGENT, conversationId: "conversation" },
  }),
  r("agents/:agentId/chat/:conversationId/sub/:runId", "podgladam/zlecenie/:runId/w-rozmowie/:conversationId/z-agentem/:agentId", "viewing/delegation/:runId/in-conversation/:conversationId/with-agent/:agentId", {
    kinds: { ...AGENT, conversationId: "conversation", runId: "agent_run" },
  }),
  r("agents/:agentId/chats", "przegladam/rozmowy-z-agentem/:agentId", "browsing/chats-with-agent/:agentId", { kinds: AGENT }),
  ...folderRoutes("agents", "agentow", "agent"),

  // skille i wiedza
  r("config/skills", "przegladam/skille", "browsing/skills"),
  r("config/skills/new", "dodaje/skill", "adding/skill"),
  r("config/skills/:skillId", "edytuje/skill/:skillId", "editing/skill/:skillId", {
    kinds: { skillId: "skill" },
    view: s("podgladam/skill/:skillId", "viewing/skill/:skillId"),
  }),
  ...folderRoutes("config/skills", "skilli", "skill"),
  r("config/knowledge", "przegladam/wiedze", "browsing/knowledge"),
  r("config/knowledge/new", "dodaje/zrodlo-wiedzy", "adding/knowledge-source"),
  r("config/knowledge/:itemId", "edytuje/zrodlo-wiedzy/:itemId", "editing/knowledge-source/:itemId", {
    kinds: { itemId: "knowledge" },
    view: s("podgladam/zrodlo-wiedzy/:itemId", "viewing/knowledge-source/:itemId"),
  }),
  r("config/knowledge/relations", "przegladam/powiazania-wiedzy", "browsing/knowledge-relations"),
  r("config/knowledge/:itemId/relations/new", "dodaje/powiazanie/do-zrodla/:itemId", "adding/relation/to-source/:itemId", { kinds: { itemId: "knowledge" } }),
  r("config/knowledge/:itemId/relations/:relationId", "edytuje/powiazanie/:relationId/ze-zrodla/:itemId", "editing/relation/:relationId/from-source/:itemId", { kinds: { itemId: "knowledge" } }),
  r("config/knowledge/:itemId/documents/:docId", "podgladam/dokument/:docId/ze-zrodla/:itemId", "viewing/document/:docId/from-source/:itemId", { kinds: { itemId: "knowledge" } }),
  r("config/knowledge/:itemId/files/:fileId", "podgladam/plik-wiedzy/:fileId/ze-zrodla/:itemId", "viewing/knowledge-file/:fileId/from-source/:itemId", { kinds: { itemId: "knowledge" } }),
  ...folderRoutes("config/knowledge", "wiedzy", "knowledge"),

  // usługi zewnętrzne, poświadczenia, MCP
  r("config/services", "przegladam/uslugi", "browsing/services"),
  r("config/services/new", "dodaje/usluge", "adding/service"),
  r("config/services/new-broker", "dodaje/broker", "adding/broker"),
  r("config/services/new-system", "dodaje/usluge-systemu", "adding/system-service"),
  r("config/services/:serviceId", "edytuje/usluge/:serviceId", "editing/service/:serviceId", {
    kinds: SERVICE,
    view: s("podgladam/usluge/:serviceId", "viewing/service/:serviceId"),
  }),
  r("config/services/:serviceId/operations/new", "dodaje/operacje/uslugi/:serviceId", "adding/operation/of-service/:serviceId", { kinds: SERVICE }),
  r("config/services/:serviceId/operations/:operation/edit", "edytuje/operacje/:operation/uslugi/:serviceId", "editing/operation/:operation/of-service/:serviceId", { kinds: SERVICE }),
  r("config/services/:serviceId/operations/:operation", "testuje/operacje/:operation/uslugi/:serviceId", "testing/operation/:operation/of-service/:serviceId", { kinds: SERVICE }),
  ...folderRoutes("config/services", "uslug", "service"),
  r("config/credentials", "przegladam/poswiadczenia", "browsing/credentials"),
  r("config/credentials/new", "dodaje/poswiadczenie", "adding/credential"),
  r("config/credentials/:credentialId", "edytuje/poswiadczenie/:credentialId", "editing/credential/:credentialId", {
    kinds: { credentialId: "credential" },
    view: s("podgladam/poswiadczenie/:credentialId", "viewing/credential/:credentialId"),
  }),
  ...folderRoutes("config/credentials", "poswiadczen", "credential"),
  r("config/mcp", "przegladam/serwery-mcp", "browsing/mcp-servers"),
  r("config/mcp/new", "dodaje/serwer-mcp", "adding/mcp-server"),
  r("config/mcp/abpm", "przegladam/narzedzia-xbpm", "browsing/xbpm-tools"),
  r("config/mcp/abpm/:toolsetId", "podgladam/narzedzia-xbpm/:toolsetId", "viewing/xbpm-tools/:toolsetId"),
  r("config/mcp/import", "importuje/serwery-mcp", "importing/mcp-servers"),
  r("config/mcp/catalog", "przegladam/katalog-mcp", "browsing/mcp-catalog"),
  r("config/mcp/catalog/:slug", "podgladam/pakiet-mcp/:slug", "viewing/mcp-package/:slug"),
  r("config/mcp/:serverId", "edytuje/serwer-mcp/:serverId", "editing/mcp-server/:serverId", {
    kinds: { serverId: "mcp" },
    view: s("podgladam/serwer-mcp/:serverId", "viewing/mcp-server/:serverId"),
  }),
  ...folderRoutes("config/mcp", "mcp", "mcp"),

  // współdzielenie
  r("config/sharing", "przegladam/wspoldzielenie", "browsing/sharing"),
  r("config/sharing/catalog", "przegladam/katalog-paczek", "browsing/package-catalog"),
  r("config/sharing/catalog/:slug", "podgladam/paczke-z-katalogu/:slug", "viewing/catalog-package/:slug"),
  r("config/sharing/new", "dodaje/paczke", "adding/package"),
  r("config/sharing/:packageId", "podgladam/paczke/:packageId", "viewing/package/:packageId", { kinds: { packageId: "package" } }),
  r("config/sharing/:packageId/edit", "edytuje/paczke/:packageId", "editing/package/:packageId", { kinds: { packageId: "package" } }),

  // konta
  r("config/users", "przegladam/uzytkownikow", "browsing/users"),
  r("config/users/new", "dodaje/uzytkownika", "adding/user"),
  r("config/users/:userId", "edytuje/uzytkownika/:userId", "editing/user/:userId", { kinds: { userId: "user" } }),
  r("config/users/:userId/password", "zmieniam/haslo-uzytkownika/:userId", "changing/user-password/:userId", { kinds: { userId: "user" } }),
  r("config/users/roles/new", "dodaje/role", "adding/role"),
  r("config/users/roles/:roleKey", "edytuje/role/:roleKey", "editing/role/:roleKey"),
  r("config/users/groups/new", "dodaje/grupe", "adding/group"),
  r("config/users/groups/:groupId", "edytuje/grupe/:groupId", "editing/group/:groupId", { kinds: { groupId: "group" } }),
  r("account/settings", "edytuje/moje-ustawienia", "editing/my-settings"),
  r("account/password", "zmieniam/haslo", "changing/password"),
  r("settings", "edytuje/ustawienia", "editing/settings"),

  // przewodniki, biblioteka, formularze
  r("guides", "przegladam/przewodniki", "browsing/guides"),
  r("guides/new", "dodaje/przewodnik", "adding/guide"),
  r("guides/:guideId", "edytuje/przewodnik/:guideId", "editing/guide/:guideId", {
    kinds: { guideId: "guide" },
    view: s("podgladam/przewodnik/:guideId", "viewing/guide/:guideId"),
  }),
  ...folderRoutes("guides", "przewodnikow", "guide"),
  r("library", "przegladam/biblioteke", "browsing/library"),
  r("library/:fileId", "podgladam/plik/:fileId", "viewing/file/:fileId", { kinds: { fileId: "library_file" } }),
  ...folderRoutes("library", "biblioteki", "library"),
  r("forms", "przegladam/formularze", "browsing/forms"),
  r("forms/new", "dodaje/formularz", "adding/form"),
  r("forms/:templateId", "edytuje/formularz/:templateId", "editing/form/:templateId", {
    kinds: { templateId: "form" },
    view: s("podgladam/formularz/:templateId", "viewing/form/:templateId"),
  }),
  ...folderRoutes("forms", "formularzy", "form"),

  // strony
  r("pages", "przegladam/strony", "browsing/pages"),
  r("pages/:pageId", "podgladam/strone/:pageId", "viewing/page/:pageId", { kinds: PAGE }),
  // identyfikator rekordu zostaje cały: dostęp do niego daje udostępnienie strony, nie uprawnienie do rekordów
  r("pages/:pageId/records/:componentId/:recordId", "podgladam/rekord/:recordId/na-stronie/:pageId/:componentId", "viewing/record/:recordId/on-page/:pageId/:componentId", { kinds: PAGE }),
  r("pages/:pageId/run/:componentId", "uruchamiam/proces/na-stronie/:pageId/:componentId", "running/process/on-page/:pageId/:componentId", { kinds: PAGE }),
  r("config/pages", "przegladam/konfiguracje-stron", "browsing/page-settings"),
  r("config/pages/new", "dodaje/strone", "adding/page"),
  r("config/pages/:pageId", "edytuje/strone/:pageId", "editing/page/:pageId", {
    kinds: PAGE,
    view: s("podgladam/uklad-strony/:pageId", "viewing/page-layout/:pageId"),
  }),
  r("config/pages/:pageId/share", "udostepniam/strone/:pageId", "sharing/page/:pageId", { kinds: PAGE }),
  r("config/pages/:pageId/publish", "publikuje/strone/:pageId", "publishing/page/:pageId", { kinds: PAGE }),
  r("config/pages/:pageId/history", "przegladam/historie-strony/:pageId", "browsing/page-history/:pageId", { kinds: PAGE }),
  ...folderRoutes("config/pages", "stron", "page"),

  // obiekty i rekordy
  r("config/objects", "przegladam/obiekty", "browsing/objects"),
  r("config/objects/new", "dodaje/obiekt", "adding/object"),
  r("config/objects/new-external", "dodaje/obiekt-zewnetrzny", "adding/external-object"),
  r("config/objects/:objectId", "edytuje/obiekt/:objectId", "editing/object/:objectId", {
    kinds: OBJECT,
    view: s("podgladam/obiekt/:objectId", "viewing/object/:objectId"),
  }),
  r("config/objects/:objectId/publish", "publikuje/obiekt/:objectId", "publishing/object/:objectId", { kinds: OBJECT }),
  r("config/objects/:objectId/history", "przegladam/historie-obiektu/:objectId", "browsing/object-history/:objectId", { kinds: OBJECT }),
  r("config/objects/:objectId/data", "przegladam/rekordy/:objectId", "browsing/records/:objectId", { kinds: OBJECT }),
  r("config/objects/:objectId/data/new", "dodaje/rekord/w-obiekcie/:objectId", "adding/record/in-object/:objectId", { kinds: OBJECT }),
  r("config/objects/:objectId/data/:recordId", "edytuje/rekord/:recordId/w-obiekcie/:objectId", "editing/record/:recordId/in-object/:objectId", {
    kinds: { ...OBJECT, recordId: "record" },
    view: s("podgladam/rekord/:recordId/w-obiekcie/:objectId", "viewing/record/:recordId/in-object/:objectId"),
    compact: { pl: "edytuje/rekord/:recordId", en: "editing/record/:recordId", view: s("podgladam/rekord/:recordId", "viewing/record/:recordId") },
  }),
  ...objectPart("views", "viewId", "view", "widok", "widok", "view"),
  ...objectPart("layouts", "layoutKey", "view", "uklad", "uklad", "layout", "_new").map((e) => ({ ...e, kinds: OBJECT })),
  ...objectPart("related", "relatedId", "related", "liste-powiazana", "liste-powiazana", "related-list"),
  ...objectPart("quick-actions", "actionId", "quick_action", "szybka-akcje", "szybka-akcje", "quick-action"),
  ...objectPart("record-triggers", "triggerId", "record_trigger", "wyzwalacz-rekordu", "wyzwalacz-rekordu", "record-trigger"),
  r("config/objects/:objectId/fields/:fieldKey/flow", "edytuje/przejscia/:fieldKey/w-obiekcie/:objectId", "editing/transitions/:fieldKey/in-object/:objectId", { kinds: OBJECT }),
  r("config/objects/:objectId/fields/:fieldKey/values", "edytuje/zaleznosc/:fieldKey/w-obiekcie/:objectId", "editing/dependency/:fieldKey/in-object/:objectId", { kinds: OBJECT }),
  r("config/objects/:objectId/types", "edytuje/typy/w-obiekcie/:objectId", "editing/types/in-object/:objectId", { kinds: OBJECT }),
  ...objectPart("rules", "ruleKey", "view", "regule", "regule", "rule", "_new").map((e) => ({ ...e, kinds: OBJECT })),
  ...folderRoutes("config/objects", "obiektow", "object"),

  // goście
  r("config/guests", "przegladam/gosci", "browsing/guests"),
  r("config/guests/people/new", "dodaje/gosci", "adding/guests"),
  r("config/guests/people/:personId", "edytuje/goscia/:personId", "editing/guest/:personId"),
  r("config/guests/groups/new", "dodaje/grupe-gosci", "adding/guest-group"),
  r("config/guests/groups/:groupId", "edytuje/grupe-gosci/:groupId", "editing/guest-group/:groupId"),

  // usługi wyzwalające
  r("config/triggers", "przegladam/wyzwalacze", "browsing/triggers"),
  r("config/triggers/new", "dodaje/wyzwalacz", "adding/trigger"),
  r("config/triggers/:serviceId", "edytuje/wyzwalacz/:serviceId", "editing/trigger/:serviceId", {
    kinds: TRIGGER,
    view: s("podgladam/wyzwalacz/:serviceId", "viewing/trigger/:serviceId"),
  }),
  r("config/triggers/:serviceId/hook", "edytuje/adres-wyzwalacza/:serviceId", "editing/trigger-address/:serviceId", { kinds: TRIGGER }),
  r("config/triggers/:serviceId/events", "przegladam/zdarzenia-wyzwalacza/:serviceId", "browsing/trigger-events/:serviceId", { kinds: TRIGGER }),
  r("config/triggers/:serviceId/test", "testuje/wyzwalacz/:serviceId", "testing/trigger/:serviceId", { kinds: TRIGGER }),
  r("config/triggers/:serviceId/guests", "przegladam/gosci-wyzwalacza/:serviceId", "browsing/trigger-guests/:serviceId", { kinds: TRIGGER }),
  r("config/triggers/:serviceId/devices", "przegladam/urzadzenia-strony/:serviceId", "browsing/page-devices/:serviceId", { kinds: TRIGGER }),
  r("config/triggers/:serviceId/devices/new", "dodaje/urzadzenie-strony/:serviceId", "adding/page-device/:serviceId", { kinds: TRIGGER }),
  r("config/triggers/:serviceId/devices/:deviceId", "lacze/urzadzenie/:deviceId/strony/:serviceId", "pairing/device/:deviceId/of-page/:serviceId", { kinds: TRIGGER }),
  ...folderRoutes("config/triggers", "wyzwalaczy", "trigger"),
];
