# CHANGELOG — A10 agents

## 0.27.0 (2026-12-31)
- GET /api/agents/toolsets/{id}/usage: skille, agenci i źródła wiedzy używające usługi albo Budowniczego.

## 0.26.0 (2026-12-31)
- Skille i zakres kroku przyjmują `environment` w odwołaniu do operacji usługi.

## 0.25.2 (2026-12-30)
- Opis grupy `view` obejmuje formularze, ekrany szczegółów, strony i ustawienia.

## 0.25.1 (2026-12-29)
- Opis grupy narzędzi „Obsługa ekranu” obejmuje wszystkie listy.

## 0.25.0 (2026-12-29)
- Grupa narzędzi wbudowanych `view` („Obsługa ekranu”): agent w czacie na ekranie dostaje narzędzia `view_*` (A51).

## 0.24.0 (2026-12-29)
- Agent systemowy (`system_key`, `ensure_system_agent`): nie ma go na listach, nie da się go otworzyć, zmienić ani wskazać jako sub-agenta. Migracja 0134.

## 0.23.0 — 2026-12-27
- `GET /api/agents` bez `limit` oddaje najwyżej 200 agentów, `total` i `offset` dają resztę.

## 0.22.0 — 2026-12-27
- `GET /api/agents`: strona liczona bez wczytywania całej tabeli, nowe `exclude` i `text` (słowa w nazwie, roli i modelu), a z `limit` `folder_id=root` obejmuje agentów z niewidocznych folderów.
- Liczniki na kafelkach czytają tylko skille ze strony, a użycie jako sub-agent tylko listy sub-agentów.

## 0.21.0 — 2026-12-26
- Konflikt zapisu: odpowiedzi mają `revision`, a `PUT …?base=` z nieaktualnej wersji kończy się `409 agents|skills|knowledge.stale` (ta sama treść i zapis bez `base` przechodzą, `app/core/revision.py`). Dotyczy agentów, skilli i wiedzy (przepis pobierania układany przez serwer nie zmienia wersji).

## Niewydane
- Grupa narzędzi wbudowanych `library` w skillu: agent dostaje `library_save`, `library_search`, `library_read` (moduł `library`).
- `POST /api/agents/packages/{slug}/install`: paczka agenta tematycznego jako jedna operacja (skill z instrukcjami, zasadami i serwerami MCP paczki oraz agent z tym skillem). Wymaga zainstalowanych serwerów MCP paczki i uprawnienia `mcp.manage`, nazwa zajęta daje błąd (opcjonalne `name`).
- Pole `desktop` w specyfikacji agenta („Dostępny w aplikacji desktop”, domyślnie wyłączone, child może je nadpisać): rozmowa z agentem w aplikacji XBPM na pulpicie, gdy administrator włączył `external_api.desktop.agents`.
- Źródło wiedzy rodzaju `files` (wgrane pliki, `value` niepotrzebne) i ustawienia `config.max_file_mb` (1..100, domyślnie 20) oraz `config.file_types` (pdf, docx, doc, image, text). `INDEXED_KINDS` obejmuje `files`.
- `GET /api/agents` przyjmuje `ids`, `limit` i `offset` i zwraca `total` (okno wyboru agenta z szukaniem i stronami, np. komponent „Chat z agentem” stron).
- Źródło wiedzy „katalog” z opcją `config.writable` („Agent może zmieniać pliki w tym katalogu”, np. projekt z kodem). Włącza ją tylko osoba z uprawnieniem do plików serwera (także po zmianie ścieżki), dla innych rodzajów źródeł błąd. `writable_knowledge_dirs(session, spec)` zwraca takie katalogi.
- Poświadczenie źródła wiedzy podpina tylko jego właściciel, także po zmianie adresu. Nową operację zapisującą cudzej usługi dodaje do skilla tylko właściciel usługi.
- Listy „używane przez” (`used_by`, `used_by_agents`, `used_by_skills`, użycie serwera MCP, sub-agenci) bez cudzych prywatnych elementów. Komunikat o blokadzie usunięcia podaje tylko ich liczbę. Dane z XBPM w skillu (włączenie, nowe obiekty, „wszystkie”) zapisuje osoba z `object.manage`.
- Powłokę (`shell`) i komendy lokalne (`cmd:<id>`) nadaje skillowi tylko człowiek z uprawnieniem `agent.shell` albo `command.manage` (domyślnie administrator), do agenta dodaje taki skill też tylko on (audyt bezpieczeństwa pkt 9). Kolumna `library_skills.capabilities_by` (migracja `0088`): kto zatwierdził. `resolve` i widok agenta pomijają te zdolności, gdy zatwierdzający stracił uprawnienie albo skill autora bez uprawnień powstał wcześniej. Zapis skilla przez administratora zatwierdza zaznaczone zdolności.
- `builtin_tools` skilla przyjmuje też wpisy `cmd:<id>` (komendy lokalne z modułu `local_commands`, A33). W edytorze skilla wybór komend w oknie z szukaniem i stronami.
- Listy agentów (`GET /api/agents`, `summary`) zwracają też `description` agenta.

## 0.20.0 — 2026-12-26
- `GET /api/agents`: filtry `model`, `effort` (`@default` = brak własnego), `skill`, `sub_agents`, strony z `letter`, `sort`, `dir`, `in_folder`. Odpowiedź ma też `letters`, `folder_counts`, `all_total` i `models` (tylko z widocznych agentów). Eksport `AgentFilters`, `DEFAULT_CHOICE`.

## 0.19.0 — 2026-12-24
- `ToolScope` i `GET /api/agents/{id}/tool-scope` (narzędzia agenta do wyboru zakresu).

## 0.17.0 (2026-12-13)
- Źródło wiedzy „katalog”: nigdy katalog danych XBPM ani katalog, który go zawiera. Poza katalogami z `ABPM_KNOWLEDGE_DIRS` wskazuje go tylko administrator (`settings.manage`), ścieżka musi być pełna (`app/core/local_dirs.py`).

## 0.16.0 (2026-12-09)
- Grupa narzędzi wbudowanych `graphics` (rysowanie obrazków i wykresów jako plików SVG, narzędzie `Write`). Prompt agenta dostaje wspólny styl grafik z ustawienia `agents.graphics_style` (`app/graphics.py`).

## 0.15.0 — 2026-12-08
- Szczegóły agenta (`GET/PUT /api/agents/{id}`) mają też pola audytu (`created_by`/`updated_by` jako `{id, name}`, `created_at`/`updated_at`) — karta „Informacje” działa na stronie agenta jak na innych szczegółach.

## 0.14.0

- Kategorie: opis i wiele wartości. Rodzaju zapisanego źródła nie da się zmienić.

## 0.14.0 — 2026-12-07
- Wiedza: rodzaj `confluence` usunięty, serwer MCP i wariant Confluence należą do adresu. Zapis formularza nie kasuje przepisu.

## 0.13.0 (2026-12-07)
- Źródło wiedzy: nowy rodzaj `confluence` i `config` (częstotliwość sprawdzania, odbiorcy, serwer MCP), migracja `0059`. `ResolvedAgentSpec.knowledge_ids`. Katalog o zawężonych odbiorcach nie trafia do agenta jako pliki.

## 0.12.0 — 2026-12-02
- „Dane z XBPM” (`abpm_data`) należą do skilla (`SkillIn.abpm_data`, kolumna `library_skills.abpm_data`, migracja 0056). Agent dostaje je z sumy swoich skilli (`resolve`: skill bez wskazanych obiektów daje wszystkie). Pole na agencie jest odrzucane, gdy włączone, a migracja tworzy skill „<agent>: dane z XBPM” i dopina go agentowi.

## 0.11.0 — 2026-12-01
- Narzędzia wbudowane (`builtin_tools`) i Budowanie w XBPM (`builder`) należą do skilla (`SkillIn`, kolumny `library_skills.builtin_tools` i `builder`, migracja 0052). Agent ma tylko skille: niepuste pola na agencie są odrzucane czytelnym komunikatem, puste ze starych zapisów są pomijane. Migracja tworzy skill „<agent>: narzędzia wbudowane i budowanie” i dopina go agentowi (child dziedziczy jak w 0037).
- `resolve(s, spec) -> ResolvedAgentSpec`: konfiguracja z sumą grup i zakresów ze skilli (przebieg, Budowniczy), nigdy nie zapisywana. `allowed_builtin_tools()` jest na `ResolvedAgentSpec`.
- Uprawnienia: zakres budowania w skillu wymaga uprawnienia twórcy (nowe zakresy, `agents.builder_forbidden`). Dodanie agentowi skilla z zakresem, do którego nie masz uprawnień, też jest odrzucane (ścieżka `skills.N`).
- Szczegóły agenta: `effective_builtin` i `effective_builder` (`{key, via}`), `tool_count` liczy grupy wbudowane ze skilli. `builtin_tools` nie jest już nadpisywalne w childach.

## 0.10.0 — 2026-11-28
- `AgentSpec.abpm_data` (`enabled`, `objects`, puste = wszystkie) z opisem w schemacie budowniczego.

## 0.9.2 — 2026-11-28
- Pole `builtin_tools` ma opis grup (trafia do schematu budowniczego): przy `openai-compatible` działają tylko `files_read`, `files_write` i `shell`.

## 0.9.1 — 2026-11-26
- Pole `runtime` ma opis wykonawców (trafia do schematu budowniczego). `openai-compatible` działa przez OpenHands: pliki, polecenia systemowe, wiedza i MCP, bez Internetu. Etykieta i uwaga w formularzu agenta.

## 0.9.0 — 2026-11-25
- Przykładowi agenci integracyjni (usunięci z repozytorium).

## 0.8.0 — 2026-11-25
- `AgentSpec.sub_agents` (`SubAgentRef`: `agent_id` + `hint` do 500 znaków, do 10, bez duplikatów). Zapis odrzuca 422 `agents.sub_agent_missing`, `agents.sub_agent_self` i `agents.sub_agent_cycle` (przeszukanie grafu, także pośrednie cykle). Pole jest nadpisywalne w childach. Bez migracji (konfiguracja jest w JSON).
- `sub_agent_usage`: odwrotne wyszukiwanie. Lista i szczegóły agenta zwracają `used_by_agents` i `sub_agent_count`, szczegóły także `resolved_sub_agents`. Usunięcie agenta będącego sub-agentem → 409 `agents.used_as_sub_agent`, odpięcie przez `DELETE /agents/{id}/links/sub_agents/{sub_id}`.

## 0.7.0 — 2026-11-24
- **Zmiana kontraktu:** agent ma tylko skille. Pola `tools`, `mcp_servers` i `knowledge` zniknęły z `AgentSpec` (niepuste są odrzucane komunikatem „agent ma tylko skille”). Skill dostał `mcp_tool_filter` (zawężenie serwera MCP do wybranych narzędzi, migracja `0037`). `GET /agents/{id}` zwraca `effective_tools` i `effective_mcp` z listą skilli (`via`) zamiast `resolved_tools` i `resolved_mcp`. Migracja przenosi dotychczasowe bezpośrednie narzędzia, MCP i wiedzę do automatycznego skilla „Agent: narzędzia” (child dziedziczy po rodzicu przez jego skill). Grupy wbudowane i zakresy budowania zostają na agencie jako uprawnienia.

## 0.6.1 — 2026-11-24
- Publiczne API dla Budowniczego (A21): `create_agent`, `update_agent`, `create_skill`, `update_skill`, `create_knowledge`, `update_knowledge`, `list_skills`, `skill_for`, `knowledge_for`, `as_skill_in`.

## 0.6.0 — 2026-11-23
- `AgentSpec.builder` (zakresy `services|skills|agents|processes`, bez duplikatów, domyślnie `[]`) — opt-in na narzędzia Budowniczego (A21). Zapis (create/update/duplicate/child) odrzuca 422 `agents.builder_forbidden`, gdy użytkownik dopisuje zakres bez odpowiedniego uprawnienia (`BUILDER_PERMISSIONS`).

## 0.5.3 — 2026-11-24
- `AgentSpec.runtime`: dodany `copilot-cli` (model: nazwa z katalogu modeli A09).

## 0.5.0 — 2026-11-24
- Skill ma własną listę źródeł wiedzy (`knowledge`, migracja 0024; 422 `skills.knowledge_missing` na `knowledge.<n>`). Agent dostaje je automatycznie: `effective_knowledge(_info)` (wprost + ze skilli, bez powtórzeń, `missing` jawnie), `knowledge_dirs` i `knowledge_count` liczą wiedzę skuteczną; użycie wiedzy z `used_by_skills` i `via`; usunięcie wiedzy wymaganej przez skill → 409.

## 0.4.0 — 2026-11-24
- Child agent: `parent_id` + `overrides` (migracja 0023), konfiguracja efektywna w `spec`/wersjach (runtime pracuje na pełnym AgentSpec), propagacja zmian parenta na potomków (nowe wersje), `POST/GET /agents/{id}/children`, `GET …/effective`, `PUT …/parent` (zmiana/odłączenie, walidacja cyklu), 409 przy usuwaniu parenta z dziećmi, `composite`/`children_count`/`descendants_count` w liście.

## 0.5.2 — 2026-11-23
- Użycie skillu, wiedzy i MCP zwraca id oraz nazwy agentów, by UI mogło linkować do powiązanych encji.

## 0.5.1 — 2026-11-23
- Dodano listę agentów używających serwera MCP, także pośrednio przez wybrany skill.

## 0.5.0 — 2026-11-24
- Źródła wiedzy URL/repo mogą wskazywać poświadczenie; użyte poświadczenie jest chronione przed usunięciem.
- Runtime nie pobiera jeszcze zdalnych źródeł wiedzy; ich adres i poświadczenie są na razie konfiguracją katalogu.

## 0.4.0 — 2026-11-23
- Skille mogą wymagać całych serwerów MCP; `effective_mcp_servers` łączy je z MCP wskazanymi bezpośrednio przez agenta.
- Migracja `0015` dodaje serwery MCP do biblioteki skilli.

## 0.3.0 — 2026-11-23
- `AgentSpec.goal` — główne zadanie agenta (w każdym procesie); w prompcie sekcja „# Główne zadanie” po roli.

## 0.2.0 — 2026-11-23
- Biblioteka: skille i źródła wiedzy definiowane raz (`/api/skills`, `/api/knowledge`), agent wybiera je po id.
- Narzędzia skilla dochodzą agentowi automatycznie (`effective_tools`); katalogi wiedzy → `knowledge_dirs`.
- `summary`: `skill_count`, `knowledge_count` zamiast nazw skilli. Migracja `0009` przenosi dane.

## 0.1.0 — 2026-11-22
- Agent = bloczki (`AgentSpec`), zapis całej konfiguracji z walidacją odwołań (narzędzia usług, serwery MCP i ich narzędzia).
- Wersje: migawka przy każdej zmianie (bez zmian = bez nowej wersji); duplikowanie z unikalną nazwą.
- Prompt systemowy z roli, zasad (3 rodzaje), skilli i formy wyniku; grupy narzędzi wbudowanych → nazwy CLI.

- `get_version` bez wiersza historii dla bieżącej wersji bierze konfigurację agenta (rozmowa i uruchomienie nie kończą się błędem „Nie znaleziono: wersja agenta”).
