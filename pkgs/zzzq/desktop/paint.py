"""Shared Cairo geometry for the rails and tiled side panels."""

from math import pi
from time import strftime

import cairocffi as cairo
import icons
from settings import ink, lime, white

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
    "stats": "SYS",
    "capture": "REC",
    "session": "PWR",
    "clipboard": "CLIP",
    "windows": "APP",
    "find": "WIN",
    "tools": "SYS",
    "control": "SLIDERS",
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


def symbol(d, name, cx, cy, color=white):
    d.set_source_rgb(color)
    icons.icon(d.ctx, name, cx, cy)


def rail(view):
    d = view.drawer
    d.clear(clear)
    h = view.bar.height
    pad, size = spacing(view.bar.screen.width)
    cx = view.base / 2
    x = cx - size / 2
    groups = view.qtile.groups[:10]
    middle = [("group", g) for g in groups if g.windows or g in groups[:5] or g.screen]
    bottom = ["find", "control", "tools"]
    top = max(104, min(148, h // 4))
    root = view.path[0] if view.path else view.mode
    step = min(60, round(h * 0.064) + 4, (h - top - 2 * pad - 44) // (len(middle) + 3))
    mid_h, bot_h = step * len(middle) + 16, step * 3 + 16
    gap = (h - 2 * pad - top - mid_h - bot_h) / 2

    view.hits.append((x, pad, size, top, "date"))
    shell(d, x, pad, size, top)
    if view.mode == "date" or view.hover == "date":
        box(d, x + 4, pad + 4, size - 8, top - 8, lime, 16, stroke=2)
    text(d, strftime("%H"), cx, pad + top * 0.21, white, heavy, 0.5, scale=2)
    text(d, strftime("%M"), cx, pad + top * 0.49, lime, heavy, 0.5, scale=2)
    box(d, x + size * 0.24, pad + top * 0.69, size * 0.52, 2, "444444")
    text(d, strftime("%m/%d"), cx, pad + top * 0.83, white, heavy, 0.5)
    for start, items, height in [
        (pad + top + gap, middle, mid_h),
        (h - pad - bot_h, bottom, bot_h),
    ]:
        shell(d, x, start, size, height)
        for i, action in enumerate(items):
            y = start + 10 + i * step
            cy = y + (step - 4) / 2
            group = action[1] if isinstance(action, tuple) else None
            current = group and group is view.bar.screen.group
            hot = view.hover == action
            active = current or hot
            w = min(view.base - 10, (size - 14) * 1.36) if current else size - 13
            view.hits.append((cx - w / 2, y, w, step - 4, action))
            if active:
                box(
                    d,
                    cx - w / 2,
                    y,
                    w,
                    step - 4,
                    lime,
                    10,
                    -0.155 if current else -0.10,
                )
                box(
                    d,
                    cx - w / 2,
                    y,
                    w,
                    step - 4,
                    black,
                    10,
                    -0.155 if current else -0.10,
                    2,
                )
            elif root == action:
                box(d, cx - w / 2, y, w, step - 4, lime, 11, stroke=2)
            color = black if active else lime if action == root else white
            if group:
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
            elif action == "tools" and step >= 44:
                symbol(d, "SYS", cx, cy - 8, black if hot else lime)
                text(d, view.battery, cx, cy + 11, color, heavy, 0.5)
            else:
                symbol(d, symbols[action], cx, cy, color)
    view.draw_at_default_position()


def rounded(ctx, w, h, r):
    r = min(r, w / 2, h / 2)
    a, b = w / 2 - r, h / 2 - r
    ctx.new_sub_path()
    for i, (cx, cy) in enumerate(((a, b), (-a, b), (-a, -b), (a, -b))):
        ctx.arc(cx, cy, r, i * pi / 2, (i + 1) * pi / 2)
    ctx.close_path()
