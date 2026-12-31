# CHANGELOG — A11 chat

## 0.14.0 (2026-12-31)
- `GET /conversations/{id}/history` i `add_history_scope`: wcześniejsze rozmowy przy tym samym elemencie.

## 0.13.0 (2026-12-30)
- Czat przy zadaniu także przy ocenie i zapoznaniu się: agent czyta i wyjaśnia, propozycje zmian ma tylko zadanie manualne.

## 0.12.0 (2026-12-29)
- `send` przyjmuje `context_ref` i `extra_taint` wywołującego (czat na ekranie, A51).

## 0.11.0 (2026-12-29)
- Rozmowa z pomocnikiem w edytorze strony (`page_component = PAGE_HELPER`): wysłanie wymaga prawa edycji stron.

## 0.10.0 — 2026-12-26
- Narzędzie `task_read`: asystent zadania manualnego doczytuje dane wejściowe i wyniki kroków, gdy kontekst zadania jest skrócony (ta sama maska co `task_get`).

## 0.9.0 — 2026-12-26
- Agenta do pomocy przy zadaniu manualnym wybiera człowiek: GET `/api/tasks/{id}/assistant` (i `/agents`), POST `/api/tasks/{id}/conversation` z `agent_id`. Kontekst przebiegu i jego pochodzenie silnik zapisuje przy każdym zadaniu manualnym.

## 0.8.0 — 2026-12-26
- Załączniki, dołączone rekordy i zadanie przekazują agentowi swoje pochodzenie (etykiety, A46).

## 0.7.0 — 2026-12-25
- Rozmowa przy procesie: `Conversation.process_id` (migracja `0110`), `create_for_process`, `latest_for_process`, `process_id` w odpowiedzi API.

## Niewydane
- `POST /api/conversations/{id}/export-attachments`: załączniki rozmowy jako pliki w magazynie (start procesu z czatu).
- `send(..., source=)` (źródło zużycia AI, np. `desktop`, w audycie `chat.message` jako `via`), `list_for_agent` bez `agent_id` z `agent_ids` (historia rozmów ze wszystkimi agentami z listy). Publiczne API modułu eksportuje też `create`, `update`, `delete`, `set_tags`, `tags_of`, `attachments`, `add_attachment`, `can_read_files`, `RECORDS_HEADER` (rozmowy w aplikacji na pulpicie, A35).
- Tagi rozmów (`ConversationTag`, tabela `conversation_tags`, migracja `0098`): `PATCH /api/conversations/{id}` z `tags` (cała lista, do 20 tagów po 40 znaków, bez dubli wielkości liter, pisownia z istniejącego tagu), `tags` w liście i szczególe rozmowy, filtr `?tag=` (powtarzalny, wystarczy jeden), `GET /api/conversation-tags[?agent_id=]` z liczbą rozmów. Tagi są prywatne, bo rozmowę widzi tylko właściciel.
- Rozmowa ze strony (`Conversation.page_id`, `page_component`, migracja `0095`): `create_for_page`, `list_for_page`, `send(..., via_page=True)`. Lista rozmów agenta pomija rozmowy ze stron.
- Nazwa załącznika będąca nazwą urządzenia Windows (`CON`, `NUL.txt`, `COM1`) dostaje przedrostek `_`.

## 0.5.0 — 2026-12-17
- Rozmowa należy tylko do właściciela: cudza daje 404 (podgląd, zmiana, wiadomość, załączniki, usunięcie). Lista rozmów agenta pokazuje tylko własne (`list_for_agent` wymaga `owner_id`), nowa funkcja `get_own`.
- Założenie rozmowy i wiadomość wymagają widoczności agenta (cudzy prywatny = 404), poza asystentem zadania.

## 0.4.0 — 2026-12-14
- Asystent zadania manualnego: rozmowa przy zadaniu, narzędzia `task_get` i `task_propose` (zmiany tylko za zgodą człowieka).

## 0.3.0 (2026-12-09)
- Rozmowa ma pole `favorite` (migracja `0071`). `PATCH /api/conversations/{id}` zmienia tytuł i ulubione bez przesuwania rozmowy na początek listy. Lista rozmów agenta przyjmuje `limit`, `offset`, `favorite`, `q` i zwraca `total`.
- Rozmowy bez ruchu od 30 dni znikają same (pętla godzinna, wpis audytu `chat.purge`), ulubione zostają.
- Załączniki tylko dla agenta, którego skille dają `files_read` (`409 chat.no_file_access`). Narzędzie `Read` nie jest już dorzucane po cichu przy załączniku.
- Szczegóły rozmowy podają `can_read_files` i `context` (model, zajętość i okno kontekstu).

## 0.2.0 — 2026-12-08
- Wiadomość może dołączyć rekordy obiektów (`records`) do kontekstu rozmowy.

## 0.1.0 — 2026-11-23
- Rozmowa = jedna sesja Claude CLI i jeden katalog roboczy; wiadomość = uruchomienie A09 (`--session-id`, potem `--resume`, gdy sesja powstała).
- Załączniki (do 20 MB, bezpieczne nazwy, bez nadpisywania) w `attachments/`; z załącznikiem agent dostaje `Read` (ograniczony do katalogu).
- Tytuł z pierwszej wiadomości; blokada drugiej wiadomości, gdy agent odpowiada.
