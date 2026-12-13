import os
import subprocess
import time
from collections import deque

import dashboard
import month
import paint
import psutil
import wallpaper
import zero
from libqtile import bar
from libqtile.log_utils import logger
from libqtile.widget.base import ORIENTATION_VERTICAL, _Widget
from menus import (
    capture,
    copy,
    hints,
    indicators,
    metrics,
    provide,
    sections,
    shortcuts,
    titles,
)
from motion import progress
from settings import ink, lime, muted, preview, settings, white

read_only = ("date", "data")


def matches(label, action, query):
    parts = [label]
    if isinstance(action, str):
        parts.extend((hints.get(action, ""), shortcuts.get(action, "")))
    return query.casefold() in " ".join(parts).casefold()


def panel_width(screen):
    return screen.width - screen.left.size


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
        self.history = deque(maxlen=40)
        self.transitions = {}
        self.departure = None
        self.pending = False
        self.wall_fade = None
        self.wall_pending = False
        self.phase = None
        self.sampled = -10
        self.sampling = False
        self.battery = "AC"
        self.hits = []

    @property
    def base(self):
        return self.bar.size

    def _configure(self, qtile, bar):
        # Hits belong to one layout only. The new positions are registered
        # by draw after Qtile has finished reconfiguring the output.
        self.hits = []
        self.hover = None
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
        self.phase = None
        if not settings.get("lattice", True) and not settings.get("wallpaper") and os.getenv("ZZZQ_WALLPAPER"):
            self.timeout_add(.05, wallpaper.refresh, (self,))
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
        # A separator is not a new selection. Keep mouse, Enter and context
        # on the same row even when the pointer leaves the list.
        if row is not None and row != self.selected:
            self.selected = row
            # Coalesce a burst of motion events before painting the latest row.
            if not self.pending:
                self.pending = True
                self.qtile.call_soon(self.repaint)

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
        self.sample()
        self.tick()
        if not settings.get("wallpaper") and os.getenv("ZZZQ_WALLPAPER") and settings.get("lattice", True):
            wallpaper.update(self)

    def sample(self):
        if self.finalized:
            return
        if not self.sampling:
            self.sampling = True
            self.qtile.run_in_executor(metrics).add_done_callback(self.update_metrics)
        self.timeout_add(3, self.sample)

    def update_metrics(self, future):
        self.sampling = False
        if future.cancelled():
            return
        try:
            self.status.update(future.result())
            self.history.append((self.status["cpu"], self.status["memory"]))
        except Exception as error:
            logger.warning("ZZZQ metrics: %s", type(error).__name__)
        if not self.finalized:
            self.draw()

    def tick(self):
        battery = psutil.sensors_battery()
        self.battery = f"{battery.percent:.0f}%" if battery else "AC"
        self.draw()
        self.timeout_add(60 - time.time() % 60, self.tick)

    def show(self, mode, path=(), restore=None):
        q, b = self.qtile, self.bar
        self.generation += 1
        was_open = bool(self.mode)
        self.path = path
        self.mode = mode
        self.hits = [hit for hit in self.hits if hit[0] < self.base]
        self.slider = None
        self.opened = time.monotonic()
        self.duration = .1 if mode and was_open else .15 if mode else .12
        self.row_bounds = []
        self.searching = False
        self.selected, self.query = restore or (0, "")
        self.rows = self.items = []
        if not mode:
            b.widget_ungrab_keyboard()
        extra = panel_width(b.screen) if mode else 0
        # Keep client geometry intact. Layouts hide clients for the panel lifetime.
        if mode:
            if not self.dock:
                x = b.x + self.base
                self.dock = q.core.create_internal(x, b.y, extra, b.height, 32)
                self.canvas = self.dock.create_drawer(extra, b.height)
                self.dock.process_button_click = lambda x, y, button: self.button_press(
                    x + self.base, y, button
                )
                self.dock.process_pointer_motion = self.dock_motion
                self.dock.process_pointer_leave = lambda * args: self.dock_motion(-1, -1)
                self.dock.process_key_press = self.process_key_press
                self.dock.process_window_expose = self.draw
                self.dock.opacity = 0
            self.dock.unhide()
        if self.dock:
            self.start_alpha = self.dock.opacity * (.72 if mode and was_open else 1)
            self.animate(self.generation)
        b.draw()
        if was_open != bool(mode):
            wallpaper.refresh(self)
            b.screen.group.layout_all(focus=not mode)
        if not mode:
            return
        if not was_open:
            b.widget_grab_keyboard(self)

        if mode in ("control", "audio", "volume") and time.monotonic() - self.sampled > 3:
            self.sampled = time.monotonic()
            self.qtile.run_in_executor(indicators).add_done_callback(self.update_status)
        if mode == "data":
            return
        if mode in sections:
            self.items = [(titles[m], m) for m in sections[mode]]
        elif mode == "date":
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
        # Qtile may deliver the next key before its queued bar repaint.
        self.filter_rows()

    def filter_rows(self):
        self.rows = [row for row in self.items if matches(*row, self.query)]
        if self.rows:
            self.selected = min(self.selected, len(self.rows) - 1)

    def update_status(self, future):
        if future.cancelled():
            return
        try:
            self.status.update(future.result())
        except Exception as error:
            logger.warning("ZZZQ status: %s", type(error).__name__)
        if not self.finalized:
            self.draw()

    def animate(self, generation):
        if generation != self.generation or self.finalized:
            return
        t = progress(self.opened, self.duration)
        self.dock.opacity = self.start_alpha * (1 - t) + (t if self.mode else 0)
        if t < 1:
            self.timeout_add(1 / 60, self.animate, (generation,))
        elif not self.mode:
            self.dock.hide()

    def tween(self, key, target, duration):
        start, end, since = self.transitions.get(key, (target, target, 0))
        t = progress(since, duration)
        value = start + (end - start) * t
        if end != target:
            self.transitions[key] = value, target, time.monotonic()
        elif t == 1:
            self.transitions[key] = target, target, 0
            return target
        if not self.pending:
            self.pending = True
            self.timeout_add(1 / 60, self.repaint)
        return value

    def repaint(self):
        self.pending = False
        self.draw()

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
                    "ime",
                    "volume",
                    "brightness",
                    "cpu",
                    "memory",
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
            return self.show(action, (*self.path, self.snapshot()))
        if isinstance(action, list):
            self.sampled = -10
            close(q)
            q.spawn(action)
            return
        kind, value = action
        if kind == "back":
            return self.back()
        if kind == "confirm_kill":
            pid, name, created = value
            self.path = (*self.path, self.snapshot())
            self.searching = False
            self.mode = "confirm"
            self.items = [
                ("Cancel", ("back", None)),
                (
                    "Confirm / End " + name[:20],
                    ("terminate", (pid, created)),
                ),
            ]
            self.selected = 0
            self.query = ""
            self.draw()
            return
        if kind == "confirm":
            self.path = (*self.path, self.snapshot())
            self.searching = False
            self.mode = "confirm"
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
        if kind == "terminate":
            pid, created = value
            try:
                process = psutil.Process(pid)
                if abs(process.create_time() - created) < 0.01:
                    process.terminate()
            except psutil.Error:
                pass
        if kind == "capture":
            q.call_later(.21, q.run_in_executor, capture, value)
        if kind == "copy":
            q.run_in_executor(copy, value)

    def snapshot(self):
        return self.mode, self.selected, self.query

    def back(self):
        if self.path:
            parent, index, query = self.path[-1]
            self.show(parent, self.path[:-1], (index, query))
        else:
            self.show(None)

    def process_key_press(self, key):
        if not self.mode:
            return
        if self.searching:
            if key == 0xff1b:
                self.searching = False
                self.query = ""
            elif key in (0xff0d, 0xff52, 0xff54):
                self.searching = False
                if key != 0xff0d:
                    return self.process_key_press(key)
                return self.draw()
            elif key == 0xff08:
                self.query = self.query[:-1]
            elif 32 <= key < 127:
                self.query += chr(key)
            self.selected = 0
        elif key in (0xff51, ord("h"), 0xff1b):
            if key == 0xff1b and self.query:
                self.query = ""
                self.selected = 0
            else:
                return self.back()
        elif self.mode in read_only:
            return
        elif key == ord("/") and self.mode != "confirm":
            self.searching = True
            self.query = ""
            self.selected = 0
        elif key in (0xff52, 0xff54, ord("j"), ord("k")):
            delta = 1 if key in (0xff54, ord("j")) else -1
            self.selected = max(0, min(len(self.rows) - 1, self.selected + delta))
        elif key in (0xff53, ord("l"), 0xff0d):
            if self.rows:
                self.run(self.rows[self.selected][1])
            return
        self.draw()

    def button_press(self, x, y, button):
        if button in (4, 5) and self.mode:
            return self.process_key_press(0xFF52 if button == 4 else 0xFF54)
        if (
            button == 1
            and self.mode in ("audio", "volume", "brightness")
            and self.slider
            and not preview
        ):
            sx, sy, length, kind = self.slider
            if sx <= x <= sx + length and abs(y - sy) < 18:
                level = round(100 * (x - sx) / length)
                if kind == "brightness":
                    level = max(1, level)
                    command = ["brightnessctl", "set", str(level) + "%"]
                else:
                    command = [
                        "wpctl",
                        "set-volume",
                        "@DEFAULT_AUDIO_SINK@",
                        str(level) + "%",
                    ]
                self.qtile.spawn(command)
                self.status[kind] = level
                self.draw()
                return
        if button == 1:
            for a, b, w, h, action in self.hits:
                if a <= x < a + w and b <= y < b + h:
                    if x < self.base and isinstance(action, str):
                        root = self.path[0][0] if self.path else self.mode
                        self.show(None if root == action else action)
                    else:
                        for index, _, ry, _, _ in self.row_bounds:
                            if ry == b:
                                self.selected = index
                                break
                        self.run(action)
                    return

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
        x = pad + 14
        w = d.width - 2 * x
        self.row_bounds = []
        self.slider = None
        d.ctx.save()
        paint.shell(d, 4, pad, d.width - pad - 4, h - 2 * pad)
        tag = "  /  ".join(titles[p[0]].upper() for p in self.path)
        if self.mode == "data":
            tag = "LIVE   /   3 SEC"
        elif self.mode == "date":
            tag = "LOCAL TIME"
        zero.header(d, x + 6, pad + 47, w - 16, titles[self.mode], tag)
        y = pad + 90
        available = h - pad - y - 24
        if self.mode in read_only:
            (month if self.mode == "date" else dashboard).draw(self, x, y, w, available)
        else:
            self.actions(d, x, y, w, available)
        d.ctx.restore()
        d.draw()

    def actions(self, d, x, y, w, h):
        self.filter_rows()
        footer = y + h - 20
        self.hits.append((self.base + x, footer - 18, 115, 36, ("back", None)))
        paint.text(d, "❮  BACK" if self.path else "ESC  CLOSE", x + 6, footer, lime, paint.heavy)
        help_text = "J K   Move     H L   Back / Select     /   Search" if w > 610 else "H J K L    /"
        if self.searching:
            help_text = "Enter   Apply     Esc   Cancel"
        elif self.mode == "confirm":
            help_text = "J K   Move     H L   Back / Select"
        paint.text(d, help_text, x + w - 6, footer, muted, paint.heavy, 1, limit=w - 136)
        h -= 52
        if self.searching or self.query:
            zero.search(d, x, y, w, self.query, self.searching, len(self.rows))
            y += 72
            h -= 72
        if w > 820:
            nav = min(settings.get("contextWidth", 380), round(w * .32))
            self.context(d, x, y, nav, h)
            x += nav + 20
            w -= nav + 20
        zero.card(d, x, y, w, h)
        x += 16
        y += 14
        w -= 32
        h -= 28
        if self.mode in ("volume", "brightness", "audio"):
            key = "volume" if self.mode == "audio" else self.mode
            level = self.status.get(key)
            if level is not None:
                zero.progress(d, x + 16, y + 20, w - 120, level)
                paint.text(d, f"{level}%", x + w - 18, y + 26, white, paint.heavy, 1)
                self.slider = (self.base + x + 16, y + 26, w - 120, key)
                y += 60
                h -= 60
        if not self.rows:
            paint.text(d, "No matches" if self.query else "Loading…", x + 20, y + 28, muted)
            return
        step = min(94 if self.mode in sections else 68, max(46, h // len(self.rows)))
        count = max(1, h // step)
        start = self.selected // count * count
        for i, (label, action) in enumerate(self.rows[start:start + count], start):
            rh = step - 6
            cy = y + rh / 2
            self.hits.append((self.base + x, y, w, rh, action))
            self.row_bounds.append((i, x, y, w, rh))
            active = i == self.selected
            color = ink if active else white
            if active:
                paint.box(d, x + 4, y, w - 8, rh, lime, 8, -.13)
            elif i != start:
                paint.box(d, x + 8, y - 3, w - 16, 1, "39393c")
            icon = paint.symbols.get(action) if isinstance(action, str) else None
            if self.mode == "apps":
                icon = "CLI" if isinstance(action, tuple) else "APP"
            tx = x + 22
            if icon:
                paint.symbol(d, icon, x + 34, cy, color)
                tx += 38
            detail = self.mode in sections and step >= 68
            info = ""
            if isinstance(action, str):
                info = self.battery if action == "power" else self.status.get(action, shortcuts.get(action, ""))
                if self.mode == "devices" and action != "ime":
                    info = "—" if info is None else f"{info}%"
                paint.symbol(d, "NEXT", x + w - 26, cy, color, .8)
            if detail:
                paint.text(d, hints[action], tx, cy + 13, ink if active else muted, limit=w - 120)
            if self.mode == "devices" and w > 540 and action != "ime":
                zero.progress(d, x + w * .56, cy - 10 if detail else cy - 6, w * .44 - 130, self.status.get(action), ink if active else lime)
            end = x + w - 48
            if info and w > 440:
                paint.text(d, info, end, cy - 12 if detail else cy, color, paint.heavy, 1, limit=w * .32)
                end -= w * .32 + 12
            state = self.toggle_state(label)
            if state is not None:
                zero.switch(d, end - 38, cy, state)
                end -= 64
            paint.text(d, label, tx, cy - 12 if detail else cy, color, paint.heavy if detail else "sans bold", limit=end - tx)
            y += step

    def toggle_state(self, label):
        if label == "Toggle input method":
            return self.status.get("ime_active")
        if label == "Toggle mute" and self.status.get("audio"):
            return self.status["audio"] == "Muted"
        if label == "Toggle microphone" and self.status.get("mic"):
            return self.status["mic"] == "On"
        return None

    def context(self, d, x, y, w, h):
        zero.card(d, x, y, w, h)
        if self.path and self.path[-1][0] in sections:
            parent, index, query = self.path[-1]
            modes = [m for m in sections[parent] if matches(titles[m], m, query)]
            step = min(66, (h - 36) / len(modes))
            for i, m in enumerate(modes):
                cy = y + 18 + step * (i + .5)
                if i == index:
                    paint.box(d, x + 18, cy - step * .42, w - 36, step * .84, "38393a", 8, -.13)
                color = lime if i == index else muted
                paint.symbol(d, paint.symbols[m], x + 44, cy, color)
                paint.text(d, titles[m], x + 70, cy, color, paint.heavy, limit=w - 96)
        elif self.rows:
            index = self.selected
            label, action = self.rows[index]
            icon = paint.symbols.get(action) if isinstance(action, str) else None
            paint.symbol(d, icon or paint.symbols.get(self.mode, "ALL"), x + w / 2, y + h * .35, lime, min(5, w / 70))
            paint.text(d, label, x + w / 2, y + h * .55, white, paint.heavy, .5, w - 32, scale=1.5)
            paint.text(d, f"{index+1:02}   /   {len(self.rows):02}", x + w / 2, y + h * .66, muted, paint.heavy, .5)
            zero.progress(d, x + 30, y + h * .76, w - 60, 100 * (index + 1) / len(self.rows))
