"""Read-only snapshot of the rail, with CPU and RAM history."""
from math import pi

import cairocffi as cairo
from paint import box, heavy, symbol, text
from settings import lime, muted, white
from zero import card, progress


def trend(d, samples, x, y, w, h):
    c = d.ctx
    c.save()
    c.translate(x, y)
    c.set_line_width(1)
    d.set_source_rgb("414145")
    for i in range(5):
        c.move_to(0, i * h / 4)
        c.rel_line_to(w, 0)
    for i in range(11):
        c.move_to(i * w / 10, 0)
        c.rel_line_to(0, h)
    c.stroke()
    if samples:
        ceiling = max(25, 25 * ((max(samples) + 24) // 25))
        points = [(w - i * w / max(1, len(samples) - 1), h * (1 - value / ceiling))
                  for i, value in enumerate(reversed(samples))]
        for px, py in points:
            c.line_to(px, py)
        c.set_line_width(3)
        c.set_line_join(cairo.LINE_JOIN_ROUND)
        d.set_source_rgb(lime)
        c.stroke_preserve()
        c.line_to(0, h)
        c.line_to(w, h)
        shade = cairo.LinearGradient(0, 0, 0, h)
        shade.add_color_stop_rgba(0, .8, .89, .11, .42)
        shade.add_color_stop_rgba(1, .8, .89, .11, .04)
        c.set_source(shade)
        c.fill()
        d.set_source_rgb(lime)
        c.arc(*points[0], 5, 0, 2 * pi)
        c.fill()
    c.restore()


def gauge(d, cx, cy, r, level):
    c = d.ctx
    c.save()
    c.translate(cx, cy)
    start, sweep = .75 * pi, 1.5 * pi
    for i in range(41):
        c.save()
        c.rotate(start + sweep * i / 40)
        d.set_source_rgb(white if i % 10 == 0 else "616164")
        c.rectangle(r + 5, -1, 10 if i % 10 == 0 else 5, 2)
        c.fill()
        c.restore()
    c.set_line_width(r * .19)
    for value, color in ((100, "404043"), (level or 0, lime)):
        d.set_source_rgb(color)
        c.arc(0, 0, r * .87, start, start + sweep * value / 100)
        c.stroke()
    c.restore()
    symbol(d, "RAM", cx, cy, white, min(2, r / 28))


def draw(view, x, y, w, h):
    d, s = view.canvas, view.status
    gap = 16
    width = (w - gap) / 2
    tall = h * .53
    for i, (key, title) in enumerate([("cpu", "Processor"), ("memory", "Memory")]):
        a = x + i * (width + gap)
        card(d, a, y, width, tall)
        symbol(d, "CPU" if not i else "RAM", a + 32, y + 34, lime, 1.2)
        text(d, title.upper(), a + 57, y + 34, white, heavy, scale=1.5 if width > 320 else 1)
        level = s.get(key)
        text(d, f"{level}%" if level is not None else "—", a + 22, y + tall * .37, white, heavy, scale=max(2, min(6, int(tall / 60), int(width / 58))))
        if not i:
            samples = [pair[0] for pair in view.history]
            trend(d, samples, a + 24, y + tall * .56, width - 48, tall * .22)
            if samples and width > 380:
                text(d, f"PEAK  {max(samples)}%", a + width - 22, y + tall * .37, lime, heavy, 1)
                text(d, f"Last {3 * (len(samples) - 1)} s" if len(samples) > 1 else "Live",
                     a + width - 22, y + tall * .37 + 24, muted, heavy, 1)
            info = f"{s.get('cores','—')} cores"
            if 'freq' in s:
                info += f"    {s['freq']:.2f} GHz"
            if width > 510:
                info += "    Load  " + s.get('load', '')
        else:
            r = min(width * .18, tall * .31)
            gauge(d, a + width * .73, y + tall * .5, r, level)
            text(d, "AVAILABLE", a + 22, y + tall * .60, muted, heavy)
            free = f"{s['memory_available']:.1f} GiB" if "memory_available" in s else "—"
            text(d, free, a + 22, y + tall * .72, lime, heavy, scale=1.5 if width > 340 else 1)
            info = f"{s.get('memory_used',0):.1f} / {s.get('memory_total',0):.1f} GiB"
            if width > 460:
                info += f"    Swap  {s.get('swap_used',0):.1f} GiB"
        text(d, info, a + 22, y + tall * .89, muted, limit=width - 44)
    y += tall + gap
    h -= tall + gap
    card(d, x, y, w, h)
    values = [
        ("IME", "Input", s.get("ime_name") or s.get("ime", "—"), s.get("ime_group") or ("Active" if s.get("ime_active") else "Direct")),
        ("VOL", "Volume", "Muted" if s.get("audio") == "Muted" else None, s.get("volume")),
        ("BRI", "Brightness", s.get("brightness_device"), s.get("brightness")),
        ("CELL", "Battery", None, view.battery)]
    for i, (icon, title, detail, value) in enumerate(values):
        cy = y + (i + .5) * h / 4
        if i:
            box(d, x + 20, y + i * h / 4, w - 40, 1, "39393b")
        symbol(d, icon, x + 35, cy, lime)
        text(d, title, x + 62, cy, white, heavy)
        if detail:
            text(d, detail, x + 186, cy, muted, limit=max(10, w * .45 - 195))
        if isinstance(value, str) and value.endswith("%"):
            value = int(value[:-1])
        if isinstance(value, (float, int)):
            progress(d, x + w * .46, cy - 6, w * .54 - 110, value)
            value = f"{value}%"
        text(d, value or "—", x + w - 26, cy, white, heavy, 1, limit=w * .4)
