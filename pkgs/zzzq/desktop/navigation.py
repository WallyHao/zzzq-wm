"""Bounded window/workspace navigation shared by keys and three-finger swipes."""
from math import cos, exp, pi, sin
from time import monotonic

import grid
from grid import api, scene, address, ffi
from settings import ink, lime

api.cdef("""
    void *listen_swipe(uintptr_t, void (*)(int, double, double));
    void unlisten_swipe(void *);
    void *slide_create(uintptr_t, int, int);
    void slide_rect(void *, int, int, int, int, int);
    void slide_glow(void *, int, int, int, int, int, int, float);
    void *slide_capture(void *, uintptr_t);
    void slide_move(void *, int, int, int, int);
    void slide_release(void *);
""")

directions = {"Left": ("h", 0xff51), "Right": ("l", 0xff53),
              "Down": ("j", 0xff54), "Up": ("k", 0xff52)}


def listen(q):
    unlisten(q)
    cursor = int(ffi.cast("uintptr_t", q.core.qw_cursor.cursor))
    callback = api.callback("void(int,double,double)", Swipe(q))
    q.core.zzzq_swipe = scene.listen_swipe(cursor, callback), callback


def unlisten(q):
    listener = getattr(q.core, "zzzq_swipe", None)
    if listener and listener[0]:
        scene.unlisten_swipe(listener[0])
    q.core.zzzq_swipe = None


class Swipe:
    def __init__(self, q):
        self.q = q
        self.screen = None

    def __call__(self, phase, dx, dy):
        q = self.q
        if not phase or q.core.session_lock_status():
            self.screen = None
        elif phase == 1:
            self.screen = q.current_screen
            self.x = self.y = 0
        elif self.screen and self.screen is q.current_screen:
            if phase == 2:
                self.x += dx
                self.y += dy
            elif phase == 3:
                self.screen = None
                x, y = self.x, self.y
                if max(abs(x), abs(y)) < 42 or max(abs(x), abs(y)) < 1.35 * min(abs(x), abs(y)):
                    return
                if abs(x) > abs(y):
                    direction = "Right" if x < 0 else "Left"
                else:
                    direction = "Down" if y < 0 else "Up"
                if q.current_screen.left.widgets[0].mode in (None, "grid"):
                    navigate(q, direction)


def stop(rail):
    slide = getattr(rail, "slide", None)
    if slide:
        slide.clear()
        rail.slide = None


def visible(screen):
    windows = sorted(screen.group.windows, key=lambda w: (w.floating, w.has_focus))
    return {w: (w.x - screen.dx, w.y - screen.dy) for w in windows if w.is_visible()}


def navigate(q, direction):
    screen = q.current_screen
    rail = screen.left.widgets[0]
    if q.core.session_lock_status():
        return
    if rail.mode == "grid":
        return grid.navigate(rail, directions[direction][1])
    vertical = direction in ("Up", "Down")
    delta = 1 if direction in ("Right", "Down") else -1
    group = screen.group
    if vertical:
        # Never swap the workspace currently displayed on another output.
        groups = [g for g in q.groups if g.screen is None or g is group]
        i = groups.index(group) + delta
        if not 0 <= i < len(groups):
            return
        target = groups[i]
    else:
        clients = group.layout.clients
        i = clients.current_index + delta
        if not 0 <= i < len(clients):
            return
        target = clients[i]
    if rail.mode:
        rail.show(None)
    before = visible(screen)
    incoming = target.windows if vertical else (target,)
    sizes = {w: (w.width, w.height) for w in incoming if w not in before}
    focus = group.current_window
    old = getattr(rail, "slide", None)
    rail.navigating = True
    try:
        if vertical:
            target.toscreen()
        else:
            group.focus(target, False)
    finally:
        rail.navigating = False
    after = visible(screen)
    # A focus step within the incoming pair should not snap the strip to rest.
    if (old and old.paths and not vertical and before.keys() == after.keys()
            and old.after.keys() == after.keys()):
        old.retarget(focus, before, delta)
        return
    stop(rail)
    rail.slide = Slide(rail, vertical, delta, before, after, focus, old)
    # A hidden workspace can still have buffers from a previous resolution.
    # Take the first new commit for resized clients, then reuse it until rest.
    rail.slide.pending = {w: scene.overview_version(address(w)) for w in after
                          if w in sizes and sizes[w] != (w.width, w.height)}
    rail.slide.frame()


class Slide:
    def __init__(self, rail, vertical, delta, before, after, focus, old):
        self.rail = rail
        self.screen = screen = rail.bar.screen
        self.group = screen.group
        self.width, self.height = screen.dwidth, screen.dheight
        self.tree = None
        self.owners = []
        self.parts = {}
        self.overlay = None
        self.vertical = vertical
        self.start = monotonic()
        self.after = after
        self.positions = {}
        self.paths = {}
        self.marker = old.marker if old else None
        self.glow_start = None
        self.line = None
        self.pair = (not vertical and before.keys() == after.keys()
                     and focus in before and screen.group.current_window in after)
        if not vertical:
            self.retarget(focus, before, delta)
        if self.pair:
            return
        # One column of travel at the scroll edge, one page in Max or on J/K.
        span = self.height if vertical else self.width
        if not vertical and before.keys() & after.keys():
            span = max(abs(before[w][0] - after[w][0]) for w in before.keys() & after.keys())
        dx, dy = (0, delta * span) if vertical else (delta * span, 0)
        previous = old.positions if old and old.vertical == vertical else {}
        # Carry a partially visible trailing page through repeated key presses.
        offset = (0, 0)
        if previous and old.after.keys() == before.keys():
            for win, (x, y) in previous.items():
                if win in before:
                    offset = x - before[win][0], y - before[win][1]
                elif (win not in after and rail.qtile.windows_map.get(win.wid) is win
                      and x < self.width and y < self.height
                      and x + win.width > 0 and y + win.height > 0):
                    tx, ty = old.paths[win][1]
                    self.paths[win] = (x, y), (tx - dx, ty - dy)
        for win, (x, y) in (before | after).items():
            src = previous.get(win, before.get(win, (x + dx + offset[0], y + dy + offset[1])))
            dst = after.get(win, (x - dx, y - dy))
            self.paths[win] = src, dst
        if vertical:
            self.dest = 0 if delta > 0 else self.height
            self.origin = self.height - self.dest + offset[1]
            if old and old.line is not None and old.dest != self.dest:
                self.origin = old.line

    def retarget(self, focus, before, delta):
        target = self.group.current_window
        if target not in self.after:
            return
        self.glow_start = monotonic()
        self.glow_to = self.center(target, self.after)
        self.glow_from = self.marker
        if self.glow_from is None:
            self.glow_from = self.center(focus, before) if focus in before else self.glow_to
        # When the viewport scrolls, both focused columns occupy the same
        # screen slot. Sweep towards the entering edge before settling back.
        self.sweep = delta * min(180, self.width * .14) if focus in before and (
            abs(self.center(focus, before) - self.glow_to) < 3
        ) else 0

    @staticmethod
    def center(win, coords):
        return coords[win][0] + win.width // 2 + win.borderwidth

    def clear(self):
        if self.overlay:
            scene.overview_destroy(self.overlay)
            self.overlay = None
        for item in self.parts.values():
            scene.slide_release(item)
        self.parts.clear()
        if self.tree:
            scene.overview_destroy(self.tree)
            self.tree = None
        # The native border strips borrow pixels from the client's Cairo surface.
        self.owners.clear()

    def frame(self):
        r, s = self.rail, self.screen
        if r.slide is not self:
            return
        now = monotonic()
        t = min(1, (now - self.start) / (.165 if self.pair else .225))
        pulse = min(1, (now - self.glow_start) / .165) if self.glow_start else 1
        if ((t >= 1 and pulse >= 1) or r.finalized or r.mode or s.group is not self.group
                or (s.dwidth, s.dheight) != (self.width, self.height)):
            return stop(r)
        # Under-damped step with zero initial velocity and a small settling overshoot.
        a = 1 if t == 1 else 1 - exp(-6*t) * (cos(5*t) + 1.2*sin(5*t))

        def mix(x, y):
            return round(x + (y-x)*a)

        w, h = self.width, self.height
        if any(r.qtile.windows_map.get(win.wid) is not win for win in self.paths):
            return stop(r)
        for win, version in list(self.pending.items()):
            if scene.overview_version(address(win)) != version:
                del self.pending[win]
                self.clear()
        if not self.tree and not self.pair:
            self.tree = scene.slide_create(address(r.bar.window), s.dx, s.dy)
            if not self.tree:
                return stop(r)
            if self.after:
                scene.slide_rect(self.tree, 0, 0, w, h, int(ink, 16))
            for win in self.paths:
                self.owners.append(getattr(win, "_zzzq_frame", None))
                self.parts[win] = scene.slide_capture(self.tree, address(win))
        if self.overlay:
            scene.overview_destroy(self.overlay)
        self.overlay = scene.slide_create(address(r.bar.window), s.dx, s.dy)
        if not self.overlay:
            return stop(r)
        for win, ((x, y), (tx, ty)) in self.paths.items():
            self.positions[win] = pos = mix(x, tx), mix(y, ty)
            scene.slide_move(self.parts[win], *pos, w, h)
        if self.vertical:
            self.line = mix(self.origin, self.dest)
            if 2 <= self.line < h-2:
                scene.slide_rect(self.overlay, 0, self.line-1, w, 2, 0x626b6b)
                half = round(w * (.08 + .11 * sin(pi * self.line / h)))
                scene.slide_glow(self.overlay, w//2, self.line, half, w, h, int(lime, 16), 1)
        if pulse < 1:
            wave = sin(pulse*pi)
            travel = 1 - (1-pulse)**3
            self.marker = round(self.glow_from + (self.glow_to-self.glow_from)*travel
                                + self.sweep * wave)
            for y in (5, h-5):
                scene.slide_glow(self.overlay, self.marker, y, round(32 + 40*wave),
                                 w, h, int(lime, 16), min(1, (1-pulse)*4))
        elif self.glow_start:
            self.marker = self.glow_to
        r.timeout_add(1/120, self.frame)
