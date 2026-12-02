from datetime import datetime
from zoneinfo import ZoneInfo

from app.scheduling import kickoff_moscow_date, next_daily_run


MOSCOW = ZoneInfo("Europe/Moscow")


def test_kickoff_timestamp_is_converted_to_moscow_date():
    # 2026-12-01 00:00 UTC is 2026-12-01 03:00 in Moscow.
    assert kickoff_moscow_date("datet t1796083200-5-1-0-0").isoformat() == "2026-12-01"


def test_invalid_kickoff_timestamp_is_ignored():
    assert kickoff_moscow_date("not-a-date") is None


def test_next_run_is_005_when_before_005():
    now = datetime(2026, 12, 1, 0, 0, tzinfo=MOSCOW)
    assert next_daily_run(now) == datetime(2026, 12, 1, 0, 5, tzinfo=MOSCOW)


def test_next_run_is_0900_after_005():
    now = datetime(2026, 12, 1, 0, 6, tzinfo=MOSCOW)
    assert next_daily_run(now) == datetime(2026, 12, 1, 9, 0, tzinfo=MOSCOW)


def test_next_run_is_tomorrow_005_after_0900():
    now = datetime(2026, 12, 1, 9, 1, tzinfo=MOSCOW)
    assert next_daily_run(now) == datetime(2026, 12, 2, 0, 5, tzinfo=MOSCOW)
