"""Small line icons in a 24×24 coordinate system, independent of icon fonts."""

from math import pi

paths = {
    "SLIDERS": (
        "3 6 5 6",
        "9 6 21 6",
        "3 12 14 12",
        "18 12 21 12",
        "3 18 7 18",
        "11 18 21 18",
    ),
    "ALL": (
        "3 3 10 3 10 10 3 10 3 3",
        "14 3 21 3 21 10 14 10 14 3",
        "3 14 10 14 10 21 3 21 3 14",
        "14 14 21 14 21 21 14 21 14 14",
    ),

    "NET": ("12 19 12 19.3",),
    "BT": ("5 6 18 17 12 22 12 2 18 7 5 18",),
    "VOL": ("3 9 7 9 12 5 12 19 7 15 3 15 3 9",),
    "VPN": ("12 2 20 5 20 12 17 18 12 22 7 18 4 12 4 5 12 2", "9 12 11 14 15 10"),
    "BAT": ("2 6 20 6 20 18 2 18 2 6", "23 10 23 14", "6 10 15 10 15 14 6 14 6 10"),
    "SYS": ("2 13 7 13 10 4 14 20 17 13 22 13",),
    "REC": ("2 7 7 7 9 4 15 4 17 7 22 7 22 20 2 20 2 7",),
    "PWR": ("12 2 12 11",),
    "DATA": ("3 20 21 20", "6 16 6 20", "11 11 11 20", "16 6 16 20", "21 3 21 20"),
    "IME": ("3 12 21 12", "12 3 12 21"),
    "BRI": (
        "12 2 12 5",
        "12 19 12 22",
        "2 12 5 12",
        "19 12 22 12",
        "4.9 4.9 7.6 7.6",
        "16.3 4.9 19 7.6",
        "4.9 19.1 7.6 16.3",
        "16.3 19.1 19 16.4",
    ),
    "RAM": (
        "3 7 21 7 21 17 3 17 3 7",
        "6 10 6 14",
        "10 10 10 14",
        "14 10 14 14",
        "18 10 18 14",
    ),
}
arcs = {
    "SLIDERS": [(7, 6, 2, 0, 2), (16, 12, 2, 0, 2), (9, 18, 2, 0, 2)],

    "NET": [(12, 19, r, 1.25, 1.75) for r in (5, 10, 14)],
    "VOL": [(11, 12, r, -0.23, 0.23) for r in (6, 10)],
    "REC": [(12, 13, 4, 0, 2)],
    "PWR": [(12, 13, 8, -0.28, 1.28)],
    "IME": [(12, 12, 9, 0, 2)],
    "BRI": [(12, 12, 4, 0, 2)],
}


def icon(ctx, name, x, y, scale=1):
    ctx.save()
    ctx.translate(x - 12 * scale, y - 12 * scale)
    ctx.scale(scale, scale)
    if name in solids:
        ctx.set_fill_rule(1)
        for points in solids[name]:
            ctx.move_to(*points[0])
            for point in points[1:]:
                ctx.line_to(*point)
            ctx.close_path()
        if name == "WIN":
            for r in (7.5, 4):
                ctx.new_sub_path()
                ctx.arc(10, 10, r, 0, 2 * pi)
        ctx.fill()
        ctx.restore()
        return
    ctx.set_line_width(2.2)
    ctx.set_line_cap(1)
    ctx.set_line_join(1)
    for line in paths[name]:
        coords = iter(map(float, line.split()))
        ctx.move_to(next(coords), next(coords))
        for point in zip(coords, coords):
            ctx.line_to(*point)
    for cx, cy, r, a, b in arcs.get(name, []):
        ctx.new_sub_path()
        ctx.arc(cx, cy, r, a * pi, b * pi)
    ctx.stroke()
    ctx.restore()


paths.update(
    {
        "KEY": (
            "2 5 22 5 22 19 2 19 2 5",
            "6 10 6.1 10",
            "10 10 10.1 10",
            "14 10 14.1 10",
            "18 10 18.1 10",
            "8 15 16 15",
        ),
        "APP": ("3 4 21 4 21 20 3 20 3 4", "3 9 21 9"),
        "CLI": ("4 5 11 12 4 19", "13 19 21 19"),
    }
)

# Converted from zzzUI src/components/zero/icons (MIT, see LICENSE.zzzUI).
solids = {
 "WIN": [[(15, 18), (18, 15), (22, 19), (19, 22)]],
 "NEXT": [[(7, 2), (7, 7), (12, 12), (7, 17), (7, 22), (17, 12)]],
 "CLIP": [[(8, 2), (22, 2), (22, 16), (19, 16), (19, 5), (8, 5)], [(2, 8), (16, 8), (16, 22), (2, 22)]],
 "CPU": [[(7, 5), (17, 5), (18, 6), (18, 18), (17, 19), (7, 19), (6, 18), (6, 6)], [(10, 10), (15, 10), (14, 14), (9, 14)]] + [[(x, y), (x + 3, y), (x + 3, y + 3), (x, y + 3)] for x in (3, 18) for y in (7, 14)],
 "CELL": [[(6, 6), (20, 6), (17, 18), (3, 18)], [(13, 10), (16, 10), (15, 14), (12, 14)], [(19, 10), (21.5, 10), (20.5, 14), (18, 14)]],
}
