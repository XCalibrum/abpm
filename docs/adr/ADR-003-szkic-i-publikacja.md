# ADR-003: szkic i publikacja (procesy, obiekty, strony), twórca i edytujący

Status: zaakceptowany przez właściciela (2026-11-24, `todo/wersjonowanie.md`).

## Decyzje

1. **Szkic i wersja.** Pole z treścią (`Process.spec`, `ObjectDef.fields`, `Page.components`) jest SZKICEM, który
   edytuje człowiek. „Opublikuj” tworzy numerowaną wersję (`*Version` z notatką). Zapis szkicu nie tworzy wersji.
2. **Kto czyta co.** Przebiegi, wyzwalacze, formularz publiczny i podprocesy używają tylko wersji opublikowanej
   (`processes.published_spec`, jedyny punkt zasady). Rekordy i silnik używają `objects.live`, oglądający strony
   dostają `published_components`. Proces bez publikacji nie startuje (409 `processes.not_published`), obiekt bez
   publikacji nie przyjmuje rekordów (409 `objects.not_published`), strona bez publikacji jest ukryta przed oglądającymi.
3. **Kopia opublikowanej treści.** Obiekty i strony trzymają `published_fields` / `published_components` na wierszu
   (jedno zapytanie, bez złączeń przy każdym odczycie rekordu). Proces czyta wersję z `process_versions`.
4. **Operacje.** `publish` (422 z listą uwag, gdy proces nie jest gotowy, 409, gdy nie ma zmian), `restore` (wersja
   do szkicu, bez publikacji), `discard-draft` (szkic = wersja opublikowana), dla procesów także `diff`.
5. **Uprawnienia.** `process.publish` osobno (autor procesów, administrator). Obiekty i strony: `object.manage`.
6. **Agenci bez szkicu.** Karty agenta zapisują się od razu, a runtime, czat i dziedziczenie czytają `Agent.spec`.
   Szkic dla agentów wymagałby przebudowy UI i dziedziczenia, więc jest poza zakresem.
7. **Twórca i ostatni edytujący.** Domieszka `Audited` (`created_by`, `updated_by`, `updated_at`) na elementach
   konfiguracji, ustawiana jednym zdarzeniem `before_flush` z aktora sesji (`current_user`, `builder.actor_for`).
   Bez klucza obcego, bo dodanie go w SQLite wymaga przebudowy tabel, która przy włączonych kluczach kasuje powiązane
   wiersze. Brak użytkownika daje `null` w API. Osobnej historii zmian per element nie ma (audyt A04 bez zmian).

## Konsekwencje

- Migracje `0038`, `0039`, `0040`: istniejące elementy są opublikowane w aktualnej wersji.
- Budowniczy ABPM zapisuje szkice i ma `builder_publish_process`, `builder_publish_object`, `builder_publish_page`.
- Testy: `tests/fixtures.py` publikuje obiekty i strony po zapisie, nagłówek `x-test-draft` to wyłącza.
