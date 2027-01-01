"""Auburn. Heights are above the sea; fitted to the 2022 lidar, colours by eye from 2024 photos."""
import numpy as np
from landmarks import circle, landmark, rect
CREAM, TAN, GRANITE, SLATE, PALE, GLASS = (214, 200, 172), (196, 172, 138), (168, 160, 148), (112, 118, 122), (214, 214, 206), (74, 80, 86)
@landmark("placer_county_courthouse", (-29400.7, 13729.8), 16.7)
def courthouse(m):
    """Placer County Courthouse, 1898: a Greek cross with a drum and dome over the middle."""
    g, eave = 375., 394.5
    def wall(u, y): return np.where((y < 4.4)[:, None], GRANITE, np.where(((abs((u % 3.4) - 1.7) < .65) & (((y > 5.6) & (y < 9)) | ((y > 11) & (y < 15.4))))[:, None], GLASS, np.where(((y > 9.6) & (y < 10.2) | (y > 17.4))[:, None], CREAM, TAN)))
    for P in (rect(-10.2, 10.2, -16.4, 16.4), rect(-17.6, 17.6, -6.4, 6.4)):
        a, b = P[:, 0].max(), P[:, 1].max(); m.prism(P, g, eave, wall, roof=SLATE, windows=True); m.prism(rect(-a - .6, a + .6, -b - .6, b + .6), eave - 1, eave, CREAM, roof=CREAM)
        m.prism(P, eave, 397.4, SLATE, top=rect(-max(a - 8, 2), max(a - 8, 2), -max(b - 8, 2), max(b - 8, 2)), roof=SLATE)
    for s in (-1, 1):                          # porches: columns and a pediment
        m.box(-5, 5, *sorted((s * 16.4, s * 19.4)), g, g + 4.4, GRANITE); m.box(-5, 5, *sorted((s * 16.4, s * 19)), g + 15.4, g + 17.6, CREAM, roof=SLATE); m.box(*sorted((s * 17.6, s * 20.4)), -4.4, 4.4, g, g + 4.4, GRANITE); m.box(*sorted((s * 17.6, s * 20)), -4.4, 4.4, g + 15.4, g + 17.6, CREAM, roof=SLATE)
        for q in (-4, -1.4, 1.4, 4): m.line([(q, g + 4.4, s * 18.4), (q, g + 15.4, s * 18.4)], .8, PALE); m.line([(s * 19.4, g + 4.4, q), (s * 19.4, g + 15.4, q)], .8, PALE)
    m.prism(circle(7.6, 8), 395, 399, CREAM, roof=SLATE); m.prism(circle(4.7, 24), 398, 405.6, lambda u, y: np.where(((u % 2.5 < 1.1) & (y > 1.6) & (y < 6))[:, None], GLASS, CREAM), windows=True)
    for t in np.arange(12) * np.pi / 6: m.line([(5.5 * np.cos(t), 399, 5.5 * np.sin(t)), (5.5 * np.cos(t), 404.6, 5.5 * np.sin(t))], .5, PALE)
    m.prism(circle(5.9, 32), 404.4, 405.8, PALE, roof=PALE); R = ((405.6, 5.1), (407.5, 4.5), (409, 3.7), (410.6, 2.9), (412, 1.8), (412.9, 1.1))
    for (y0, r0), (y1, r1) in zip(R[:-1], R[1:]): m.prism(circle(r0, 32), y0, y1, (176, 182, 182), top=circle(r1, 32), roof=(176, 182, 182))
    m.prism(circle(1.1, 12), 412.4, 415.4, PALE, roof=PALE); m.line([(0, 415, 0), (0, 417, 0)], .5, (190, 168, 104))
