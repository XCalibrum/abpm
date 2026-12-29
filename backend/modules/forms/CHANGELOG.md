# CHANGELOG — forms

## 0.16.1 (2026-12-29)
- Eksport typu `DateFormat` (pola dat obiektów).

## 0.16.0 — 2026-12-27
- Komórki tabeli i wartości `data`/`json` w podsumowaniu nie są ucinane do 2000 znaków. Komórka ponad 100 tys. znaków to błąd formularza.
- Typ pola `file` (Plik) dla parametrów wejściowych procesu.

## 0.15.0 — 2026-12-21
- Typy pól `user` (Użytkownik) i `group` (Grupa użytkowników) dla parametrów wejściowych procesu: wartość to id osoby albo grupy, `PRINCIPAL_TYPES`.

## 0.14.0 — 2026-12-15
- Pole `image` (Grafika): `image_id` zdjęcia z biblioteki, `crop {x, y, w, h}` w ułamkach oryginału i `width` w px. Pole tylko do wyświetlania, bez wartości w wynikach. `forms.ImageCrop`.

## 0.13.0 — 2026-12-15
- Sekcja ma ułożenie elementów w komórkach: `halign` (left, center, right) i `valign` (top, middle, bottom), domyślnie lewo i góra.

## 0.12.0 — 2026-12-08
- Nowy typ pola `record` (parametr wejściowy procesu: id rekordu obiektu `object_id`).

## 0.11.0 — 2026-12-07
- Typ pola `object` (`object_id`, `records_from`, `filters`, `save`, `editable`).

## 0.10.0 — 2026-11-25
- Typy pól wyniku tylko do odczytu: `status` (opcje z `tone`), `amount` (waluta w `unit`), `data` (obiekt), `json`. Źródło `input` oraz części `data` i `tool_response` ze ścieżką `path` i `operation`. Klucze kolumn tabeli dopuszczają wielkie litery (`cardAction`).

## 0.9.0 — 2026-11-24
- `FormField.ai_mode` (`pick` albo `generate`): AI wybiera źródło z procesu albo tworzy dane według opisu.

## 0.8.0 — 2026-11-24
- Opcje wyboru jako `{key, label}`: wartość w wyniku to klucz (generowany z etykiety, unikalny w polu), etykieta tylko do wyświetlania. Stary zapis `list[str]` migruje się przy wczytaniu (key = label). Wartość stała wyboru musi być opcją. Walidacja przyjmuje też etykietę (np. od AI) i zamienia ją na klucz.
- Tekst informacyjny może mieć `ai=true` i `prompt` (wymaganie dla AI); silnik (A15) generuje wtedy treść przy zadaniu podglądu, a `value` jest pusta.
- Liczba: `min`, `max`, `step_by`, `unit`. Data: `date_format` (date, datetime, time), `min_date`, `max_date`. Tekst i tekst wielolinijkowy: `max_length`, `pattern`.

## 0.7.0 — 2026-11-24
- Tabela o stałej zawartości: `rows` (lista obiektów, klucze kolumn) przy `source=const`; obce klucze i wiersze przy innym źródle są odrzucane.

## 0.6.0 — 2026-11-24
- Kolumna tabeli: `align` (left, center, right), `format` (text, number, date, link, badge), `width` (narrow, auto, wide). Pole tabeli: `show_header`, `striped`, `compact` (domyślnie nagłówek i paski włączone).

## 0.5.0 — 2026-11-24
- `Form.read_only=true` wymusza `editable=false` w każdym polu (nie da się zdefiniować pola do zmiany w formularzu tylko do odczytu).

## 0.6.0 — 2026-11-23
- Pole `table` (kolumny, `select` none/one/many, limity 20×500), źródła `part=table|field`, `table_text`.

## 0.5.0 — 2026-11-23
- `Source` += `system`, `Part` += `error_message|error_step|process_name|run_link|started_at`.

## 0.4.0 — 2026-11-23
- Typy `spacer` (pusta linia, etykieta może być pusta) i `info` (Markdown w `value`): nie mają wartości, są pomijane w walidacji i podsumowaniu (`Form.input_fields()`); `Form.empty` liczy tylko pola z wartością.

## 0.3.0 — 2026-11-24
- `FormSection.columns`, `Form.read_only`, wiązania pól (`source`, `step`, `part`, `ai`, `prompt`, `value`, `editable`).

## 0.1.0
- Pierwsza wersja: `Form`, walidacja odpowiedzi, podsumowanie tekstowe.
