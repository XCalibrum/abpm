# F03 — services (Konfiguracja: Usługi zewnętrzne, Poświadczenia, MCP)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.3.4 · **Źródło:** adaptacja — xbpm `frontend/src/modules/integrations`
(uproszczony UX: kreator zamiast jednego ekranu).

## (a) Cel
Ekrany Konfiguracji: Poświadczenia (gotowe), Usługi zewnętrzne — kreator 3 kroków (A07), MCP (A08).

## (b) Kontrakt
**provides:** `ServicesPage`, `ServiceWizardPage`, `ServiceDetailPage`, `OperationTryPage`, `McpPage`,
`McpServerFormPage`, `CredentialsPage`, `CredentialFormPage`; `CredentialForm`, `emptyDraft`, `toPayload` (krok „poświadczenia”
w kreatorze usługi). **requires:** design_system, shell, A06, A07, A08, A10
(`GET /api/agents/mcp-servers/{id}/usage`).

## (c) Jak działa
0. Bez okien: dodanie/edycja/kreator/„Wypróbuj” to podwidoki (`/new`, `/:id`, `/:id/operations/:op`)
   z breadcrumbem; okno tylko do potwierdzenia usunięcia.
1. Usługi: lista → kreator importu (*definicja*: adres/plik/wklej) albo ręcznego REST; szczegóły
   pozwalają konfigurować test/produkcję, wybrać aktywne środowisko, testować usługę i zarządzać
   operacjami. Operacja REST definiuje parametry oraz schematy i przykłady odpowiedzi sukcesu/błędu.
2. MCP: zewnętrzne serwery (polecenie lub adres; poświadczenie wyłącznie wybierane z istniejących;
   zapis od razu wczytuje narzędzia; błąd widać przy serwerze; szczegóły pokazują agentów używających
   serwera bezpośrednio lub przez skill w osobnej karcie pod formularzem) są na górze widoku; narzędzia XBPM,
   pogrupowane według usług (adres serwera MCP — zaawansowane), są pod nimi. Sekcje zajmują jedną kolumnę.
3. Poświadczenia: lista (nazwa, rodzaj, miejsca użycia) → podwidok dodania/zmiany, usunięcie
   z potwierdzeniem i powodem, jeśli poświadczenie jest używane.
4. Rodzaj wybierany przyciskami; pola sekretu z ludzkimi etykietami (`credentialKinds.ts`) —
   użytkownik nie wpisuje nazw pól. Pola z wartością domyślną (nagłówek, scope) w widoku zaawansowanym.
4a. Usługa systemu z dodatku (`format: "connector"`, np. baza danych): pola połączenia i język zapytań podaje łącznik
   (`GET /services/connectors`), ekran nie zna żadnego systemu z nazwy. `ConnectorServicePage` (nowa usługa),
   `EnvironmentOptions` (środowisko, zapis dopiero przy komplecie pól), `QueryOperationForm` (zapisane zapytanie),
   `FreeQueryPage` (dowolne zapytanie i „Zapisz jako operację”), `QueryEditor`, `ResourceDialog` (wybór tabeli), `ResultTable`.
5. Edycja: puste pola sekretu = bez zmian (zmiana nazwy = `PATCH`, nowy sekret = `PUT …/secret`).
6. Błędy walidacji z serwera trafiają do pól (`issues[].path`), inne — nad formularzem.

## (d) Granice — czego moduł NIE robi
- Sekret nigdy nie jest wyświetlany ani odczytywany z API.

## (e) Kryteria akceptacji i testy
- [x] dodanie, zmiana nazwy bez pustego sekretu, błędy przy polach, blokada usunięcia z powodem
- [x] kreator usługi: adres → nowe poświadczenie → test; nieudany test → zmiana poświadczeń; zły plik
- [x] ekran usługi: przełączanie operacji; lista → szczegóły
- [x] usługa ręczna REST, operacje z opisem odpowiedzi oraz środowiska test/produkcja
- [x] MCP wybiera istniejące poświadczenie; lista i szczegóły poświadczeń pokazują użycie
- [x] widok MCP: zewnętrzne serwery na górze, narzędzia XBPM poniżej, układ jednokolumnowy
- [x] szczegóły serwera MCP pokazują agentów w linkowanej karcie pod formularzem
- [x] MCP: narzędzia XBPM według usług, dodanie serwera stdio (argumenty, env), błąd wykrycia i odświeżenie
- [x] MCP: import `mcpServers` z podglądem (podwidok), eksport całości i pojedynczego serwera (`tests/mcpImport.test.tsx`, Chromium)
- Komenda: `cd frontend && npx vitest run src/modules/services`
