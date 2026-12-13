from math import ceil, sqrt


def cell(index, count, width, height, landscape=None):
    """Return a tile inside the usable screen, distributing rounding at edges."""
    if landscape is None:
        landscape = width >= height
    if count == 3 and landscape:
        split = width * 7 // 12
        if not index:
            return 0, 0, split, height
        y = (index - 1) * height // 2
        return split, y, width - split, index * height // 2 - y
    cols = ceil(sqrt(count)) if landscape else max(1, int(sqrt(count)))
    rows = ceil(count / cols)
    row, col = divmod(index, cols)
    n = min(cols, count - row * cols)
    x, y = col * width // n, row * height // rows
    return x, y, (col + 1) * width // n - x, (row + 1) * height // rows - y
