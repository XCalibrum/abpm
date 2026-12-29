# SPDX-License-Identifier: LicenseRef-ABPM
"""Maskowanie tokenów w dzienniku dostępu uvicorna.

Webhooki, SOAP, formularze publiczne i API formularzy mają token w ścieżce adresu, a niektóre usługi przyjmują klucz
w zapytaniu (``?api_key=``). Dziennik dostępu zapisuje pełną ścieżkę, więc kto czyta logi, mógłby wysłać zdarzenie
w imieniu nadawcy. Filtr zamienia takie wartości na ``***`` zanim wiersz trafi do logu.
"""

from __future__ import annotations

import logging
import re

#: segment po tych członach ścieżki to token
_PATH = re.compile(
    r"(/(?:hooks|soap|public-forms|public-pages|form-api|public/form|public/page)/"
    r"|/(?:public-x|public/x)/[a-z0-9-]+/(?!public\.js))[^/?#\s]+"
)
_QUERY = re.compile(r"([?&](?:token|api_key|apikey|key|access_token|code|state)=)[^&#\s]+", re.I)


def redact_path(path: str) -> str:
    return _QUERY.sub(r"\1***", _PATH.sub(r"\1***", path))


class RedactTokens(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            record.args = (*args[:2], redact_path(args[2]), *args[3:])
        return True


def install(logger_name: str = "uvicorn.access") -> None:
    """Dokłada filtr raz (kolejne wywołania ``create_app`` w testach go nie powielają)."""
    logger = logging.getLogger(logger_name)
    if not any(isinstance(f, RedactTokens) for f in logger.filters):
        logger.addFilter(RedactTokens())
