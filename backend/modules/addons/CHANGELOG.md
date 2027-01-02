# addons

## 0.22.0 (2027-01-02)
- Dodatek Tester w katalogu.
- Manifest deklaruje zależność od `guides`.

## 0.21.0 (2027-01-02)
- Pliki, które dodatek zapisuje na prośbę agenta (np. obrazy X-Render), trafiają też do Biblioteki.

## 0.20.1 (2027-01-02)
- Opis X-Render w katalogu: zdjęcia z opisu.

## 0.20.0 (2027-01-02)
- Katalog: X-Render (grafiki i dokumenty z ikonami 3D).

## 0.19.0 (2027-01-01)
- `router.read_aloud`: dodatek czyta na głos teksty platformy (kroki „Prezentuj” przewodników).

## 0.18.0 (2027-01-01)
- `router.object_interface`: dodatek zamienia operacje zwykłej usługi w źródło obiektów.

## 0.17.1 (2027-01-01)
- Katalog: Analyst (bazy danych jako usługi i obiekty).

## 0.17.0 (2027-01-01)
- `router.connectors()`: dodatek dokłada systemy, z którymi można założyć usługę zewnętrzną.

## 0.16.0 (2026-12-31)
- Klocki stron: `router.page_blocks` dodatku z publiczną stroną trafia do palety edytora stron, `Host.pages_with` podaje strony z danym elementem.

## 0.15.1 (2026-12-31)
- Użycie poświadczenia i element z gośćmi w dodatku zawsze mają link w „Używane przez” (`Host.usage_ref`, `to` z `router.guest_subjects`, w ostateczności widok dodatku albo Ustawienia).

## 0.15.0 (2026-12-31)
- `GET /api/addons/updates`: numer najnowszego wydania zainstalowanych dodatków z katalogu i znacznik, czy jest nowszy. Wynik pamiętany 6 godzin.
- Lista dodatków podaje `catalog` (czy dodatek da się zaktualizować z GitHuba).

## 0.14.1 (2026-12-30)
- Dodatek bez interfejsu (X-Office, X-Reader) nie pokazuje w Ustawieniach błędu wczytywania.

## 0.14.0 (2026-12-30)
- Pliki w dodatkach: `Host.read_file` i `Host.save_file`. `router.agent_server` zakłada przy instalacji wspólny serwer MCP z narzędziami. W katalogu X-Office i X-Reader.
- `router.local_commands`: komendy lokalne dodatku zakładane przy instalacji, wyłączane i usuwane razem z nim.
- Skompilowane biblioteki dodatku leżą w `addons/.sites`, więc na Windows da się go zaktualizować i usunąć.

## 0.13.0 (2026-12-30)
- `Host.trigger_runs(s, usługa, klucz)`: przebiegi uruchomione przez zdarzenie dodatku (dziennik rozmów Talkera).

## 0.12.0 (2026-12-30)
- Teksty elementów dodatków w innych językach: `router.field_owners`, `Host.field_values`, `Host.forget_field_values`.

## 0.11.0 (2026-12-30)
- Goście z kodem przy elementach dodatków: `router.guest_subjects`, `Host.guest_can_request`, `guest_request_code`, `guest_login`, `guest_visitor`, `guest_logout`, `guest_forget`, `seal`, `unseal`, panel `Guests` dla dodatków.
- `Host.ask_ai(effort=...)`. Ostrzeżenie przy starcie od gościa mówi agentowi, żeby na takich danych niczego nie usuwał.

## 0.10.0 (2026-12-29)
- Publiczna strona dodatku (`/api/public-x`, `router.public_api`, `web/public.js`, most za zgodą dodatku).
- `Host.start_guest_process`, `api_credentials`, `check_api_credential`, `api_key`.

## 0.9.0
- Poczta dla dodatków (pierwszy: Mail): `Host.mail_credentials`, `check_mail_credential`, `mail_credential`, `mail_login`, `mail_address`, `send_mail`.
- `Host.trigger_listeners`, `principal`, `mark_foreign`, `ensure_real`, `record_audit`, `router.credential_usage`, `Host.session` (praca poza żądaniem) i `Host.error`.
- Usługi wyzwalające z dodatku: ładunek może nieść `_dedupe` (klucz powtórzonej dostawy), a `{"_waiting": "powód"}` pokazuje, na co słuchacz czeka.
- `CATALOG`: Mail. `API_VERSION` bez zmian (nowości dodane).

## 0.8.0
- Serwery MCP obsługiwane przez dodatek wewnątrz XBPM (`router.mcp_servers`, `agent_servers.py`): `Host.save_agent_server`, `refresh_agent_server`, `remove_agent_servers`. Narzędzia działają w bramie MCP z prawami osoby, która uruchomiła agenta, z limitem głębokości i liczby uruchomień, barierą na dane spoza firmy i audytem `mcp_server.addon_call`. Uruchomienie przebiegu i procesu z takiego narzędzia zapisuje głębokość łańcucha. `Host.mcp_servers` i `mcp_tools` pomijają serwery dodatków. `API_VERSION` bez zmian (nowości dodane).

## 0.7.0
- Trasy dla aplikacji (Desktop, PWA, telefon): `router.client_api`, `Host.client_actor`, `Addons.client_app`. Przy wywołaniu z aplikacji `Host` sam stosuje „Dostępny w” procesu i agenta oraz przełącznik integracji. `Host.process_activity` i `agent_activity` pokazują przebiegi uruchomione przez tę osobę. `API_VERSION` bez zmian (nowości dodane).

## 0.6.0
- Dodatek można wyłączyć i włączyć bez usuwania (`/disable`, `/enable`, przycisk w Ustawieniach).

## 0.5.0
- `Host.agents`, `agent`, `run_agent`: wybór agenta i jego przebieg jako zalogowana osoba, z wpisem `agent.run` w audycie. `API_VERSION` bez zmian.

## 0.4.0
- Narzędzia agentów z dodatku: `router.agent_tools`, czytane przez `Addons.agent_tools` (kontrakt w `builder/addon_tools.py`).
- `CATALOG`: Pilot. Nazwy dodatków w interfejsie bez przedrostka „XBPM” („Voice”, „Pilot”).

## 0.3.0
- Dodatek z własnymi elementami: `router.share_kinds` daje im okno udostępniania platformy (rodzaj `x.<dodatek>.<nazwa>`), a `Host.can_view` i `can_edit` stosują te same reguły dostępu.
- `Host.processes`, `process`, `start_process`: lista i start procesów jako zalogowana osoba.
- `Host.mcp_servers`, `mcp_tools`, `call_mcp_tool`: wywołanie jednego narzędzia na żądanie człowieka, z prawem uruchamiania, dostępem do serwera i wpisem `mcp_server.call` w audycie.
- `API_VERSION` bez zmian, starsze dodatki działają.

## 0.2.1
- `POST /addons/upload?expected=<id>`: aktualizacja z pliku odrzuca paczkę innego dodatku.

## 0.2.0
- Dodatek może dawać zdarzenia usługom wyzwalającym: `Host.triggers`, `save_trigger`, `set_trigger_enabled`, `delete_trigger` i `router.trigger_stream(source)`. `triggers` w `addon.json` pokazuje źródło na ekranie nowej usługi. `API_VERSION` bez zmian, starsze dodatki działają.

## 0.1.0
- XBPM Voice wydzielony do dodatku: nakładki (`Layer`) i `Host.require`.
- Instalacja, usuwanie i ładowanie dodatków bez restartu. Pierwszy dodatek: UDM (Universal Device Manager).
