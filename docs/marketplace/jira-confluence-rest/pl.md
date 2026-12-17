Gotowe narzędzia do Jiry i Confluence dla Twoich agentów. Płatne serwery MCP do Confluence zwykle wymagają wersji chmurowej. Tu narzędzia powstają ze zwykłych usług REST: w XBPM każda operacja usługi zewnętrznej jest jednym narzędziem MCP, więc wystarczy adres, poświadczenie i lista operacji.

## Co dostajesz

- usługę Jira REST: szukanie zgłoszeń (JQL), odczyt, zakładanie, komentarze i zmiana statusu,
- usługę Confluence REST: lista przestrzeni, szukanie stron (CQL), odczyt, zakładanie i zmiana stron, komentarze,
- dwa poświadczenia (e-mail i token API) w postaci pustych szablonów,
- skill, który ma wszystkie te operacje jako narzędzia,
- agenta Asystent Jira i Confluence z tym skillem,
- przewodnik: pokazuje, że to własny MCP z usług, i prowadzi przez ustawienia.

## Jak z tego korzystać

- Dodaj skill do własnych agentów, żeby mogli czytać i zakładać zgłoszenia oraz strony.
- Operacje tylko do odczytu są oznaczone jako takie, więc agent może ich używać bez dodatkowej zgody.
- Dla Jiry Server albo Data Center zmień rodzaj poświadczenia na Bearer (token osobisty) i adres usługi.

## Co musisz ustawić

- tokeny w obu poświadczeniach (token API z konta Atlassian),
- adresy Jiry i Confluence w usługach (w chmurze Confluence ma końcówkę /wiki).

## Uwagi

- Narzędzia działają z uprawnieniami konta, z którego pochodzi token. Dla bezpieczeństwa użyj konta z ograniczonymi prawami.
- Zmiana strony w Confluence wymaga numeru wersji o jeden większego niż obecny, a skill podpowiada to agentowi.
