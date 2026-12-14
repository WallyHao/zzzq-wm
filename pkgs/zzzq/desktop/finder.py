"""Compact search and its subpages share one non-modal Wayland surface."""
import paint
from menus import search_pages, shortcuts, titles
from settings import ink, lime, muted, white

modes = {"find", "confirm", *search_pages}


def bounds(bar):
    screen = bar.screen
    pad, _ = paint.spacing(screen.width)
    # Half the usable dimensions of a maximized window, independent of results.
    width = (screen.width - bar.size - pad) // 2
    height = (screen.height - 2 * pad) // 2
    return (screen.x + (screen.width - width) // 2,
            screen.y + (screen.height - height) // 2, width, height)


def margin(w, h):
    return min(48, max(16, min(w // 19, h // 17)))


def field(rail, d, w, count, pad, height):
    cy = pad + height // 2
    counter = f"{rail.selected + 1 if count else 0} / {count}"
    clear = rail.mode == "find" and rail.query
    action = "clear" if clear else "back"
    glyph = "‹" if rail.path and not clear else "×"
    rail.hits.append((rail.base + w - pad - 38, pad, 38, height, (action, None)))
    paint.text(d, glyph, w - pad - 19, cy, muted, align=.5)
    paint.text(d, counter, w - pad - 42, cy, muted, align=1)
    left, right = pad + 16, w - pad - 138
    if not rail.query:
        label = {"find": "Search apps & windows", "confirm": "Confirm action"}.get(
            rail.mode, titles[rail.mode])
        paint.text(d, label, left + 6, cy, white, limit=max(1, right - left - 6))
    if rail.mode == "confirm":
        return
    layout = d.textlayout(rail.query, white, paint.heavy, paint.font_size, None, wrap=False)
    d.ctx.save()
    d.ctx.rectangle(left - 2, pad, max(1, right - left + 2), height)
    d.ctx.clip()
    x = min(left, right - layout.width - 8)
    layout.draw(x, round(cy - layout.height / 2))
    paint.box(d, x + layout.width + (4 if rail.query else 0), cy - 10, 2, 20, lime, 1)
    d.ctx.restore()
    layout.finalize()


def describe(mode, action):
    if isinstance(action, str):
        return paint.symbols[action], shortcuts.get(action, "")
    if isinstance(action, tuple):
        kind, item = action
        if kind == "key":
            return paint.symbols.get(item[1], "KEY"), item[0]
        if kind == "window" and item.group:
            return "APP", "WS  " + item.group.name.zfill(2)
        if kind in ("terminal", "app"):
            return "CLI" if kind == "terminal" else "APP", "App" if mode == "find" else ""
        if kind == "capture":
            return "REC", ""
        if kind == "confirm":
            return "PWR", "…"
    return paint.symbols.get(mode, "PWR"), ""


def draw(rail):
    rail.row_bounds = []
    rail.sliders = []
    rail.filter_rows()
    count = len(rail.rows)
    d = rail.canvas
    d.clear(paint.clear)
    w, h = d.width, d.height
    pad = margin(w, h)
    header = min(56, max(34, h // 9))
    top = pad + header + pad // 2
    room = h - top - pad
    page = max(1, min(7, room // 31))
    row_height = room // page
    rh = row_height - min(10, row_height // 7)
    span = w - 2 * pad
    rail.offset = max(0, rail.selected - page + 1, min(rail.offset, rail.selected, count - page))
    paint.popup(d, pad, header)
    field(rail, d, w, count, pad, header)
    if not count:
        message = "Loading…" if rail.loading or rail.indexing else "No matches" if rail.query else "No items"
        paint.text(d, message, w / 2, top + room / 2, muted, paint.heavy, .5)

    for slot, (label, action) in enumerate(rail.rows[rail.offset:rail.offset + page]):
        i = rail.offset + slot
        y = top + slot * row_height
        cy = y + rh / 2
        active = i == rail.selected
        color = ink if active else white if action else muted
        rail.row_bounds.append((i, pad, y, span, rh))
        rail.hits.append((rail.base + pad, y, span, rh, action))
        if active:
            paint.selection(d, pad, y, span, rh, action is None)
        icon, detail = describe(rail.mode, action)
        if action == "capture" and span < 430:
            label = "Capture"
        paint.symbol(d, icon, pad + 24, cy, color if active else muted, .8)
        end = w - pad - 14
        if detail:
            badge = min(w * .48, 24 + 10 * len(detail))
            paint.box(d, end - badge, cy - 12, badge, 24, ink if active else "28292d", 6)
            paint.text(d, detail, end - badge / 2, cy, lime if active else white,
                       paint.heavy, .5, badge - 8)
            end -= badge + 12
        paint.text(d, label, pad + 48, cy, color, limit=max(1, end - pad - 50))
    if count > page:
        height = row_height * page
        length = max(14, height * page / count)
        top += (height - length) * rail.offset / (count - page)
        paint.box(d, w - pad + 6, top, 3, length, lime, 1)
    d.draw()
