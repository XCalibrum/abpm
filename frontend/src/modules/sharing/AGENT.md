# F23 — sharing (frontend)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../../docs/AGENT-COMMON.md)

## (a) Cel
Jedno miejsce (Konfiguracja → Współdzielenie) do pakowania wielu elementów w plik i do importu takich plików. Zapisane paczki można pobrać ponownie w każdej chwili.

## (b) Kontrakt
Strony: lista paczek z zakładką Import, kreator paczki, podgląd paczki. API: `/transfer/items`, `/transfer/resolve`, `/transfer/packages` (zob. `backend/modules/transfer/AGENT.md`).

## (c) Jak działa
1. Kreator: zakładki rodzajów (tylko te, do których użytkownik ma uprawnienie), na każdej szukanie i strony po stronie serwera, zaznaczenia pamiętane między rodzajami. Podgląd zawartości pyta serwer, na co wskazują wybrane elementy, i pokazuje zależności z plakietką. Przełącznik wyłącza dodawanie zależności.
2. Import: plik, podgląd (`inspect`: co powstanie, co już jest, czego brakuje), import, wynik dla każdego elementu.
3. `DiveStage`: ośmiornice stoją na pomoście i po kolei wskakują do wody. Barwa, plakietka z ikoną i sposób skoku zależą od rodzaju (`KIND_META`). Scena nie blokuje (przycisk „Pomiń animację”), przy `prefers-reduced-motion` skraca się do kilkuset ms, przy wielu elementach skacze najwyżej 10 ośmiornic. Po skokach pokazuje znaczki wyniku w wodzie, potem ustępuje miejsca wynikowi.
4. Sekcje (karty) na stronach paczek są zwijane i rozwijane (`collapseKey`); stan pamiętany w ciasteczku — ten sam mechanizm co w pozostałych modułach.
5. `AccessSummary` (sekcja w szczegółach użytkownika): `KindPicker` w trybie `readOnly` z własnym źródłem `/sharing/access/{rodzaj}`, zakładki rodzajów, przełącznik „publiczne”, plakietki powodu dostępu (właściciel, wprost, grupa, publiczny).

## (d) Granice
Bez budowania paczek przez agenta (narzędzia Budowniczego do dodania). Poświadczenia nie są pakowane.

## (e) Testy
`cd frontend && npx vitest run src/modules/sharing`
