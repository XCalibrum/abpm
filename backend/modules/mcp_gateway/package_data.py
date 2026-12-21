# SPDX-License-Identifier: LicenseRef-ABPM
"""Dane katalogu pakietów MCP: popularne aplikacje ze zdalnym serwerem MCP oraz paczki tematyczne agentów.

Do katalogu trafia tylko aplikacja, której dostawca udostępnia zdalny serwer MCP pod stałym adresem
(sprawdzonym sondą ``initialize`` 2026-12-21). Aplikacje bez takiego serwera (protokoły, serwery lokalne,
adres zależny od instalacji klienta) zostały usunięte. Zainstalować można dopiero wtedy, gdy wykrycie narzędzi
(``tools/list``) zakończy się sukcesem (sprawdza to ``packages.install``).
"""

from __future__ import annotations

from typing import Any

LIST_CHECKED = "2026-12-21"
#: serwery, które 2026-12-21 uruchomiono na prawdziwym npx i wykryły narzędzia (atrapy zmiennych, bez kont).
#: MongoDB i Stripe nie przeszły z atrapami (MongoDB kończy działanie, Stripe nie odpowiada), GitHub po HTTP
#: wymaga prawdziwego tokenu, więc ich tu nie ma.
VERIFIED = {
    "slack": "2026-12-21",
    "airtable": "2026-12-21",
    "notion": "2026-12-21",
    "supabase": "2026-12-21",
    "hubspot": "2026-12-21",
    "todoist": "2026-12-21",
    "gitlab": "2026-12-21",
    "deepl": "2026-12-21",
    "mailgun": "2026-12-21",
    "discord": "2026-12-21",
    "graphql": "2026-12-21",
    "twitter": "2026-12-21",
    "jira-software": "2026-12-21",
    "pipedrive": "2026-12-21",
    "zendesk": "2026-12-21",
    "sendgrid": "2026-12-21",
}

#: Gdzie znaleźć wartość zmiennej instalacji (pole „where” w przewodniku). Brak wpisu daje opis ogólny.
ENV_HINTS: dict[str, str] = {
    "SLACK_BOT_TOKEN": "Na api.slack.com/apps otwórz swoją aplikację, potem OAuth & Permissions i skopiuj Bot User OAuth Token (zaczyna się od xoxb-).",
    "SLACK_TEAM_ID": "Identyfikator workspace'u zaczyna się od T. Znajdziesz go w adresie przeglądarkowego Slacka (app.slack.com/client/T.../...).",
    "GITLAB_PERSONAL_ACCESS_TOKEN": "GitLab, Preferencje, Access Tokens. Nadaj zakres api albo read_api.",
    "GITLAB_API_URL": "Tylko dla własnej instalacji GitLab, na przykład https://gitlab.firma.pl/api/v4. Puste oznacza gitlab.com.",
    "DEEPL_API_KEY": "Konto DeepL, Account, sekcja Authentication Key for DeepL API.",
    "MAILGUN_API_KEY": "Mailgun, Settings, API Security, klucz prywatny API.",
    "MAILGUN_API_REGION": "us albo eu, zależnie od regionu domeny w Mailgun.",
    "DISCORD_TOKEN": "discord.com/developers/applications, aplikacja, zakładka Bot, Reset Token.",
    "ENDPOINT": "Adres punktu GraphQL udostępnionego przez usługę, na przykład https://api.example.com/graphql.",
    "HEADERS": 'Obiekt JSON z nagłówkami, na przykład {"Authorization": "Bearer TOKEN"}. Zostaw puste, gdy punkt jest publiczny.',
    "API_KEY": "developer.x.com, projekt i aplikacja, zakładka Keys and tokens, API Key.",
    "API_SECRET_KEY": "developer.x.com, aplikacja, Keys and tokens, API Key Secret.",
    "ACCESS_TOKEN": "developer.x.com, aplikacja, Keys and tokens, Access Token (z uprawnieniem odczytu i zapisu, jeśli agent ma publikować).",
    "ACCESS_TOKEN_SECRET": "developer.x.com, aplikacja, Keys and tokens, Access Token Secret.",
    "ATLASSIAN_SITE_NAME": "Część adresu Jira przed .atlassian.net, na przykład firma w firma.atlassian.net.",
    "ATLASSIAN_USER_EMAIL": "Adres e-mail konta Atlassian, na którym utworzysz token.",
    "ATLASSIAN_API_TOKEN": "id.atlassian.com/manage-profile/security/api-tokens, Create API token.",
    "PIPEDRIVE_API_TOKEN": "Pipedrive, ikona profilu, Personal preferences, zakładka API.",
    "ZENDESK_SUBDOMAIN": "Część adresu Zendesk przed .zendesk.com.",
    "ZENDESK_EMAIL": "Adres e-mail agenta, na którym utworzysz token.",
    "ZENDESK_API_TOKEN": "Zendesk, Admin Center, Apps and integrations, APIs, Zendesk API, Add API token.",
    "SENDGRID_API_KEY": "SendGrid, Settings, API Keys, Create API Key.",
    "NOTION_TOKEN": "notion.so/profile/integrations, utwórz integrację i skopiuj Internal Integration Secret. Potem udostępnij integracji strony, z których ma korzystać agent.",
    "AIRTABLE_API_KEY": "airtable.com/create/tokens, utwórz token osobisty z zakresami i bazami dla agenta.",
    "MDB_MCP_CONNECTION_STRING": "Ciąg połączenia z MongoDB, na przykład mongodb+srv://użytkownik:hasło@klaster.mongodb.net/baza. W Atlas: Connect, Drivers.",
    "STRIPE_SECRET_KEY": "dashboard.stripe.com/apikeys, Create restricted key (rk_), z uprawnieniami tylko do odczytu, jeśli to wystarczy.",
    "SUPABASE_ACCESS_TOKEN": "supabase.com/dashboard/account/tokens, Generate new token.",
    "PRIVATE_APP_ACCESS_TOKEN": "HubSpot, Ustawienia, Integracje, Aplikacje prywatne, utwórz aplikację i skopiuj token.",
    "TODOIST_API_KEY": "Todoist, Ustawienia, Integracje, Programista, token API.",
    "AWS_ACCESS_KEY_ID": "AWS IAM, Użytkownicy, wybrany użytkownik, Poświadczenia zabezpieczeń, Utwórz klucz dostępu.",
    "AWS_SECRET_ACCESS_KEY": "Pokazywany tylko raz, razem z identyfikatorem klucza dostępu, przy tworzeniu klucza w IAM.",
    "AWS_REGION": "Kod regionu, na przykład eu-central-1. Puste oznacza us-east-1.",
}

# Rodzaje poświadczeń: klucz, nazwa, kroki zdobycia danych.
AUTH: dict[str, dict[str, Any]] = {
    "api_key": {
        "label": "Klucz API",
        "fields": [("api_key", "Klucz API", "Panel dostawcy, sekcja kluczy API albo tokenów")],
        "steps": [
            "Zaloguj się do panelu dostawcy.",
            "Otwórz ustawienia konta i sekcję kluczy API.",
            "Utwórz nowy klucz z najmniejszym potrzebnym zakresem.",
            "W XBPM dodaj poświadczenie rodzaju „Klucz API” i wklej klucz.",
        ],
    },
    "bearer": {
        "label": "Token (Bearer)",
        "fields": [
            ("token", "Token dostępu", "Panel dostawcy, sekcja tokenów osobistych albo integracji")
        ],
        "steps": [
            "Zaloguj się do panelu dostawcy.",
            "Utwórz token osobisty albo token integracji z najmniejszym potrzebnym zakresem.",
            "Skopiuj token od razu, bo dostawca zwykle pokazuje go tylko raz.",
            "W XBPM dodaj poświadczenie rodzaju „Bearer” i wklej token.",
        ],
    },
    "basic": {
        "label": "Użytkownik i hasło lub klucz (Basic)",
        "fields": [
            ("username", "Użytkownik albo identyfikator klucza", "Panel dostawcy"),
            ("password", "Hasło albo sekret klucza", "Panel dostawcy"),
        ],
        "steps": [
            "Zaloguj się do panelu dostawcy.",
            "Utwórz konto techniczne albo parę klucz i sekret API.",
            "W XBPM dodaj poświadczenie rodzaju „Basic” i wpisz obie wartości.",
        ],
    },
    "oauth2": {
        "label": "OAuth2",
        "fields": [
            ("client_id", "Identyfikator klienta", "Konsola dewelopera dostawcy"),
            ("client_secret", "Sekret klienta", "Konsola dewelopera dostawcy"),
        ],
        "steps": [
            "W konsoli dewelopera dostawcy zarejestruj aplikację i skonfiguruj ekran zgody.",
            "Dodaj adres zwrotny XBPM z ustawień poświadczeń.",
            "Wybierz najmniejszy potrzebny zakres uprawnień.",
            "W XBPM dodaj poświadczenie OAuth2 w przeglądarce i zaloguj się kontem użytkownika.",
        ],
    },
    "private_key": {
        "label": "Klucz prywatny",
        "fields": [("private_key", "Klucz prywatny", "Konto serwisowe albo para kluczy dostawcy")],
        "steps": [
            "Utwórz konto serwisowe albo parę kluczy u dostawcy.",
            "Nadaj mu tylko potrzebne role.",
            "Pobierz klucz prywatny i wklej go do poświadczenia w XBPM.",
        ],
    },
    "connection_string": {
        "label": "Ciąg połączenia",
        "fields": [("connection_string", "Ciąg połączenia", "Panel bazy albo administrator")],
        "steps": [
            "Utwórz użytkownika bazy tylko do odczytu, chyba że agent ma zapisywać dane.",
            "Złóż ciąg połączenia z adresem, portem, nazwą bazy i danymi użytkownika.",
            "Wklej go do poświadczenia w XBPM.",
        ],
    },
    "user_password": {
        "label": "Użytkownik i hasło",
        "fields": [
            ("username", "Użytkownik", "Administrator usługi"),
            ("password", "Hasło", "Administrator usługi"),
        ],
        "steps": [
            "Poproś administratora o konto techniczne z potrzebnymi uprawnieniami.",
            "Zanotuj adres serwera i port.",
            "W XBPM dodaj poświadczenie z użytkownikiem i hasłem.",
        ],
    },
    "header_token": {
        "label": "Token w nagłówku",
        "fields": [("token", "Token", "Panel dostawcy, sekcja API albo integracji")],
        "steps": [
            "W panelu dostawcy utwórz token API.",
            "Sprawdź w dokumentacji dostawcy nazwę nagłówka, w którym token jest wysyłany.",
            "W XBPM dodaj poświadczenie z tym nagłówkiem i wklej token.",
        ],
    },
    "none": {
        "label": "Bez poświadczeń",
        "fields": [],
        "steps": [
            "Ten pakiet nie wymaga poświadczeń. Ogranicz tylko katalog roboczy albo zakres dostępu."
        ],
    },
}

GROUPS: dict[str, str] = {
    "google": "Google",
    "microsoft": "Microsoft",
    "communication": "Komunikacja",
    "databases": "Bazy danych",
    "devtools": "Narzędzia deweloperskie",
    "crm": "CRM i sprzedaż",
    "productivity": "Praca i projekty",
    "storage": "Pliki i magazyny",
    "cloud": "Chmura",
    "marketing": "Marketing i e-mail",
    "ecommerce": "E-commerce i strony",
    "messaging": "Kolejki i komunikaty",
    "social": "Media społecznościowe",
    "finance": "Finanse",
    "ai": "AI i tłumaczenia",
    "security": "Bezpieczeństwo",
    "other": "Inne",
}

# (nazwa, dostawca, grupa, rodzaj poświadczenia) w kolejności katalogu.
APPS: list[tuple[str, str, str, str]] = [
    ("Google Sheets", "Google", "google", "oauth2"),
    ("Gmail", "Google", "google", "oauth2"),
    ("Slack", "Slack", "communication", "bearer"),
    ("Airtable", "Airtable", "productivity", "bearer"),
    ("Google Drive", "Google", "google", "oauth2"),
    ("Notion", "Notion", "productivity", "bearer"),
    ("Supabase", "Supabase", "databases", "bearer"),
    ("Discord", "Discord", "communication", "bearer"),
    ("GitHub", "GitHub", "devtools", "bearer"),
    ("Google Calendar", "Google", "google", "oauth2"),
    ("MongoDB", "MongoDB", "databases", "connection_string"),
    ("OpenWeatherMap", "OpenWeather", "other", "api_key"),
    ("GraphQL", "GraphQL", "devtools", "bearer"),
    ("HubSpot", "HubSpot", "crm", "bearer"),
    ("Twitter", "X", "social", "oauth2"),
    ("Baserow", "Baserow", "productivity", "header_token"),
    ("SendGrid", "Twilio", "marketing", "bearer"),
    ("Jira Software", "Atlassian", "devtools", "basic"),
    ("ClickUp", "ClickUp", "productivity", "api_key"),
    ("Trello", "Atlassian", "productivity", "api_key"),
    ("Twilio", "Twilio", "communication", "basic"),
    ("Todoist", "Doist", "productivity", "bearer"),
    ("Pipedrive", "Pipedrive", "crm", "api_key"),
    ("NocoDB", "NocoDB", "productivity", "header_token"),
    ("Google Docs", "Google", "google", "oauth2"),
    ("Google Contacts", "Google", "google", "oauth2"),
    ("Jira", "Atlassian", "devtools", "basic"),
    ("Calendly", "Calendly", "productivity", "bearer"),
    ("Salesforce", "Salesforce", "crm", "oauth2"),
    ("Mailgun", "Mailgun", "marketing", "basic"),
    ("Dropbox", "Dropbox", "storage", "oauth2"),
    ("Google Cloud Firestore", "Google", "google", "private_key"),
    ("Mailchimp", "Intuit", "marketing", "api_key"),
    ("Asana", "Asana", "productivity", "bearer"),
    ("WordPress", "Automattic", "ecommerce", "basic"),
    ("Google BigQuery", "Google", "google", "private_key"),
    ("Stripe", "Stripe", "finance", "bearer"),
    ("Monday.com", "monday.com", "productivity", "bearer"),
    ("CoinGecko", "CoinGecko", "finance", "header_token"),
    ("Zendesk", "Zendesk", "crm", "basic"),
    ("Kafka", "Apache", "messaging", "user_password"),
    ("GitLab", "GitLab", "devtools", "bearer"),
    ("Brevo", "Brevo", "marketing", "api_key"),
    ("Webflow", "Webflow", "ecommerce", "bearer"),
    ("SeaTable", "SeaTable", "productivity", "bearer"),
    ("PhantomBuster", "PhantomBuster", "marketing", "header_token"),
    ("Bubble", "Bubble", "other", "bearer"),
    ("DeepL", "DeepL", "ai", "header_token"),
    ("Google Analytics", "Google", "google", "oauth2"),
    ("AWS", "Amazon", "cloud", "api_key"),
    ("Coda", "Coda", "productivity", "bearer"),
]

# Znane serwery MCP: slug → transport. ``env`` to nazwy zmiennych (bez wartości), ``source`` to strona projektu.
# Gotowość „ready” znaczy: jest transport do wypróbowania. Prawdziwą weryfikacją jest wykrycie narzędzi przy instalacji.
TRANSPORTS: dict[str, dict[str, Any]] = {
    "aws": {
        "kind": "stdio",
        "command": "uvx",
        "args": ["mcp-proxy-for-aws@latest", "https://aws-mcp.us-east-1.api.aws/mcp"],
        "env": [
            ("AWS_ACCESS_KEY_ID", "Identyfikator klucza dostępu", True),
            ("AWS_SECRET_ACCESS_KEY", "Tajny klucz dostępu", True),
            ("AWS_REGION", "Region (domyślnie us-east-1)", False),
        ],
        "source": "https://pypi.org/project/mcp-proxy-for-aws/",
        "scopes": "Serwer AWS MCP podpisuje żądania SigV4, więc XBPM uruchamia oficjalny most. Wymaga programu uv na serwerze XBPM. Użytkownik IAM powinien mieć tylko potrzebne uprawnienia.",
    },
    "google-sheets": {
        "kind": "http",
        "url": "https://sheetsmcp.googleapis.com/mcp/v1",
        "credential": "oauth2",
        "source": "https://developers.google.com/workspace/guides/configure-mcp-servers",
        "scopes": "Token OAuth Google jako Bearer, z zakresem tylko tej usługi.",
    },
    "gmail": {
        "kind": "http",
        "url": "https://gmailmcp.googleapis.com/mcp/v1",
        "credential": "oauth2",
        "source": "https://developers.google.com/workspace/guides/configure-mcp-servers",
        "scopes": "Token OAuth Google jako Bearer, z zakresem tylko tej usługi.",
    },
    "google-drive": {
        "kind": "http",
        "url": "https://drivemcp.googleapis.com/mcp/v1",
        "credential": "oauth2",
        "source": "https://developers.google.com/workspace/guides/configure-mcp-servers",
        "scopes": "Token OAuth Google jako Bearer, z zakresem tylko tej usługi.",
    },
    "google-calendar": {
        "kind": "http",
        "url": "https://calendarmcp.googleapis.com/mcp/v1",
        "credential": "oauth2",
        "source": "https://developers.google.com/workspace/guides/configure-mcp-servers",
        "scopes": "Token OAuth Google jako Bearer, z zakresem tylko tej usługi.",
    },
    "google-docs": {
        "kind": "http",
        "url": "https://docsmcp.googleapis.com/mcp/v1",
        "credential": "oauth2",
        "source": "https://developers.google.com/workspace/guides/configure-mcp-servers",
        "scopes": "Token OAuth Google jako Bearer, z zakresem tylko tej usługi.",
    },
    "google-contacts": {
        "kind": "http",
        "url": "https://people.googleapis.com/mcp/v1",
        "credential": "oauth2",
        "source": "https://developers.google.com/workspace/guides/configure-mcp-servers",
        "scopes": "Token OAuth Google jako Bearer, z zakresem tylko tej usługi.",
    },
    "google-analytics": {
        "kind": "http",
        "url": "https://analyticsdata.googleapis.com/mcp/v1",
        "credential": "oauth2",
        "source": "https://developers.google.com/analytics/devguides/reporting/data/v1/mcp",
        "scopes": "Token OAuth Google jako Bearer, z zakresem tylko tej usługi.",
    },
    "google-cloud-firestore": {
        "kind": "http",
        "url": "https://firestore.googleapis.com/mcp",
        "credential": "oauth2",
        "source": "https://cloud.google.com/firestore/docs",
        "scopes": "Token OAuth Google jako Bearer, z zakresem tylko tej usługi.",
    },
    "google-bigquery": {
        "kind": "http",
        "url": "https://bigquery.googleapis.com/mcp",
        "credential": "oauth2",
        "source": "https://cloud.google.com/bigquery/docs",
        "scopes": "Token OAuth Google jako Bearer, z zakresem tylko tej usługi.",
    },
    "openweathermap": {
        "kind": "http",
        "url": "https://mcp.openweathermap.org/mcp",
        "credential": "bearer",
        "source": "https://mcp.openweathermap.org/",
        "scopes": "Klucz danych serwera MCP wysyłany jako Bearer.",
    },
    "baserow": {
        "kind": "http",
        "url": "https://api.baserow.io/mcp",
        "credential": "oauth2",
        "source": "https://api.baserow.io/.well-known/oauth-protected-resource/mcp",
        "scopes": "Dotyczy Baserow Cloud.",
    },
    "clickup": {
        "kind": "http",
        "url": "https://mcp.clickup.com/mcp",
        "credential": "oauth2",
        "source": "https://developer.clickup.com/docs/connect-an-ai-assistant-to-clickups-mcp-server",
    },
    "trello": {
        "kind": "http",
        "url": "https://mcp.trello.com/v1",
        "credential": "oauth2",
        "source": "https://support.atlassian.com/trello/docs/connect-trello-to-ai-assistants-with-trello-mcp/",
    },
    "twilio": {
        "kind": "http",
        "url": "https://mcp.twilio.com/mcp",
        "credential": "bearer",
        "source": "https://www.twilio.com/docs",
    },
    "nocodb": {
        "kind": "http",
        "url": "https://app.nocodb.com/mcp",
        "credential": "oauth2",
        "source": "https://nocodb.com/docs/apis-and-mcp/mcp",
        "scopes": "Dotyczy NocoDB Cloud.",
    },
    "jira": {
        "kind": "http",
        "url": "https://mcp.atlassian.com/v2/mcp",
        "credential": "bearer",
        "source": "https://support.atlassian.com/atlassian-rovo-mcp-server/docs/configuring-authentication-via-api-token/",
        "scopes": "Token API musi włączyć administrator organizacji.",
    },
    "calendly": {
        "kind": "http",
        "url": "https://mcp.calendly.com",
        "credential": "oauth2",
        "source": "https://developer.calendly.com/mcp-server",
    },
    "salesforce": {
        "kind": "http",
        "url": "https://api.salesforce.com/platform/mcp/v1/platform/sobject-all",
        "credential": "oauth2",
        "source": "https://developer.salesforce.com/docs/platform/hosted-mcp-servers/guide/index.html",
        "scopes": "Serwer trzeba włączyć w organizacji Salesforce.",
    },
    "dropbox": {
        "kind": "http",
        "url": "https://mcp.dropbox.com/mcp",
        "credential": "oauth2",
        "source": "https://help.dropbox.com/integrations/connect-dropbox-mcp-server",
    },
    "mailchimp": {
        "kind": "http",
        "url": "https://mcp.mailchimp.com/mcp",
        "credential": "oauth2",
        "source": "https://mailchimp.com/developer/mcp/guides/connect",
    },
    "asana": {
        "kind": "http",
        "url": "https://mcp.asana.com/v2/mcp",
        "credential": "oauth2",
        "source": "https://developers.asana.com/docs/using-asanas-mcp-server",
    },
    "wordpress": {
        "kind": "http",
        "url": "https://public-api.wordpress.com/wpcom/v2/mcp/v1",
        "credential": "oauth2",
        "source": "https://github.com/Automattic/wordpress-mcp",
        "scopes": "Dotyczy WordPress.com.",
    },
    "monday-com": {
        "kind": "http",
        "url": "https://mcp.monday.com/mcp",
        "credential": "oauth2",
        "source": "https://developer.monday.com/apps/docs/mondaycom-mcp-integration",
    },
    "coingecko": {
        "kind": "http",
        "url": "https://mcp.api.coingecko.com/mcp",
        "credential": "bearer",
        "source": "https://docs.coingecko.com/docs/mcp-server",
    },
    "brevo": {
        "kind": "http",
        "url": "https://mcp.brevo.com/v1/brevo/mcp",
        "credential": "bearer",
        "source": "https://developers.brevo.com",
    },
    "webflow": {
        "kind": "http",
        "url": "https://mcp.webflow.com/mcp",
        "credential": "oauth2",
        "source": "https://developers.webflow.com",
    },
    "seatable": {
        "kind": "http",
        "url": "https://mcp.seatable.com/mcp",
        "credential": "bearer",
        "source": "https://forum.seatable.com",
    },
    "phantombuster": {
        "kind": "http",
        "url": "https://mcp.phantombuster.com/mcp",
        "credential": "oauth2",
        "source": "https://hub.phantombuster.com/docs/mcp-server",
    },
    "bubble": {
        "kind": "http",
        "url": "https://mcp.bubble.io/mcp",
        "credential": "oauth2",
        "source": "https://bubble.io",
    },
    "coda": {
        "kind": "http",
        "url": "https://coda.io/apis/mcp",
        "credential": "oauth2",
        "source": "https://coda.io/apis",
    },
    "kafka": {
        "kind": "http",
        "url": "https://api.confluent.cloud/mcp/v1",
        "credential": "oauth2",
        "source": "https://docs.confluent.io/cloud/current/ai/ai-tools/managed-mcp-server.html",
        "scopes": "Dotyczy Confluent Cloud.",
    },
    "github": {
        "kind": "http",
        "url": "https://api.githubcopilot.com/mcp/",
        "credential": "bearer",
        "source": "https://github.com/github/github-mcp-server",
        "scopes": "Token osobisty: repo, read:org i inne tylko, gdy agent ich potrzebuje.",
    },
    "notion": {
        "kind": "stdio",
        "command": "npx",
        "args": ["-y", "@notionhq/notion-mcp-server"],
        "env": [("NOTION_TOKEN", "Token integracji Notion", True)],
        "source": "https://github.com/makenotion/notion-mcp-server",
        "scopes": "Integracja widzi tylko strony, które jej udostępnisz.",
    },
    "slack": {
        "kind": "stdio",
        "command": "npx",
        "args": ["-y", "@modelcontextprotocol/server-slack"],
        "env": [
            ("SLACK_BOT_TOKEN", "Token bota (xoxb)", True),
            ("SLACK_TEAM_ID", "Identyfikator zespołu", True),
        ],
        "source": "https://github.com/modelcontextprotocol/servers-archived",
        "scopes": "channels:read, channels:history, chat:write, users:read.",
    },
    "gitlab": {
        "kind": "stdio",
        "command": "npx",
        "args": ["-y", "@modelcontextprotocol/server-gitlab"],
        "env": [
            ("GITLAB_PERSONAL_ACCESS_TOKEN", "Token osobisty GitLab", True),
            ("GITLAB_API_URL", "Adres API (domyślnie gitlab.com)", False),
        ],
        "source": "https://github.com/modelcontextprotocol/servers-archived",
        "scopes": "api albo read_api.",
    },
    "airtable": {
        "kind": "stdio",
        "command": "npx",
        "args": ["-y", "airtable-mcp-server"],
        "env": [("AIRTABLE_API_KEY", "Token osobisty Airtable", True)],
        "source": "https://github.com/domdomegg/airtable-mcp-server",
        "scopes": "data.records:read, data.records:write, schema.bases:read.",
    },
    "deepl": {
        "kind": "stdio",
        "command": "npx",
        "args": ["-y", "deepl-mcp-server@1.3.16"],
        "env": [
            ("DEEPL_API_KEY", "Klucz API DeepL", True),
        ],
        "source": "https://github.com/DeepL/deepl-mcp-server",
        "scopes": "Klucz DeepL API (Free albo Pro). Serwer od producenta usługi.",
    },
    "mailgun": {
        "kind": "stdio",
        "command": "npx",
        "args": ["-y", "@mailgun/mcp-server@2.5.0"],
        "env": [
            ("MAILGUN_API_KEY", "Klucz API Mailgun", True),
            ("MAILGUN_API_REGION", "Region (us albo eu)", False),
        ],
        "source": "https://github.com/mailgun/mailgun-mcp-server",
        "scopes": "Klucz API z uprawnieniami tylko do potrzebnych domen. Serwer od producenta usługi.",
    },
    "discord": {
        "kind": "stdio",
        "command": "npx",
        "args": ["-y", "mcp-discord@1.5.4"],
        "env": [
            ("DISCORD_TOKEN", "Token bota Discord", True),
        ],
        "source": "https://github.com/barryyip0625/mcp-discord",
        "scopes": "Bot z uprawnieniami tylko do potrzebnych kanałów. Serwer społecznościowy (autor barryyip0625, licencja MIT), nie od producenta usługi. Przed użyciem przejrzyj jego kod, wersja jest przypięta.",
    },
    "graphql": {
        "kind": "stdio",
        "command": "npx",
        "args": ["-y", "mcp-graphql@2.0.4"],
        "env": [
            ("ENDPOINT", "Adres punktu GraphQL", True),
            ("HEADERS", "Nagłówki JSON, np. Authorization", False),
        ],
        "source": "https://github.com/blurrah/mcp-graphql",
        "scopes": "Domyślnie serwer tylko odpytuje schemat i wykonuje zapytania, mutacje są wyłączone. Serwer społecznościowy (autor blurrah, licencja MIT), nie od producenta usługi. Przed użyciem przejrzyj jego kod, wersja jest przypięta.",
    },
    "twitter": {
        "kind": "stdio",
        "command": "npx",
        "args": ["-y", "@enescinar/twitter-mcp@0.3.0"],
        "env": [
            ("API_KEY", "Klucz API", True),
            ("API_SECRET_KEY", "Sekret klucza API", True),
            ("ACCESS_TOKEN", "Token dostępu", True),
            ("ACCESS_TOKEN_SECRET", "Sekret tokenu dostępu", True),
        ],
        "source": "https://github.com/EnesCinr/twitter-mcp",
        "scopes": "Aplikacja deweloperska z dostępem do odczytu i zapisu postów. Serwer społecznościowy (autor enescinar, licencja MIT), nie od producenta usługi. Przed użyciem przejrzyj jego kod, wersja jest przypięta.",
    },
    "jira-software": {
        "kind": "stdio",
        "command": "npx",
        "args": ["-y", "@aashari/mcp-server-atlassian-jira@3.3.0"],
        "env": [
            ("ATLASSIAN_SITE_NAME", "Nazwa witryny (część przed .atlassian.net)", True),
            ("ATLASSIAN_USER_EMAIL", "E-mail konta", True),
            ("ATLASSIAN_API_TOKEN", "Token API Atlassian", True),
        ],
        "source": "https://github.com/aashari/mcp-server-atlassian-jira",
        "scopes": "Token z konta, które ma dostęp tylko do potrzebnych projektów. Serwer społecznościowy (autor aashari, licencja ISC), nie od producenta usługi. Przed użyciem przejrzyj jego kod, wersja jest przypięta.",
    },
    "pipedrive": {
        "kind": "stdio",
        "command": "npx",
        "args": ["-y", "@iamsamuelfraga/mcp-pipedrive@2.3.0"],
        "env": [
            ("PIPEDRIVE_API_TOKEN", "Token API Pipedrive", True),
        ],
        "source": "https://github.com/iamsamuelfraga/mcp-pipedrive",
        "scopes": "Token użytkownika z uprawnieniami potrzebnymi agentowi. Serwer społecznościowy (autor iamsamuelfraga, licencja MIT), nie od producenta usługi. Przed użyciem przejrzyj jego kod, wersja jest przypięta.",
    },
    "zendesk": {
        "kind": "stdio",
        "command": "npx",
        "args": ["-y", "zendesk-mcp-server@1.2.2"],
        "env": [
            ("ZENDESK_SUBDOMAIN", "Subdomena Zendesk", True),
            ("ZENDESK_EMAIL", "E-mail agenta", True),
            ("ZENDESK_API_TOKEN", "Token API Zendesk", True),
        ],
        "source": "https://github.com/markusvankempen/zendesk-mcp",
        "scopes": "Token API konta agenta z minimalną rolą. Serwer społecznościowy (autor markusvankempen, licencja Apache-2.0), nie od producenta usługi. Przed użyciem przejrzyj jego kod, wersja jest przypięta.",
    },
    "sendgrid": {
        "kind": "stdio",
        "command": "npx",
        "args": ["-y", "sendgrid-mcp@1.4.0"],
        "env": [
            ("SENDGRID_API_KEY", "Klucz API SendGrid", True),
        ],
        "source": "https://github.com/deyikong/sendgrid-mcp",
        "scopes": "Klucz z uprawnieniem tylko do wysyłki, jeśli agent nie zarządza kontem. Serwer społecznościowy (autor deyikong, licencja ISC), nie od producenta usługi. Przed użyciem przejrzyj jego kod, wersja jest przypięta.",
    },
    "mongodb": {
        "kind": "stdio",
        "command": "npx",
        "args": ["-y", "mongodb-mcp-server"],
        "env": [("MDB_MCP_CONNECTION_STRING", "Ciąg połączenia MongoDB", True)],
        "source": "https://github.com/mongodb-js/mongodb-mcp-server",
        "scopes": "Użytkownik bazy tylko do odczytu, chyba że agent ma zapisywać. Serwer wymaga Node.js w wersji 22.12 lub nowszej (na starszej kończy działanie z błędem ERR_REQUIRE_ESM).",
    },
    "stripe": {
        "kind": "stdio",
        "command": "npx",
        "args": ["-y", "@stripe/mcp", "--tools=all"],
        "env": [("STRIPE_SECRET_KEY", "Ograniczony klucz API (rk_)", True)],
        "source": "https://github.com/stripe/agent-toolkit",
        "scopes": "Ograniczony klucz API z uprawnieniami tylko do potrzebnych zasobów. Serwer sprawdza klucz w Stripe zaraz po starcie, więc wykrycie narzędzi działa dopiero z prawdziwym kluczem (z kluczem próbnym też).",
    },
    "supabase": {
        "kind": "stdio",
        "command": "npx",
        "args": ["-y", "@supabase/mcp-server-supabase@latest", "--read-only"],
        "env": [("SUPABASE_ACCESS_TOKEN", "Token dostępu Supabase", True)],
        "source": "https://github.com/supabase-community/supabase-mcp",
        "scopes": "Token osobisty. Pakiet startuje w trybie tylko do odczytu.",
    },
    "hubspot": {
        "kind": "stdio",
        "command": "npx",
        "args": ["-y", "@hubspot/mcp-server"],
        "env": [("PRIVATE_APP_ACCESS_TOKEN", "Token aplikacji prywatnej", True)],
        "source": "https://github.com/HubSpot/mcp-server",
        "scopes": "Zakresy crm.objects.*.read, a zapis tylko, gdy potrzebny.",
    },
    "todoist": {
        "kind": "stdio",
        "command": "npx",
        "args": ["-y", "@doist/todoist-ai"],
        "env": [("TODOIST_API_KEY", "Token API Todoist", True)],
        "source": "https://github.com/Doist/todoist-ai",
        "scopes": "Token konta, pełny dostęp do zadań.",
    },
}

# Strony ustawień dostawcy tam, gdzie adres jest pewny.
PROVIDER_SETUP: dict[str, str] = {
    "github": "https://github.com/settings/tokens",
    "notion": "https://www.notion.so/profile/integrations",
    "slack": "https://api.slack.com/apps",
    "gitlab": "https://gitlab.com/-/user_settings/personal_access_tokens",
    "airtable": "https://airtable.com/create/tokens",
    "stripe": "https://dashboard.stripe.com/apikeys",
    "supabase": "https://supabase.com/dashboard/account/tokens",
    "todoist": "https://app.todoist.com/app/settings/integrations/developer",
    "openai": "https://platform.openai.com/api-keys",
    "anthropic": "https://console.anthropic.com/settings/keys",
    "google-gemini": "https://aistudio.google.com/apikey",
    "deepl": "https://www.deepl.com/your-account/keys",
    "google-sheets": "https://console.cloud.google.com/apis/credentials",
    "gmail": "https://console.cloud.google.com/apis/credentials",
    "google-drive": "https://console.cloud.google.com/apis/credentials",
    "google-calendar": "https://console.cloud.google.com/apis/credentials",
    "google-docs": "https://console.cloud.google.com/apis/credentials",
    "google-contacts": "https://console.cloud.google.com/apis/credentials",
    "google-tasks": "https://console.cloud.google.com/apis/credentials",
    "google-bigquery": "https://console.cloud.google.com/iam-admin/serviceaccounts",
    "google-analytics": "https://console.cloud.google.com/apis/credentials",
    "youtube": "https://console.cloud.google.com/apis/credentials",
}

# Zakresy OAuth2 Google (stabilne, publiczne nazwy zakresów).
GOOGLE_SCOPES: dict[str, list[str]] = {
    "gmail": [
        "https://www.googleapis.com/auth/gmail.readonly",
        "https://www.googleapis.com/auth/gmail.send",
    ],
    "google-calendar": ["https://www.googleapis.com/auth/calendar"],
    "google-drive": ["https://www.googleapis.com/auth/drive"],
    "google-contacts": ["https://www.googleapis.com/auth/contacts"],
    "google-sheets": ["https://www.googleapis.com/auth/spreadsheets"],
    "google-docs": ["https://www.googleapis.com/auth/documents"],
    "google-tasks": ["https://www.googleapis.com/auth/tasks"],
    "google-bigquery": ["https://www.googleapis.com/auth/bigquery"],
    "google-analytics": ["https://www.googleapis.com/auth/analytics.readonly"],
    "youtube": ["https://www.googleapis.com/auth/youtube.readonly"],
}

AGENT_GOOGLE_MCP = [
    "gmail",
    "google-calendar",
    "google-drive",
    "google-contacts",
    "google-sheets",
    "google-docs",
    "google-bigquery",
    "google-analytics",
]

AGENT_PACKAGES: list[dict[str, Any]] = [
    {
        "slug": "agent-google",
        "name": "Agent Google",
        "description": "Asystent do pracy z kontem Google: poczta, kalendarz, dysk, kontakty, arkusze, dokumenty, zadania.",
        "version": "0.1.0",
        "group": "google",
        "mcp": AGENT_GOOGLE_MCP,
        "model": "sonnet",
        "system_prompt": (
            "Jesteś asystentem pracy z kontem Google użytkownika. Korzystasz tylko z narzędzi, które masz. "
            "Przed wysłaniem wiadomości, zmianą wydarzenia albo usunięciem pliku pokaż plan i poproś o zgodę."
        ),
        "rules": [
            "Nie wysyłaj wiadomości i nie zmieniaj danych bez potwierdzenia użytkownika.",
            "Streszczaj treść wiadomości zamiast cytować ją w całości.",
            "Gdy brakuje uprawnienia, powiedz, którego zakresu OAuth2 brakuje.",
        ],
        "examples": [
            "Podsumuj nieprzeczytane wiadomości z ostatnich dwóch dni.",
            "Znajdź wolny termin na godzinne spotkanie w przyszłym tygodniu.",
            "Dodaj wiersze z tej wiadomości do arkusza Sprzedaż.",
        ],
    }
]
