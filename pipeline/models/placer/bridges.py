"""Placer County bridges. Heights are above the sea; fitted to the 2022 lidar, colours by eye."""
import numpy as np
from landmarks import landmark, rect
STEEL, DARK, ROAD, RAIL, STONE = (132, 156, 140), (112, 136, 122), (104, 104, 102), (176, 176, 170), (186, 182, 170)
A0, A1, PIERS, T, TOP = -304., 348., (-109., 153.), 7.5, 388.7                 # ends, piers, half the distance between the trusses, road
def low(a):
    """The truss's lower chord: 357 m at the piers, rising to 371 m away from them."""
    d = np.min([abs(np.asarray(a, float) - p) for p in PIERS], 0); return 371.2 - 14.4 * np.clip(1 - d / 131, 0, 1) ** 2
@landmark("foresthill_bridge", (-26119.6, 10864.6), -7.818, far="hang", region=rect(A0 + 2, A1 - 2, -14, 14))
def foresthill_bridge(m):
    """Auburn-Foresthill Bridge, 1973: 222 m above the river, the highest in California."""
    m.box(A0, A1, -11.5, 11.5, TOP - 1.2, TOP, ROAD); [m.box(A0, A1, *sorted((s * 11, s * 11.5)), TOP, TOP + 1.1, RAIL) for s in (1, -1)]
    x = np.concatenate([np.linspace(A0, PIERS[0], 17), np.linspace(*PIERS, 23)[1:], np.linspace(PIERS[1], A1, 17)[1:]]); y = low(x); h = TOP - 2.4
    for b in (-T, T):
        m.line(np.column_stack([x, y * 0 + h, y * 0 + b]), 1., STEEL); m.line(np.column_stack([x, y, y * 0 + b]), 1., STEEL)
        for i in range(len(x)):
            m.line([(x[i], h, b), (x[i], y[i], b)], .6, STEEL)
            if i < len(x) - 1: p, q = ((h, y[i + 1]), (y[i], h))[i % 2]; m.line([(x[i], p, b), (x[i + 1], q, b)], .7, STEEL)
    for i in range(len(x)):
        m.line([(x[i], h, -11), (x[i], h, 11)], .7, DARK); m.line([(x[i], y[i], -T), (x[i], y[i], T)], .6, DARK)
        if i < len(x) - 1: s = 1 if i % 2 else -1; m.line([(x[i], y[i], -s * T), (x[i + 1], y[i + 1], s * T)], .5, DARK)
        if i % 2 == 0: m.line([(x[i], y[i], -T), (x[i], h, T)], .5, DARK); m.line([(x[i], y[i], T), (x[i], h, -T)], .5, DARK)
    for p in PIERS:
        m.box(p - 9, p + 9, -14, 14, 226, 240, STONE); m.prism(rect(p - 6.7, p + 6.7, -9.4, 9.4), 239, 351, STONE, top=rect(p - 2.5, p + 2.5, -3.2, 3.2))
        m.prism(rect(p - 2.6, p + 2.6, -3.4, 3.4), 346, 351.5, STONE, top=rect(p - 2.6, p + 2.6, -9.5, 9.5)); m.box(p - 2.6, p + 2.6, -9.5, 9.5, 351, 355.6, STONE, roof=STONE)
    for a, s in ((A0, 1), (A1, -1)): m.box(*sorted((a, a + s * 5)), -11.5, 11.5, 366, TOP - 1, STONE)
