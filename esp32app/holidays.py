"""The user's own holidays, kept on the ESP32 and sent to the clock on the day."""


def month_days(year, month):
    if month == 2:
        return 29 if year % 4 == 0 else 28
    return 30 if month in (4, 6, 9, 11) else 31


def weekday(year, month, day):
    """1 = Monday ... 7 = Sunday (Sakamoto's method)."""
    t = (0, 3, 2, 5, 0, 3, 5, 1, 4, 6, 2, 4)
    if month < 3:
        year -= 1
    return (year + year // 4 - year // 100 + year // 400 + t[month - 1] + day) % 7 or 7


def year_day(year, month, day):
    return sum(month_days(year, m) for m in range(1, month)) + day


def clean(item):
    """Validate one entry from the web page; raises on rubbish."""
    kind = item['type']
    if kind not in ('date', 'nth', 'last', 'yday'):
        raise ValueError('type')
    text = str(item['text']).strip()[:40]
    if not text:
        raise ValueError('text')
    out = {'type': kind, 'text': text}
    limits = {'date': (('day', 31), ('month', 12)), 'nth': (('n', 5), ('wd', 7), ('month', 12)),
              'last': (('wd', 7), ('month', 12)), 'yday': (('yday', 366),)}
    for key, top in limits[kind]:
        value = int(item[key])
        if not 1 <= value <= top:
            raise ValueError(key)
        out[key] = value
    return out


def matches(h, year, month, day):
    kind = h['type']
    if kind == 'yday':
        return year_day(year, month, day) == h['yday']
    if h['month'] != month:
        return False
    if kind == 'date':
        return h['day'] == day
    if weekday(year, month, day) != h['wd']:
        return False
    if kind == 'nth':
        return (day - 1) // 7 + 1 == h['n']
    return day + 7 > month_days(year, month)


def today(items, year, month, day):
    """Text for the day ('' if none); several entries are joined."""
    return ' * '.join(h['text'] for h in items if matches(h, year, month, day))[:40]
