# SPDX-License-Identifier: LicenseRef-ABPM
"""Dane katalogu pakietów MCP: 100 popularnych aplikacji oraz paczki tematyczne agentów.

Sama obecność na liście nie jest dowodem dostępności MCP. Pakiet ma transport
(``transport``) tylko tam, gdzie znany jest działający serwer MCP. Reszta ma gotowość ``catalog``: widać ją
w katalogu i ma przewodnik poświadczeń, ale instalacja jest zablokowana, dopóki nie zostanie zweryfikowany transport.
Zainstalować można dopiero wtedy, gdy wykrycie narzędzi zakończy się sukcesem (sprawdza to ``packages.install``).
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
    ("OpenAI", "OpenAI", "ai", "api_key"),
    ("Slack", "Slack", "communication", "bearer"),
    ("Telegram", "Telegram", "communication", "api_key"),
    ("Google Gemini", "Google", "ai", "api_key"),
    ("Anthropic", "Anthropic", "ai", "api_key"),
    ("Airtable", "Airtable", "productivity", "bearer"),
    ("Google Drive", "Google", "google", "oauth2"),
    ("Microsoft Excel", "Microsoft", "microsoft", "oauth2"),
    ("Notion", "Notion", "productivity", "bearer"),
    ("Supabase", "Supabase", "databases", "bearer"),
    ("Discord", "Discord", "communication", "bearer"),
    ("PostgreSQL", "PostgreSQL", "databases", "connection_string"),
    ("MySQL", "Oracle", "databases", "user_password"),
    ("IMAP Email", "IMAP", "communication", "user_password"),
    ("GitHub", "GitHub", "devtools", "bearer"),
    ("SSH", "SSH", "devtools", "private_key"),
    ("FTP", "FTP", "storage", "user_password"),
    ("Google Calendar", "Google", "google", "oauth2"),
    ("MongoDB", "MongoDB", "databases", "connection_string"),
    ("Microsoft SQL", "Microsoft", "databases", "user_password"),
    ("OpenWeatherMap", "OpenWeather", "other", "api_key"),
    ("GraphQL", "GraphQL", "devtools", "bearer"),
    ("HubSpot", "HubSpot", "crm", "bearer"),
    ("Twitter", "X", "social", "oauth2"),
    ("Lokalny plik", "XBPM", "storage", "none"),
    ("Mautic", "Mautic", "marketing", "basic"),
    ("Baserow", "Baserow", "productivity", "header_token"),
    ("Redis", "Redis", "databases", "connection_string"),
    ("Pushover", "Pushover", "communication", "api_key"),
    ("SendGrid", "Twilio", "marketing", "bearer"),
    ("Jira Software", "Atlassian", "devtools", "basic"),
    ("ClickUp", "ClickUp", "productivity", "api_key"),
    ("Trello", "Atlassian", "productivity", "api_key"),
    ("AWS S3", "Amazon", "cloud", "api_key"),
    ("Twilio", "Twilio", "communication", "basic"),
    ("Todoist", "Doist", "productivity", "bearer"),
    ("Pipedrive", "Pipedrive", "crm", "api_key"),
    ("Nextcloud", "Nextcloud", "storage", "basic"),
    ("Microsoft Outlook", "Microsoft", "microsoft", "oauth2"),
    ("Obróbka obrazu", "XBPM", "other", "none"),
    ("Mattermost", "Mattermost", "communication", "bearer"),
    ("Facebook Graph API", "Meta", "social", "oauth2"),
    ("WooCommerce", "Automattic", "ecommerce", "basic"),
    ("NocoDB", "NocoDB", "productivity", "header_token"),
    ("Google Docs", "Google", "google", "oauth2"),
    ("S3", "Zgodne z S3", "cloud", "api_key"),
    ("Spotify", "Spotify", "other", "oauth2"),
    ("ActiveCampaign", "ActiveCampaign", "marketing", "api_key"),
    ("MQTT", "MQTT", "messaging", "user_password"),
    ("Google Contacts", "Google", "google", "oauth2"),
    ("YouTube", "Google", "google", "oauth2"),
    ("RabbitMQ", "RabbitMQ", "messaging", "user_password"),
    ("Jira", "Atlassian", "devtools", "basic"),
    ("Rocket.Chat", "Rocket.Chat", "communication", "header_token"),
    ("Calendly", "Calendly", "productivity", "bearer"),
    ("TheHive", "StrangeBee", "security", "bearer"),
    ("Salesforce", "Salesforce", "crm", "oauth2"),
    ("Microsoft Teams", "Microsoft", "microsoft", "oauth2"),
    ("Mailgun", "Mailgun", "marketing", "basic"),
    ("Matrix", "Matrix", "communication", "bearer"),
    ("Dropbox", "Dropbox", "storage", "oauth2"),
    ("Google Cloud Firestore", "Google", "google", "private_key"),
    ("Markdown", "XBPM", "other", "none"),
    ("Mailchimp", "Intuit", "marketing", "api_key"),
    ("Asana", "Asana", "productivity", "bearer"),
    ("WordPress", "Automattic", "ecommerce", "basic"),
    ("Gotify", "Gotify", "communication", "header_token"),
    ("Mailjet", "Mailjet", "marketing", "basic"),
    ("Elasticsearch", "Elastic", "databases", "api_key"),
    ("Google BigQuery", "Google", "google", "private_key"),
    ("Stripe", "Stripe", "finance", "bearer"),
    ("Microsoft OneDrive", "Microsoft", "microsoft", "oauth2"),
    ("Monday.com", "monday.com", "productivity", "bearer"),
    ("CoinGecko", "CoinGecko", "finance", "header_token"),
    ("Git", "Git", "devtools", "user_password"),
    ("Shopify", "Shopify", "ecommerce", "header_token"),
    ("Zendesk", "Zendesk", "crm", "basic"),
    ("APITemplate.io", "APITemplate", "other", "header_token"),
    ("AWS Lambda", "Amazon", "cloud", "api_key"),
    ("Kafka", "Apache", "messaging", "user_password"),
    ("GitLab", "GitLab", "devtools", "bearer"),
    ("Brevo", "Brevo", "marketing", "api_key"),
    ("Microsoft To Do", "Microsoft", "microsoft", "oauth2"),
    ("Pushbullet", "Pushbullet", "communication", "header_token"),
    ("LinkedIn", "Microsoft", "social", "oauth2"),
    ("AWS SES", "Amazon", "cloud", "api_key"),
    ("Webflow", "Webflow", "ecommerce", "bearer"),
    ("Odoo", "Odoo", "crm", "user_password"),
    ("SeaTable", "SeaTable", "productivity", "bearer"),
    ("PhantomBuster", "PhantomBuster", "marketing", "header_token"),
    ("Bubble", "Bubble", "other", "bearer"),
    ("Google Tasks", "Google", "google", "oauth2"),
    ("AWS DynamoDB", "Amazon", "cloud", "api_key"),
    ("DeepL", "DeepL", "ai", "header_token"),
    ("Google Analytics", "Google", "google", "oauth2"),
    ("Coda", "Coda", "productivity", "bearer"),
    ("Zoho CRM", "Zoho", "crm", "oauth2"),
    ("Google Translate", "Google", "ai", "api_key"),
]

# Znane serwery MCP: slug → transport. ``env`` to nazwy zmiennych (bez wartości), ``source`` to strona projektu.
# Gotowość „ready” znaczy: jest transport do wypróbowania. Prawdziwą weryfikacją jest wykrycie narzędzi przy instalacji.
TRANSPORTS: dict[str, dict[str, Any]] = {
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
    "google-tasks",
    "google-bigquery",
    "google-analytics",
    "youtube",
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
