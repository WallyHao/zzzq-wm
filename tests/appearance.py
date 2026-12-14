"""Compare pixels from an isolated headless session with and without the rails."""

import subprocess
import time

from headless import resize


def frame(env, width, height):
    time.sleep(0.15)
    raw = subprocess.check_output(
        ["grim", "-t", "ppm", "-"],
        env={**env, "WAYLAND_DISPLAY": "wayland-0"},
        timeout=5,
    )
    pixels = raw.split(b"\n", 3)[-1]
    assert len(pixels) == width * height * 3
    return pixels


def verify_frames(call, env, width, height):
    for count in (2, 1):
        time.sleep(.5)
        rects = call(
            "[(w.x,w.y,w.width,w.height,w.borderwidth,w.has_focus) for w in self.current_group.windows if w.is_visible()]"
        )
        assert len(rects) == count and sum(r[-1] for r in rects) == 1, rects
        pixels = frame(env, width, height)
        pad = call("self.current_screen.left.widgets[0].hits[0][1]")
        assert min(r[1] for r in rects) == pad
        assert max(y + h + 2 * b for _, y, _, h, b, _ in rects) == height - pad
        for x, y, w, h, b, focused in rects:
            assert b == 10

            def sample(dx, dy, x=x, y=y, pixels=pixels):
                i = ((y + dy) * width + x + dx) * 3
                return tuple(pixels[i : i + 3])

            accent = (184, 204, 134) if focused else (73, 73, 73)
            for dy in (5, h + 2 * b - 5):
                assert sample(w // 2, dy) == (52, 52, 55), rects
                for dx in (36, w + 2 * b - 36):
                    assert sample(dx, dy) == accent, (dx, dy, sample(dx, dy))
        call("self.next_layout()")


def verify_rails(call, env, width, height):
    time.sleep(.45)
    normal = frame(env, width, height)
    bar = "self.current_screen.left"
    call(bar + ".window.hide()")
    try:
        wallpaper = frame(env, width, height)
    finally:
        call(bar + ".window.unhide()")
    x, base = call(f"({bar}.x,{bar}.size)")
    bounds = call(
        f"[tuple(round(v) for v in hit[:4]) for hit in {bar}.widgets[0].hits]"
    )
    for upper, lower in [(bounds[0], bounds[1]), (bounds[-3], bounds[-2])]:
        y = (upper[1] + upper[3] + lower[1]) // 2
        start = (y * width + x) * 3
        assert (
            normal[start : start + base * 3] == wallpaper[start : start + base * 3]
        ), y
    # The volume arc must never connect to the language text above it.
    left, top, size, height_px = bounds[-2]
    cy = top + 8 + (height_px - 16) // 4 - 2
    cx = x + left + size // 2
    start = (cy * width + cx - 12) * 3
    assert normal[start:start + 72] == bytes.fromhex("191b1d") * 24, (width, height, cy)

    _, top, _, h = bounds[1]

    def span(y, x=x, base=base):
        i = (y * width + x) * 3
        row = normal[i : i + base * 3]
        bright = [
            j
            for j in range(base)
            if row[j * 3 : j * 3 + 3] == bytes((184, 204, 134))
        ]
        return max(bright) - min(bright), min(bright)

    upper, mid, lower = [span(top + y) for y in (2, h // 2, h - 3)]
    assert mid[0] > max(upper[0], lower[0]) + 3, (upper, mid, lower)
    assert abs(upper[1] - lower[1]) <= 1, (upper, lower)
    assert mid[1] >= bounds[1][0] + 8
    assert mid[1] + mid[0] < bounds[1][0] + bounds[1][2] - 8


def verify_resize(call, env, width, height):
    """Resize only the private headless output, then use Qtile's click dispatcher."""
    port = call("repr(self.current_screen.output.port)")
    assert port.startswith("HEADLESS-")
    left = "self.current_screen.left"
    widget = left + ".widgets[0]"
    modes = [(1600, 960), (936, 1024), (1920, 1044), (width, height)]
    def check_panel(w, h):
        popup, x, y, width, height, base = call(
            f"(lambda r:(r.popup,r.dock.x,r.dock.y,r.dock.width,r.dock.height,r.base))({widget})"
        )
        if popup:
            assert base < x and x + width < w and 0 < y and y + height < h
            assert width == (w - base - call(widget + ".hits[0][1]")) // 2
            assert height == (h - 2 * call(widget + ".hits[0][1]")) // 2
            assert abs(2 * x + width - w) <= 1 and abs(2 * y + height - h) <= 1
        else:
            assert width == w - base and height == h

    for i, (w, h) in enumerate(modes):
        resize(env, port, w, h)
        for _ in range(12):
            time.sleep(0.2)
            if call("(self.screens[0].width,self.screens[0].height)") == (w, h):
                break
        else:
            raise AssertionError(f"Qtile did not switch to {w}x{h}")
        assert call(
            "self.screens[0] is self.current_screen is self.current_group.screen"
        )
        assert call("sorted(self.widgets_map)") == ["zzzq_left"]
        assert (
            call("sum(type(v).__name__=='Internal' for v in self.windows_map.values())")
            == (2 if i else 1)
        )
        if i:
            check_panel(w, h)
            assert call(left + ".has_keyboard()")
            assert call("self.core.focused_internal is " + left + ".window")
            assert call(widget + ".mode is not None")
            call(widget + ".show(None)")
            time.sleep(.2)
        bounds = call(f"[tuple(hit[:4]) for hit in {widget}.hits]")
        assert len(bounds) == 8, bounds
        assert call(f"sum(hit[-1]=='find' for hit in {widget}.hits)") == 1

        def click(index, bounds=bounds):
            x, y, a, b = bounds[index]
            call(f"{left}.process_button_click({int(x + a / 2)}, {int(y + b / 2)}, 1)")

        click(2)
        assert call(
            "self.screens[0].group.name == self.current_screen.group.name == '2'"
        )
        click(1)
        assert call(
            "self.screens[0].group.name == self.current_screen.group.name == '1'"
        )
        verify_rails(call, env, w, h)
        # Leave a panel open for the next resize, alternating root menus.
        click(-1 if i % 2 == 0 else 0)
        assert call("repr(" + widget + ".mode)") == (
            "find" if i % 2 == 0 else "date"
        )
        check_panel(w, h)
    call(widget + ".show(None)")
    return modes
