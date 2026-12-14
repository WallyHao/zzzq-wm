import asyncio
import language
import usage
from controls import Controls, RADIOS, LEVELS, execute
import os
import subprocess
import time
from uuid import uuid4

from geometry import viewport, COMPONENT_GAP, PANEL_INSET
import finder
import frames
import grid
import navigation
import month
import paint
import details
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
    search_pages,
    device_pages,
    shortcuts,
    titles,
)
from motion import progress
from settings import ime_enabled, monitor, ink, lime, muted, preview, settings, white


def matches(label, action, query):
    parts = [label]
    if isinstance(action, str):
        parts.extend((hints.get(action, ""), shortcuts.get(action, "")))
    if isinstance(action, tuple) and action[0] == "key":
        parts.append(action[1][0])
    if isinstance(action, tuple) and action[0] == "capture" and action[1] != "record":
        parts.append("screenshot")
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


class Rail(Controls, _Widget):
    orientations = ORIENTATION_VERTICAL

    def __init__(self):
        self.language_task = None
        self.replica = self.pick = None
        super().__init__(bar.STRETCH, name="zzzq_left")
        self.path = ()
        self.mode = None
        self.generation = 0
        self.monitor = self.monitor_id = None
        self.dock = None
        self.hover = None
        self.status = {}
        self.transitions = {}
        self.departure = None
        self.pending = False
        self.wall_fade = None
        self.wall_pending = False
        self.phase = None
        self.sampled = -10
        self.sampling = False
        self.hits = []

    @property
    def base(self):
        return self.bar.size

    @property
    def popup(self):
        return self.mode == "date" or self.mode in finder.modes

    @property
    def covers_windows(self):
        return bool(self.mode) and not self.popup

    def panel_bounds(self, bar):
        if self.popup:
            return finder.bounds(bar)
        return bar.x + bar.size, bar.y, panel_width(bar.screen), bar.height

    def ensure_panel(self, q, b):
        bounds = self.panel_bounds(b)
        if self.dock and (self.dock.x, self.dock.y, self.dock.width, self.dock.height) == bounds:
            return
        # Replacing an internal surface under a stationary pointer must also
        # refresh Qtile's click target, even if the mouse never moves.
        with q.core.masked():
            opacity = 0
            if self.dock:
                grid.clear(self)
                opacity = self.dock.opacity
                if q.hovered_window is self.dock:
                    q.hovered_window = None
                self.canvas.finalize()
                self.dock.kill()
                self.dock = None
            self.row_bounds = []
            self.create_panel(q, bounds)
            self.dock.opacity = opacity
            self.dock.unhide()

    def _configure(self, qtile, bar):
        # Hits belong to one layout only. The new positions are registered
        # by draw after Qtile has finished reconfiguring the output.
        self.stop_drag()
        self.hits = []
        self.hover = None
        if self.dock and self.mode and self.mode != "btop":
            self.ensure_panel(qtile, bar)
            self.dock.opacity = 1
            self.dock.unhide()
        elif self.dock:
            self.canvas.finalize()
            self.dock.kill()
            self.dock = None
            self.generation += 1
        super()._configure(qtile, bar)
        self.phase = None
        if self.mode == "grid":
            qtile.call_soon(wallpaper.refresh, self)
        elif not settings.get("lattice", True) and not settings.get("wallpaper") and os.getenv("ZZZQ_WALLPAPER"):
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

    def dock_leave(self, *args):
        self.stop_drag()
        if self.pick:
            grid.cancel_drag(self)
            self.draw()

    def dock_motion(self, x, y):
        if self.dragging:
            return self.drag(x + self.base)
        if self.mode == "grid":
            return grid.motion(self, x, y)
        if self.prompt:
            return
        if self.mode == "date":
            return month.hover(self, x, y)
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
            # During Qtile's output debounce the cursor can be clamped to
            # the new edge while the old surface still receives motion.
            screen = self.bar.screen
            rect = next((o.rect for o in self.qtile.core.get_output_info()
                         if o.port == screen.output.port), None)
            if not rect or (rect.width, rect.height) != (screen.width, screen.height):
                return
            self.selected = row
            # Coalesce a burst of motion events before painting the latest row.
            if not self.pending:
                self.pending = True
                self.qtile.call_soon(self.repaint)

    def monitor_bounds(self):
        s = self.bar.screen
        pad, _ = paint.spacing(s.width)
        return s.dx, s.dy + pad, s.dwidth - pad, s.dheight - 2 * pad

    def monitor_size(self):
        # btop's full layout needs 80 columns and 24 lines, plus Kitty padding.
        _, _, w, h = self.monitor_bounds()
        return max(7, min(16, (w - 2 * frames.edge - 28) // 68, (h - 2 * frames.edge - 28) // 46))

    def open_monitor(self):
        # The token also covers the gap before Kitty maps its first surface.
        if self.monitor_id:
            return self.resize_monitor()
        self.monitor_font = self.monitor_size()
        self.monitor_id = "zzzq-btop-" + uuid4().hex
        # Native Wayland surface dedicated to btop, independent of shell settings.
        self.qtile.spawn([
            "kitty", "--class", self.monitor_id,
            "-o", "linux_display_server=wayland",
            "-o", "font_family=postscript_name=MapleMono-NF-CN-Italic",
            "-o", "bold_font=postscript_name=MapleMono-NF-CN-BoldItalic",
            "-o", f"font_size={self.monitor_font}",
            "-e", "btop",
        ])
        self.timeout_add(8, self.monitor_timeout, (self.monitor_id,))

    def resize_monitor(self):
        if not self.monitor:
            return
        if self.mode != "btop":
            self.monitor.hide()
            return
        frames.place(self.monitor, *self.monitor_bounds(), panel=True)
        if self.bar.screen is self.qtile.current_screen:
            self.monitor.focus(False)

    def stop_monitor(self):
        win, self.monitor = self.monitor, None
        self.monitor_id = None
        if win and self.qtile.windows_map.get(win.wid) is win:
            win.hide()
            win.kill()

    def monitor_timeout(self, token):
        if self.monitor_id == token and self.monitor is None:
            self.monitor_id = None
            if self.mode == "btop":
                self.show(None)

    def release_panel(self):
        grid.restore(self)
        self.stop_monitor()
        if self.dock:
            self.canvas.finalize()
            self.dock.kill()
            self.dock = None
            self.mode = None
            self.path = ()
            self.generation += 1

    def finalize(self):
        navigation.stop(self)
        self.reset_controls()
        if self.language_task:
            self.language_task.cancel()
        self.release_panel()
        super().finalize()

    def timer_setup(self):
        if ime_enabled and not self.language_task:
            self.language_task = asyncio.create_task(language.track(self))
        self.sample()
        self.tick()
        if not settings.get("wallpaper") and os.getenv("ZZZQ_WALLPAPER") and settings.get("lattice", True):
            wallpaper.update(self)

    def sample(self):
        if self.finalized:
            return
        self.timeout_add(3, self.sample)
        if not self.sampling:
            self.sampling = True
            self.qtile.run_in_executor(metrics).add_done_callback(self.update_metrics)

    def update_metrics(self, future):
        self.sampling = False
        if future.cancelled():
            return
        try:
            self.update_readings(future.result())
        except Exception as error:
            logger.warning("ZZZQ metrics: %s", type(error).__name__)
        if not self.finalized:
            self.draw()

    def tick(self):
        self.draw()
        self.schedule_clock()

    def schedule_clock(self):
        interval = 1 if self.mode == "date" else 60
        self.clock_timer = self.timeout_add(interval - time.time() % interval, self.tick)

    def create_panel(self, q, bounds):
        self.dock = q.core.create_internal(*bounds, 32)
        self.canvas = self.dock.create_drawer(*bounds[2:])
        self.dock.process_button_click = lambda x, y, button: self.button_press(
            x + self.base, y, button
        )
        self.dock.process_pointer_motion = self.dock_motion
        self.dock.process_pointer_leave = self.dock_leave
        self.dock.process_key_press = self.process_key_press
        self.dock.process_window_expose = self.draw
        self.dock.opacity = 0

    def show(self, mode, path=(), restore=None, confirm=None):
        navigation.stop(self)
        q, b = self.qtile, self.bar
        covered = self.covers_windows
        was_grid = self.mode == "grid"
        if was_grid:
            grid.restore(self)
        was_monitor = self.mode == "btop"
        if was_monitor and self.monitor:
            self.monitor.hide()
        self.generation += 1
        was_open = bool(self.mode)
        self.path = path
        clock_changed = (self.mode == "date") != (mode == "date")
        self.mode = mode
        if mode == "date":
            month.reset(self)
        if clock_changed and hasattr(self, "clock_timer"):
            self.clock_timer.cancel()
            self.schedule_clock()
        self.hits = [hit for hit in self.hits if hit[0] < self.base]
        self.reset_controls()
        self.opened = time.monotonic()
        self.duration = .095 if mode else .085
        self.row_bounds = []
        self.launch_pending = False
        self.searching = mode in finder.modes and mode != "confirm"
        self.indexing = False
        self.search_items = []
        self.selected, self.query, self.offset = restore or (0, "", 0)
        self.loading = False
        self.rows = self.items = []
        if mode == "grid":
            grid.begin(self)
        if was_grid or mode == "grid" or covered != self.covers_windows:
            wallpaper.refresh(self)
        if was_open and not was_monitor and mode in (None, "btop"):
            b.widget_ungrab_keyboard()
        if mode == "btop":
            if self.dock:
                self.dock.hide()
                self.dock.opacity = 0
            b.screen.group.layout_all(focus=False)
            b.draw()
            self.open_monitor()
            return
        if mode:
            self.ensure_panel(q, b)
            self.dock.unhide()
        if mode == "grid":
            self.dock.opacity = 1
        elif was_grid and not mode:
            self.dock.hide()
            self.dock.opacity = 0
        elif self.dock:
            self.start_alpha = self.dock.opacity
            self.animate(self.generation)
        b.draw()
        if covered != self.covers_windows:
            b.screen.group.layout_all(focus=not mode)
        if not mode:
            return
        if not was_open or was_monitor:
            b.widget_grab_keyboard(self)

        if mode in device_pages and time.monotonic() - self.sampled > 3:
            self.sampled = time.monotonic()
            self.qtile.run_in_executor(indicators).add_done_callback(self.update_status)
        if mode == "grid":
            self.draw()
            return
        if mode == "confirm":
            label, command = confirm
            self.items = [("Cancel", ("back", None)), (label, ("execute", command))]
        elif mode in RADIOS:
            self.radio("list" if preview else "scan")
        elif mode == "find":
            self.items = [(titles[m], m) for m in search_pages]
            self.search_items = [(titles[m], m) for m in device_pages]
            self.search_items += self.window_items()
            self.load("apps", index=True)
        elif mode == "capture":
            # These actions are local and depend only on the recorder state.
            self.items = provide(mode)
        elif mode == "date":
            if settings.get("weatherCity"):
                self.load(mode)
        elif mode == "windows":
            self.items = self.window_items()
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

    def window_items(self):
        return [(w.name or "Window", ("window", w)) for group in self.qtile.groups for w in group.windows]

    def filter_rows(self):
        self.rows = [row for row in self.items if matches(*row, self.query)]
        if self.mode == "find" and self.query:
            captures = [row for row in provide("capture") if matches(*row, self.query)]
            if captures:
                self.rows = [row for row in self.rows if row[1] != "capture"] + captures
            self.rows.extend(row for row in self.search_items if matches(*row, self.query))
        if not self.loading:
            self.selected = min(self.selected, max(0, len(self.rows) - 1))

    def update_status(self, future):
        if future.cancelled():
            return
        try:
            self.update_readings(future.result())
        except Exception as error:
            logger.warning("ZZZQ status: %s", type(error).__name__)
        if not self.finalized:
            self.draw()

    def animate(self, generation):
        if generation != self.generation or self.finalized:
            return
        t = progress(self.opened, self.duration)
        self.dock.opacity = self.start_alpha * (1 - t) + (t if self.mode else 0)
        if t < 1 and self.start_alpha != int(bool(self.mode)):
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

    def load(self, mode, index=False):
        self.indexing = index
        self.loading = not index
        generation = self.generation

        def done(f):
            if f.cancelled():
                return
            if generation != self.generation or self.finalized:
                f.exception()
                return
            self.loading = False
            try:
                if index:
                    self.search_items.extend(f.result())
                else:
                    self.items = f.result()
                if preview and mode in LEVELS:
                    self.items = [("Preview · Read only", None)] + [
                        (name, None) for name, _ in self.items
                    ]
            except (ValueError, OSError, subprocess.SubprocessError) as e:
                logger.warning("ZZZQ provider %s: %s", mode, type(e).__name__)
                if not index:
                    self.items = [("Service unavailable", None)]
            self.indexing = False
            self.draw()
            if self.popup and self.launch_pending and self.rows:
                self.run(self.rows[self.selected][1])

        self.qtile.run_in_executor(provide, mode).add_done_callback(done)

    def run(self, action):
        q = self.qtile
        if action is None:
            return
        if isinstance(action, str):
            return self.show(action, (*self.path, self.snapshot()))
        if isinstance(action, list):
            if self.mode == "audio":
                if not preview:
                    def updated(f):
                        if not self.finalized and not f.cancelled():
                            self.notice = "" if f.result() else "Adjustment failed"
                            q.run_in_executor(indicators).add_done_callback(self.update_status)
                    q.run_in_executor(execute, action).add_done_callback(updated)
                return
            self.sampled = -10
            close(q)
            q.spawn(action)
            return
        kind, value = action
        if kind in ("power", "scan", "connect"):
            return self.radio(kind, value)
        if kind == "submit":
            return self.prompt_key(0xff0d)
        if kind == "cancel":
            return self.cancel_request()
        if kind in ("terminal", "app"):
            q.run_in_executor(usage.record, action)
        if kind == "filter":
            self.searching = True
            return self.draw()
        if kind == "app":
            if monitor and os.path.basename(value[0]) == "btop.desktop":
                return self.show("btop")
            return self.run(["gio", "launch", value[0]])
        if kind == "key":
            if not value[1]:
                return self.draw()
            return self.run(value[1])
        if kind == "clear":
            return self.process_key_press(0xff1b)
        if kind == "back":
            return self.back()
        if kind == "confirm":
            label = next(label for label, item in self.rows if item == action)
            return self.show("confirm", (*self.path, self.snapshot()), confirm=(label, value))
        close(q)
        if kind == "group":
            value.toscreen()
        if kind == "window" and value.group:
            screen = value.group.screen
            if screen and screen is not q.current_screen:
                q.focus_screen(screen.index, warp=False)
            elif not screen:
                value.group.toscreen()
            if value.minimized:
                value.minimized = False
            value.group.focus(value, False)
        if kind == "terminal":
            q.spawn(value)
        if kind == "execute":
            if value == "logout":
                q.stop()
            else:
                q.spawn(["systemctl", value])
        if kind == "capture":
            q.call_later(.12, q.run_in_executor, capture, value)
        if kind == "copy":
            q.run_in_executor(copy, value)

    def snapshot(self):
        return self.mode, self.selected, self.query, self.offset

    def back(self):
        if self.path:
            parent, index, query, offset = self.path[-1]
            self.show(parent, self.path[:-1], (index, query, offset))
        else:
            self.show(None)

    def process_key_press(self, key):
        if self.mode == "date" and key != 0xff1b:
            return month.key(self, key)
        if self.mode == "grid":
            return grid.navigate(self, key)
        if not self.mode or self.mode == "btop":
            return
        if self.prompt:
            return self.prompt_key(key)
        if self.popup and self.mode != "confirm":
            self.launch_pending = False
            if key == 0xff1b:
                if self.mode == "find" and self.query:
                    self.query = ""
                    self.selected = self.offset = 0
                    return self.draw()
                return self.back()
            if key == 0xff51 and self.path:
                return self.back()
            if key in (0xff0d, 0xff8d):
                if self.loading or (self.indexing and not self.rows):
                    self.launch_pending = True
                elif self.rows:
                    return self.run(self.rows[self.selected][1])
                return
            if key in (0xff52, 0xff54):
                delta = 1 if key == 0xff54 else -1
                self.selected = max(0, min(len(self.rows) - 1, self.selected + delta))
                return self.draw()
            if key == 0xff08:
                self.query = self.query[:-1]
            elif 32 <= key < 127:
                self.query += chr(key)
            else:
                return
            self.selected = self.offset = 0
            return self.draw()
        if self.mode in LEVELS and key in (0xff51, 0xff53):
            name = "volume" if self.mode == "audio" else "brightness"
            if self.status.get(name) is not None:
                self.set_level(name, self.status[name] + (1 if key == 0xff53 else -1))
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
            self.selected = self.offset = 0
        elif key in (0xff51, ord("h"), 0xff1b):
            if key == 0xff1b and self.query:
                self.query = ""
                self.selected = self.offset = 0
            else:
                return self.back()
        elif key == ord("/") and self.mode not in ("confirm", *RADIOS, *LEVELS):
            self.searching = True
            self.query = ""
            self.selected = self.offset = 0
        elif key in (0xff52, 0xff54, ord("j"), ord("k")):
            delta = 1 if key in (0xff54, ord("j")) else -1
            self.selected = max(0, min(len(self.rows) - 1, self.selected + delta))
        elif key in (0xff53, ord("l"), 0xff0d):
            if self.rows and (not self.loading or self.scanning):
                self.run(self.rows[self.selected][1])
            return
        self.draw()

    def button_press(self, x, y, button):
        if self.mode == "grid" and x >= self.base:
            return grid.press(self, x - self.base, y, button)
        if self.mode == "date" and x >= self.base:
            return month.click(self, x - self.base, y, button)
        if button in (4, 5) and self.mode:
            return self.process_key_press(0xFF52 if button == 4 else 0xFF54)
        if button == 1 and self.mode and not preview and self.start_drag(x, y):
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
                    if action is None:
                        self.draw()
                    return

    def draw(self):
        if self.finalized:
            return
        self.hits = []
        paint.rail(self)
        if not self.mode or self.mode == "btop" or not self.dock:
            return
        if self.mode == "date":
            return month.draw(self)
        if self.popup:
            return finder.draw(self)
        d = self.canvas
        d.clear(paint.clear)
        if self.mode == "grid":
            return grid.draw(self)
        pad, _ = paint.spacing(self.bar.screen.width)
        h = self.bar.height
        x = PANEL_INSET
        w = d.width - pad - 2 * x
        self.row_bounds = []
        self.sliders = []
        d.ctx.save()
        paint.shell(d, 0, pad, d.width - pad, h - 2 * pad)
        tag = "  /  ".join(titles[p[0]].upper() for p in self.path)
        if self.mode in LEVELS:
            tag = self.notice or ("Preview · Read only" if preview else tag)
        zero.header(d, x + 6, pad + 47, w - 60, titles[self.mode], tag)
        self.hits.append((self.base + x + w - 44, pad + 27, 40, 40, ("back", None)))
        paint.text(d, "‹" if self.path else "×", x + w - 24, pad + 47, muted, align=.5)
        y = pad + 90
        available = h - pad - y - 24
        self.actions(d, x, y, w, available)
        d.ctx.restore()
        d.draw()

    def actions(self, d, x, y, w, h):
        self.filter_rows()
        if self.mode in RADIOS:
            self.radio_header(d, x, y, w)
        elif self.mode in LEVELS:
            zero.card(d, x, y, w, 56)
            name = "volume" if self.mode == "audio" else "brightness"
            if not self.level(d, x + 28, y + 28, w - 50, name):
                paint.text(d, "Unavailable", x + 22, y + 28, muted, scale=1.3)
            if self.mode == "brightness":
                paint.text(d, self.status.get("brightness_device", ""), x + 22, y + 108, white, scale=1.4)
                return
        else:
            self.hits.append((self.base + x, y, w, 56, ("filter", None)))
            zero.search(d, x, y, w, self.query, self.searching, len(self.rows))
        y += 72
        h -= 72
        if w >= 960 and self.mode not in RADIOS:
            nav = min(settings.get("contextWidth", 380), round(w * .36))
            self.context(d, x + w - nav, y, nav, h)
            w -= nav + COMPONENT_GAP
        zero.card(d, x, y, w, h)
        x += 16
        y += 14
        w -= 32
        h -= 28
        if self.loading and not (self.scanning and self.items):
            note = self.destination if self.prompt else self.notice or "Loading…"
            paint.text(d, note, x + 20, y + 28, muted, limit=w - 40, scale=1.4)
            return
        self.selected, self.offset, count, step = viewport(len(self.rows), self.selected, self.offset, h)
        if not self.rows:
            note = "No matches" if self.query else "No items"
            if self.mode in RADIOS:
                note = "No devices found" if self.power else self.notice or "Switched off"
            paint.text(d, note, x + 20, y + 28, muted, limit=w - 40, scale=1.4)
            return
        start = self.offset
        for i, (label, action) in enumerate(self.rows[start:start + count], start):
            rh = step - 6
            cy = y + rh / 2
            self.hits.append((self.base + x, y, w, rh, action))
            self.row_bounds.append((i, x, y, w, rh))
            active = i == self.selected
            target = action if isinstance(action, str) else None
            icon = paint.symbols.get(target or self.mode, "ALL")
            disabled = action is None
            color = paint.black if active else muted if disabled else white
            if active:
                paint.selection(d, x + 6, y, w - 12, rh, disabled)
            elif i != start:
                paint.box(d, x + 8, y - 3, w - 16, 1, "39393c")
            paint.symbol(d, icon, x + 32, cy, color, min(1, rh / 36))
            end = x + w - 22
            if target:
                paint.symbol(d, "NEXT", end - 6, cy, color, .8)
                end -= 32
            key = shortcuts.get(target)
            info = key or details.value(self.status, target)
            if self.mode in RADIOS:
                info = action[1]["info"]
            state = self.toggle_state(label)
            if state is not None:
                zero.switch(d, end - 48, cy, state)
                end -= 64
            elif info:
                width = min(210, w * .38)
                if key:
                    paint.box(d, end - width, cy - 15, width, 30, ink if active else "343438", 5)
                paint.text(d, info, end - width / 2 if key else end, cy,
                           lime if key and active else white if key else color if active else lime,
                           paint.heavy, .5 if key else 1, limit=width - 10, scale=1.2)
                end -= width + 12
            paint.text(d, label, x + 58, cy, color, paint.heavy,
                       limit=max(1, end - x - 58), scale=min(1.55, rh / 25, w / 305))
            y += step

    def toggle_state(self, label):
        if label == "Toggle mute" and self.status.get("audio"):
            return self.status["audio"] == "Muted"
        if label == "Toggle microphone" and self.status.get("mic"):
            return self.status["mic"] == "On"
        return None

    def context(self, d, x, y, w, h):
        zero.card(d, x, y, w, h)
        if not self.rows or self.loading:
            paint.text(d, "—", x + w / 2, y + h / 2, muted, paint.heavy, .5)
            return
        label, action = self.rows[self.selected]
        icon = paint.symbols.get(action if isinstance(action, str) else self.mode, "ALL")
        cx = x + w / 2
        paint.symbol(d, icon, cx, y + h * .17, lime, min(4, h / 104))
        paint.text(d, label, cx, y + h * .34, white, paint.heavy, .5, w - 36, scale=1.5)
        fields = [(k, v) for k, v in details.describe(self.mode, action, self.status) if v]
        if not fields:
            fields = [("Details", "Unavailable")]
        for i, (key, value) in enumerate(fields[:2]):
            cy = y + h * (.49 + i * .205)
            paint.text(d, key.upper(), x + 20, cy, muted, paint.heavy, scale=1.15)
            paint.text(d, value, x + 20, cy + 27, white, limit=w - 40, scale=1.25)
        paint.text(d, f"{self.selected+1:02}   /   {len(self.rows):02}", cx, y + h * .9, lime, paint.heavy, .5)
