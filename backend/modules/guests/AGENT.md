# A52 guests (goście z kodem jednorazowym)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**Cel:** osoba bez konta XBPM wchodzi do formularza albo strony, podając e-mail i kod. Goście i grupy gości to wspólny
katalog (Konfiguracja, Goście). Element tylko ich wskazuje. Moduł nie zna formularzy ani stron: dostaje parę
`(kind, subject_id)`. Dla formularza i strony to `trigger` i id usługi wyzwalającej.

**Kto wchodzi** (`entitled.resolve`, na żywo przy każdym żądaniu): osoba wskazana wprost, członek wskazanej grupy albo
jedyny rekord o tym adresie z grupy opartej o obiekt. Wyłączony wpis w katalogu zamyka wszystko. `Guest` to stan tej
osoby przy jednym elemencie (kod, blokada, sesje, wysyłka). Ważność kodu i sesji jest wspólna.

**requires:** identity, audit, mail (tylko `normalize_address` i `maybe_sent`), core. Usługi i pocztę dokłada portami
`app/guest_ports.py`.

**Rekordy:** wiersz gościa z `record_id` to tylko kopia. O dostępie rozstrzyga rekord przy każdym żądaniu (istnieje,
pasuje do filtra, jako jedyny ma ten adres). Do gościa wychodzą wyłącznie pola z `prefill`, nigdy poufne.

**Zasady:** kod ma 8 znaków, działa raz i od razu powstaje następny. Każda odmowa logowania wygląda tak samo. Próba jest
liczona przed sprawdzeniem (10 złych, potem 15 minut przerwy). Wysyłka to stan w wierszu gościa (`queued`, `sent`,
`error`), przejmowany atomowo. Gość nie jest użytkownikiem i jego dane nie stają się zaufane. Kody i tokeny nie trafiają
do logów, audytu, eksportu ani narzędzi agentów, a agent nie dodaje gości i nie wysyła zaproszeń.

**Testy:** `cd backend && .venv/Scripts/python -m pytest modules/guests`
