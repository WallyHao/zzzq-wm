"""Workspace overview. Only explicit moves touch the real layout."""
from pathlib import Path

import cffi
from libqtile.backend.wayland._ffi import ffi

import paint
from geometry import overview_rows, scroll_start
from settings import lime

api = cffi.FFI()
api.cdef("""
    uint32_t overview_version(uintptr_t);
    void *overview_create(uintptr_t);
    void overview_frame(void *, uintptr_t, int, int, int, int);
    void overview_destroy(void *);
    int overview_copy(void *, uintptr_t, int, int, int, int, int);
""")
scene = api.dlopen(str(Path(__file__).with_name("overview.so")))


def address(win):
    return int(ffi.cast("uintptr_t", win._ptr))


def clear(r):
    if r.replica:
        scene.overview_destroy(r.replica)
        r.replica = None


def begin(r):
    r.workspace = r.bar.screen.group
    r.first_workspace = r.qtile.groups.index(r.workspace)
    r.overview_size = None
    r.preview_focus = r.workspace.current_window
    r.preview_rects = {}
    r.pointer = None
    r.timeout_add(.125, refresh, (r, r.generation))


def versions(r):
    return {w: scene.overview_version(address(w)) for w in r.preview_rects
            if r.qtile.windows_map.get(w.wid) is w and w.group}


def refresh(r, generation):
    if r.finalized or r.mode != "grid" or generation != r.generation:
        return
    if r.bar.screen is r.qtile.current_screen and r.qtile.core.focused_internal is None:
        r.bar.widget_grab_keyboard(r)
    if not r.pick and versions(r) != r.versions:
        r.draw()
    r.timeout_add(.125, refresh, (r, generation))


def cancel_drag(r):
    if r.pick:
        r.qtile.process_button_release = r.previous_release
        r.pick = r.pointer = None


def restore(r):
    cancel_drag(r)
    clear(r)
    reset_motion(r)
    r.preview_rects = r.versions = {}
    r.preview_focus = None


def clients(group):
    order = list(group.layout.clients.clients)
    return order + [w for w in group.windows if w not in order]


def select(r, group, win=None, *, scroll=False):
    groups = r.qtile.groups
    index = groups.index(group)
    r.first_workspace = index if scroll else scroll_start(len(groups), index, r.first_workspace)
    r.workspace = group
    r.preview_focus = win or group.current_window
    r.draw()


def navigate(r, key):
    cancel_drag(r)
    if key == 0xff1b:
        return r.show(None)
    if key in (0xff0d, 0xff8d):
        return r.run(("window", r.preview_focus) if r.preview_focus else ("group", r.workspace))
    groups = r.qtile.groups
    if key in (0xff52, 0xff54):
        idx = groups.index(r.workspace) + (1 if key == 0xff54 else -1)
        if 0 <= idx < len(groups):
            select(r, groups[idx], scroll=True)
        return
    if key in (0xff09, 0xfe20):
        order = [w for group in groups for w in clients(group)]
        if order:
            idx = order.index(r.preview_focus) if r.preview_focus in order else -1
            win = order[(idx + (1 if key == 0xff09 else -1)) % len(order)]
            select(r, win.group, win)
    elif key in (0xff51, 0xff53):
        order = clients(r.workspace)
        if r.preview_focus in order:
            idx = order.index(r.preview_focus) + (1 if key == 0xff53 else -1)
            if 0 <= idx < len(order):
                select(r, r.workspace, order[idx])


def relocate(r, win, group, index=None, point=None):
    if not win.group or win not in win.group.windows:
        return
    if win.group is not group:
        win.togroup(group.name)
    if point and win.floating and not (win.fullscreen or win.maximized or win.minimized):
        x, y, w, h = r.canvases[group]
        screen = group.screen or r.bar.screen
        a = round((point[0] - x) * screen.dwidth / w - win.width / 2)
        b = round((point[1] - y) * screen.dheight / h - win.height / 2)
        win.float_x = screen.left.size + max(0, min(screen.dwidth - win.width, a))
        win.float_y = max(0, min(screen.dheight - win.height, b))
        if group.screen:
            win.set_position_floating(screen.x + win.float_x, screen.y + win.float_y)
    layout = group.layout
    order = layout.clients.clients
    if index is not None and win in order and order.index(win) != index:
        current = layout.clients.current_client
        order.remove(win)
        order.insert(index, win)
        layout.clients.current_client = current
        group.layout_all(focus=False)
    # Removing the focused client can return keyboard focus to its neighbour.
    r.bar.widget_grab_keyboard(r)
    select(r, group, win)


def move(q, direction):
    r = q.current_screen.left.widgets[0]
    cancel_drag(r)
    win = r.preview_focus
    if not win or not win.group:
        return
    delta = -1 if direction in ("Left", "Up") else 1
    if direction in ("Up", "Down"):
        idx = q.groups.index(win.group) + delta
        if 0 <= idx < len(q.groups):
            relocate(r, win, q.groups[idx])
    else:
        order = win.group.layout.clients.clients
        if win in order and 0 <= order.index(win) + delta < len(order):
            relocate(r, win, win.group, order.index(win) + delta)


def hit(rects, x, y):
    for key, (a, b, w, h) in reversed(rects.items()):
        if a <= x < a + w and b <= y < b + h:
            return key


def press(r, x, y, button):
    if button in (4, 5):
        return navigate(r, 0xff52 if button == 4 else 0xff54)
    if button != 1 or r.pick:
        return
    win = hit(r.preview_rects, x, y)
    if not win:
        group = hit(r.canvases, x, y)
        if group:
            r.run(("group", group))
        return
    r.transitions[("overview", "scale")] = 1, 1, 0
    r.pick = win, x, y, r.preview_rects[win]
    r.previous_release = previous = r.qtile.process_button_release

    def release(button, mask):
        if button == 1 and r.pick:
            point = r.pointer
            cancel_drag(r)
            if not point:
                r.run(("window", win))
            else:
                group, index = destination(r, win, point)
                if group:
                    relocate(r, win, group, index, point)
                else:
                    r.draw()
        return previous(button, mask)

    r.qtile.process_button_release = release


def motion(r, x, y):
    if not r.pick:
        return
    _, px, py, _ = r.pick
    if not r.pointer and abs(x - px) + abs(y - py) < 5:
        return
    if not r.pointer:
        r.timeout_add(.32, edge_scroll, (r, r.pick))
    r.pointer = x, y
    if not getattr(r, "drag_pending", False):
        r.drag_pending = True

        def redraw():
            r.drag_pending = False
            if r.pick:
                r.draw()

        r.timeout_add(1 / 60, redraw)


def edge_scroll(r, pick):
    if r.pick is not pick or not r.pointer:
        return
    y = r.pointer[1]
    groups = r.qtile.groups
    index = None
    if y < 32:
        index = groups.index(next(iter(r.canvases))) - 1
    elif y >= r.canvas.height - 32:
        index = groups.index(next(reversed(r.canvases))) + 1
    if index is not None and 0 <= index < len(groups):
        select(r, groups[index])
    r.timeout_add(.32, edge_scroll, (r, pick))


def slots(width, bounds, count):
    """Columns for the complete strip, including the part off the desktop."""
    if not count:
        return []
    x, y, w, h = bounds
    span = min(width - 80, w * count // min(2, count))
    cw = max(1, span // count)
    ch = min(h, round(h * cw * min(count, 2) / w))
    left = x + (w - cw * count) // 2
    return [(left + i*cw + 4, y + (h - ch)//2 + 4, max(1, cw - 8), max(1, ch - 8))
            for i in range(count)]


def destination(r, win, point):
    # Derive hit zones from the final number of columns, never from the
    # moving thumbnails. A stationary pointer must keep the same insertion.
    px, py = point
    for group, bounds in r.canvases.items():
        x, y, w, h = bounds
        if not y <= py < y + h:
            continue
        if win.floating or group.layout.name != "scroll":
            return (group, None) if x <= px < x + w else (None, None)
        order = group.layout.clients.clients
        cells = slots(r.canvas.width, bounds, len(order) + int(win not in order))
        if cells[0][0] - 4 <= px < cells[-1][0] + cells[-1][2] + 4:
            index = min(range(len(cells)), key=lambda i: abs(cells[i][0] + cells[i][2]/2 - px))
            return group, index
    return None, None


def rectangles(r, group, bounds, positions):
    x, y, w, h = bounds
    screen = group.screen or r.bar.screen
    order = clients(group)
    top = r.preview_focus if r.preview_focus in order else group.current_window
    if top in order:
        order.remove(top)
        order.append(top)
    order.sort(key=lambda win: win.floating)
    for win in order:
        if r.qtile.windows_map.get(win.wid) is not win or win.group is not group:
            continue
        if win in positions and not win.fullscreen:
            yield win, positions[win]
            continue
        if win.floating and not (win.fullscreen or win.maximized):
            sx, sy = w / screen.dwidth, h / screen.dheight
            a = round(((win.float_x or 0) - screen.left.size) * sx)
            b = round((win.float_y or 0) * sy)
            cw, ch = min(w, round(win.width * sx)), min(h, round(win.height * sy))
            a, b = max(0, min(w - cw, a)), max(0, min(h - ch, b))
        else:
            a, b, cw, ch = 0, 0, w, h
        yield win, (x + a + 4, y + b + 4, max(1, cw - 8), max(1, ch - 8))


def reset_motion(r):
    for key in list(r.transitions):
        if isinstance(key, tuple) and key[0] == "overview":
            del r.transitions[key]


def workspace_frames(r, groups):
    d = r.canvas
    if r.overview_size != (d.width, d.height):
        reset_motion(r)
        r.overview_size = d.width, d.height
    rows = overview_rows(d.width, d.height, len(groups), r.first_workspace)
    first, x, gap, w, h = rows[0]
    stride = h + gap
    # Move a single viewport. Partial rows enter and leave at the same speed.
    r.scroll_y = round(r.tween(("overview", "scroll"), first * stride, .16))
    frames = {}
    for index, group in enumerate(groups):
        y = gap + index * stride - r.scroll_y
        if -h < y < d.height:
            frames[group] = (x, y, w, h)
    return frames


def animate_tiles(r, dragged):
    # Animate in workspace coordinates so a scrolling viewport doesn't
    # continually retarget every thumbnail. Only animate preview buffers.
    active = set()
    for win, (x, y, w, h) in r.preview_rects.items():
        values = []
        active.add(win.wid)
        for i, target in enumerate((x, y + r.scroll_y, w, h)):
            key = ("overview", win.wid, i)
            if win is dragged:
                # Seed the release animation at the actual grab position.
                r.transitions[key] = target, target, 0
                values.append(target)
            else:
                values.append(round(r.tween(key, target, .125)))
        values[1] -= r.scroll_y
        r.preview_rects[win] = tuple(values)
    for key in list(r.transitions):
        if (isinstance(key, tuple) and key[0] == "overview" and len(key) == 3
                and key[1] not in active):
            del r.transitions[key]


def draw(r):
    d = r.canvas
    clear(r)
    r.replica = scene.overview_create(address(r.dock))
    d.clear(paint.clear)
    groups = r.qtile.groups
    if r.preview_focus not in r.workspace.windows:
        r.preview_focus = r.workspace.current_window
    if r.pick and (not r.pick[0].group or r.pick[0] not in r.pick[0].group.windows):
        cancel_drag(r)
    r.canvases = workspace_frames(r, groups)
    r.preview_rects = {}
    dragged = r.pick[0] if r.pick and r.pointer else None
    target, index = destination(r, dragged, r.pointer) if dragged else (None, None)
    vacancy = None
    for group, bounds in r.canvases.items():
        x, y, w, h = bounds
        active = group is (target or r.workspace)
        positions = {}
        if group.layout.name == "scroll":
            order = list(group.layout.clients.clients)
            if target and dragged in order:
                order.remove(dragged)
            if group is target and index is not None:
                order.insert(index, dragged)
            positions = dict(zip(order, slots(d.width, bounds, len(order))))
            if group is target:
                vacancy = positions.get(dragged)
        rects = dict(rectangles(r, group, bounds, positions))
        rects.pop(dragged, None)
        areas = list(rects.values()) + list(positions.values())
        left = min([x] + [a for a, *_ in areas])
        right = max([x + w] + [a + width for a, _, width, _ in areas])
        paint.box(d, left - 36, y + h / 2 - 15, 30, 30, paint.ink, 8)
        paint.text(d, group.name, left - 21, y + h / 2, lime if active else paint.muted, align=.5)
        paint.box(d, left, y, right - left, h, "23272aa0")
        if active and not group.windows and not target:
            paint.box(d, x, y, w, h, lime, stroke=2)
        r.preview_rects.update(rects)
    if vacancy:
        paint.box(d, *vacancy, lime + "30", 6)
        d.ctx.save()
        d.ctx.set_dash([7, 5])
        paint.box(d, *vacancy, lime, 6, stroke=2)
        d.ctx.restore()
    if dragged:
        win, px, py, original = r.pick
        if win.group and r.qtile.windows_map.get(win.wid) is win:
            x, y, w, h = original
            # Keep the grab point under the cursor and expose the drop outline.
            scale = .72 * min(1, vacancy[2]/w, vacancy[3]/h) if vacancy else 1
            scale = r.tween(("overview", "scale"), scale, .105)
            w, h = max(1, round(w * scale)), max(1, round(h * scale))
            a = min(d.width - w, max(0, round(r.pointer[0] - (px - x) * scale)))
            b = min(d.height - h, max(0, round(r.pointer[1] - (py - y) * scale)))
            r.preview_rects[win] = (a, b, w, h)
    animate_tiles(r, dragged)
    r.copied = 0
    focus = r.pick[0] if r.pick else r.preview_focus
    raised = dragged or (focus if focus in r.preview_rects and any(
        r.transitions[("overview", focus.wid, i)][2] for i in range(4)
    ) else None)
    if raised in r.preview_rects:
        r.preview_rects[raised] = r.preview_rects.pop(raised)
    for win, (x, y, w, h) in r.preview_rects.items():
        if y + h <= 0 or y >= d.height:
            continue
        selected = win is focus
        paint.box(d, x, y, w, h, paint.ink, 5)
        paint.box(d, x, y, w, h, lime if selected else "495051", 5, stroke=3 if selected else 1)
        if min(w, h) > 6 and r.replica:
            if win is raised:
                # The stroke is centred on the edge. Include its outer half.
                a, b = max(0, x - 2), max(0, y - 2)
                scene.overview_frame(r.replica, address(r.dock), a, b,
                                     min(d.width, x + w + 2) - a, min(d.height, y + h + 2) - b)
            r.copied += scene.overview_copy(r.replica, address(win), x + 3, y + 3, w - 6, h - 6, d.height)
    r.versions = versions(r)
    d.draw()
