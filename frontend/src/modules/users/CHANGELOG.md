# CHANGELOG — F10 users

## 0.8.0 (2026-12-31)
- Konto: przełącznik „Synchronizuj z rolą” w uprawnieniach. Włączony blokuje ręczną edycję.

## 0.7.0 (2026-12-30)
- Strona hasła w stylu „Pingwiny”.

## 0.6.1 (2026-12-29)
- Lista użytkowników, grup i ról zgłasza stan czatowi na ekranie (`useAssistantList`).

## 0.6.0 — 2026-12-29
- Prośba o nowe hasło wysyła język ekranu, w nim przychodzi wiadomość.

## 0.5.0 — 2026-12-26
- Lista kont stronicowana na serwerze (szukanie, litera, strony). Zapisane widoki działają jak dotąd.

## Niewydane
- Zakładka „Role” w Użytkownikach i grupach, strona roli (nazwa, opis, uprawnienia, usuwanie, przywracanie domyślnych). Rola konta wybierana w oknie z szukaniem i stronami, także w logowaniu domenowym, udostępnianiu stron i odbiorcach wiedzy.
- Szczegóły użytkownika: zwijana sekcja „Dostęp do elementów” (komponent `AccessSummary` z modułu `sharing`).

## 0.4.1 (2026-12-15)
- Użytkownicy i Grupy to jedna strona `/config/users` z zakładkami (`?tab=groups`). Grupa otwiera się pod `/config/users/groups/...`, stary `/config/groups` przekierowuje. W menu jedna pozycja „Użytkownicy i grupy”.

## 0.4.0 (2026-12-15)
- Strona `/public/password` („Ustaw hasło”) dostaje wygląd ekranu logowania: morze w tle (`OceanBackdrop` ze shellu, bez statków na horyzoncie), poświata, karta w papierowej palecie (`login-paper`) i ośmiornica siedząca na krawędzi karty — zasłania oczy przy wpisywaniu hasła, patrzy w dół przy loginie i kręci głową przy błędzie.
- „Przejdź do logowania” na `/public/password` to teraz pełnowymiarowy przycisk secondary z ikoną strzałki, zamiast bezkształtnego linku ghost.

## 0.3.0 (2026-12-14)
- „Ustaw hasło” na koncie użytkownika.

## 0.2.0 (2026-12-08)
- Adres e-mail konta (drugi login), wysyłka linku do ustawienia hasła przy tworzeniu i ze strony konta.
- Przełącznik „Tylko logowanie domenowe” (z potwierdzeniem).
- Publiczna strona `/public/password`: ustawienie hasła z linku i prośba o nowy link.

## Konta domenowe (2026-12-08)
- Strona konta pokazuje domenę i nie oferuje resetu hasła.

## 0.1.0 — 2026-11-24
- Lista użytkowników (kafelki, szukanie), konto w podwidoku: nazwa, status, szablon roli i przełączniki pojedynczych uprawnień pogrupowane (zapis od razu), odblokowanie, reset hasła z hasłem tymczasowym pokazanym raz, nowe konto, zmiana własnego hasła.
