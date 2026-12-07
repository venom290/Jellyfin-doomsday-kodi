"""Countdown rules from Countdown.svelte, Finale.svelte and phases.ts.

The target is local midnight at the start of the release date, in the
viewer's own time zone. Dates are parsed by hand: time.strptime is unreliable
inside Kodi's embedded Python (it can fail on second use in a process).
"""

import datetime as _dt
import time as _time
from typing import List, NamedTuple, Optional, Union

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def parse_date(text: str) -> _dt.date:
    y, m, d = (int(p) for p in text.strip()[:10].split("-"))
    return _dt.date(y, m, d)


def target_epoch(release_date: str) -> float:
    """Seconds since the epoch of local midnight on the release date."""
    d = parse_date(release_date)
    return _time.mktime((d.year, d.month, d.day, 0, 0, 0, 0, 0, -1))


class Parts(NamedTuple):
    days: int
    hours: int
    minutes: int
    seconds: int
    released: bool


def parts(release_date: str, now: Optional[float] = None) -> Parts:
    left_ms = max(0, int((target_epoch(release_date) - (_time.time() if now is None else now)) * 1000))
    return Parts(
        days=left_ms // 86_400_000,
        hours=(left_ms // 3_600_000) % 24,
        minutes=(left_ms // 60_000) % 60,
        seconds=(left_ms // 1000) % 60,
        released=left_ms == 0,
    )


def days_until(release_date: str, now: Optional[float] = None) -> int:
    """Whole days left, floored (11 days 22 hours reads as 11). Finale.svelte
    treats 0 as released, so the finale card flips a day before the ticker."""
    left = target_epoch(release_date) - (_time.time() if now is None else now)
    return max(0, int(left // 86_400))


def released(release_date: str, now: Optional[float] = None) -> bool:
    """True from local midnight at the start of the release date (the ticker's OUT NOW)."""
    return (_time.time() if now is None else now) >= target_epoch(release_date)


def moment(day: Union[_dt.date, _dt.datetime, None] = None) -> float:
    """Seconds since the epoch for a day the caller has: None or today's date
    is now, a datetime is that moment (naive = local time), any other date is
    midday on it. So a widget that has only today's date counts exactly as the
    map does at the same moment."""
    if day is None:
        return _time.time()
    if isinstance(day, _dt.datetime):
        return day.timestamp()
    if day == _dt.date.today():
        return _time.time()
    return _time.mktime((day.year, day.month, day.day, 12, 0, 0, 0, 0, -1))


def format_date(release_date: str) -> str:
    """'Dec 18, 2026' (upstream uses the browser locale; a TV gets a fixed form)."""
    d = parse_date(release_date)
    return "{} {}, {}".format(MONTHS[d.month - 1], d.day, d.year)


def digits(value: int, pad: int = 2) -> List[str]:
    """Digits to show for a tile. Days are not padded upstream; the rest are."""
    s = str(max(0, value))
    return list(s.rjust(pad, "0")) if pad else list(s)
