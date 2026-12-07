import os
import time

import pytest

from doomsday.core import countdown as cd


@pytest.fixture
def tz():
    """Switch the process time zone for one test (time.mktime uses it)."""
    if not hasattr(time, "tzset"):
        pytest.skip("time.tzset is not available on this platform")
    old = os.environ.get("TZ")

    def set_tz(name):
        os.environ["TZ"] = name
        time.tzset()

    yield set_tz
    if old is None:
        os.environ.pop("TZ", None)
    else:
        os.environ["TZ"] = old
    time.tzset()


def test_target_is_local_midnight(tz):
    tz("America/Toronto")
    assert cd.target_epoch("2026-12-18") == 1797570000  # 2026-12-18T05:00:00Z
    tz("Asia/Tokyo")
    assert cd.target_epoch("2026-12-18") == 1797519600  # 2026-12-17T15:00:00Z
    tz("UTC")
    assert cd.target_epoch("2026-12-18T20:00:00Z") == 1797552000  # only the date counts


def test_parts_from_fixed_now():
    t = cd.target_epoch("2026-12-18")
    p = cd.parts("2026-12-18", now=t - (11 * 86400 + 22 * 3600 + 7 * 60 + 9))
    assert p == cd.Parts(days=11, hours=22, minutes=7, seconds=9, released=False)
    assert cd.parts("2026-12-18", now=t - 59.4) == cd.Parts(0, 0, 0, 59, False)


def test_parts_released_at_and_after_midnight():
    t = cd.target_epoch("2026-12-18")
    assert cd.parts("2026-12-18", now=t) == cd.Parts(0, 0, 0, 0, True)
    assert cd.parts("2026-12-18", now=t + 3600).released
    # Half a second left: not released yet, the clock just reads zero (as upstream).
    assert cd.parts("2026-12-18", now=t - 0.5) == cd.Parts(0, 0, 0, 0, False)


def test_days_until_floors_and_never_goes_negative():
    t = cd.target_epoch("2026-12-18")
    assert cd.days_until("2026-12-18", now=t - (11 * 86400 + 22 * 3600)) == 11
    assert cd.days_until("2026-12-18", now=t - 3600) == 0
    assert cd.days_until("2026-12-18", now=t + 5 * 86400) == 0


def test_released_from_local_midnight():
    t = cd.target_epoch("2026-12-18")
    assert not cd.released("2026-12-18", now=t - 1)
    assert cd.released("2026-12-18", now=t) and cd.released("2026-12-18", now=t + 86400)


def test_moment():
    import datetime as dt
    assert cd.moment(dt.datetime(2026, 12, 7, 20, 50)) == time.mktime((2026, 12, 7, 20, 50, 0, 0, 0, -1))
    assert cd.moment(dt.date(2026, 12, 6)) == time.mktime((2026, 12, 6, 12, 0, 0, 0, 0, -1))
    for today in (dt.date.today(), None):
        assert abs(cd.moment(today) - time.time()) < 5


def test_format_date():
    assert cd.format_date("2026-12-18") == "Dec 18, 2026"
    assert cd.format_date("2027-05-01") == "May 1, 2027"


def test_digits_days_not_padded_others_padded():
    assert cd.digits(5, pad=0) == ["5"]
    assert cd.digits(123, pad=0) == ["1", "2", "3"]
    assert cd.digits(7) == ["0", "7"]
    assert cd.digits(42) == ["4", "2"]
    assert cd.digits(0) == ["0", "0"]
    assert cd.digits(-3) == ["0", "0"]


def test_parse_date():
    assert cd.parse_date(" 2026-12-18 ").isoformat() == "2026-12-18"
    with pytest.raises(ValueError):
        cd.parse_date("18/12/2026")
