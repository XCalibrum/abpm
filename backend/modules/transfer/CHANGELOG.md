# CHANGELOG: transfer

## 0.13.2 (2027-01-01)
- Import przewodnika z odsłuchem do systemu bez dodatku z mową mówi w wyniku, że odsłuch pominięto.

## 0.13.1 (2026-12-30)
- Import procesu nie włącza powłoki przy danych spoza firmy.

## 0.13.0 (2026-12-29)
- Paczka i pakiet: strony powiązane nazwą jadą razem, odwołania między nimi są uzupełniane po imporcie, publikacja na końcu.

## Niewydane
- 0.12.0: publiczne `get_package` (rozwiązywanie adresów stron, A47).
- Import paczki na SQLite jest znów całością: błąd bazy w połowie nie zostawia części elementów.
- Eksport agenta w formacie dostawcy: `GET /transfer/agent/{id}/export/provider?provider=` zwraca ZIP z agentem i skillami (Claude Code `.claude/`, Copilot `.github/`, Cursor `.cursor/`, `AGENTS.md`), domyślnie wg wykonawcy agenta. Okno eksportu agenta ma obok formatu XBPM przycisk formatu dostawcy.
- Paczka „Salesforce dla programistów”: komenda `sf_deploy_resume` (`sf project deploy resume --job-id`), skill każe po przekroczeniu czasu czekać na to samo zadanie zamiast walidować od nowa.
- Eksport źródła wiedzy przenosi zgodę na zmiany plików w katalogu (`config.writable`), pozostałe ustawienia nie. Paczka „Salesforce dla programistów” ma ją włączoną dla „Projekt Salesforce”.
- Import pakietu (`bundle`) wymaga uprawnienia do każdego rodzaju elementów w pliku. Proces z pakietu i z paczki jest publikowany tylko z `process.publish`, inaczej zostaje szkicem.
- Import wyzwalacza sprawdza poświadczenia jak zapis z formularza. Podgląd paczki pokazuje polecenie serwera MCP stdio (`command`).

## 0.10.0 — 2026-12-17
- Rodzaje `trigger` (harmonogram i webhook, bez tokenu i poświadczeń, po imporcie wyłączony) oraz `guide` (przewodnik, kroki po nazwach) w eksporcie i paczkach; kolejność tworzenia: wyzwalacze po procesach, przewodniki na końcu.

## 0.9.0 — 2026-12-15
- Komentarze (A32) w eksporcie (`?comments=true`) i paczkach (pole `comments` elementu wyboru, licznik w podglądzie importu); import dopisuje je do nowego elementu.

## 0.8.0 — 2026-12-15
- Rodzaj `credential` (`abpm.credential/1`, uprawnienie `credential.manage`): rodzaj i ustawienia (adresy, zakresy), bez żadnej wartości sekretu i bez adresu powrotu logowania. Import tworzy szablon bez sekretu (`has_secret` = fałsz), który użytkownik uzupełnia albo loguje. Poświadczenia jadą w paczkach i są zbierane jako zależności usług.
- `presets.py`: gotowa paczka „Panele reklamowe i marketingowe” (Meta, Google, LinkedIn, Microsoft, Pinterest, TikTok, Mailchimp, HubSpot, SendGrid) z adresami i zakresami.

## 0.7.0 — 2026-12-15
- Paczki współdzielenia (`abpm.package/1`): wiele elementów w jednym pliku, zapisane w systemie (tabela `transfer_packages`, migracja 0078) i do ponownego pobrania. Rodzaje `object` i `page` dołączają do eksportu i importu pojedynczych elementów.
- Zbieranie zależności (`POST /transfer/resolve`), lista elementów do wyboru z szukaniem i stronami (`GET /transfer/items`), podgląd importu (`/packages/inspect`) i import z wynikiem dla każdego elementu (`created`, `skipped`, `failed`). Jeden błędny element nie zatrzymuje reszty.

## 0.6.0 — 2026-12-08
- Usunięty `GET /api/transfer/bundle/order-scenario` razem z przykładowymi danymi `seeds` modułów. `POST /bundle/import` bez zmian.

## 0.5.0 — 2026-11-26
- Rodzaj `mcp` (`abpm.mcp/1`, uprawnienie `mcp.manage`): serwer z nazwą poświadczenia (w `refs`), nazwami zmiennych env bez wartości i nazwą folderu. Import zostawia env puste i wykrywa narzędzia od razu tylko dla HTTP. Pakiet `abpm.bundle/1` nie niesie serwerów MCP (ma uprawnienie obiektów).

## 0.4.0 — 2026-11-25
- Pakiet `abpm.bundle/1` ma `records` (upsert po wskazanym polu, np. domyślna Reguła wysyłki). Pakiet startowy zawiera też procesy i agenta Operator zamówień.

## 0.3.1 — 2026-11-25
- Pakiet startowy zamówienia zachowuje `refs` skilli i agentów (odwołania do usług i skilli rozwiązywane po nazwie).

## 0.3.0 — 2026-11-25
- Pakiet `abpm.bundle/1` obejmuje usługi, wiedzę, skille, agentów i procesy (odwołania po nazwie, procesy publikowane).

## 0.2.0 — 2026-11-25
- Pakiet `abpm.bundle/1` (obiekty i strony): `import_bundle`, `POST /api/transfer/bundle/import`. Tworzy i publikuje brakujące elementy, powtórzenie pomija istniejące.

## 0.1.1 - 2026-11-25
- Eksport i import agenta niesie `sub_agents` jako odwołania do agentów (mapowanie po nazwie, brak sub-agenta = 422 „Brakuje agenta”). Bez zmian w kodzie, dodany test.

## 0.1.0
- Eksport i import skilli, źródeł wiedzy, agentów, procesów i usług (`abpm.<rodzaj>/1`) z odwołaniami po nazwie.
