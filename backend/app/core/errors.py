# SPDX-License-Identifier: LicenseRef-ABPM
"""Błędy domenowe i jednolity format odpowiedzi błędu (reguła UI 7.7).

Użytkownik zawsze dostaje komunikat ludzki; szczegół techniczny tylko
dla użytkowników technicznych i w logach — nigdy stacktrace.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.redaction import mask_path

log = logging.getLogger("abpm.errors")

NUL_MESSAGE = "Tekst zawiera niedozwolony znak (NUL). Usuń go i spróbuj ponownie."
# jak sterowniki PostgreSQL zgłaszają znak NUL w tekście lub JSON (psycopg: „NUL (0x00)”,
# asyncpg: „invalid byte sequence … 0x00”, JSONB: „\\u0000 cannot be converted to text”)
_NUL_MARKERS = ("nul (0x00)", "nul character", 'utf8": 0x00', "\\u0000 cannot be converted")


def is_nul_error(exc: BaseException) -> bool:
    """Czy błąd (bazy lub sterownika) wynika z znaku NUL w danych użytkownika."""
    text = f"{exc} {getattr(exc, 'orig', '')}".lower()
    return any(marker in text for marker in _NUL_MARKERS)


UNAVAILABLE_MESSAGE = "Usługa jest chwilowo niedostępna. Spróbuj za chwilę."
RETRY_AFTER_SECONDS = 5


def is_unavailable_error(exc: BaseException) -> bool:
    """Awaria zaplecza (połączenie, timeout, restart bazy) — nie błąd danych ani logiki.

    ``IntegrityError``, ``DataError``, ``ProgrammingError`` itp. zostają błędami aplikacji.
    """
    if isinstance(exc, DBAPIError):
        return isinstance(exc, OperationalError | InterfaceError) or exc.connection_invalidated
    return isinstance(exc, PoolTimeoutError | ConnectionError)


def unavailable_response() -> JSONResponse:
    return JSONResponse(
        _body("service.unavailable", UNAVAILABLE_MESSAGE, [], None),
        status_code=503,
        headers={"Retry-After": str(RETRY_AFTER_SECONDS)},
    )


def nul_body() -> dict[str, Any]:
    return {"error": {"code": "validation_failed", "message": NUL_MESSAGE, "issues": []}}


@dataclass(frozen=True)
class Issue:
    """Pojedynczy problem walidacji, wskazujący miejsce i działanie naprawcze."""

    code: str
    message: str
    path: str = ""
    params: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "path": self.path,
            "params": self.params,
        }


class DomainError(Exception):
    status_code = 400

    def __init__(
        self,
        code: str,
        message: str,
        *,
        technical: str | None = None,
        issues: list[Issue] | None = None,
        status_code: int | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.technical = technical
        self.issues = issues or []
        self.headers = headers  # np. ``Retry-After`` przy 429
        if status_code is not None:
            self.status_code = status_code


class NotFound(DomainError):
    status_code = 404

    def __init__(self, what: str, ident: object) -> None:
        super().__init__("not_found", f"Nie znaleziono: {what}.", technical=f"{what} id={ident}")


class Forbidden(DomainError):
    status_code = 403

    def __init__(self, message: str = "Brak uprawnień do tej operacji.") -> None:
        super().__init__("forbidden", message)


class Unauthorized(DomainError):
    status_code = 401

    def __init__(self, message: str = "Zaloguj się ponownie.") -> None:
        super().__init__("unauthorized", message)


class Conflict(DomainError):
    status_code = 409


class ValidationFailed(DomainError):
    status_code = 422

    def __init__(self, message: str, issues: list[Issue]) -> None:
        super().__init__("validation_failed", message, issues=issues)


def _body(
    code: str, message: str, issues: list[dict[str, Any]], technical: str | None
) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message, "issues": issues}
    if technical:
        err["technical"] = technical
    return {"error": err}


def _wants_technical(request: Request) -> bool:
    user = getattr(request.state, "user", None)
    return bool(getattr(user, "is_technical", False))


def domain_response(request: Request, exc: DomainError) -> JSONResponse:
    """Odpowiedź błędu domenowego (szczegóły techniczne tylko dla kont technicznych)."""
    tech = exc.technical if _wants_technical(request) else None
    if (
        exc.status_code == 422 and exc.issues
    ):  # powód odrzucenia ma być w dzienniku (Ustawienia, System)
        log.warning(
            "Odrzucono %s %s: %s %s",
            request.method,
            mask_path(request.url.path),
            exc.message,
            "; ".join(f"{i.path}: {i.message}" if i.path else i.message for i in exc.issues),
        )
    return JSONResponse(
        _body(exc.code, exc.message, [i.to_dict() for i in exc.issues], tech),
        status_code=exc.status_code,
        headers=exc.headers,
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _domain(request: Request, exc: DomainError) -> JSONResponse:
        return domain_response(request, exc)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        issues = [
            Issue(
                code=str(e.get("type", "invalid")),
                message=describe_pydantic_error(dict(e)),
                path=".".join(str(p) for p in e.get("loc", ()) if p != "body"),
            ).to_dict()
            for e in exc.errors()
        ]
        return JSONResponse(
            _body("validation_failed", "Popraw zaznaczone pola.", issues, None), status_code=422
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        msg = {404: "Nie znaleziono.", 405: "Operacja niedozwolona."}.get(
            exc.status_code, "Nie udało się wykonać operacji."
        )
        return JSONResponse(_body("http_error", msg, [], None), status_code=exc.status_code)

    @app.exception_handler(DBAPIError)
    @app.exception_handler(ValueError)
    async def _nul_safety_net(request: Request, exc: Exception) -> JSONResponse:
        """Siatka bezpieczeństwa: NUL, który ominął walidację wejścia, to 422, nie 500."""
        if is_nul_error(exc):
            return JSONResponse(nul_body(), status_code=422)
        if is_unavailable_error(exc):
            return await _unavailable(request, exc)
        return await _unhandled(request, exc)

    @app.exception_handler(PoolTimeoutError)
    @app.exception_handler(ConnectionError)
    async def _unavailable(request: Request, exc: Exception) -> JSONResponse:
        """Baza niedostępna: 503 z ``Retry-After`` zamiast ogólnego 500."""
        # tylko typ błędu — komunikaty sterowników bywają z adresem i hasłem
        log.warning(
            "Zaplecze niedostępne (%s): %s %s",
            type(exc).__name__,
            request.method,
            mask_path(request.url.path),
        )
        return unavailable_response()

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.exception("Nieobsłużony błąd: %s %s", request.method, mask_path(request.url.path))
        return JSONResponse(
            _body("internal_error", "Coś poszło nie tak. Spróbuj ponownie za chwilę.", [], None),
            status_code=500,
        )


def describe_pydantic_error(err: dict[str, Any]) -> str:
    """Komunikat po ludzku z błędu Pydantic (``exc.errors()``); własne komunikaty walidatorów
    (``value_error``) są już po polsku i przechodzą bez zmian."""
    kind = str(err.get("type", ""))
    field = next((str(p) for p in reversed(err.get("loc", ())) if not isinstance(p, int)), "")
    ctx = err.get("ctx") or {}
    named = f"„{field}”" if field else "to pole"
    if kind == "value_error":
        return str(err.get("msg", "")).removeprefix("Value error, ")
    if kind == "missing":
        return f"Uzupełnij pole {named}."
    if kind == "extra_forbidden":
        return f"Nieznane pole {named}."
    if kind in ("string_too_short", "too_short"):
        n = ctx.get("min_length", 1)
        return f"Pole {named} jest za krótkie (minimum: {n})."
    if kind in ("string_too_long", "too_long"):
        return f"Pole {named} jest za długie (maksimum: {ctx.get('max_length', '')})."
    if kind in ("greater_than", "greater_than_equal", "less_than", "less_than_equal"):
        return f"Wartość pola {named} jest poza dozwolonym zakresem."
    if kind == "string_pattern_mismatch":
        return f"Pole {named} ma niepoprawny format."
    if kind in ("literal_error", "enum"):
        return f"Wybierz jedną z dozwolonych wartości w polu {named}."
    if kind.endswith("_type") or kind.endswith("_parsing"):
        return f"Pole {named} ma niepoprawny typ wartości."
    return f"Niepoprawna wartość pola {named}."
