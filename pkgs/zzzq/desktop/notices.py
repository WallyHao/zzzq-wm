"""Qtile's notification protocol with a bounded, history-free Wayland stack."""

from html import unescape
import re

from dbus_fast.aio import MessageBus
from dbus_fast.constants import NameFlag, RequestNameReply
from libqtile import notify, qtile
from libqtile.log_utils import logger
import paint
from settings import ink, lime, muted, palette, preview, settings, white


def plain(value):
    return unescape(re.sub(r"</?(?:b|i|u|a|img)(?:\s[^>]*)?>", "", value[:2048]))


PAD = 28
BODY_FONT = "DejaVu Sans Oblique"
BODY_SIZE = 20
LINE = 34
BUTTON = 44


def body_lines(drawer, body, width):
    """Measure the first line before allocating the fixed-size Wayland surface."""
    if not body:
        return []
    first, _, rest = body.partition("\n")
    layout = drawer.textlayout(first, white, BODY_FONT, BODY_SIZE, None, wrap=False)
    try:
        if layout.width > width:
            lo, hi = 1, min(150, len(first))
            while lo < hi:
                mid = (lo + hi + 1) // 2
                layout.text = first[:mid]
                if layout.width <= width:
                    lo = mid
                else:
                    hi = mid - 1
            # Prefer a word boundary, but keep CJK and long URLs breakable.
            space = first.rfind(" ", 0, lo + 1)
            cut = space if space >= lo // 2 and space > 0 else lo
            first, rest = first[:cut], body[cut:]
    finally:
        layout.finalize()
    rest = " ".join(rest.split())
    return [first] + ([rest] if rest else [])


class Stack:
    def __init__(self):
        self.items = {}
        self.timers = {}
        self.surfaces = []
        self.serial = 0
        self.pending = False
        self.bus = None
        self.options = settings.get("notifications", {})

    async def start(self):
        if preview or not self.options.get("enable", True) or self.bus:
            return
        bus = await MessageBus().connect()
        self.service = notify.NotificationService(self)
        self.service.register_capabilities("actions")
        bus.export(notify.SERVICE_PATH, self.service)
        reply = await bus.request_name(notify.BUS_NAME, flags=NameFlag.DO_NOT_QUEUE)
        if reply != RequestNameReply.PRIMARY_OWNER:
            bus.disconnect()
            logger.warning("Another notification server owns the session bus")
            return
        self.bus = bus

    def add(self, note):
        nid = note.replaces_id
        if nid not in self.items:
            self.serial = self.serial % 0xffffffff + 1
            nid = self.serial
            if len(self.items) >= 32:
                self.close(next(iter(self.items)), notify.ClosedReason.expired)
        self.items.pop(nid, None)
        self.items[nid] = note
        if nid in self.timers:
            self.timers.pop(nid).cancel()
        ms = note.timeout if note.timeout >= 0 else self.options.get("timeout", 5000)
        if ms:
            self.timers[nid] = qtile.call_later(ms / 1000, self.close, nid, notify.ClosedReason.expired)
        self.schedule()
        return nid

    def close(self, nid, reason=notify.ClosedReason.method):
        if self.items.pop(nid, None) is None:
            return
        if nid in self.timers:
            self.timers.pop(nid).cancel()
        self.service.NotificationClosed(nid, reason)
        self.schedule()

    def schedule(self):
        if not self.pending:
            self.pending = True
            qtile.call_soon(self.draw)

    def clear(self):
        for window, drawer in self.surfaces:
            if qtile.hovered_window is window:
                qtile.hovered_window = None
            drawer.finalize()
            window.kill()
        self.surfaces.clear()

    def stop(self):
        for timer in self.timers.values():
            timer.cancel()
        self.timers.clear()
        self.items.clear()
        self.clear()
        if self.bus:
            self.bus.disconnect()
            self.bus = None

    def click(self, nid, hits, x, y, button):
        note = self.items.get(nid)
        if not note or button not in (1, 3):
            return
        if button == 1:
            action = next((k for a, b, w, h, k in hits if a <= x < a+w and b <= y < b+h), "default")
            if action and action in note.actions[::2]:
                self.service.ActionInvoked(nid, action)
                if getattr(note.hints.get("resident"), "value", False):
                    return
        self.close(nid, notify.ClosedReason.dismissed)

    def draw(self):
        self.pending = False
        self.clear()
        screen = qtile.current_screen
        if not screen or not self.items:
            return
        w = min(448, screen.dwidth - 36)
        y = screen.dy + 16
        for nid, note in reversed(self.items.items()):
            actions = [(k, v) for k, v in zip(note.actions[::2], note.actions[1::2]) if k != "default"][:3]
            value = getattr(note.hints.get("value"), "value", None)
            body = body_lines(screen.left.drawer, plain(note.body).strip(), w - 2 * PAD)
            h = 118 + LINE * len(body)
            if isinstance(value, int):
                h += 22
            if actions:
                h += BUTTON + 14
            if y + h > screen.dy + screen.dheight - 12 or len(self.surfaces) == 4:
                break
            window = qtile.core.create_internal(screen.dx + screen.dwidth - w - 16, y, w, h, 32)
            d = window.create_drawer(w, h)
            self.surfaces.append((window, d))
            hits = self.card(d, note, body, value, actions)
            window.process_button_click = lambda x, y, button, n=nid, targets=hits: self.click(n, targets, x, y, button)
            window.unhide()
            y += h + 12

    def card(self, d, note, body, value, actions):
        w, h = d.width, d.height
        critical = getattr(note.hints.get("urgency"), "value", 1) == 2
        accent = palette[8] if critical else lime
        d.clear(paint.clear)
        paint.shell(d, 0, 0, w, h - 4)
        c = d.ctx
        c.save()
        for x in (0, w - 32):
            for y in (0, h - 30):
                c.rectangle(x, y, 32, 30)
        c.clip()
        paint.box(d, 4, 4, w - 8, h - 12, accent, 16, stroke=3)
        c.restore()
        width = w - 2 * PAD
        for i in range(3):
            paint.box(d, PAD + 8*i, 27, 5, 14, accent, 1, -.22)
        paint.text(d, note.app_name or "System", PAD + 34, 34, accent, limit=w - 128, scale=1.25)
        paint.text(d, "×", w - 34, 34, muted, align=.5, scale=1.5)
        hits = [(w - 58, 10, 48, 48, None)]
        paint.text(d, plain(note.summary), PAD, 76, white, limit=width, scale=1.5)
        y = 112
        for line in body:
            paint.text(d, line, PAD, y, "c5cdc7", font=BODY_FONT, limit=width,
                       scale=BODY_SIZE / paint.font_size)
            y += LINE
        if isinstance(value, int):
            paint.box(d, PAD, y - 4, width, 6, palette[2], 3)
            if value > 0:
                paint.box(d, PAD, y - 4, width * min(value, 100) / 100, 6, accent, 3)
            y += 22
        for i, (key, label) in enumerate(actions):
            step = (width + 10) / len(actions)
            x = PAD + i * step
            hits.append((x, y, step - 10, BUTTON, key))
            paint.box(d, x, y, step - 10, BUTTON, accent if not i else palette[2], 9)
            paint.text(d, label, x + (step - 10)/2, y + BUTTON/2, ink if not i else white,
                       align=.5, limit=step - 30, scale=1.25)
        d.draw()
        return hits


stack = Stack()
