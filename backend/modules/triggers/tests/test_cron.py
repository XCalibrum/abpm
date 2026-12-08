# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

from datetime import UTC, datetime

import pytest

from modules.triggers import cron


def utc(*a: int) -> datetime:
    return datetime(*a, tzinfo=UTC)


def test_next_run_basic_and_steps():
    assert cron.next_run("0 8 * * *", utc(2026, 11, 23, 7, 59)) == utc(2026, 11, 23, 8, 0)
    assert cron.next_run("0 8 * * *", utc(2026, 11, 23, 8, 0)) == utc(
        2026, 11, 24, 8, 0
    )  # ściśle po
    assert cron.next_run("*/15 * * * *", utc(2026, 11, 23, 10, 1)) == utc(2026, 11, 23, 10, 15)
    assert cron.next_run("0 9-17/4 * * *", utc(2026, 11, 23, 10, 0)) == utc(2026, 11, 23, 13, 0)


def test_weekdays_and_sunday_aliases():
    # 23.11.2026 to poniedziałek; „0 8 * * 1-5” w piątek po 8 → poniedziałek
    assert cron.next_run("0 8 * * 1-5", utc(2026, 11, 27, 9, 0)) == utc(2026, 11, 30, 8, 0)
    assert cron.next_run("0 8 * * 0", utc(2026, 11, 23, 0, 0)) == utc(2026, 11, 29, 8, 0)
    assert cron.next_run("0 8 * * 7", utc(2026, 11, 23, 0, 0)) == utc(2026, 11, 29, 8, 0)


def test_dom_or_dow_when_both_restricted_and_month():
    # 1. dnia miesiąca LUB poniedziałek
    assert cron.next_run("0 0 1 * 1", utc(2026, 11, 23, 12, 0)) == utc(2026, 11, 30, 0, 0)
    assert cron.next_run("0 0 15 3 *", utc(2026, 11, 23, 0, 0)) == utc(2027, 3, 15, 0, 0)


def test_timezone_is_applied_and_result_is_utc():
    # 8:00 w Warszawie zimą (UTC+1) = 7:00 UTC
    assert cron.next_run("0 8 * * *", utc(2026, 1, 10, 0, 0), "Europe/Warsaw") == utc(
        2026, 1, 10, 7, 0
    )
    # latem (UTC+2) = 6:00 UTC
    assert cron.next_run("0 8 * * *", utc(2026, 7, 10, 0, 0), "Europe/Warsaw") == utc(
        2026, 7, 10, 6, 0
    )


@pytest.mark.parametrize(
    "bad", ["", "* * * *", "61 * * * *", "* 24 * * *", "a * * * *", "*/0 * * * *", "5-1 * * * *"]
)
def test_invalid_expressions_are_rejected(bad):
    with pytest.raises(cron.CronError):
        cron.next_run(bad, utc(2026, 1, 1, 0, 0))
