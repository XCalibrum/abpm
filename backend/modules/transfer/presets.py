# SPDX-License-Identifier: LicenseRef-ABPM
"""Gotowe paczki poświadczeń do paneli reklamowych i marketingowych (``abpm.package/1``).

Paczka niesie tylko ustawienia: adresy logowania i pobierania tokenu, adres usługi i zakresy (scope). Sekretów nie ma
(identyfikator klienta, hasło klienta i tokeny uzupełnia użytkownik po imporcie). Zakresy to najwęższy komplet, który
wystarcza do raportowania i zarządzania kampaniami, do zawężenia po stronie użytkownika.
"""

from __future__ import annotations

from typing import Any

from modules.credentials import KINDS
from modules.transfer.packages import PACKAGE_FORMAT, min_version

GOOGLE_AUTH = "https://accounts.google.com/o/oauth2/v2/auth?access_type=offline&prompt=consent"
GOOGLE_EXCHANGE = "https://oauth2.googleapis.com/token"
GOOGLE_SCOPE = "https://www.googleapis.com/auth/"


def _browser(
    name: str, resource: str, auth: str, token: str, scope: str, client_auth: str = "body"
) -> dict[str, Any]:
    """Logowanie w przeglądarce (OAuth2): adresy i zakresy gotowe, klienta podaje użytkownik."""
    return {
        "name": name,
        "kind": "oauth2_browser",
        "meta": {
            "resource_url": resource,
            "authorization_url": auth,
            "token_url": token,
            "scope": scope,
            "client_auth": client_auth,
        },
    }


def _google(name: str, resource: str, scope: str) -> dict[str, Any]:
    return _browser(name, resource, GOOGLE_AUTH, GOOGLE_EXCHANGE, GOOGLE_SCOPE + scope)


MARKETING: list[dict[str, Any]] = [
    _browser(
        "Meta Ads (Facebook)",
        "https://graph.facebook.com",
        "https://www.facebook.com/dialog/oauth",
        "https://graph.facebook.com/oauth/access_token",
        "ads_read ads_management business_management",
    ),
    _browser(
        "Meta Leady (Facebook)",
        "https://graph.facebook.com",
        "https://www.facebook.com/dialog/oauth",
        "https://graph.facebook.com/oauth/access_token",
        "leads_retrieval pages_show_list pages_read_engagement",
    ),
    _google("Google Ads", "https://googleads.googleapis.com", "adwords"),
    _google("Google Analytics", "https://analyticsdata.googleapis.com", "analytics.readonly"),
    _google("Google Search Console", "https://searchconsole.googleapis.com", "webmasters.readonly"),
    _google("Google Tag Manager", "https://tagmanager.googleapis.com", "tagmanager.readonly"),
    _google("Google Merchant Center", "https://shoppingcontent.googleapis.com", "content"),
    _google(
        "Google Business Profile",
        "https://mybusinessbusinessinformation.googleapis.com",
        "business.manage",
    ),
    _browser(
        "LinkedIn Ads",
        "https://api.linkedin.com",
        "https://www.linkedin.com/oauth/v2/authorization",
        "https://www.linkedin.com/oauth/v2/accessToken",
        "r_ads r_ads_reporting rw_ads",
    ),
    _browser(
        "Microsoft Advertising",
        "https://api.bingads.microsoft.com",
        "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        "https://login.microsoftonline.com/common/oauth2/v2.0/token",
        "https://ads.microsoft.com/msads.manage offline_access",
    ),
    _browser(
        "Pinterest Ads",
        "https://api.pinterest.com",
        "https://www.pinterest.com/oauth/",
        "https://api.pinterest.com/v5/oauth/token",
        "ads:read,ads:write,user_accounts:read",
        client_auth="basic",
    ),
    _browser(
        "Mailchimp",
        "https://login.mailchimp.com",
        "https://login.mailchimp.com/oauth2/authorize",
        "https://login.mailchimp.com/oauth2/token",
        "",
    ),
    _browser(
        "HubSpot",
        "https://api.hubapi.com",
        "https://app.hubspot.com/oauth/authorize",
        "https://api.hubapi.com/oauth/v1/token",
        "crm.objects.contacts.read crm.objects.contacts.write",
    ),
    # TikTok Marketing API: token z portalu deweloperskiego idzie w nagłówku Access-Token
    {
        "name": "TikTok Ads",
        "kind": "api_key",
        "meta": {"location": "header", "name": "Access-Token"},
    },
    {"name": "SendGrid", "kind": "bearer", "meta": {}},
]


def credential_package(name: str, description: str, specs: list[dict[str, Any]]) -> dict[str, Any]:
    """Plik paczki (``abpm.package/1``) z poświadczeniami-szablonami."""
    items = []
    for spec in specs:
        meta = {k: v for k, v in spec["meta"].items() if v}
        items.append(
            {
                "kind": "credential",
                "name": spec["name"],
                "file": {
                    "format": "abpm.credential/1",
                    "name": spec["name"],
                    "kind": spec["kind"],
                    "meta": meta,
                    "secret_fields": sorted(KINDS[spec["kind"]][0]),
                    "refs": [],
                },
            }
        )
    return {
        "format": PACKAGE_FORMAT,
        "name": name,
        "description": description,
        "min_version": min_version(i["kind"] for i in items),
        "items": items,
    }


MARKETING_NAME = "Panele reklamowe i marketingowe"
MARKETING_DESCRIPTION = (
    "Poświadczenia do Meta Ads, Google Ads, Google Analytics i innych paneli, z adresami logowania, "
    "adresami usług i zakresami. Bez sekretów: po imporcie uzupełnij identyfikator klienta (albo token) "
    "przy każdym poświadczeniu i zaloguj się."
)


def marketing_package() -> dict[str, Any]:
    return credential_package(MARKETING_NAME, MARKETING_DESCRIPTION, MARKETING)
