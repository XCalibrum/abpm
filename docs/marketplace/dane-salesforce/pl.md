Analityk Salesforce odpowiada na pytania o dane z Twojej organizacji: klientów, kontakty, szanse sprzedaży, sprawy i raporty. Działa na zwykłym REST API Salesforce, bez płatnych serwerów MCP. Każdy użytkownik loguje się w przeglądarce swoim kontem, więc agent widzi tylko to, co ten użytkownik widzi w Salesforce.

## Co dostajesz

- usługę Salesforce REST z narzędziami tylko do odczytu: zapytania SOQL (z kolejnymi porcjami), wyszukiwanie SOSL, lista i opis obiektów, odczyt rekordu, raporty, limity API,
- skill „Dane Salesforce” z zasadami pisania zapytań (najpierw pola, zawsze LIMIT, zliczanie po stronie Salesforce),
- agenta Analityk Salesforce,
- przewodnik: rejestracja aplikacji w Salesforce, logowanie, pierwsze pytanie.

## Co musisz ustawić

- w Salesforce aplikację w External Client App Manager z adresem zwrotnym XBPM, zakresami api i refresh_token oraz wymaganym PKCE,
- poświadczenie z logowaniem w przeglądarce (OAuth z PKCE, bez sekretu i bez certyfikatu): identyfikator klienta (Consumer Key) oraz adresy autoryzacji i tokenu, przewodnik w paczce podaje je krok po kroku,
- adres swojej organizacji (My Domain) w usłudze.

## Uwagi

- Wszystkie operacje to odczyt. Uprawnienia, współdzielenie i widoczność pól pilnuje sam Salesforce.
- Dla sandboksa utwórz osobne poświadczenie z adresami test.salesforce.com.
