"""Calendar panel with a live day card and a browsable month grid."""

from calendar import isleap, monthrange
from datetime import datetime, timedelta

from paint import black, box, heavy, text
from settings import lime, muted, white

months = [
    "JAN",
    "FEB",
    "MAR",
    "APR",
    "MAY",
    "JUN",
    "JUL",
    "AUG",
    "SEP",
    "OCT",
    "NOV",
    "DEC",
]
days = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"]


def draw(view, x, y, w, bottom):
    d = view.canvas
    now = datetime.now()
    today = now.date()
    year, m = divmod(today.year * 12 + today.month - 1 + view.month_offset, 12)
    first = today.replace(year=year, month=m + 1, day=1)
    start = first - timedelta(days=first.weekday())
    narrow = w < 280
    weather = view.items[0][0] if view.items else ""
    space = bottom - y
    if weather and space > 420:
        text(d, weather, x, bottom - 14, white, limit=w)
        space -= 38
    footer = min(168, space * 0.2) if space >= 490 else 0
    hero = min(205, round(space * 0.235)) if space >= 380 else 0
    if hero:
        box(d, x + 4, y, w - 8, hero - 12, lime, 16, -0.045)
        scale = min(7, (hero - 18) // 16, (w - 12) // 50)
        cy = y + (hero - 12) / 2
        text(d, f"{today.day:02}", x + w * 0.25, cy, black, heavy, 0.5, scale=scale)
        tx = x + w * 0.5
        day = days[today.weekday()]
        text(d, day[:3] if narrow else day, tx, cy - 15, black, heavy)
        text(
            d,
            months[today.month - 1] + " " + str(today.year)
            if w >= 190
            else str(today.year),
            tx,
            cy + 12,
            black,
            heavy,
        )
        if hero >= 136 and w >= 190:
            for i in range(6):
                box(d, tx + i * 12, y + hero - 35, 8, 12, black, 1, -0.38)
        y += hero
    height = space - hero - footer
    box(d, x, y, w, height - 6, "202020", 15)

    def button(label, cx, width, delta):
        box(d, cx - width / 2, y + 10, width, 34, "393939", 8)
        text(d, label, cx, y + 27, white, heavy, 0.5)
        view.hits.append(
            (view.base + cx - width / 2, y + 10, width, 34, ("month", delta))
        )

    button("❮", x + 24, 32, -1)
    button("❯", x + w - 24, 32, 1)
    text(
        d,
        f"{months[m]} {year}",
        x + w / 2,
        y + 27,
        white,
        heavy,
        0.5,
        scale=1 if narrow else 1.5,
    )
    col = (w - 12) / 7
    weeks = (first.weekday() + monthrange(year, m + 1)[1] + 6) // 7
    row = (height - 140) / weeks
    for j, day in enumerate(days):
        cx = x + 6 + (j + 0.5) * col
        text(
            d,
            day[: 1 if narrow else 2],
            cx,
            y + 66,
            lime if j >= 5 else muted,
            heavy,
            0.5,
        )
        for i in range(weeks):
            date = start + timedelta(days=i * 7 + j)
            cy = y + 82 + (i + 0.5) * row
            color = white if date.month == m + 1 else "767676"
            if date == today:
                box(
                    d,
                    cx - col * 0.46,
                    cy - row * 0.45,
                    col * 0.92,
                    row * 0.9,
                    lime,
                    9,
                    -0.1,
                )
                color = black
            elif date.month == m + 1:
                box(
                    d,
                    cx - col * 0.46,
                    cy - row * 0.45,
                    col * 0.92,
                    row * 0.9,
                    "303030" if j < 5 else "393939",
                    8,
                )
            text(
                d, date.day, cx, cy, color, heavy if date == today else "sans bold", 0.5
            )
    y += height - 60
    text(
        d,
        f"W{first.isocalendar().week:02} – W{(start + timedelta(weeks=weeks - 1)).isocalendar().week:02}"
        if not narrow
        else f"W{first.isocalendar().week:02}",
        x + 15,
        y + 25,
        muted,
        heavy,
    )
    button("TODAY", x + w - 56, 92, 0)
    if footer:
        y += 60
        day_num = today.timetuple().tm_yday
        total = 365 + isleap(today.year)
        for title, value, ratio in [
            ("DAY", now.strftime("%H:%M"), (now.hour * 60 + now.minute) / 1440),
            ("YEAR", f"{day_num} / {total}", (day_num - 1) / total),
        ]:
            cy = y + footer * 0.22
            text(d, title, x + 6, cy, white, heavy)
            text(d, value, x + w - 6, cy, white, heavy, 1)
            for i in range(24):
                box(
                    d,
                    x + 6 + i * (w - 12) / 24,
                    cy + 14,
                    (w - 12) / 24 - 2,
                    9,
                    lime if i < round(ratio * 24) else "393939",
                    1,
                    -0.2,
                )
            y += footer / 2
