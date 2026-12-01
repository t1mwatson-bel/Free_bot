"""Daily scan scheduling and OddsPortal kickoff date parsing."""
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

MOSCOW = ZoneInfo("Europe/Moscow")
UNIX_KICKOFF = re.compile(r"(?:^|[^0-9])t(\d{10})(?:[^0-9]|$)")


def kickoff_moscow_datetime(kickoff_text):
    """Parse OddsPortal's embedded Unix kickoff timestamp in Moscow time."""
    match = UNIX_KICKOFF.search(str(kickoff_text or ""))
    if not match:
        return None
    try:
        return datetime.fromtimestamp(int(match.group(1)), MOSCOW)
    except (OverflowError, OSError, ValueError):
        return None


def kickoff_moscow_date(kickoff_text):
    """Extract the Unix kickoff timestamp embedded in OddsPortal's date field."""
    kickoff = kickoff_moscow_datetime(kickoff_text)
    return kickoff.date() if kickoff else None


def next_daily_run(now=None):
    """Return the next 00:05 Moscow run time, always strictly in the future."""
    current = now or datetime.now(MOSCOW)
    if current.tzinfo is None:
        current = current.replace(tzinfo=MOSCOW)
    else:
        current = current.astimezone(MOSCOW)
    target = current.replace(hour=0, minute=5, second=0, microsecond=0)
    if target <= current:
        target += timedelta(days=1)
    return target
