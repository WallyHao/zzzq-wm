def scroll_start(count, focus, first):
    """Pan just enough to reveal the focus, including after a removal."""
    return max(0, min(count - 2, focus, max(first, focus - 1)))


def column(index, count, width, height, pad):
    """Compensate for inset's right padding so panning keeps client sizes."""
    if count == 1:
        return 0, 0, width, height
    split = (width - pad) // 2
    return (0, 0, split, height) if index == 0 else (width - pad - split, 0, split + pad, height)


def viewport(total, selected, offset, height):
    """Clamp navigation independently of the list's content and page type."""
    count = min(7, max(1, height // 38))
    step = min(96, height // count)
    selected = min(max(0, selected), max(0, total - 1))
    offset = max(0, selected - count + 1, min(offset, selected, total - count))
    return selected, offset, count, step


PANEL_INSET = 16
COMPONENT_GAP = 16
RAIL_GAP = 12
WINDOW_GAP = 10


def spacing(screen_width):
    return max(10, min(16, screen_width // 100)), max(54, min(66, round(screen_width * .043)))


def reserved(screen_width):
    pad, rail = spacing(screen_width)
    return pad + rail + RAIL_GAP


def inset(screen, x, y, w, h):
    pad, _ = spacing(screen.width)
    gap = min(WINDOW_GAP // 2, w // 5, h // 5)
    left = 0 if x == screen.dx else gap
    right = min(pad, w // 5) if x + w == screen.dx + screen.dwidth else gap
    top = min(pad, h // 5) if y == screen.dy else gap
    bottom = min(pad, h // 5) if y + h == screen.dy + screen.dheight else gap
    return x + left, y + top, w - left - right, h - top - bottom


def overview_rows(width, height, count, focus):
    """Stack scaled workspace canvases with identical aspect ratios."""
    n = min(2, count)
    if not n:
        return []
    gap = min(24, height // 32)
    h = (height - (n + 1) * gap) // n
    w = h * width // height
    first = max(0, min(count - n, focus))
    return [(first + i, (width - w) // 2, gap + i * (gap + h), w, h)
            for i in range(n)]
