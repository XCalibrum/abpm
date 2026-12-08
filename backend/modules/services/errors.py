# SPDX-License-Identifier: LicenseRef-ABPM
"""Błąd wywołania usługi zewnętrznej — komunikat ludzki, szczegół techniczny osobno."""

from __future__ import annotations

from app.core.errors import DomainError


class ServiceCallError(DomainError):
    """Sygnatura zgodna z xbpm ``BlockError`` (``message, technical, retryable, code``)."""

    status_code = 502

    def __init__(
        self,
        message: str,
        *,
        technical: str | None = None,
        retryable: bool = False,
        code: str = "service.call_failed",
    ) -> None:
        # zły argument od wywołującego (agent/UI) to błąd danych, nie awaria usługi
        super().__init__(
            code,
            message,
            technical=technical,
            status_code=422 if code == "service.bad_args" else None,
        )
        self.retryable = retryable
