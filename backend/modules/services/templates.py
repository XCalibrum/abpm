# SPDX-License-Identifier: LicenseRef-ABPM
"""Gotowe usługi zewnętrzne (szablony): kilka popularnych API opisanych raz, do dodania jednym kliknięciem.

Szablon to to samo, co ręcznie opisana usługa — po dodaniu jest zwykłą usługą, którą można zmienić. Służy
też jako wzorzec: pokazuje listy w zapytaniu (csv), wartości stałe, zakresy i listy dozwolonych wartości.
"""

from __future__ import annotations

from typing import Any

_DECIMAL = {"type": "number"}
_ERROR = {
    "type": "object",
    "properties": {"error": {"type": "boolean"}, "reason": {"type": "string"}},
}


def _list(description: str, options: list[str] | None = None) -> dict[str, Any]:
    items: dict[str, Any] = {"type": "string"}
    if options:
        items["enum"] = options
    return {"type": "array", "items": items, "description": description}


def _q(name: str, schema: dict[str, Any], description: str, **extra: Any) -> dict[str, Any]:
    return {
        "name": name,
        "location": "query",
        "description": description,
        "schema": schema,
        **extra,
    }


HOURLY = [
    "temperature_2m",
    "relative_humidity_2m",
    "apparent_temperature",
    "precipitation",
    "rain",
    "snowfall",
    "weather_code",
    "cloud_cover",
    "pressure_msl",
    "wind_speed_10m",
    "wind_direction_10m",
    "wind_gusts_10m",
    "is_day",
]
DAILY = [
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_sum",
    "rain_sum",
    "snowfall_sum",
    "weather_code",
    "sunrise",
    "sunset",
    "wind_speed_10m_max",
    "wind_gusts_10m_max",
]


def _forecast(
    title: str, description: str, max_days: int, fixed_model: str | None
) -> dict[str, Any]:
    params = [
        _q("latitude", _DECIMAL, "Szerokość geograficzna (WGS84), np. 52.52.", required=True),
        _q("longitude", _DECIMAL, "Długość geograficzna (WGS84), np. 13.41.", required=True),
        _q("hourly", _list("Zmienne godzinowe.", HOURLY), "Zmienne godzinowe.", style="csv"),
        _q(
            "daily",
            _list("Zmienne dobowe (wymagają strefy czasowej).", DAILY),
            "Zmienne dobowe — wymagają ``timezone``.",
            style="csv",
        ),
        _q("current", _list("Zmienne bieżące.", HOURLY), "Bieżące wartości.", style="csv"),
        _q(
            "timezone",
            {"type": "string", "default": "GMT"},
            "Strefa czasowa IANA (np. Europe/Warsaw) albo ``auto``.",
        ),
        _q(
            "forecast_days",
            {"type": "integer", "minimum": 0, "maximum": max_days, "default": 7},
            f"Ile dni prognozy (0–{max_days}).",
        ),
        _q(
            "past_days",
            {"type": "integer", "minimum": 0, "maximum": 92, "default": 0},
            "Ile dni wstecz (0–92).",
        ),
        _q("start_date", {"type": "string"}, "Początek zakresu, rrrr-mm-dd."),
        _q("end_date", {"type": "string"}, "Koniec zakresu, rrrr-mm-dd."),
        _q(
            "temperature_unit",
            {"type": "string", "enum": ["celsius", "fahrenheit"], "default": "celsius"},
            "Jednostka temperatury.",
        ),
        _q(
            "wind_speed_unit",
            {"type": "string", "enum": ["kmh", "ms", "mph", "kn"], "default": "kmh"},
            "Jednostka prędkości wiatru.",
        ),
        _q(
            "precipitation_unit",
            {"type": "string", "enum": ["mm", "inch"], "default": "mm"},
            "Jednostka opadów.",
        ),
    ]
    if fixed_model:
        params.append(_q("models", {"type": "string"}, "Model pogodowy.", fixed=fixed_model))
    else:
        params.append(
            _q("models", _list("Modele pogodowe, np. dwd_icon_seamless."), "Modele.", style="csv")
        )
    return {
        "title": title,
        "description": description,
        "protocol": "rest",
        "method": "GET",
        "path": "/v1/forecast",
        "params": params,
        "read_only": True,
        "response_example": {
            "latitude": 52.52,
            "longitude": 13.42,
            "timezone": "GMT",
            "hourly_units": {"temperature_2m": "°C"},
            "hourly": {"time": ["2026-11-24T00:00"], "temperature_2m": [4.1]},
        },
        "error_schema": _ERROR,
        "error_example": {
            "error": True,
            "reason": "Cannot initialize WeatherVariable from invalid String value",
        },
    }


def _obj_params(*, with_id: bool) -> list[dict[str, Any]]:
    params: list[dict[str, Any]] = [
        {
            "name": "collectionName",
            "location": "path",
            "required": True,
            "description": "Nazwa kolekcji, np. products.",
            "schema": {"type": "string"},
        }
    ]
    if with_id:
        params.append(
            {
                "name": "id",
                "location": "path",
                "required": True,
                "description": "Identyfikator obiektu.",
                "schema": {"type": "string"},
            }
        )
    return params


_OBJECT_BODY = {
    "type": "object",
    "properties": {"name": {"type": "string"}, "data": {"description": "Dowolny JSON."}},
    "required": ["name"],
}
_OBJECT_EXAMPLE = {
    "id": "7",
    "name": "Apple MacBook Pro 16",
    "data": {"year": 2019, "price": 1849.99},
}

TEMPLATES: dict[str, dict[str, Any]] = {
    "open-meteo": {
        "title": "Open-Meteo (pogoda)",
        "description": "Prognoza pogody i dane godzinowe/dobowe; model DWD ICON. Wersja komercyjna: adres customer-api i klucz w zapytaniu (apikey).",
        "base_url": "https://api.open-meteo.com",
        "production_url": "https://customer-api.open-meteo.com",
        "operations": {
            "forecast": _forecast(
                "Prognoza pogody", "Prognoza dla współrzędnych, dowolny model.", 16, None
            ),
            "dwd_icon_forecast": _forecast(
                "Prognoza DWD ICON",
                "Prognoza modelu DWD ICON (Niemiecka Służba Pogodowa) dla współrzędnych.",
                10,
                "dwd_icon_seamless",
            ),
        },
    },
    "restful-api": {
        "title": "restful-api.dev (obiekty testowe)",
        "description": "Piaskownica REST: kolekcje obiektów JSON (lista, odczyt, dodanie, zmiana, usunięcie). Klucz w nagłówku x-api-key.",
        "base_url": "https://api.restful-api.dev",
        "production_url": None,
        "operations": {
            "list_collections": {
                "title": "Lista kolekcji",
                "path": "/collections",
                "read_only": True,
                "method": "GET",
            },
            "list_objects": {
                "title": "Lista obiektów kolekcji",
                "method": "GET",
                "path": "/collections/{collectionName}/objects",
                "params": [
                    *_obj_params(with_id=False),
                    _q("id", _list("Tylko te identyfikatory."), "Zawęź do identyfikatorów."),
                    _q("limit", {"type": "integer", "minimum": 1}, "Najwyżej tyle obiektów."),
                    _q("offset", {"type": "integer", "minimum": 0}, "Ile obiektów pominąć."),
                ],
                "read_only": True,
                "response_example": [_OBJECT_EXAMPLE],
            },
            "get_object": {
                "title": "Odczyt obiektu",
                "method": "GET",
                "path": "/collections/{collectionName}/objects/{id}",
                "params": _obj_params(with_id=True),
                "read_only": True,
                "response_example": _OBJECT_EXAMPLE,
            },
            "create_object": {
                "title": "Dodanie obiektu",
                "method": "POST",
                "path": "/collections/{collectionName}/objects",
                "params": _obj_params(with_id=False),
                "body_schema": _OBJECT_BODY,
                "body_required": True,
                "response_example": {**_OBJECT_EXAMPLE, "createdAt": "2026-11-24T10:00:00.000Z"},
            },
            "replace_object": {
                "title": "Podmiana obiektu",
                "method": "PUT",
                "path": "/collections/{collectionName}/objects/{id}",
                "params": _obj_params(with_id=True),
                "body_schema": _OBJECT_BODY,
                "body_required": True,
            },
            "update_object": {
                "title": "Zmiana części obiektu",
                "method": "PATCH",
                "path": "/collections/{collectionName}/objects/{id}",
                "params": _obj_params(with_id=True),
                "body_schema": {"type": "object", "properties": {"name": {"type": "string"}}},
                "body_required": True,
            },
            "delete_object": {
                "title": "Usunięcie obiektu",
                "method": "DELETE",
                "path": "/collections/{collectionName}/objects/{id}",
                "params": _obj_params(with_id=True),
                "response_example": {"message": "Object with id = 6, has been deleted."},
            },
        },
    },
}


def listing() -> list[dict[str, Any]]:
    return [
        {
            "id": key,
            "title": t["title"],
            "description": t["description"],
            "base_url": t["base_url"],
            "operations": len(t["operations"]),
        }
        for key, t in TEMPLATES.items()
    ]
