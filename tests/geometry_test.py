from itertools import combinations

from geometry import cell

for w, h in [(1920, 1080), (1079, 1921), (801, 721), (764, 720)]:
    for n in range(1, 33):
        tiles = [cell(i, n, w, h) for i in range(n)]
        assert sum(a * b for x, y, a, b in tiles) == w * h
        for x, y, a, b in tiles:
            assert 0 <= x < x + a <= w and 0 <= y < y + b <= h
        for (x, y, a, b), (p, q, c, d) in combinations(tiles, 2):
            assert x + a <= p or p + c <= x or y + b <= q or q + d <= y
assert cell(0, 3, 1200, 800) == (0, 0, 700, 800)
assert cell(0, 3, 704, 720, landscape=True) == (0, 0, 410, 720)
