# A21 — builder („Budowniczy XBPM”)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · plan: todo/narzedziaabpm.md

**wersja kontraktu:** 0.64.1 · **Źródło:** nowy (wzór: A12 knowledge).

## (a) Cel
Agent tworzy z opisu usługi zewnętrzne (REST i serwery MCP), skille, agentów i procesy — narzędziami MCP XBPM, z uprawnieniami człowieka, który uruchomił przebieg.

## (b) Kontrakt
**provides / requires:** zob. `manifest.json`.

## (c) Jak działa
1. Opt-in: pole `builder` skilla (zakresy `services|skills|agents|processes|objects|pages`), agent dostaje sumę zakresów swoich skilli (`agents.resolve`). Bez zakresu agent nie widzi żadnego narzędzia (`tools_for`).
2. Przepustka MCP niesie `user_id` inicjatora (A08 0.3.0). Handler zapisu woła `actor_for(s, grant, permission)` → `Principal` albo
   `DomainError("builder.forbidden")`; bez człowieka w przepustce — brak zapisu.
3. Każdy zapis audytowany `builder.<zasób>.<akcja>` z aktorem `agent` i `run_id` (`audit_write`).
4. Agent nie widzi ani nie ustawia sekretów — tylko wskazuje istniejące poświadczenie po id.
5. `builder_get_schema(kind)` — samoopis formatu zasobów (małe opisy narzędzi).

6. Narzędzia (opt-in wg zakresu): odczyt `builder_list_*`/`builder_get_*`; `services` — `builder_create_service`, `builder_add_operation`, `builder_update_operation`, `builder_test_service` (tylko `read_only`), `builder_import_mcp_servers` (podgląd, zapis tylko HTTP bez sekretów), `builder_export_mcp_servers`, katalog pakietów MCP (`builder_list/get/install/uninstall/export/import_mcp_package`, `builder_list/get_agent_package`, plik `mcp_packages.py`); `skills` — skille i wiedza; `agents` — `builder_create|update_agent` (bez nadawania `builder`, bez dodawania skilli z `shell` lub `cmd:<id>`), skille bez zmiany wpisów `shell` i `cmd:<id>` (nawet gdy inicjator jest administratorem); `processes` — `builder_create|update_process`, `builder_edit_process` (tylko podane części szkicu, odpowiedź z `ready`, `issues`).
7. Limity: `MAX_WRITES_PER_RUN` = 50 zapisów na przebieg (`builder.quota`); uprawnienia wynikają wyłącznie z przepustki, nie z tekstu danych (test). Błędy walidacji wracają z listą „ścieżka: komunikat”.

8. **Tryb przewodnika** (plan: todo/superagentabpm.md): agent z każdym zakresem (`services`, `skills`, `agents`, `processes`, `objects`, `pages`) jest przewodnikiem po rozwiązaniach, bez nowego pola w specyfikacji (`is_guide(spec)`). Przebieg w rozmowie czatu dostaje fragment promptu `GUIDE_PROMPT` (hak `RunManager.prompt_providers`), przebieg procesu go nie dostaje.
   - **Rejestr** `builder_session_items` (`session.py`): każde `builder_create_*` i `builder_save_record` bez `record_id` wpisuje element do rozmowy (jedno miejsce: `guard.py`). `builder_session_list` zwraca elementy rozmowy.
   - **Strażnik** `builder.not_owned` (też w `guard.py`): zmiana i publikacja elementu spoza rejestru rozmowy jest odrzucona z linkiem do ręcznej zmiany. Przepustka bez rozmowy (przebieg poza czatem) działa jak dawniej, bez rejestru.
   - **Czat w edytorze procesu** (`process_chat.py`): rozmowa z `Conversation.process_id`. `DRAFT_TOOLS` w `guard.py` przepuszcza zmianę szkicu tego jednego procesu, prompt to `PROCESS_PROMPT` zamiast `GUIDE_PROMPT`. Agent zmienia szkic małymi krokami przez `builder_edit_process` (`process_edit.py`), publikuje człowiek.
   - **Usuwanie** `builder_delete_service|operation|skill|knowledge|agent|process|object|record|page` (`delete.py`): tylko elementy rozmowy, bez kaskady, odmowa z listą użytkowników (`dependents.py`, `builder.in_use`), `deleted_at` w rejestrze, audyt `builder.<zasób>.delete`, liczy się do limitu 50 zapisów. Usuwanie bez rozmowy przewodnika: `builder.no_session`.
   - Poza zakresem: elementy z innych rozmów, usuwanie masowe, wyzwalacze, nadawanie uprawnień. Zależności od wyzwalaczy (`triggers`) nie są sprawdzane.
   - **Foldery** (`folders.py`): każde narzędzie tworzące ma opcjonalny `folder` („A/B/C”, brakujące foldery powstają, każdy rodzaj zasobów ma własne drzewo), a `builder_move_to_folder` (`kind`, `id`, `folder`; pusty = katalog główny) przenosi własny element. Uprawnienie jak do zmiany zasobu, w trybie przewodnika tylko elementy rozmowy. Błąd folderu nie cofa utworzenia (`folder_error`).

9. **Pomocnik w edytorze strony** (`page_helper.py`): agent systemowy bez skilli (`system_key = page_helper`, ustawienia `pages.helper_*`), narzędzia z listy `TOOLS` dostaje tylko przebieg rozmowy z `page_component = PAGE_HELPER` człowieka z `object.manage` i `agent.run`. Granice w `restrict` i strażniku własności. Nowe narzędzie dla stron dopisz do `TOOLS` i oceń, czy nie wychodzi poza otwartą stronę.

## (d) Granice
Usuwanie tylko w trybie przewodnika (elementy rozmowy). Bez startu nowych przebiegów (stan i wznowienie istniejącego: `builder_get_run`, `builder_resume_run`), poświadczeń, serwerów MCP i wyzwalaczy (v2).

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/builder`

## Opisy schematów
Schematy (`builder_get_schema`) opisują krok `publish`, `record_keys`, źródła strukturalne, przykłady MOCK i działania wierszy stron.
