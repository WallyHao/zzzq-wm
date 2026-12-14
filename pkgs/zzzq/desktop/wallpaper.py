"""Fixed lattice on the native wallpaper plane. No input surface or wave clock."""
import os
from functools import lru_cache
from math import pi
from time import monotonic

import cairocffi as cairo
from libqtile.backend.wayland._ffi import ffi, lib
from libqtile.images import Img
from motion import progress
from paint import rounded
from settings import settings


@lru_cache(maxsize=1)
def portrait():
    return Img.from_path(os.environ["ZZZQ_WALLPAPER"]).default_surface


@lru_cache(maxsize=1)
def lattice():
    # zzzUI LoadingScreen adapted to a denser grid, fading toward the left.
    tile = cairo.ImageSurface(cairo.FORMAT_ARGB32, 10, 10)
    ctx = cairo.Context(tile)
    ctx.set_source_rgb(1, 1, 1)
    ctx.arc(5, 5, 1.35, 0, 2 * pi)
    ctx.fill()
    pattern = cairo.SurfacePattern(tile)
    pattern.set_extend(cairo.EXTEND_REPEAT)
    return pattern


def depart(group, client):
    # On unmap Wayland no longer owns the buffer. Animate only its outline
    # on the wallpaper plane so it can never intercept a click.
    screen = group.screen
    rect = getattr(client, "_rect", None)
    if not screen or not rect or getattr(client, "_closing", False):
        return
    rail = screen.left.widgets[0]
    if rail.mode or settings.get("wallpaper"):
        return
    x, y, w, h = rect
    rail.departure = (group, monotonic(), (x - screen.x, y - screen.y, w, h))


def advance(rail):
    rail.wall_pending = False
    refresh(rail)


def refresh(rail):
    screen = rail.bar.screen
    if rail.finalized or not screen.group or not screen.width or not screen.height:
        return
    core = rail.qtile.core
    w, h = screen.width, screen.height
    if rail.mode == "grid":
        # Keep the transparent overview above the hatch even on empty groups.
        # Cancel any in-flight wallpaper blend before drawing the first frame.
        rail.wall_fade = rail.departure = None
        phase = (w, h, True, None, None, 1.0)
        if rail.phase != phase:
            render(core, screen, w, h, None, None, 1.0)
            rail.phase = phase
        return
    if settings.get("wallpaper"):
        if rail.phase:
            screen.paint(settings["wallpaper"], screen.wallpaper_mode)
            rail.phase = None
        return
    if not os.getenv("ZZZQ_WALLPAPER"):
        return
    occupied = bool(screen.group.windows)
    pointer = None
    if not occupied and not rail.mode and settings.get("lattice", True):
        x, y = core.get_mouse_position()
        x, y = x - screen.x, y - screen.y
        if 0 <= x < w and 0 <= y < h:
            pointer = (x, y)
    trace = None
    if rail.departure:
        group, start, rect = rail.departure
        t = progress(start, .085)
        if t == 1 or rail.mode or group is not screen.group:
            rail.departure = None
        else:
            trace = rect, t

    # Keep only the blend weight so rapid workspace changes reverse in place.
    mix = float(occupied)
    if not rail.phase:
        rail.wall_fade = None
    elif rail.phase[2] != occupied:
        rail.wall_fade = monotonic(), rail.phase[5]
    if rail.wall_fade:
        start, previous = rail.wall_fade
        t = progress(start, .115)
        mix = previous * (1 - t) + mix * t
        if t == 1:
            rail.wall_fade = None
    if (rail.wall_fade or trace) and not rail.wall_pending:
        rail.wall_pending = True
        rail.timeout_add(1 / 60, advance, (rail,))
    phase = (w, h, occupied, pointer, trace, mix)
    if phase != rail.phase:
        render(core, screen, w, h, pointer, trace, mix)
        rail.phase = phase


def update(rail):
    if rail.finalized or rail.bar.screen not in rail.qtile.screens:
        return
    refresh(rail)
    rail.timeout_add(.25 if rail.mode or rail.bar.screen.group.windows else .04, update, (rail,))


def working(ctx, w, h):
    shade = cairo.LinearGradient(0, 0, w, 0)
    shade.add_color_stop_rgb(0, .235, .235, .245)
    shade.add_color_stop_rgb(.27, .11, .11, .12)
    shade.add_color_stop_rgb(1, .075, .075, .085)
    ctx.set_source(shade)
    ctx.paint()
    ctx.set_source_rgba(0, 0, 0, .32)
    ctx.set_line_width(5)
    for x in range(0, w + h, 16):
        ctx.move_to(x, 0)
        ctx.rel_line_to(-h, h)
    ctx.stroke()


def empty(ctx, w, h):
    ctx.save()
    src = portrait()
    ratio = h / src.get_height()
    ctx.scale(ratio, ratio)
    ctx.set_source_surface(src)
    ctx.get_source().set_extend(cairo.EXTEND_PAD)
    ctx.paint()
    ctx.restore()

    dots = lattice()
    fade = cairo.LinearGradient(0, 0, w, 0)
    fade.add_color_stop_rgba(.28, .74, .74, .78, .04)
    fade.add_color_stop_rgba(.78, .74, .74, .78, .23)
    ctx.set_source(fade)
    ctx.mask(dots)

def highlight(ctx, h, pointer):
    if pointer:
        dots = lattice()
        x, y = pointer
        glow = cairo.RadialGradient(x, y, 0, x, y, min(340, h * .35))
        glow.add_color_stop_rgba(0, .77, .85, .62, 1)
        glow.add_color_stop_rgba(.33, .70, .79, .52, .83)
        glow.add_color_stop_rgba(.74, .62, .71, .49, .22)
        glow.add_color_stop_rgba(1, .62, .71, .49, 0)
        ctx.save()
        ctx.rectangle(x - 340, y - 340, 680, 680)
        ctx.clip()
        ctx.set_source(glow)
        ctx.mask(dots)
        ctx.restore()


@lru_cache(maxsize=2)
def backdrop(w, h, scale, occupied):
    # Keep the static lattice, portrait and hatch out of the animation loop.
    image = cairo.ImageSurface(cairo.FORMAT_RGB24, max(1, round(w * scale)), max(1, round(h * scale)))
    ctx = cairo.Context(image)
    ctx.scale(scale, scale)
    (working if occupied else empty)(ctx, w, h)
    return image


def render(core, screen, w, h, pointer, trace, mix):
    # Bound the intermediate buffer on very large outputs.
    scale = min(1, 1920 / w, 1200 / h)
    image = backdrop(w, h, scale, mix == 1)
    if pointer or trace or 0 < mix < 1:
        frame = cairo.ImageSurface(cairo.FORMAT_RGB24, image.get_width(), image.get_height())
        ctx = cairo.Context(frame)
        ctx.set_source_surface(image)
        ctx.paint()
        if 0 < mix < 1:
            ctx.set_source_surface(backdrop(w, h, scale, True))
            ctx.paint_with_alpha(mix)
        image = frame
        ctx.scale(scale, scale)
        highlight(ctx, h, pointer)
    if trace:
        (x, y, width, height), t = trace
        ctx.translate(x + width / 2, y + height / 2)
        ctx.scale(1 - .16 * t, 1 - .16 * t)
        rounded(ctx, width, height, 16)
        ctx.set_source_rgba(.07, .07, .08, .8 * (1 - t))
        ctx.fill_preserve()
        ctx.set_source_rgba(.72, .72, .74, .7 * (1 - t))
        ctx.set_line_width(3)
        ctx.stroke()
    image.flush()
    lib.qw_server_paint_wallpaper(
        core.qw, screen.x, screen.y,
        ffi.cast("cairo_surface_t *", image._pointer), lib.WALLPAPER_MODE_STRETCH
    )
