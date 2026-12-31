Gotowe narzędzia do Jiry i Confluence dla Twoich agentów. Tu narzędzia powstają ze zwykłych usług REST: w XBPM każda operacja usługi zewnętrznej jest jednym narzędziem MCP, więc wystarczy adres, poświadczenie i lista operacji.

## Co dostajesz

- usługę Jira REST: listę projektów i typów zgłoszeń, szukanie zgłoszeń (JQL), odczyt, zakładanie, komentarze i zmiana statusu,
- usługę Confluence REST: lista przestrzeni, szukanie stron (CQL), odczyt, zakładanie i zmiana stron, komentarze,
- dwa poświadczenia (e-mail i token API) w postaci pustych szablonów,
- skill, który ma wszystkie te operacje jako narzędzia,
- agenta Asystent Jira i Confluence z tym skillem,
- przewodnik: pokazuje, że to własny MCP z usług, i prowadzi przez ustawienia.

## Jak z tego korzystać

- Dodaj skill do własnych agentów, żeby mogli czytać i zakładać zgłoszenia oraz strony.
- Operacje tylko do odczytu są oznaczone jako takie, więc agent może ich używać bez dodatkowej zgody.
- Paczka działa z Jirą i Confluence w chmurze Atlassian. Wersje Server i Data Center mają inne adresy API.

## Co musisz ustawić

- tokeny w obu poświadczeniach (token API z konta Atlassian),
- adresy Jiry i Confluence w usługach (w chmurze Confluence ma końcówkę /wiki).

## Zmiany w wersji 1.1

- Confluence przeszedł na API v2. Stare adresy odpowiadają błędem 410.
- Wyszukiwanie w Jirze zwraca tytuł, status i osobę, a nie same identyfikatory.
- Nowe operacje: lista projektów i typy zgłoszeń projektu.
- Import nie nadpisuje istniejących elementów. Aby przejść z 1.0, usuń najpierw agenta, skill, przewodnik i obie usługi (poświadczenia mogą zostać), potem zaimportuj paczkę.

## Uwagi

- Narzędzia działają z uprawnieniami konta, z którego pochodzi token. Dla bezpieczeństwa użyj konta z ograniczonymi prawami.
- Zmiana strony w Confluence wymaga numeru wersji o jeden większego niż obecny, a skill podpowiada to agentowi.
