"""Shared Cairo geometry for the rails and tiled side panels."""

from functools import lru_cache
from math import pi
from time import strftime

import cairocffi as cairo
import icons
from geometry import spacing, reserved
from settings import monitor, ink, lime, muted, white

clear = "00000000"
black = "050505"
heavy = "DejaVu Sans Bold Oblique"
symbols = {
    "overview": "ALL",
    "btop": "CPU",
    "apps": "WIN",
    "keys": "KEY",
    "network": "NET",
    "bluetooth": "BT",
    "audio": "VOL",
    "capture": "REC",
    "session": "PWR",
    "clipboard": "CLIP",
    "windows": "APP",
    "find": "WIN",
    "brightness": "BRI",
}
font_size = 16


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


def rail_selection(d, x, y, w, h):
    box(d, x, y, w, h, lime, 10)
    box(d, x, y, w, h, black, 10, stroke=2)


def selection(d, x, y, w, h, disabled=False):
    box(d, x, y, w, h, muted if disabled else lime, 10)
    box(d, x, y, w, h, black, 10, stroke=2)


def shell(d, x, y, w, h):
    box(d, x, y + 4, w, h, "000000cc", 20)
    box(d, x, y, w, h, black, 20)
    box(d, x + 3, y + 3, w - 6, h - 6, "343434", 17)
    box(d, x + 5, y + 5, w - 10, h - 10, ink, 15)


@lru_cache(maxsize=2)
def texture(dots):
    size = 8 if dots else 12
    tile = cairo.ImageSurface(cairo.FORMAT_A8, size, size)
    ctx = cairo.Context(tile)
    if dots:
        ctx.arc(4, 4, 1.15, 0, 2 * pi)
        ctx.fill()
    else:
        for x in (0, size):
            ctx.move_to(x - 1, size + 2)
            ctx.line_to(x + size / 2 + 1, -2)
        ctx.set_line_width(3)
        ctx.stroke()
    pattern = cairo.SurfacePattern(tile)
    pattern.set_extend(cairo.EXTEND_REPEAT)
    return pattern


def popup(d, pad, header):
    w, h = d.width, d.height - 4
    shell(d, 0, 0, w, h)
    ctx = d.ctx
    # Fade the perforations into the reading area and hatch the title band.
    for dots, inset, height, radius in ((True, 5, h - 10, 15), (False, pad, header, 10)):
        width = w - 2 * inset
        if not dots:
            box(d, pad, pad, width, header, "292f32", radius)
        ctx.save()
        ctx.translate(inset + width / 2, inset + height / 2)
        rounded(ctx, width, height, radius)
        ctx.clip()
        fade = cairo.LinearGradient(-width / 2, 0, width / 2, 0)
        for offset, alpha in ((0, .20), (.32, .035), (.68, .035), (1, .20)):
            fade.add_color_stop_rgba(offset, .74, .83, .71, alpha if dots else alpha * .62)
        ctx.set_source(fade)
        ctx.mask(texture(dots))
        ctx.restore()
    # Mirrored registration marks stay inside the unused outer margin.
    for i in range(6):
        color = lime if i < 2 else "75836a" if i < 4 else "474f45"
        x = pad + 9 + i * 9
        y = (pad + 5) / 2
        for cx, cy in ((x, y), (w - x, h - y)):
            box(d, cx - 3, cy - 2, 6, 4, color, 0, tilt=-.5)


def text(
    d, label, x, cy, color=white, font=heavy, align=0, limit=None, *, scale=1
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
    cx = pad + size / 2
    x = cx - size / 2
    groups = view.qtile.groups[:10]
    middle = [("group", g) for g in groups if g.windows or g in groups[:5] or g.screen]
    top = max(104, min(148, h // 4))
    root = view.path[0][0] if view.path else view.mode

    data_step = max(26, min(56, h // 18))
    data_h = data_step * 4 + 16
    room = h - 2 * pad - top - data_h - 16 * 3 - 45
    step = min(60, round(h * 0.064) + 4, max(18, room // max(1, len(middle) + 1)))
    mid_h = step * len(middle) + 16
    bot_h = step + 16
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
    text(d, strftime("%m/%d"), cx, pad + top * 0.83, white, "DejaVu Sans Condensed Bold Oblique", 0.5)

    shell(d, x, mid_y, size, mid_h)
    index = next((i for i, (_, g) in enumerate(middle) if g is view.bar.screen.group), 0)
    mark = mid_y + 10 + view.tween("workspace", index, .095) * step
    chip = size - 16
    rail_selection(d, cx - chip / 2, mark, chip, step - 4)
    for i, action in enumerate(middle):
        y = mid_y + 10 + i * step
        cy = y + (step - 4) / 2
        group = action[1] if isinstance(action, tuple) else None
        current = group and group is view.bar.screen.group
        hot = view.hover == action
        active = abs(y - mark) < step / 2
        w = chip
        view.hits.append((x, y, size, step - 4, action))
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
            scale=min(1.5, (w - 5) / 22) if current and step >= 30 else 1,
        )
        if group.windows:
            box(d, cx - 3, y + step - 10, 6, 3, color, 1.5)

    shell(d, x, data_y, size, data_h)
    if root == "btop" or view.hover == "btop":
        box(d, x + 4, data_y + 4, size - 8, data_h - 8, lime, 16, stroke=2)
    if monitor:
        view.hits.append((x, data_y, size, data_h, "btop"))

    # Input language, volume, backlight, dual-ring CPU (outside) and RAM.
    status = view.status
    ime = status.get("ime", "EN")
    for i, (icon, key) in enumerate([(ime, "ime"), ("VOL", "volume"), ("BRI", "brightness"), ("CPU", "cpu")]):
        cy = data_y + 8 + (i + .5) * data_step
        radius = min(size * .36, data_step * .42)
        if i:
            rings = [(key, radius, lime)]
            if i == 3:
                rings.append(("memory", radius - 6, "c1c4c7"))
            for metric, r, color in rings:
                ctx = d.ctx
                # Pango leaves a current point. Cairo would join it to the arc.
                ctx.new_path()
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
            text(d, ime, cx, cy, lime if ime == "中" else white, heavy, .5, scale=1.35)
            continue
        symbol(d, icon, cx, cy, color, min(1.1, radius / (23 if i == 3 else 15)))
        if i == 1 and status.get("audio") == "Muted":
            box(d, cx - 2.5, cy - 9, 5, 18, black, 1, -.8)
            box(d, cx - 1.5, cy - 9, 3, 18, white, 1, -.8)

    shell(d, x, bot_y, size, bot_h)
    y = bot_y + 10
    hot = view.hover == "find"
    view.hits.append((x, bot_y, size, bot_h, "find"))
    if hot:
        rail_selection(d, cx - chip / 2, y, chip, step - 4)
    elif view.popup and view.mode != "date":
        box(d, cx - chip / 2, y, chip, step - 4, lime, 11, stroke=2)
    color = black if hot else lime if view.popup and view.mode != "date" else white
    symbol(d, symbols["find"], cx, bot_y + bot_h / 2, color)
    view.draw_at_default_position()


def rounded(ctx, w, h, r):
    r = min(r, w / 2, h / 2)
    a, b = w / 2 - r, h / 2 - r
    ctx.new_sub_path()
    for i, (cx, cy) in enumerate(((a, b), (-a, b), (-a, -b), (a, -b))):
        ctx.arc(cx, cy, r, i * pi / 2, (i + 1) * pi / 2)
    ctx.close_path()
