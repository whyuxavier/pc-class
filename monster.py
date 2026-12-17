"""Піксельні монстрики з тестів ІТ-Майстерні (apps/mood). Тут вони дрімають на заблокованому екрані."""

import math
import random

SIZE = 36
INK, WHITE = "#3b3450", "#ffffff"
# основний, тінь, світло, тло
COLORS = [("#f08a7c", "#d0685f", "#ffb3a6", "#d9ecff"), ("#f7b07a", "#da8a55", "#ffd2a8", "#dff3ea"),
          ("#f5d35f", "#d6ab3c", "#ffeb9c", "#e6dcff"), ("#7fd0a0", "#56aa7d", "#b1ebc6", "#ffe9d6"),
          ("#78b8ec", "#5290cb", "#b0daff", "#fdeecb"), ("#ad93e6", "#8569c4", "#d3c2fb", "#dff3ea"),
          ("#f29bc0", "#cf709b", "#ffc6dd", "#d9ecff"), ("#a9a7ba", "#807e95", "#cfcddc", "#ffe9d6")]


def _round(x):
    return math.floor(x + 0.5)


def _ellipse(cy, rx, ry):
    def half(y):
        d = 1 - ((y - cy) / ry) ** 2
        return 0 if d <= 0 else _round(rx * math.sqrt(d))
    return half


_low = _ellipse(22, 11.4, 10)
_dome = _ellipse(20.5, 10.4, 10)
# верх, низ, рядок очей, півширина, чи привид
SHAPES = [
    (12, 31, 20, _ellipse(21.5, 11.4, 10), False),
    (12, 31, 19, lambda y: 9 if y in (12, 31) else 10 if y in (13, 30) else 11, False),
    (8, 31, 21, lambda y: _round(1 + 10 * max(0, (y - 7) / 15) ** .85) if y < 22 else _low(y), False),
    (11, 31, 19, lambda y: _dome(y) if y < 20 else 10, True),
    (10, 31, 17, lambda y: 4 if y == 10 else 6 if y in (11, 31) else 7, False),
    (15, 31, 21, _ellipse(23, 14.4, 8.6), False),
]
MOUTHS = [0, 2, 3, 4]         # усмішка, рівний, хвилястий, «о»
EXTRAS = [0, 1, 2, 4, 5, 6, 7]  # без темних окулярів: за ними не видно, що він спить


def sleepy(rng=random):
    """Випадковий монстрик: форма, колір, рот, роги чи вуха, річ."""
    return {"s": rng.randrange(6), "c": rng.randrange(8), "m": rng.choice(MOUTHS), "t": rng.randrange(6),
            "a": rng.choice(EXTRAS)}


def paint(o):
    """→ SIZE×SIZE кольорів або None."""
    buf = [[None] * SIZE for _ in range(SIZE)]
    top, bottom, f, half, ghost = SHAPES[o["s"]]
    main, dark, light, _bg = COLORS[o["c"]]

    def put(x, y, c):
        if 0 <= x < SIZE and 0 <= y < SIZE:
            buf[y][x] = c

    def mir(k, y, c):  # k — відстань від осі
        put(17 - k, y, c)
        put(18 + k, y, c)

    def inside(x, y):
        if not top <= y <= bottom:
            return False
        k = 17 - x if x < 18 else x - 18
        return k < half(y) and not (ghost and y > 29 and k in (2, 3, 7, 8))

    def surf(k):
        return next((y for y in range(top, bottom + 1) if half(y) > k), top)

    def layer(cells):
        taken = {(x, y) for x, y, _ in cells}
        for x, y, _ in cells:
            for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if (x + a, y + b) not in taken:
                    put(x + a, y + b, INK)
        for cell in cells:
            put(*cell)

    def both(cells):
        return [c for k, y, col in cells for c in ((17 - k, y, col), (18 + k, y, col))]

    # роги, вуха, антени, гребінь
    if o["t"] == 1:
        y = surf(7)
        a, b = "#fff3cf", "#f3d79a"
        layer(both([(5, y, a), (6, y, a), (7, y, b), (6, y - 1, a), (7, y - 1, b), (7, y - 2, a), (8, y - 2, b),
                    (8, y - 3, a), (6, y + 1, main), (7, y + 1, main)]))
    elif o["t"] == 2:
        y = surf(5)
        layer(both([(k, y - 4 + i, "#ffc6dd" if i > 1 and k == 6 else main)
                    for i in range(6) for k in range(6 - (i + 1) // 2, 7 + i // 2)]))
    elif o["t"] == 3:
        y = surf(4)
        layer(both([(k, y + i, "#ffc6dd" if k == 4 and i > -7 else main)
                    for i in range(-8, 3) for k in range(3, 6) if not (i == -8 and k != 4)]))
    elif o["t"] == 4:
        y = surf(4)
        for k, j in ((4, 0), (4, -1), (4, -2), (5, -3), (5, -4)):
            mir(k, y + j, INK)
        layer(both([(5, y - 6, "#ffeb9c"), (6, y - 6, "#f5d35f"), (5, y - 5, "#f5d35f"), (6, y - 5, "#f5d35f")]))
    elif o["t"] == 5:
        layer(both([(k, surf(k) + i, "#8fe0d0" if k % 2 else "#5fc2b0")
                    for k, h in enumerate((6, 4, 5, 2, 3)) for i in range(-h, 2)]))

    # тіло
    body = []
    for y in range(SIZE):
        for x in range(SIZE):
            if inside(x, y):
                if not inside(x + 2, y) or not inside(x, y + 2):
                    c = dark
                elif (not inside(x - 2, y) and y < f + 2) or (not inside(x - 1, y - 2) and x < 18):
                    c = light
                else:
                    c = main
                body.append((x, y, c))
    if not ghost:
        layer(both([(3, 32, dark), (4, 32, dark), (5, 32, dark)]))
    layer(body)

    # заплющені очі
    for k in range(2, 6):
        mir(k, f - 2, dark)
        mir(k, f - 1, dark)
        mir(k, f, INK)

    # рот
    y = f + 4
    if o["m"] == 0:
        for k, j in ((3, 0), (2, 1), (1, 1), (0, 1)):
            mir(k, y + j, INK)
    elif o["m"] == 2:
        for k in (2, 1, 0):
            mir(k, y + 1, INK)
    elif o["m"] == 3:
        for i, j in enumerate((0, 1, 1, 0, 0, 1, 1, 0)):
            put(14 + i, y + j, INK)
    elif o["m"] == 4:
        for k, j, c in ((0, 0, INK), (1, 1, INK), (1, 2, INK), (0, 3, INK), (0, 1, "#b9485a"), (0, 2, "#b9485a")):
            mir(k, y + j, c)

    # речі
    if o["a"] == 1:  # навушники
        band = [(x, j, "#5b5475") for j in range(f - 1) for x in range(SIZE) if not inside(x, j)
                and any(inside(x + a, j + q) for a in (-1, 0, 1) for q in (-1, 0, 1))]
        layer(band)
        h = half(f)
        layer(both([(k, j, "#d0685f" if k == h + 1 else "#f08a7c")
                    for j in range(f - 2, f + 3) for k in range(h - 1, h + 2)]))
    elif o["a"] == 2:  # окуляри
        for j in range(f - 3, f + 3):
            for k in range(1, 7):
                edge_y, edge_x = j in (f - 3, f + 2), k in (1, 6)
                if edge_y != edge_x:
                    mir(k, j, "#c2506a")
        mir(0, f - 1, "#c2506a")
        for k in range(7, half(f)):
            mir(k, f - 1, "#c2506a")
    elif o["a"] == 4:  # шапка
        r = f - 5
        layer(both([(k, j, "#4f86bb" if math.fmod(j - top, 4) > 1 else "#6fa8dc")
                    for j in range(top - 1, r) for k in range(max(half(max(j, top)), 3))]))
        layer(both([(k, j, WHITE if k % 2 else "#dfe9f5") for j in (r, r + 1) for k in range(half(r + 1) + 1)]))
        layer(both([(0, top - 4, WHITE), (0, top - 3, WHITE), (0, top - 2, "#dfe9f5"), (1, top - 3, WHITE),
                    (1, top - 2, "#dfe9f5")]))
    elif o["a"] == 5:  # корона
        q = surf(4)
        layer(both([(k, j, "#d6ab3c" if j == q else "#ffd95a") for j in range(q - 3, q + 1) for k in range(6)
                    if j > q - 2 or (j == q - 2 and k != 2) or (j == q - 3 and k in (0, 5))]
                   + [(0, q - 4, "#ffeb9c")]))
        mir(0, q - 1, "#f0708a")
        mir(3, q - 1, "#78b8ec")
    elif o["a"] == 6:  # метелик
        q, m = min(f + 10, 30), "#e0607c"
        layer(both([(0, q, "#a83c55"), (0, q + 1, "#a83c55"), (1, q, m), (1, q + 1, m), (2, q - 1, m), (2, q, m),
                    (2, q + 1, m), (2, q + 2, m), (3, q - 1, m), (3, q, "#f08a9a"), (3, q + 1, m), (3, q + 2, m)]))
    elif o["a"] == 7:  # шарф
        q, m = min(f + 8, 28), "#e0607c"
        cells = []
        for j in (q, q + 1):
            for k in range(half(j) + 1):
                c = WHITE if (k >> 1) % 2 else m
                cells += [(17 - k, j, c), (18 + k, j, c)]
        layer(cells)
        layer([(x, j, m if (j - q) % 2 else WHITE) for j in range(q + 1, q + 6) for x in range(22, 25)])
    return buf


def background(o):
    return COLORS[o["c"]][3]


def shade(color, k=0.86):
    """Тінь під монстриком: те саме тло, трохи темніше."""
    return "#" + "".join(f"{int(int(color[i:i + 2], 16) * k):02x}" for i in (1, 3, 5))


Z = ("####", "..#.", ".#..", "####")
