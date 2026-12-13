"""Read-only calendar and local time."""
from calendar import isleap, monthrange
from datetime import datetime, timedelta

from paint import black, box, heavy, rounded, text
from settings import lime, muted, white
from zero import card, hatch, progress

months = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
days = "MONDAY TUESDAY WEDNESDAY THURSDAY FRIDAY SATURDAY SUNDAY".split()


def ticket(d, x, y, w, h, today):
    cx = x + w / 2
    box(d, x + 6, y + 5, w - 12, h, black, 20)
    box(d, x + 6, y, w - 12, h, lime, 20)
    c = d.ctx
    c.save()
    c.translate(cx, y + h / 2)
    rounded(c, w - 12, h, 20)
    c.clip()
    # Screen print dots and slanted bands stay inside the die-cut edge.
    for i in range(10):
        for j in range(int(h / 10) + 1):
            size = 4 - i * .35
            c.rectangle(14 - w / 2 + i * 10, j * 10 - h / 2, size, size)
    c.set_source_rgba(0, 0, 0, .26)
    c.fill()
    c.set_line_width(14)
    for i in range(6):
        c.move_to(w / 2 - 24 * i, -h / 2)
        c.rel_line_to(h * .55, h)
    c.set_source_rgba(0, 0, 0, .13)
    c.stroke()
    c.restore()
    if h >= 205:
        box(d, x + 24, y + 14, 90, 28, black, 5, -.18)
        text(d, "TODAY", x + 69, y + 28, lime, heavy, .5)
        text(d, f"DAY  {today.timetuple().tm_yday:03}", x + w - 25, y + 28, black, heavy, 1)
    scale = max(2, min(int(w / 28), int(h / 32), 13))
    cy = y + h * (.44 if h >= 205 else .36)
    label = f"{today.day:02}"
    text(d, label, cx + 4, cy + 4, "eff79b", heavy, .5, scale=scale)
    text(d, label, cx, cy, black, heavy, .5, scale=scale)
    seam = y + h * .73
    c.save()
    c.set_source_rgba(0, 0, 0, .5)
    c.set_line_width(2)
    c.set_dash([6, 5])
    c.move_to(x + 19, seam)
    c.rel_line_to(w - 38, 0)
    c.stroke()
    c.restore()
    for edge in (x + 6, x + w - 6):
        box(d, edge - 10, seam - 10, 20, 20, "101010", 10)
    text(d, days[today.weekday()], cx, y + h * .86, black, heavy, .5,
         scale=2 if h > 180 else 1.5 if h > 120 else 1)


def draw(view, x, y, w, h):
    d = view.canvas
    now = datetime.now()
    today = now.date()
    first = today.replace(day=1)
    start = first - timedelta(days=first.weekday())
    weeks = (first.weekday() + monthrange(today.year, today.month)[1] + 6) // 7
    narrow = w < 760
    left = round(w * .35) if not narrow else w
    hero = round(h * .29) if narrow else round(h * .52)
    ticket(d, x, y, left, hero, today)
    cx = x + left / 2
    if narrow:
        y += hero + 16
        h -= hero + 16
    else:
        top = y + hero + 16
        rest = h - hero - 16
        card(d, x, top, left, rest)
        text(d, now.strftime("%H:%M"), cx, top + rest * .23, white, heavy, .5, scale=max(1, min(int(left / 60), int(rest / 56), 6)))
        for i, (label, ratio) in enumerate([("DAY", (now.hour * 60 + now.minute) / 1440), ("YEAR", (today.timetuple().tm_yday - 1) / (365 + isleap(today.year)))]):
            cy = top + rest * (.48 + i * .23)
            text(d, label, x + 22, cy, muted, heavy)
            text(d, f"{ratio:.0%}", x + left - 22, cy, white, heavy, 1)
            progress(d, x + 22, cy + 13, left - 44, ratio * 100)
        x += left + 20
        w -= left + 20
    card(d, x, y, w, h)
    x += 20
    w -= 40
    text(d, f"{months[today.month-1]}  {today.year}", x, y + 38, white, heavy, scale=2)
    text(d, f"W{today.isocalendar().week:02}", x + w, y + 38, lime, heavy, 1, scale=1.5)
    if w > 480:
        pitch = min(20, (w - 296) / 12)
        for i in range(12):
            current = i == today.month - 1
            height = 24 if current else 12
            color = lime if current else "818185" if i < today.month else "424246"
            box(d, x + 212 + i * pitch, y + 38 - height / 2, pitch - 5, height, color, 2, -.24)
    box(d, x, y + 62, w, 2, "414144", 1)
    col = w / 7
    footer = 46 if view.items or narrow else 16
    row = (h - 110 - footer) / weeks
    for j, name in enumerate(days):
        cx = x + (j + .5) * col
        text(d, name[:2], cx, y + 86, lime if j >= 5 else muted, heavy, .5)
        for i in range(weeks):
            date = start + timedelta(days=i * 7 + j)
            cy = y + 110 + (i + .5) * row
            active = date == today
            color = white if date.month == today.month else "737378"
            if date.month == today.month:
                box(d, cx - col * .45, cy - row * .44, col * .9, row * .88, lime if active else "303033" if j < 5 else "3a393b", 10, -.12 if active else 0)
                if j >= 5 and not active:
                    hatch(d, cx - col * .4, cy - row * .38, col * .8, row * .76)
                if active and min(row, col) >= 48:
                    for k in range(3):
                        box(d, cx + col * .16 + k * 5, cy - row * .32, 3, 8, black, 1, -.28)
            text(d, date.day, cx, cy, black if active else color, heavy, .5, scale=2 if active and min(col, row) > 56 else 1.5 if min(col, row) > 44 else 1)
    if narrow:
        text(d, now.strftime("%H:%M"), x, y + h - 24, lime, heavy)
    if view.items:
        text(d, view.items[0][0], x + w, y + h - 24, white, heavy, 1, limit=w - 88)
