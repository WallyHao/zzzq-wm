"""Titleless window frames for Qtile's Wayland scene graph."""

import cairocffi as cairo
from libqtile.utils import rgb
from paint import black, rounded, spacing
from settings import lime

try:
    from libqtile.backend.wayland._ffi import ffi, lib

    buffer_type = lib.QW_BORDER_BUFFER
except (ImportError, AttributeError):
    buffer_type = None

edge = 10


def render(w, h, accent):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    ctx = cairo.Context(surface)
    ctx.translate(w / 2, h / 2)
    rounded(ctx, w - edge, h - edge, 12)
    ctx.set_source_rgb(*rgb(black)[:3])
    ctx.set_line_width(edge)
    ctx.stroke_preserve()
    # Clip the high-contrast stroke to four camera-style brackets.
    ctx.set_source_rgb(*rgb("343437")[:3])
    ctx.set_line_width(2)
    ctx.stroke_preserve()
    arm = min(54, w // 3, h // 3)
    path = ctx.copy_path()
    ctx.new_path()
    for sx in (-1, 1):
        for sy in (-1, 1):
            ctx.rectangle(sx * w / 2, sy * h / 2, -sx * arm, -sy * arm)
    ctx.clip()
    ctx.append_path(path)
    ctx.set_source_rgb(*rgb(accent)[:3])
    ctx.set_line_width(5 if accent == lime else 3)
    ctx.stroke()
    surface.flush()
    return surface


def bounds(client, x, y, w, h):
    gap = min(5, w // 5, h // 5)
    screen = client.group.screen
    pad = min(spacing(screen.width)[0], h // 5)
    top = pad if y == screen.dy else gap
    bottom = pad if y + h == screen.dy + screen.dheight else gap
    x, y, w, h = x + gap, y + top, w - 2 * gap, h - top - bottom
    return x, y, w, h


def place(client, x, y, w, h):
    screen = client.group.screen
    accent = lime if client.has_focus else "494949"
    if buffer_type is None or min(w, h) < 96 or not hasattr(client, "_ptr"):
        bw = min(3, max(0, (min(w, h) - 1) // 2))
        client.place(x, y, max(1, w - 2 * bw), max(1, h - 2 * bw), bw, accent)
    else:
        # Window.place only exposes solid layers. Use its native buffer variant
        # and retain the pixel owner until the compositor replaces all four strips.
        key = w, h, accent
        old, surface = getattr(client, "_zzzq_frame", (None, None))
        if old != key:
            surface = render(*key)
        border = ffi.new("struct qw_border *")
        border.type, border.width = buffer_type, edge
        border.buffer.surface = ffi.cast("cairo_surface_t *", surface._pointer)
        client.float_x, client.float_y = x - screen.x, y - screen.y
        client.borderwidth, client.bordercolor = edge, accent
        client._ptr.place(client._ptr, x, y, w - 2 * edge, h - 2 * edge, border, 1, 0)
        client._zzzq_frame = key, surface
    client.unhide()
