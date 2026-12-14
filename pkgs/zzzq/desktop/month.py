"""Calendar navigation and local time. A null selection follows midnight."""
from time import monotonic
from periods import periods, shift
from datetime import date, datetime, timedelta

from finder import margin
from paint import black, box, clear, heavy, popup, text
from settings import lime, muted, white
from zero import progress, slant

months = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
days = "MONDAY TUESDAY WEDNESDAY THURSDAY FRIDAY SATURDAY SUNDAY".split()


def reset(view):
    view.chosen = view.hot_day = None
    view.day_boxes = []
    view.transitions["calendar"] = (0, 1, monotonic())
    view.transitions.pop("hover_day", None)


def select(view, value):
    today = date.today()
    old = view.chosen or today
    new = value or today
    if (new.year, new.month) != (old.year, old.month):
        view.transitions["calendar"] = (0, 1, monotonic())
    view.chosen = value if new != today else None
    view.hot_day = None
    view.transitions["day"] = (0, 1, monotonic())
    view.draw()


def key(view, code):
    current = view.chosen or date.today()
    step = {0xff51: -1, 0xff53: 1, 0xff52: -7, 0xff54: 7}
    if code in step:
        target = current + timedelta(days=step[code])
        if 1 < target.year < 9999:
            select(view, target)
    elif code in (0xff55, 0xff56):
        select(view, shift(current, -1 if code == 0xff55 else 1))
    elif code in (0xff50, ord("t")):
        select(view, None)


def hit(view, x, y):
    return next((day for a, b, w, h, day in view.day_boxes
                 if a <= x < a + w and b <= y < b + h), None)


def hover(view, x, y):
    value = hit(view, x, y)
    if value != view.hot_day:
        view.hot_day = value
        view.transitions["hover_day"] = (0, 1, monotonic())
        view.draw()


def click(view, x, y, button):
    if button in (4, 5):
        key(view, 0xff55 if button == 4 else 0xff56)
    elif button == 1:
        value = hit(view, x, y)
        if value:
            select(view, value)


def draw(view):
    d = view.canvas
    d.clear(clear)
    x = margin(d.width, d.height)
    w, h = d.width - 2 * x, d.height
    header = min(56, max(34, h // 9))
    mid = x + header / 2
    now = datetime.now()
    selected = view.chosen or now.date()
    view.day_boxes = []
    reveal = view.tween("calendar", 1, .15)
    pulse = view.tween("day", 1, .09)
    hover_amount = view.tween("hover_day", 1, .07)
    first = selected.replace(day=1)
    start = first - timedelta(days=first.weekday())

    popup(d, x, header)
    for offset, label, left in ((-1, "❮", x), (1, "❯", x + w - 42)):
        target = shift(selected, offset)
        view.day_boxes.append((left, x, 42, header, target))
        text(d, label, left + 21, mid, white if target == view.hot_day else lime, heavy, .5)
    text(d, f"{months[selected.month-1]}  {selected.year}", x + 44, mid, white)
    center = x + w / 2
    if w >= 460:
        text(d, f"W{selected.isocalendar().week:02}", center - 44, mid, muted, align=.5)
        center += 26
    view.day_boxes.append((center - 36, x, 72, header, now.date()))
    text(d, "TODAY", center, mid, white if view.hot_day == now.date() else lime, align=.5)
    text(d, now.strftime("%H:%M:%S"), x + w - 44, mid, lime, align=1)

    # Keep the same grid and hit targets across four-, five- and six-week months.
    col = w / 7
    top = x + header + 32
    footer = h - x - 12 - (30 if view.items else 0)
    show_progress = h >= 335
    bottom = footer - 42 if show_progress else footer + 6
    row = (bottom - top) / 6
    for j, name in enumerate(days):
        cx = x + (j + .5) * col
        text(d, name[:3], cx, top - 15, lime if j >= 5 else muted, align=.5)
        for i in range(6):
            day = start + timedelta(days=i * 7 + j)
            cy = top + (i + .5) * row
            view.day_boxes.append((cx - col / 2, cy - row / 2, col, row, day))
            cy += max(0, 1 - reveal * 1.4 + i * .07) * min(12, row * .3)
            active = day == selected
            hot = day == view.hot_day
            if active:
                cy += 4 * (1 - pulse)
            if hot:
                cy -= 2 * hover_amount
            cell = (cx - col / 2 + 3, cy - row / 2 + 2, col - 6, row - 4)
            if active or hot or day == now.date():
                box(d, *cell, lime if active else "39393e", 8)
                if not active and day == now.date():
                    box(d, *cell, lime, 8, stroke=2)
            color = white if day.month == selected.month or hot else "848489"
            text(d, day.day, cx, cy, black if active else color, align=.5, scale=min(1, row / 20))

    if show_progress:
        size = (w - 40) / 3
        for i, (label, ratio) in enumerate(periods(now)):
            left = x + i * (size + 20)
            text(d, label, left, footer - 19, muted)
            text(d, f"{ratio:.1%}" if size >= 132 else f"{ratio:.0%}", left + size, footer - 19, white, align=1)
            progress(d, left, footer - 3, size, ratio * 100 * reveal, height=8, tilt=slant)
    if view.items:
        text(d, view.items[0][0], x, h - x - 12, muted, limit=w)
    d.draw()
