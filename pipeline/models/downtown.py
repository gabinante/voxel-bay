"""Downtown towers. Outlines are read off survey.py's elevations; heights are above the sea, not the street."""
import numpy as np
from landmarks import circle, facade, landmark, rect
def squircle(h, a=0., b=0., p=4.6, n=56, hb=None):
    """A square with bulging sides and round corners, half as wide as h."""
    t = (np.arange(n) + .5) * 2 * np.pi / n; c, s = np.cos(t), np.sin(t); r = (abs(c) ** p + abs(s) ** p) ** (-1 / p); return np.column_stack([a + h * r * c, b + (hb or h) * r * s])
@landmark("salesforce_tower", (37.78978, -122.39693), 45, clear=5)
def salesforce(m):
    y = (4, 150, 170, 192, 213, 237, 255, 272, 287, 298, 315, 331.5); h = (26.9, 26.8, 26.4, 25.9, 25.2, 24.2, 23.2, 21.9, 20.4, 19.1, 16.9, 14.3); f = facade((226, 230, 234), (126, 150, 172), 4.42, 1.)
    for i in range(len(y) - 1):
        g = (lambda u, v, o=y[i] - 4: f(u, v + o)) if y[i] < 298 else facade((222, 227, 232), (170, 184, 198), 2., 1.)        # the crown is an open screen
        m.prism(squircle(h[i], 1.45, -.65), y[i], y[i + 1], g, top=squircle(h[i + 1], 1.45, -.65), windows=y[i] < 298, hollow=y[i] >= 298, roof=(120, 124, 128))
    m.prism(squircle(17.5, 1.45, -.65), 297, 298.5, (120, 124, 128)); m.box(-1, 4, -3.2, 1.8, 298, 330, (150, 156, 162))
@landmark("transamerica_pyramid", (37.79517, -122.40278), 82, clear=4)
def transamerica(m):
    a, b, W = .6, -.35, (224, 219, 207); half = lambda y: 23.3 - (y - 25) * .0912; sq = lambda h: rect(a - h, a + h, b - h, b + h)
    m.prism(sq(18), 5, 25, facade(W, (70, 76, 84), 4, 1), roof=W); m.prism(sq(28), 9, 10.5, W)
    m.prism(sq(half(25)), 25, 211, facade(W, (84, 88, 94), 3.95, 1.8, 2.2, 1.), top=sq(half(211)), roof=W, windows=True)
    for s in (1, -1): m.box(a - 3.7, a + 3.7, *sorted((b + s * 5, b + s * 13.6)), 128, 209, W)                                     # lift and stair shafts
    m.prism(sq(half(211)), 211, 264, facade((206, 206, 202), (186, 188, 188), 2.7, 1.2), top=sq(1.3), roof=W)
    for i in range(6):                                                                                                             # the zigzag of struts at the foot
        p, q = -28 + i * 56 / 6, -28 + (i + 1) * 56 / 6; k = 23.3 / 28
        for s in (1, -1):
            for u, v in ((p, (p + q) / 2 * k), (q, (p + q) / 2 * k)): m.line([(a + u, 10, b + s * 28), (a + v, 25, b + s * 23.3)], 1.2, W); m.line([(a + s * 28, 10, b + u), (a + s * 23.3, 25, b + v)], 1.2, W)
