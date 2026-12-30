# SPDX-License-Identifier: LicenseRef-ABPM
"""Hak ``PreToolUse`` Claude CLI (A46): pyta XBPM, czy przebieg może jeszcze użyć powłoki.

Uruchamia go CLI jako osobny proces, więc korzysta tylko z biblioteki standardowej. Każda wątpliwość (brak odpowiedzi,
błąd) blokuje wywołanie: kod wyjścia 2 zatrzymuje narzędzie, a tekst ze strumienia błędów dostaje agent.
"""

from __future__ import annotations

import json
import sys
import urllib.request

FAILED = "XBPM nie potwierdził, że wolno użyć tego narzędzia, więc wywołanie zostało wstrzymane."


def main(url: str) -> int:
    try:
        event = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        args = event.get("tool_input")
        body = {
            "tool_name": str(event.get("tool_name") or ""),
            "tool_input": args if isinstance(args, dict) else {},
        }
        request = urllib.request.Request(  # noqa: S310 (adres podaje serwer XBPM)
            url,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        # adres XBPM na tym samym komputerze: bez serwera pośredniczącego ze zmiennych środowiskowych
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=30) as response:
            answer = json.load(response)
        if answer.get("allow") is True:
            return 0
        message = str(answer.get("message") or FAILED)
    except Exception:
        message = FAILED
    sys.stderr.buffer.write(message.encode("utf-8"))
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
