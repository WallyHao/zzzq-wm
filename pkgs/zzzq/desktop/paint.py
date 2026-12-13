"""Shared Cairo geometry for the rails and tiled side panels."""

from math import pi
from time import strftime

import cairocffi as cairo
import icons
from settings import ink, lime, muted, white

clear = "00000000"
black = "050505"
heavy = "DejaVu Sans Bold Oblique"
symbols = {
    "overview": "ALL",
    "apps": "WIN",
    "keys": "KEY",
    "network": "NET",
    "bluetooth": "BT",
    "audio": "VOL",
    "proxy": "VPN",
    "power": "BAT",
    "capture": "REC",
    "session": "PWR",
    "clipboard": "CLIP",
    "windows": "APP",
    "find": "WIN",
    "control": "SLIDERS",
    "devices": "DATA",
    "ime": "IME",
    "volume": "VOL",
    "brightness": "BRI",
    "cpu": "CPU",
    "memory": "RAM",
}
font_size = 16


def spacing(screen_width):
    pad = max(10, min(28, round(screen_width * 0.013)))
    rail = max(58, min(82, round(screen_width * 0.05)))
    return pad, rail


def reserved(screen_width):
    pad, rail = spacing(screen_width)
    return 2 * pad + rail


def box(d, x, y, w, h, color, r=10, tilt=0, stroke=0):
    ctx = d.ctx
    ctx.save()
    ctx.translate(x + w / 2, y + h / 2)
    ctx.transform(cairo.Matrix(xy=tilt))
    rounded(ctx, w, h, r)
    d.set_source_rgb(color)
    if stroke:
        ctx.set_line_width(stroke)
        ctx.stroke()
    else:
        ctx.fill()
    ctx.restore()


def shell(d, x, y, w, h):
    box(d, x, y + 4, w, h, "000000cc", 20)
    box(d, x, y, w, h, black, 20)
    box(d, x + 3, y + 3, w - 6, h - 6, "343434", 17)
    box(d, x + 5, y + 5, w - 10, h - 10, ink, 15)


def text(
    d, label, x, cy, color=white, font="sans bold", align=0, limit=None, *, scale=1
):
    layout = d.textlayout(
        str(label).replace("\n", " ")[:150],
        color,
        font,
        font_size * scale,
        None,
        wrap=False,
    )
    if limit and layout.width > limit:
        layout.width = max(1, int(limit))
    layout.draw(round(x - layout.width * align), round(cy - layout.height / 2))
    layout.finalize()


def symbol(d, name, cx, cy, color=white, scale=1):
    d.set_source_rgb(color)
    icons.icon(d.ctx, name, cx, cy, scale)


def rail(view):
    d = view.drawer
    d.clear(clear)
    h = view.bar.height
    pad, size = spacing(view.bar.screen.width)
    cx = view.base / 2
    x = cx - size / 2
    groups = view.qtile.groups[:10]
    middle = [("group", g) for g in groups if g.windows or g in groups[:5] or g.screen]
    bottom = ["find", "control"]
    top = max(104, min(148, h // 4))
    root = view.path[0][0] if view.path else view.mode

    data_step = max(26, min(56, h // 18))
    data_h = data_step * 4 + 16
    room = h - 2 * pad - top - data_h - 16 * 3 - 45
    step = min(60, round(h * 0.064) + 4, max(18, room // max(1, len(middle) + 2)))
    mid_h = step * len(middle) + 16
    bot_h = step * len(bottom) + 16
    gap = (h - 2 * pad - top - mid_h - data_h - bot_h) / 3
    mid_y = pad + top + gap
    data_y = mid_y + mid_h + gap
    bot_y = h - pad - bot_h

    view.hits.append((x, pad, size, top, "date"))
    shell(d, x, pad, size, top)
    if view.mode == "date" or view.hover == "date":
        box(d, x + 4, pad + 4, size - 8, top - 8, lime, 16, stroke=2)
    text(d, strftime("%H"), cx, pad + top * 0.21, white, heavy, 0.5, scale=2)
    text(d, strftime("%M"), cx, pad + top * 0.49, lime, heavy, 0.5, scale=2)
    box(d, x + size * 0.24, pad + top * 0.69, size * 0.52, 2, "444444")
    text(d, strftime("%m/%d"), cx, pad + top * 0.83, white, heavy, 0.5)

    shell(d, x, mid_y, size, mid_h)
    index = next((i for i, (_, g) in enumerate(middle) if g is view.bar.screen.group), 0)
    mark = mid_y + 10 + view.tween("workspace", index, .15) * step
    chip = min(view.base - 10, (size - 14) * 1.36)
    box(d, cx - chip / 2, mark, chip, step - 4, lime, 10, -.155)
    box(d, cx - chip / 2, mark, chip, step - 4, black, 10, -.155, 2)
    for i, action in enumerate(middle):
        y = mid_y + 10 + i * step
        cy = y + (step - 4) / 2
        group = action[1] if isinstance(action, tuple) else None
        current = group and group is view.bar.screen.group
        hot = view.hover == action
        active = abs(y - mark) < step / 2
        w = chip if current else size - 13
        view.hits.append((cx - w / 2, y, w, step - 4, action))
        if hot and not active:
            box(d, cx - w / 2, y, w, step - 4, lime, 11, stroke=2)
        color = black if active else lime if hot else white
        text(
            d,
            group.name.zfill(2),
            cx,
            cy,
            color if active or group.windows else "858585",
            heavy,
            0.5,
            scale=2
            if current and step >= 40 and w >= 65
            else 1.5
            if current and step >= 30
            else 1,
        )
        if group.windows:
            box(d, cx + w / 2 - 9, cy - 2.5, 5, 5, color, 2.5)

    shell(d, x, data_y, size, data_h)
    if root == "data" or view.hover == "data":
        box(d, x + 4, data_y + 4, size - 8, data_h - 8, lime, 16, stroke=2)
    view.hits.append((x, data_y, size, data_h, "data"))

    # Keyboard / globe, volume, backlight, dual-ring CPU (outside) and RAM.
    status = view.status
    ime = "IME" if status.get("ime_active") else "KEY"
    for i, (icon, key) in enumerate([(ime, "ime"), ("VOL", "volume"), ("BRI", "brightness"), ("CPU", "cpu")]):
        cy = data_y + 8 + (i + .5) * data_step
        radius = min(size * .36, data_step * .42)
        if i:
            rings = [(key, radius, lime)]
            if i == 3:
                rings.append(("memory", radius - 6, "c1c4c7"))
            for metric, r, color in rings:
                ctx = d.ctx
                ctx.set_line_width(min(5, radius * .27))
                d.set_source_rgb("38383a")
                ctx.arc(cx, cy, r, 0, 2 * pi)
                ctx.stroke()
                value = status.get(metric)
                if value:
                    d.set_source_rgb(color)
                    ctx.arc(cx, cy, r, -pi / 2, pi * (value / 50 - .5))
                    ctx.stroke()
        color = white if status.get(key) is not None else muted
        if i == 0:
            color = lime if status.get("ime_active") else white if status.get("ime_available") else muted
        symbol(d, icon, cx, cy, color, min(1.1, radius / (23 if i == 3 else 15)))
        if i == 1 and status.get("audio") == "Muted":
            box(d, cx - 2.5, cy - 9, 5, 18, black, 1, -.8)
            box(d, cx - 1.5, cy - 9, 3, 18, white, 1, -.8)

    shell(d, x, bot_y, size, bot_h)
    for i, action in enumerate(bottom):
        y = bot_y + 10 + i * step
        cy = y + (step - 4) / 2
        hot = view.hover == action
        w = size - 13
        view.hits.append((cx - w / 2, y, w, step - 4, action))
        if hot:
            box(d, cx - w / 2, y, w, step - 4, lime, 10, -0.10)
            box(d, cx - w / 2, y, w, step - 4, black, 10, -0.10, 2)
        elif root == action:
            box(d, cx - w / 2, y, w, step - 4, lime, 11, stroke=2)
        color = black if hot else lime if action == root else white
        symbol(d, symbols[action], cx, cy, color)
    view.draw_at_default_position()


def rounded(ctx, w, h, r):
    r = min(r, w / 2, h / 2)
    a, b = w / 2 - r, h / 2 - r
    ctx.new_sub_path()
    for i, (cx, cy) in enumerate(((a, b), (-a, b), (-a, -b), (a, -b))):
        ctx.arc(cx, cy, r, i * pi / 2, (i + 1) * pi / 2)
    ctx.close_path()
