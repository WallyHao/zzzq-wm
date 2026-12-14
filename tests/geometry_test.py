from datetime import date, datetime
from itertools import combinations
from types import SimpleNamespace

from geometry import WINDOW_GAP, column, scroll_start, inset, reserved, spacing, overview_rows, viewport
from periods import periods, shift

assert shift(date(2024, 1, 31), 1) == date(2024, 2, 29)
assert shift(date(2025, 3, 31), -1) == date(2025, 2, 28)
assert shift(date(2026, 12, 13), 1) == date(2027, 1, 13)

for n in range(1, 33):
    first = 0
    for focus in [*range(n), *reversed(range(n))]:
        previous = first
        first = scroll_start(n, focus, first)
        assert first <= focus < first + 2
        assert 0 <= first <= max(0, n - 2)
        if previous <= focus < previous + 2:
            assert previous == first


for height in (300, 470, 780):
    for n in (0, 1, 6, 7, 8, 20):
        offset = 0
        for i in [*range(n), n, -1]:
            selected, offset, count, step = viewport(n, i, offset, height)
            assert count == 7 and step == min(height // 7, 96)
            assert offset <= selected < offset + count
            if i == n:
                assert selected == max(0, n - 1) and offset == max(0, n - 7)
            if i == -1:
                assert selected == offset == 0


for width, height in [(1280, 720), (936, 1024), (1600, 960), (1920, 1044)]:
    pad = spacing(width)[0]
    base = reserved(width)
    screen = SimpleNamespace(width=width, dx=base, dy=0, dwidth=width-base, dheight=height)
    for count in (1, 2, 3, 7):
        frames = []
        for i in range(min(2, count)):
            x, y, w, h = column(i, count, screen.dwidth, height, pad)
            frames.append(inset(screen, base + x, y, w, h))
        assert min(f[0] for f in frames) == base
        assert max(x + w for x, _, w, _ in frames) == width - pad
        assert min(f[1] for f in frames) == pad
        assert max(y + h for _, y, _, h in frames) == height - pad
        for (x,y,w,h), (a,b,c,d) in combinations(frames, 2):
            assert w == c and h == d
            assert max(a-x-w, b-y-h, x-a-c, y-b-d) >= WINDOW_GAP

assert dict(periods(datetime(2024, 1, 1))) == dict(DAY=0, MONTH=0, YEAR=0)
assert dict(periods(datetime(2024, 2, 29, 12))) == dict(DAY=.5, MONTH=28.5/29, YEAR=59.5/366)
assert dict(periods(datetime(2023, 3, 1))) == dict(DAY=0, MONTH=0, YEAR=59/365)
assert dict(periods(datetime(2024, 12, 31, 23, 59, 59)))["YEAR"] > .99999


for width in (480, 836, 1200, 1810):
    for count in (0, 1, 2, 3, 10, 30):
        for focus in range(count):
            tiles = overview_rows(width, 720, count, focus)
            assert len(tiles) == min(2, count)
            assert all(abs(w - width*h/720) <= 1 for _, _, _, w, h in tiles)
            assert any(i == focus for i, *_ in tiles)
            assert all(0 <= x < x+w <= width and 0 < y < y+h < 720 for _, x, y, w, h in tiles)
            assert all(a[2]+a[4] < b[2] for a, b in zip(tiles, tiles[1:]))
assert not overview_rows(1200, 720, 0, 0)
