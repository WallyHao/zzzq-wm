"""Interruptible Qtile layout transitions, measured in monotonic time."""

from time import monotonic

import frames
from libqtile import qtile


def progress(start, duration):
    t = min(1, (monotonic() - start) / duration)
    return t * t * (3 - 2 * t)


def hide(client):
    client._target = client._rect = None
    if getattr(client, "_entry_alpha", None) is not None:
        client.opacity = client._entry_alpha
        client._entry_alpha = None
    client.hide()


def place(client, *tile):
    target = frames.bounds(client, *tile)
    if getattr(client.group.screen.left.widgets[0], "navigating", False):
        client._target = client._rect = target
        if getattr(client, "_entry_alpha", None) is not None:
            client.opacity = client._entry_alpha
            client._entry_alpha = None
        return frames.place(client, *target)
    old = getattr(client, "_rect", None)
    entering = not old or not client.is_visible()
    if not entering and target == getattr(client, "_target", None):
        if old == target:
            frames.place(client, *target)
        return
    # Commit the final size once. Resizing a terminal or browser on every
    # animation frame forces relayouts and repeated full-size border uploads.
    if entering or old[2:] != target[2:]:
        old = target
    if entering:
        if getattr(client, "_entry_alpha", None) is None:
            client._entry_alpha = client.opacity
        client.opacity = .12 * client._entry_alpha
    alpha = client.opacity
    client._target = target
    if old == target:
        client._rect = target
        frames.place(client, *target)
        if getattr(client, "_entry_alpha", None) is None:
            return
    wid, screen, start = client.wid, client.group.screen, monotonic()

    def step():
        # Identity also cancels an old A -> B -> A callback.
        if client._target is not target or qtile.windows_map.get(wid) is not client:
            return
        if (not client.group or client.group.screen is not screen or client.floating
                or screen.left.widgets[0].covers_windows):
            client._target = client._rect = None
            if getattr(client, "_entry_alpha", None) is not None:
                client.opacity = client._entry_alpha
                client._entry_alpha = None
            return
        t = progress(start, .105)
        if old != target:
            rect = tuple(round(a + (b - a) * t) for a, b in zip(old, target))
            if client._rect != rect:
                client._rect = rect
                frames.place(client, *rect)
        end = getattr(client, "_entry_alpha", None)
        if end is not None:
            client.opacity = alpha + (end - alpha) * t
            if t == 1:
                client._entry_alpha = None
        if t < 1:
            qtile.call_later(1 / 60, step)

    step()


def close_window(manager):
    client = manager.current_window
    if not client or getattr(client, "_closing", False):
        return
    start, wid = monotonic(), client.wid
    alpha = getattr(client, "_entry_alpha", None)
    client._entry_alpha = None
    client._closing = True
    original = client.opacity if alpha is None else alpha

    def step():
        if manager.windows_map.get(wid) is not client:
            return
        t = progress(start, .085)
        if t < 1:
            client.opacity = original * (1 - t)
            manager.call_later(1 / 60, step)
        else:
            client.kill()
            # A client may refuse the close request, e.g. unsaved work.
            manager.call_later(.08, restore)

    def restore():
        if manager.windows_map.get(wid) is client:
            client.opacity = original
            client._closing = False

    step()
