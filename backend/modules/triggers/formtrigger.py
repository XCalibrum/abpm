# SPDX-License-Identifier: LicenseRef-ABPM
"""Wyzwalacz „Formularz”: formularz z polami wystawiony pod adresem z tokenem (bez logowania albo z logowaniem),
którego zatwierdzenie uruchamia wskazany proces. Pola formularza mapują się na parametry wejściowe procesu."""

from __future__ import annotations

import re
from typing import Any

from pydantic import ValidationError

from app.core.errors import DomainError
from modules.forms import Form
from modules.processes import ProcessSpec
from modules.triggers import conversation
from modules.triggers.oauth import clean_auth

#: pola, które człowiek może wypełnić na stronie publicznej (bez tabel, obiektów, wyników i źródeł z procesu)
FIELD_TYPES = frozenset(
    {"text", "textarea", "number", "date", "boolean", "choice", "multi", "spacer", "info", "image"}
)
MAX_DONE = 500
MAX_INTRO = 2000
#: pod czym usługa jest wystawiona: strona z formularzem, API (REST z opisem OpenAPI) albo oba
CHANNELS = ("form", "api", "both")
#: wygląd strony publicznej: morze z ośmiornicą (domyślny) albo zwykła strona
THEMES = ("ocean", "plain")
#: kto może wypełnić: każdy z linkiem, zalogowany w XBPM albo gość z kodem jednorazowym
ACCESS = ("open", "login", "guest")
#: dane zalogowanego gościa w treści zdarzenia (wstawia je serwer) i pola, które można przypisać do parametrów
GUEST_KEY = "_guest"
GUEST_FIELDS = ("_guest.email", "_guest.name", "_guest.record_id")


def access_of(config: dict[str, Any]) -> str:
    """Zapis sprzed pola ``access`` ma tylko ``login_required``."""
    value = str(config.get("access") or "")
    if value in ACCESS:
        return value
    return "login" if config.get("login_required") is True else "open"


def theme_of(config: dict[str, Any]) -> str:
    theme = str(config.get("theme") or "")
    return theme if theme in THEMES else THEMES[0]


def has_page(config: dict[str, Any]) -> bool:
    return str(config.get("channels", "form")) != "api"


def has_api(config: dict[str, Any]) -> bool:
    return str(config.get("channels", "form")) != "form"


#: najwięcej stron, z których przeglądarka może wołać API formularza
MAX_ORIGINS = 20
_ORIGIN = re.compile(r"https?://[a-z0-9.-]+(:\d{1,5})?")


def _origins(raw: Any) -> list[str]:
    """Strony (``schemat://host[:port]``), których skrypty w przeglądarce mogą wysyłać do API formularza (CORS)."""
    items = (
        re.split(r"[\s,]+", raw) if isinstance(raw, str) else raw if isinstance(raw, list) else []
    )
    out: list[str] = []
    for item in items:
        origin = str(item).strip().rstrip("/").lower()
        if not origin:
            continue
        if not _ORIGIN.fullmatch(origin):
            raise DomainError(
                "triggers.form_origins",
                f"„{origin}” nie jest adresem strony. Wpisz np. https://portal.firma.pl, bez ścieżki.",
                status_code=422,
            )
        if origin not in out:
            out.append(origin)
    if len(out) > MAX_ORIGINS:
        raise DomainError(
            "triggers.form_origins",
            f"Najwyżej {MAX_ORIGINS} stron z dostępem z przeglądarki.",
            status_code=422,
        )
    return out


def cors_headers(config: dict[str, Any], origin: str | None) -> dict[str, str]:
    """Nagłówki CORS dla strony z listy usługi. Inna strona dostaje pustą odpowiedź, więc przeglądarka ją blokuje."""
    if not origin or not has_api(config) or origin.lower() not in config.get("origins", []):
        return {}
    return {
        "Access-Control-Allow-Origin": origin,
        "Access-Control-Allow-Methods": "POST, GET",
        "Access-Control-Allow-Headers": "Content-Type, Idempotency-Key, Authorization",
        "Access-Control-Max-Age": "600",
        "Vary": "Origin",
    }


#: najdłuższa nazwa pola w JSON
MAX_JSON_KEY = 64


def json_name(config: dict[str, Any], key: str) -> str:
    """Nazwa pola w JSON przyjmowanym przez API: własna albo klucz pola."""
    return str((config.get("json_keys") or {}).get(key) or key)


def _json_keys(raw: Any, form: Form) -> dict[str, str]:
    """Własne nazwy pól w JSON (klucz pola → nazwa). Dwa pola nie mogą mieć tej samej nazwy."""
    given = raw if isinstance(raw, dict) else {}
    out: dict[str, str] = {}
    taken: set[str] = set()
    for field in form.input_fields():
        name = str(given.get(field.key) or "").strip() or field.key
        if len(name) > MAX_JSON_KEY or not name.isprintable():
            raise DomainError(
                "triggers.form_json_keys",
                f"Pole „{field.label}”: klucz w JSON może mieć najwyżej {MAX_JSON_KEY} znaki.",
                status_code=422,
            )
        if name in taken:
            raise DomainError(
                "triggers.form_json_keys",
                f"Klucz w JSON „{name}” ma więcej niż jedno pole.",
                status_code=422,
            )
        taken.add(name)
        if name != field.key:
            out[field.key] = name
    return out


def from_api(config: dict[str, Any], form: Form, data: dict[str, Any]) -> dict[str, Any]:
    """Body żądania API (nazwy z JSON) na wartości pod kluczami pól. Obce nazwy odpadają."""
    names = {f.key: json_name(config, f.key) for f in form.input_fields()}
    return {key: data[name] for key, name in names.items() if name in data}


def _access(config: dict[str, Any]) -> dict[str, Any]:
    """Kanały, dostęp do strony, autoryzacja API i dostępność z zewnątrz (sprzeczne ustawienia = błąd)."""
    channels = str(config.get("channels") or "form")
    if channels not in CHANNELS:
        raise DomainError(
            "triggers.form_channels", "Wybierz formularz, API albo oba.", status_code=422
        )
    access = access_of(config) if channels != "api" else "open"
    login = access == "login"
    auth = clean_auth(config.get("auth") if channels != "form" else None)
    if access != "open" and channels == "both" and auth["mode"] == "token":
        raise DomainError(
            "triggers.form_access",
            "Formularz wymaga logowania, więc API z samym adresem by to omijało. Wybierz dla API autoryzację OAuth.",
            status_code=422,
        )
    external = config.get("external") is True
    if external and login:
        raise DomainError(
            "triggers.form_access",
            "Formularz z logowaniem działa tylko w sieci wewnętrznej. Wyłącz logowanie albo dostęp z zewnątrz.",
            status_code=422,
        )
    out: dict[str, Any] = {
        "channels": channels,
        "access": access,
        "login_required": login,
        "auth": auth,
    }
    origins = _origins(config.get("origins")) if channels != "form" else []
    if origins:
        out["origins"] = origins
    if external:
        out["external"] = True
    return out


def _form(raw: Any) -> Form:
    try:
        form = Form.model_validate(raw if isinstance(raw, dict) else {})
    except ValidationError as exc:
        first = exc.errors()[0]
        raise DomainError(
            "triggers.form",
            f"Formularz jest niepoprawny: {first.get('msg', '')}".strip(),
            status_code=422,
        ) from exc
    for field in form.all_fields():
        if field.type not in FIELD_TYPES:
            raise DomainError(
                "triggers.form",
                f"Pole „{field.label}” ma rodzaj, którego nie ma w formularzu publicznym.",
                status_code=422,
            )
        field.source, field.ai, field.editable = "manual", False, True
    if form.empty:
        raise DomainError(
            "triggers.form", "Dodaj do formularza co najmniej jedno pole.", status_code=422
        )
    return form


def clean(config: dict[str, Any]) -> dict[str, Any]:
    """Konfiguracja usługi „formularz”: sam formularz, proces, mapowanie pól, dostęp i komunikat po wysłaniu."""
    form = _form(config.get("form"))
    keys = {f.key for f in form.input_fields()}
    process_id = str(config.get("process_id") or "").strip()
    if not process_id:
        raise DomainError(
            "triggers.form_process", "Wybierz proces do uruchomienia.", status_code=422
        )
    access = _access(config)
    sources = keys | (set(GUEST_FIELDS) if access["access"] == "guest" else set())
    raw_map = config.get("mapping")
    mapping = (
        {
            str(param): str(field)
            for param, field in raw_map.items()
            if isinstance(param, str) and field in sources
        }
        if isinstance(raw_map, dict)
        else {}
    )
    chat = conversation.clean(config.get("conversation"), {f.key for f in form.input_fields()})
    if chat is not None and access["channels"] == "api":
        raise DomainError(
            "triggers.form_conversation",
            "Rozmowa działa na stronie formularza. Wybierz formularz albo formularz i API.",
            status_code=422,
        )
    json_keys = _json_keys(config.get("json_keys"), form) if access["channels"] != "form" else {}
    return {
        "form": form.model_dump(exclude_defaults=False),
        "process_id": process_id,
        "mapping": mapping,
        **access,
        **({"conversation": chat} if chat else {}),
        **({"json_keys": json_keys} if json_keys else {}),
        "intro": str(config.get("intro") or "").strip()[:MAX_INTRO],
        "done_message": str(config.get("done_message") or "").strip()[:MAX_DONE],
        "theme": theme_of(config),
    }


def public_view(name: str, config: dict[str, Any]) -> dict[str, Any]:
    """To, co widzi osoba wypełniająca: nazwa, wstęp, pola i komunikat po wysłaniu (bez procesu i mapowania)."""
    return {
        "name": name,
        "intro": config.get("intro", ""),
        "form": config.get("form", {}),
        "done_message": config.get("done_message", ""),
        "login_required": access_of(config) == "login",
        "theme": theme_of(config),
        "conversation": conversation.public_view(config),
    }


def localize_view(view: dict[str, Any], scope: str, found: dict[str, str]) -> dict[str, Any]:
    """Widok publiczny z tekstami w innym języku. `found`: odnośnik → wartość (`<scope>:name|intro|done`, pola
    `<scope>:f:<klucz>:label|help|value|o:<opcja>`, sekcje `<scope>:s:<nr>:title`); brak wartości zostawia oryginał."""
    if not found:
        return view
    out = dict(view)
    for key, part in (("name", "name"), ("intro", "intro"), ("done_message", "done")):
        if found.get(f"{scope}:{part}") and out.get(key):
            out[key] = found[f"{scope}:{part}"]
    form = view.get("form") or {}
    sections = []
    for i, sec in enumerate(form.get("sections") or []):
        sec = dict(sec)
        sec["title"] = found.get(f"{scope}:s:{i}:title") or sec.get("title", "")
        fields = []
        for f in sec.get("fields") or []:
            f, k = dict(f), f.get("key", "")
            f["label"] = found.get(f"{scope}:f:{k}:label") or f.get("label", "")
            if f.get("help"):
                f["help"] = found.get(f"{scope}:f:{k}:help") or f["help"]
            if f.get("type") == "info" and not f.get("ai") and f.get("value"):
                f["value"] = found.get(f"{scope}:f:{k}:value") or f["value"]
            f["options"] = [
                {
                    **o,
                    "label": found.get(f"{scope}:f:{k}:o:{o.get('key', '')}") or o.get("label", ""),
                }
                for o in f.get("options") or []
            ]
            fields.append(f)
        sec["fields"] = fields
        sections.append(sec)
    out["form"] = {**form, "sections": sections}
    return out


def start_params(
    spec: ProcessSpec, values: dict[str, Any], mapping: dict[str, str]
) -> dict[str, Any]:
    """Parametry startu procesu z odpowiedzi: pole wskazane w mapowaniu, a gdy nie ma mapowania, pole o tym samym
    kluczu co parametr. Pusta wartość nie nadpisuje parametru."""
    params = {f.key for f in spec.inputs.all_fields() if f.is_input}
    guest = values.get(GUEST_KEY)
    if isinstance(guest, dict):
        values = {**values, **{f"{GUEST_KEY}.{k}": v for k, v in guest.items()}}
    out: dict[str, Any] = {}
    for param in params:
        field = mapping.get(param) or (param if param in values else "")
        if field and field in values:
            out[param] = values[field]
    return out
