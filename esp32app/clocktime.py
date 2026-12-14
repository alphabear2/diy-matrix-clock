"""Local time for Ukraine: UTC+2, plus an hour in summer (EU rule)."""
from holidays import month_days, weekday


def last_sunday(year, month):
    day = month_days(year, month)
    return day - weekday(year, month, day) % 7


def is_summer(year, month, day, hour):
    """For a UTC date and hour: from the last Sunday of March 01:00 UTC
    to the last Sunday of October 01:00 UTC."""
    if month < 3 or month > 10:
        return False
    if 3 < month < 10:
        return True
    change = (last_sunday(year, month), 1)
    return ((day, hour) >= change) == (month == 3)


def seconds_of(year, month, day, hour, minute, second):
    """A running number of seconds, good for comparing two local times."""
    days = (year - 2000) * 365 + (year - 1997) // 4
    days += sum(month_days(year, m) for m in range(1, month)) + day - 1
    return days * 86400 + hour * 3600 + minute * 60 + second
