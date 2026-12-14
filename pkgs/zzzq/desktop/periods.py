from datetime import date
from calendar import isleap, monthrange


def periods(now):
    day = (now.hour * 3600 + now.minute * 60 + now.second) / 86400
    return (
        ("DAY", day),
        ("MONTH", (now.day - 1 + day) / monthrange(now.year, now.month)[1]),
        ("YEAR", (now.timetuple().tm_yday - 1 + day) / (365 + isleap(now.year))),
    )


def shift(value, delta):
    year, m = divmod(value.year * 12 + value.month - 1 + delta, 12)
    if not 1 < year < 9999:
        return value
    return date(year, m + 1, min(value.day, monthrange(year, m + 1)[1]))
