"""Cairo adaptations of zzzUI's zero tokens, settings menu, switch and progress."""
from math import radians, tan

from paint import black, box, font_size, heavy, symbol, text
from settings import ink, lime, muted, white

slant = -tan(radians(14))


def hatch(d, x, y, w, h):
    c = d.ctx
    c.save()
    c.rectangle(x, y, w, h)
    c.clip()
    c.set_source_rgba(1, 1, 1, .025)
    c.set_line_width(2)
    for i in range(0, int(w + h), 8):
        c.move_to(x + i, y)
        c.rel_line_to(-h, h)
    c.stroke()
    c.restore()


def progress(d, x, y, w, value, color=lime):
    cells = max(4, min(36, int(w // 15)))
    pitch = w / cells
    lit = round(cells * min(100, max(0, value or 0)) / 100)
    for i in range(cells):
        box(d, x + 2 + i * pitch, y, pitch - 4, 12, color if i < lit else "414143", 1, slant, 0 if i < lit else 1)


def switch(d, x, y, on):
    box(d, x, y - 12, 48, 24, black, 3, slant)
    box(d, x + 2, y - 10, 44, 20, lime if on else "404040", 2, slant)
    box(d, x + (25 if on else 5), y - 8, 18, 16, ink if on else white, 1, slant)


def header(d, x, y, w, title, tag):
    box(d, x + 6, y - 17, 12, 34, lime, 2, slant)
    box(d, x + 23, y - 17, 5, 34, lime, 1, slant)
    text(d, title.upper(), x + 42, y, white, heavy, limit=w - 200, scale=2 if w >= 600 else 1.5)
    if w >= 500:
        text(d, tag, x + w, y, muted, heavy, 1, limit=w * .42)


def card(d, x, y, w, h):
    box(d, x, y + 4, w, h, black, 16)
    box(d, x, y, w, h, "353537", 16)
    box(d, x + 2, y + 2, w - 4, h - 4, "18181b", 14)
    hatch(d, x + 6, y + 6, w - 12, h - 12)


def search(d, x, y, w, query, editing, count):
    """Keep the caret and the end of a long query in view."""
    edge = lime if editing else "58585b"
    box(d, x + 4, y + 4, w - 8, 56, black, 13, -.08)
    box(d, x + 4, y, w - 8, 56, edge, 13, -.08)
    box(d, x + 6, y + 2, w - 12, 52, "1c1c20", 11, -.08)
    box(d, x + 10, y + 6, 54, 44, edge, 8, slant)
    symbol(d, "WIN", x + 37, y + 28, ink if editing else white, 1.2)
    field = x + 82
    end = x + w - 24
    if w >= 420:
        label = "MATCH" if count == 1 else "MATCHES"
        box(d, end - 135, y + 11, 144, 34, "303034", 6, slant)
        text(d, f"{count:02}  {label}", end - 63, y + 28, lime if count else muted, heavy, .5)
        end -= 158
    if not query:
        text(d, "Type to filter…", field + 10, y + 28, muted, limit=end - field - 10)
    layout = d.textlayout(query, white, "sans bold", font_size, None, wrap=False)
    d.ctx.save()
    d.ctx.rectangle(field, y + 6, end - field, 44)
    d.ctx.clip()
    tx = min(field, end - layout.width - 8)
    layout.draw(round(tx), round(y + 28 - layout.height / 2))
    if editing:
        box(d, tx + layout.width + 3, y + 16, 3, 24, lime, 1)
    d.ctx.restore()
    layout.finalize()
