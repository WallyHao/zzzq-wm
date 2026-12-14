"""Device controls and transient input for the Qtile panel."""
import asyncio
import subprocess
import string

import paint
import radios
import zero
from settings import ink, lime, muted, preview, white

RADIOS = ("network", "bluetooth")
LEVELS = ("audio", "brightness")
SHIFT = str.maketrans(string.ascii_lowercase + "1234567890-=[]\\;',./`",
                      string.ascii_uppercase + '!@#$%^&*()_+{}|:"<>?~')


def execute(command):
    try:
        result = subprocess.run(command, timeout=3, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


class Controls:
    operation = prompt = dragging = writing = None
    notice = ""
    pending_levels = None
    scanning = False

    def reset_controls(self):
        self.stop_drag()
        self.end_prompt()
        if self.operation:
            self.operation.cancel()
            self.operation = None
        self.sliders = []
        self.scanning = False
        self.power = None
        self.notice = ""

    def radio(self, op, target=None):
        if self.scanning and op in ("connect", "power"):
            self.operation.cancel()
            self.loading = self.scanning = False
        if self.loading or (preview and op != "list"):
            return
        self.destination = self.rows[self.selected][0] if target else ""
        self.loading = True
        self.operation = asyncio.create_task(radios.operate(self, op, target))

    async def ask(self, title, confirm=False):
        if self.prompt or not self.operation or self.operation.cancelling():
            raise ValueError
        prompt = self.prompt = asyncio.get_running_loop().create_future()
        self.question, self.confirm, self.secret = title, confirm, ""
        # Qtile 0.37 forwards only level-zero symbols to internal windows.
        # Keep Shift available for passwords while the prompt owns focus.
        core = self.qtile.core
        self.original_key = core.handle_keyboard_key

        def key(sym, mask):
            if core.focused_internal in (self.bar.window, self.dock) and 32 <= sym < 127 and not mask & ~3:
                if mask & 1:
                    sym = ord(chr(sym).translate(SHIFT))
                if mask & 2:
                    sym = ord(chr(sym).swapcase())
                self.process_key_press(sym)
                return True
            return self.original_key(sym, mask)

        core.handle_keyboard_key = key
        self.draw()
        try:
            return await prompt
        finally:
            if self.prompt is prompt:
                self.end_prompt()

    def end_prompt(self):
        if self.prompt:
            self.qtile.core.handle_keyboard_key = self.original_key
            self.prompt.cancel()
            self.prompt = None
            self.secret = self.question = ""

    def prompt_key(self, key):
        if key == 0xff1b:
            return self.cancel_request()
        if self.prompt.done():
            return
        if key in (0xff0d, 0xff8d) and (self.confirm or self.secret):
            self.prompt.set_result(self.secret)
            self.secret = ""
        elif not self.confirm:
            if key == 0xff08:
                self.secret = self.secret[:-1]
            elif 32 <= key < 127 and len(self.secret) < 128:
                self.secret += chr(key)
        self.draw()

    def cancel_request(self):
        self.reset_controls()
        self.loading = False
        self.radio("list")

    def radio_header(self, d, x, y, w):
        def button(left, width, title, op, enabled):
            paint.box(d, left, y, width, 56, lime if enabled else "343438")
            paint.text(d, title, left + width/2, y + 28, ink if enabled else muted,
                       paint.heavy, .5, scale=1.25)
            if enabled:
                self.hits.append((self.base + left, y, width, 56, (op, None)))

        if self.prompt:
            button(x + w - 246, 116, "Cancel", "cancel", True)
            button(x + w - 118, 118, "Confirm", "submit", self.confirm or bool(self.secret))
            paint.box(d, x, y, w - 260, 56, lime, stroke=2)
            label = self.question + "   " + "•" * min(len(self.secret), 24)
            paint.text(d, label, x + 14, y + 28, white, paint.heavy,
                       limit=w - 288, scale=1.35)
            return
        enabled = (not self.loading or self.scanning) and not preview
        paint.box(d, x, y, 150, 56, "343438")
        zero.switch(d, x + 14, y + 28, self.power)
        paint.text(d, "ON" if self.power else "OFF", x + 80, y + 28, white, scale=1.25)
        if enabled and self.power is not None:
            self.hits.append((self.base + x, y, 150, 56, ("power", None)))
        button(x + 164, 132, "Refresh", "scan", enabled and self.power and not self.scanning)
        paint.text(d, self.notice, x + 315, y + 28, white, limit=w - 322, scale=1.2)

    def level(self, d, x, cy, width, key):
        level = self.status.get(key)
        if level is None or width < 140:
            return False
        length = width - 86
        filled = length * min(100, max(0, level)) / 100
        paint.box(d, x, cy - 6, length, 12, "47474d", 6)
        if filled:
            paint.box(d, x, cy - 6, filled, 12, lime, 6)
        paint.box(d, x + filled - 9, cy - 15, 18, 30, lime, 7)
        paint.box(d, x + filled - 2, cy - 7, 4, 14, ink, 2)
        paint.text(d, f"{level}%", x + width, cy, white, paint.heavy, 1, scale=1.3)
        self.sliders.append((self.base + x, cy, length, key))
        return True

    def start_drag(self, x, y):
        for slider in self.sliders:
            sx, sy, length, key = slider
            if sx - 10 <= x <= sx + length + 10 and abs(y - sy) <= 17:
                self.stop_drag()
                self.dragging = slider
                # Wayland internals receive presses and motion, but Qtile
                # dispatches release only to its manager. Forward it unchanged.
                previous = self.qtile.process_button_release

                def release(button, mask):
                    if button == 1:
                        self.stop_drag()
                    return previous(button, mask)

                self.original_release = previous
                self.qtile.process_button_release = release
                self.drag(x)
                return True
        return False

    def stop_drag(self):
        if self.dragging:
            self.qtile.process_button_release = self.original_release
            self.dragging = None

    def drag(self, x):
        sx, _, length, key = self.dragging
        self.set_level(key, round(100 * (x - sx) / length))

    def set_level(self, key, level):
        level = max(1 if key == "brightness" else 0, min(100, level))
        if preview or self.status.get(key) == level:
            return
        self.status[key] = level
        self.notice = ""
        if self.pending_levels is None:
            self.pending_levels = {}
        self.pending_levels[key] = level
        if self.writing is None:
            self.write_level()
        self.draw()

    def write_level(self):
        # One command at a time, keeping only the latest target per slider.
        if not self.pending_levels or self.finalized:
            self.writing = None
            return
        key = self.writing = next(iter(self.pending_levels))
        value = str(self.pending_levels.pop(key)) + "%"
        if key == "brightness":
            cmd = ["brightnessctl", "--class=backlight", "set", value]
        else:
            cmd = ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", value]

        def done(f):
            if not f.cancelled() and not f.result() and not self.finalized:
                self.notice = "Adjustment failed"
                self.draw()
            self.write_level()

        self.qtile.run_in_executor(execute, cmd).add_done_callback(done)

    def update_readings(self, data):
        for key in ("brightness", "volume"):
            if key == self.writing or key in (self.pending_levels or {}) or (self.dragging and key == self.dragging[3]):
                data.pop(key, None)
        self.status.update(data)
