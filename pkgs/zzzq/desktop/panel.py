import subprocess
import time

import month
import paint
import psutil
from libqtile import bar
from libqtile.log_utils import logger
from libqtile.widget.base import ORIENTATION_VERTICAL, _Widget
from menus import capture, copy, hints, indicators, provide, sections, shortcuts, titles
from settings import ink, lime, muted, preview, settings, white

search_modes = ("apps", "keys", "windows", "clipboard", "overview")


def panel_width(screen):
    return min(settings.get("panelWidth", 500), screen.width * 45 // 100)


def close(q):
    rail = q.current_screen.left.widgets[0]
    if rail.mode:
        rail.show(None)


def toggle(q, mode):
    rail = q.current_screen.left.widgets[0]
    rail.show(None if mode == rail.mode else mode)


class Rail(_Widget):
    orientations = ORIENTATION_VERTICAL

    def __init__(self):
        super().__init__(bar.STRETCH, name="zzzq_left")
        self.path = ()
        self.mode = None
        self.generation = 0
        self.dock = None
        self.hover = None
        self.status = {}
        self.sampled = -10
        self.battery = "AC"
        self.pointer_row = None
        self.hits = []

    @property
    def base(self):
        return self.bar.size

    def _configure(self, qtile, bar):
        # Hits belong to one layout only. The new positions are registered
        # by draw after Qtile has finished reconfiguring both bars.
        self.hits = []
        self.hover = self.pointer_row = None
        if self.dock:
            extra = panel_width(bar.screen)
            x = bar.x + bar.width
            if (self.dock.x, self.dock.y, self.dock.width, self.dock.height) != (
                x,
                bar.y,
                extra,
                bar.height,
            ):
                if self.mode:
                    bar.widget_ungrab_keyboard()
                self.release_panel()
        super()._configure(qtile, bar)
        if self.mode and self.dock:
            bar.fullsize = self.base + self.dock.width
        bar.window.process_pointer_motion = self.motion

    def motion(self, x, y):
        action = next(
            (
                action
                for a, b, w, h, action in self.hits
                if a <= x < a + w and b <= y < b + h
            ),
            None,
        )
        if self.hover != action:
            self.hover = action
            self.draw()

    def mouse_leave(self, x, y):
        self.motion(-1, -1)

    def dock_motion(self, x, y):
        row = next(
            (
                i
                for i, a, b, w, h in self.row_bounds
                if a <= x < a + w and b <= y < b + h
            ),
            None,
        )
        if row != self.pointer_row:
            self.pointer_row = row
            self.draw()

    def release_panel(self):
        if self.dock:
            self.canvas.finalize()
            self.dock.kill()
            self.dock = None
            self.mode = None
            self.path = ()
            self.generation += 1

    def finalize(self):
        self.release_panel()
        super().finalize()

    def timer_setup(self):
        self.tick()

    def tick(self):
        battery = psutil.sensors_battery()
        self.battery = f"{battery.percent:.0f}%" if battery else "AC"
        self.draw()
        self.timeout_add(60 - time.time() % 60, self.tick)

    def show(self, mode, path=()):
        q, b = self.qtile, self.bar
        self.generation += 1
        was_open = bool(self.mode)
        self.path = path
        self.mode = mode
        self.slider = None
        self.keyboard = False
        self.opened = time.monotonic() if not was_open else 0
        self.pointer_row = None
        self.row_bounds = []
        self.query = ""
        self.rows = self.items = []
        self.selected = 0
        if not mode:
            b.widget_ungrab_keyboard()
        extra = panel_width(b.screen) if mode else 0
        # Reserve the panel in the screen geometry. Reuse the same Wayland
        # surface: repeated Internal.place resizes retain buffers on 0.37.1.
        b.fullsize = self.base + extra
        if mode:
            if not self.dock:
                x = b.x + self.base
                self.dock = q.core.create_internal(x, b.y, extra, b.height, 32)
                self.canvas = self.dock.create_drawer(extra, b.height)
                self.dock.process_button_click = lambda x, y, button: self.button_press(
                    x + self.base, y, button
                )
                self.dock.process_pointer_motion = self.dock_motion
                self.dock.process_pointer_leave = lambda *args: self.dock_motion(-1, -1)
                self.dock.process_key_press = self.process_key_press
                self.dock.process_window_expose = self.draw
            self.dock.unhide()
        elif self.dock:
            self.dock.hide()
        b.draw()
        if was_open != bool(mode):
            b.screen.group.layout_all()
        if not mode:
            return
        if not was_open:
            b.widget_grab_keyboard(self)

        self.timeout_add(0.025, self.animate, (self.generation,))
        if mode == "control" and time.monotonic() - self.sampled > 3:
            self.sampled = time.monotonic()
            self.qtile.run_in_executor(indicators).add_done_callback(self.update_status)
        if mode in sections:
            self.items = [(titles[m], m) for m in sections[mode]]
            if mode == "tools":
                self.status["stats"] = f"RAM {psutil.virtual_memory().percent:.0f}%"
        elif mode == "date":
            self.month_offset = 0
            if settings.get("weatherCity"):
                self.load(mode)
        elif mode == "windows":
            self.items = [
                (g.name + "  " + (w.name or "Window"), ("window", w))
                for g in q.groups
                for w in g.windows
            ]
        elif mode == "overview":
            self.items = [
                (
                    g.name
                    + "   "
                    + (" · ".join(w.name or "?" for w in g.windows) or "Empty"),
                    ("group", g),
                )
                for g in q.groups
            ]
        else:
            self.load(mode)

    def update_status(self, future):
        if not future.cancelled():
            self.status = future.result()
            if self.mode == "control" and not self.finalized:
                self.draw()

    def animate(self, generation):
        if generation != self.generation or self.finalized:
            return
        self.draw()
        if time.monotonic() - self.opened < 0.18:
            self.timeout_add(0.025, self.animate, (generation,))

    def load(self, mode):
        generation = self.generation

        def done(f):
            if f.cancelled():
                return
            if generation != self.generation or self.finalized:
                f.exception()
                return
            try:
                self.items = f.result() or [("No items", None)]
                if preview and mode in (
                    "network",
                    "audio",
                    "proxy",
                    "power",
                    "bluetooth",
                ):
                    self.items = [("Preview · Read only", None)] + [
                        (name, None) for name, _ in self.items
                    ]
            except (ValueError, OSError, subprocess.SubprocessError) as e:
                logger.warning("ZZZQ provider %s: %s", mode, type(e).__name__)
                self.items = [("Service unavailable", None)]
            self.draw()

        self.qtile.run_in_executor(provide, mode).add_done_callback(done)

    def run(self, action):
        q = self.qtile
        if action is None:
            return
        if isinstance(action, str):
            return self.show(action, (*self.path, self.mode))
        if isinstance(action, list):
            self.sampled = -10
            close(q)
            q.spawn(action)
            return
        kind, value = action
        if kind == "back":
            return self.back()
        if kind == "month":
            self.month_offset = (
                max(-1200, min(1200, self.month_offset + value)) if value else 0
            )
            self.draw()
            return
        if kind == "confirm":
            self.path = (*self.path, self.mode)
            self.mode = "confirm"
            self.pointer_row = None
            self.keyboard = True
            self.items = [
                ("Cancel", ("back", None)),
                ("Confirm / " + value, ("execute", value)),
            ]
            self.selected = 0
            self.query = ""
            self.draw()
            return
        close(q)
        if kind == "group":
            value.toscreen()
        if kind == "window" and value.group:
            value.group.toscreen()
            value.group.focus(value, False)
        if kind == "terminal":
            q.spawn(value)
        if kind == "execute":
            if value == "logout":
                q.stop()
            else:
                q.spawn(["systemctl", value])
        if kind == "capture":
            q.call_later(0.2, q.run_in_executor, capture, value)
        if kind == "copy":
            q.run_in_executor(copy, value)

    def back(self):
        if self.path:
            self.show(self.path[-1], self.path[:-1])
        else:
            self.show(None)

    def process_key_press(self, key):
        if not self.mode:
            return
        if key == 0xFF1B:
            return self.back()
        if self.mode == "date":
            delta = {0xFF51: -1, 0xFF52: -1, 0xFF53: 1, 0xFF54: 1, 0xFF50: 0, 0xFF0D: 0}
            if key in delta:
                self.run(("month", delta[key]))
            return
        if key == 0xFF0D:
            if self.rows:
                self.run(
                    self.rows[
                        self.selected if self.pointer_row is None else self.pointer_row
                    ][1]
                )
            return
        self.pointer_row = None
        self.keyboard = True
        if key in (0xFF52, 0xFF54):
            self.selected = (self.selected + (1 if key == 0xFF54 else -1)) % max(
                1, len(self.rows)
            )
        elif self.mode in search_modes:
            if key == 0xFF08:
                self.query = self.query[:-1]
            elif 32 <= key < 127:
                self.query += chr(key)
            self.selected = 0
        self.draw()

    def button_press(self, x, y, button):
        if button in (4, 5) and self.mode:
            return self.process_key_press(0xFF52 if button == 4 else 0xFF54)
        if button == 1 and self.mode == "control" and self.slider and not preview:
            sx, sy, length = self.slider
            if sx <= x <= sx + length and abs(y - sy) < 18:
                volume = round(100 * (x - sx) / length)
                self.qtile.spawn(
                    ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", str(volume) + "%"]
                )
                self.status["volume"] = volume
                self.draw()
                return
        if button == 1:
            for a, b, w, h, action in self.hits:
                if a <= x < a + w and b <= y < b + h:
                    if x < self.base and isinstance(action, str):
                        root = self.path[0] if self.path else self.mode
                        self.show(None if root == action else action)
                    else:
                        self.run(action)
                    return

    def meters(self, d, x, y, w):
        step = 56 if self.bar.height >= 820 else 48
        for i, label in enumerate(("Volume", "Mic")):
            cy = y + (step - 6) / 2
            paint.box(d, x, y, w, step - 6, "262626")
            paint.symbol(d, "VOL", x + 26, cy)
            paint.text(d, label, x + 48, cy)
            reading = self.status.get("mic", "—")
            if not i:
                level = self.status.get("volume")
                reading = "—" if level is None else str(level) + "%"
                sx, length = x + 123, w - 191
                paint.box(d, sx, cy - 3, length, 6, "555555", 3)
                if level is not None:
                    fill = round(level * length / 100)
                    if fill:
                        paint.box(d, sx, cy - 3, fill, 6, lime, 3)
                    paint.box(d, sx + fill - 7, cy - 7, 14, 14, lime, 7)
                    self.slider = (self.base + sx, cy, length)
            elif not preview:
                self.hits.append(
                    (
                        self.base + x,
                        y,
                        w,
                        step - 6,
                        ["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "toggle"],
                    )
                )
            paint.text(d, reading, x + w - 15, cy, muted, "sans bold", 1)
            y += step
        return y

    def draw(self):
        if self.finalized:
            return
        self.hits = []
        paint.rail(self)
        if not self.mode or not self.dock:
            return
        d = self.canvas
        d.clear(paint.clear)
        pad, _ = paint.spacing(self.bar.screen.width)
        h = self.bar.height
        w = d.width - 48
        x = 24
        self.row_bounds = []
        offset = round(45 * max(0, 1 - (time.monotonic() - self.opened) / 0.18) ** 3)
        d.ctx.save()
        d.ctx.translate(-offset, 0)
        paint.shell(d, 4, pad, d.width - 8, h - 2 * pad)
        y = pad + 36
        paint.box(d, x + 3, y - 14, 10, 28, lime, 1, -0.25)
        paint.box(d, x + 17, y - 14, 3, 28, lime, 1, -0.25)
        title = titles[self.mode]
        if self.path:
            paint.box(d, x + 29, y - 14, 32, 28, lime, 7)
            paint.text(d, "❮", x + 45, y, ink, paint.heavy, 0.5)
            self.hits.append((self.base + x + 26, y - 18, 38, 36, ("back", None)))
        inset = 72 if self.path else 30
        paint.text(
            d,
            title.upper(),
            x + inset,
            y,
            white,
            paint.heavy,
            limit=max(1, w - inset - 70),
        )
        paint.box(d, x + w - 62, y - 14, 62, 28, "343434", 7)
        paint.text(
            d,
            "×" if self.path else "ESC ×",
            x + w - 31,
            y,
            white,
            "monospace bold",
            0.5,
        )
        self.hits.append((self.base + x + w - 62, y - 18, 62, 36, ("cancel", None)))
        y += 32
        if self.mode == "date":
            month.draw(self, x, y, w, h - pad - 18)
            d.ctx.restore()
            d.draw()
            return
        if self.mode in search_modes:
            paint.box(d, x, y, w, 46, "242424", 10)
            paint.box(d, x, y, w, 46, lime, 10, stroke=2)
            paint.text(
                d,
                self.query + "▏" if self.query else "Search " + title.lower() + "…",
                x + 14,
                y + 23,
                white if self.query else "bbbbbb",
                limit=w - 26,
            )
            y += 64
        if self.mode == "control" and w > 245:
            y = self.meters(d, x, y, w)
        self.rows = [
            item for item in self.items if self.query.casefold() in item[0].casefold()
        ]
        self.selected = min(self.selected, max(0, len(self.rows) - 1))
        step = 56 if h >= 820 else 48
        available = h - pad - y - 12
        if self.mode in sections:
            step = max(step, min(112, available // len(sections[self.mode])))
        count = max(1, available // step)
        start = self.selected // count * count
        if not self.rows:
            paint.text(d, "No matches" if self.query else "…", x + 14, y + 20, muted)
        for i, (label, action) in enumerate(self.rows[start : start + count], start):
            rh = step - 6
            cy = y + rh / 2
            self.hits.append((self.base + x, y, w, rh, action))
            self.row_bounds.append((i, x, y, w, rh))
            active = (
                action is not None
                and (self.keyboard or self.pointer_row is not None)
                and (
                    self.pointer_row if self.pointer_row is not None else self.selected
                )
                == i
            )
            color = ink if active else white
            paint.box(
                d, x, y, w, rh, lime if active else "262626", 10, -0.08 if active else 0
            )
            name = paint.symbols.get(action) if isinstance(action, str) else None
            if self.mode == "apps" and not name:
                name = "CLI" if isinstance(action, tuple) else "APP"
            info = ""
            if self.mode in sections:
                info = (
                    self.battery
                    if action == "power"
                    else self.status.get(action, shortcuts.get(action, ""))
                )
            tx = x + 14
            detail = self.mode in sections and step >= 76 and w >= 280
            if detail:
                paint.box(d, x + 13, cy - 22, 45, 44, ink, 10, -0.09)
                paint.symbol(d, name, x + 35, cy, lime)
                tx = x + 74
                paint.text(
                    d,
                    hints[action],
                    tx,
                    cy + 13,
                    ink if active else muted,
                    limit=w - 110,
                )
            elif name:
                paint.symbol(d, name, x + 26, cy, color)
                tx += 32
            suffix = "›" if isinstance(action, str) else ""
            if self.mode == "apps" and name == "CLI":
                suffix = "Enter"
            if info and w >= 250:
                paint.text(
                    d,
                    info,
                    x + w - 35,
                    cy - 12 if detail else cy,
                    ink if active else muted,
                    "sans bold",
                    1,
                    w - 226 if detail else w - 180,
                )
            if suffix:
                paint.text(
                    d,
                    suffix,
                    x + w - 15,
                    cy,
                    ink if active else muted,
                    "monospace bold",
                    1,
                )
            paint.text(
                d,
                label,
                tx,
                cy - 12 if detail else cy,
                color,
                paint.heavy if detail else "sans bold",
                limit=110 if info and w >= 250 else x + w - tx - 14 - len(suffix) * 10,
            )
            y += step
        if len(self.rows) > count:
            paint.text(
                d,
                f"{start // count + 1} / {(len(self.rows) + count - 1) // count}",
                x + w,
                h - pad - 14,
                muted,
                "monospace bold",
                1,
            )
        d.ctx.restore()
        d.draw()
