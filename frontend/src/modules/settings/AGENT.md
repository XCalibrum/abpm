# F02 — settings (Ustawienia)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.1.0 · **Źródło:** adaptacja — xbpm `frontend/src/modules/settings` (karty
ustawień); nowe: wygląd (motyw, widok zaawansowany), Claude CLI.

## (a) Cel
Jedno miejsce na wygląd (motyw, widok zaawansowany), domyślny model agentów i stan Claude CLI.

## (b) Kontrakt
**provides:** `SettingsPage`. **requires:** design_system, shell (`useAdvancedView`, `AdvancedOnly`),
A05 (`/api/settings`, `/api/settings/claude-cli`).

## (c) Jak działa
1. Karty: Wygląd (motyw — `Segmented`, widok zaawansowany — `Switch`), Agenci (domyślny model),
   Claude CLI (stan + „Sprawdź”), System (tylko widok zaawansowany: ścieżka CLI, wersja, baza).
2. Limity uruchomień i ścieżka CLI tylko w widoku zaawansowanym.
3. Pola liczbowe zapisują się po wyjściu z pola / Enter; błąd walidacji z serwera przy polu.
4. Niegotowe CLI: `role="alert"` z poleceniem z backendu (np. `claude login`).
5. Karta „Aplikacje zewnętrzne” (System): włączenie API dla aplikacji, trzy kanały integracji (`external_api.channels.*`)
   — pulpit, poczta, Salesforce — każdy z jednym zdaniem o tym, co daje, oraz adresy (zgoda, powroty, CORS, most);
   wyłączony kanał chowa wybór w edytorze procesu i wycina procesy tego kanału z API aplikacji.

## (d) Granice — czego moduł NIE robi
- Bez opisów sekcji; bez logowania CLI z przeglądarki.

## (e) Kryteria akceptacji i testy
- [x] motyw i widok zaawansowany działają z Ustawień; widok zaawansowany zapamiętany
- [x] zmiana modelu = PUT; błąd walidacji przy polu
- [x] stan CLI: gotowe z wersją / niezalogowane z instrukcją; „Sprawdź” odpytuje ponownie
- [x] Aplikacje zewnętrzne: trzy kanały (pulpit, poczta, Salesforce) jako przełączniki; przełącznik = PUT; wyłączony kanał znika z edytora procesu
- Komenda: `cd frontend && npx vitest run src/modules/settings`

## (f) Referencje
- PLAN-REALIZACJI.md: Faza 1 p.5
