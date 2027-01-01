"""Oakland and Berkeley landmarks. Heights are above the sea; plans and heights fitted to the 2021 lidar, colours by eye."""
import numpy as np
from landmarks import circle, landmark, rect
from models.civic import bays, inset
BUFF, BRICK, TRIM, COPPER, PANE = (196, 172, 136), (178, 140, 104), (216, 204, 180), (92, 140, 120), (70, 80, 90)
STONE, SHADE, SLATE = (222, 217, 205), (196, 190, 176), (128, 132, 134)
@landmark("tribune_tower", (-11339.7, -12178.3), 116.3)
def tribune_tower(m):
    g = 13.; low = lambda n: bays(BRICK, PANE, 3.5, [(1 + 4 * i, 3.4 + 4 * i, 1.7, 0) for i in range(n)], [(0, .8, TRIM)])
    m.prism(rect(-15.6, 15.6, -14, 14), g, 36, low(6), windows=True, roof=SLATE); m.prism(rect(-15.6, 13, -14, 14), 35, 41, low(1), windows=True, roof=SLATE); m.prism(rect(-15.6, 12.4, .6, 14), 40, 51.5, low(3), windows=True, roof=SLATE)
    T = rect(-15.6, 1.6, .6, 14); m.prism(T, g, 90, bays(BUFF, PANE, 3.4, [(3 + 3.9 * i, 5.4 + 3.9 * i, 1.6, 0) for i in range(19)], [(38, 38.8, TRIM), (68, 68.8, TRIM), (76, 77, TRIM)]), windows=True, roof=TRIM); m.prism(inset(T, -.6), 80.5, 81.6, TRIM); m.prism(inset(T, -.6), 89, 90.4, TRIM)
    c, d = -7.2, 7.4; m.prism(rect(c - 6.8, c + 6.8, d - 5.4, d + 5.4), 90, 104.5, COPPER, top=rect(c - 4, c + 4, d - 2.8, d + 2.8), roof=COPPER); m.box(c - 3.4, c + 3.4, d - 2.3, d + 2.3, 104, 109, bays(TRIM, PANE, 2, [(1, 3.8, 1.1, 1)]), roof=COPPER, windows=True); m.prism(circle(1.6, 12, c, d), 109, 112.5, COPPER, top=circle(.4, 12, c, d)); m.line([(c, 112, d), (c, 132, d)], .4, (210, 210, 205))
    for b, s in ((.6, -1), (14, 1)):                             # the clock faces, and the neon sign below them
        m.box(c - 2.4, c + 2.4, *sorted((b, b + s * .5)), 82.6, 87.4, (228, 226, 214)); m.box(c - .3, c + .3, *sorted((b, b + s * .8)), 84.6, 87, (40, 40, 40)); m.box(c - 5.6, c + 5.6, *sorted((b, b + s * .6)), 77.4, 79.6, (186, 48, 40))
@landmark("oakland_city_hall", (-11496., -12430.8), 116.4)
def oakland_city_hall(m):
    g = 12.8; win = lambda n, w=1.7: bays(STONE, PANE, 3.6, [(1.2 + 4 * i, 3.8 + 4 * i, w, 0) for i in range(n)])
    base = bays(STONE, PANE, 4.6, [(1, 5, 2.2, 1), (7, 13.6, 2.2, 0)], [(0, .8, SHADE), (5.8, 6.4, SHADE), (14.8, 15.5, SHADE)])
    for P in (rect(-29.1, 29.1, -24.2, 16.8), rect(-13, 10.6, 16, 24.7)): m.prism(P, g, 29.5, base, windows=True, roof=SLATE); m.prism(inset(P, -.7), 28.2, 29.2, SHADE)
    m.prism(rect(-17.8, 17, -21, 20.8), 29, 37.5, win(2), windows=True, roof=SLATE); T = rect(-18, 17.2, -17.8, 7.2); m.prism(T, 29, 77.5, win(12), windows=True, roof=SLATE); m.prism(inset(T, -1.1), 76.4, 78, SHADE, roof=SLATE); m.prism(inset(T, -.5), 40.5, 41.4, SHADE)
    a, b = -.5, -5.3; m.box(a - 11, a + 11, b - 7, b + 7, 77.5, 84.5, bays(STONE, PANE, 3.6, [(1.4, 5, 1.8, 0)]), roof=SHADE, windows=True); m.box(a - 6.2, a + 6.2, b - 5.4, b + 5.4, 84, 91, STONE, roof=SHADE)
    m.box(a - 5.2, a + 5.2, b - 5, b + 5, 91, 101, bays(STONE, PANE, 3.2, [(1, 7.6, 1.6, 1)], [(8.8, 9.4, SHADE)]), roof=SHADE)
    for r, y0, y1 in ((4.6, 101, 104.6), (4., 104.6, 107.4)): m.prism(circle(r, 16, a, b), y0, y1, STONE)
    m.prism(circle(3.6, 16, a, b), 107.4, 110.4, SHADE, top=circle(1.2, 16, a, b)); m.line([(a, 110, b), (a, 114, b)], .5, SHADE)
    for s in (-1, 1): m.box(a - 1.8, a + 1.8, *sorted((b + s * 5.4, b + s * 5.9)), 85.6, 89.2, (240, 238, 226)); m.box(*sorted((a + s * 6.2, a + s * 6.7)), b - 1.8, b + 1.8, 85.6, 89.2, (240, 238, 226))
def vesica(L, W, n=20):
    """The almond where two circles cross: half length L, half width W."""
    R = (L * L + W * W) / (2 * W); t = np.linspace(-1, 1, n + 1)[:-1] * np.arcsin(L / R); q = np.column_stack([R * np.sin(t), R * np.cos(t) - (R - W)]); return np.concatenate([q, -q])
@landmark("cathedral_of_christ_the_light", (-10661.3, -13014.), 70.)
def christ_the_light(m):
    def skin(u, y): return np.where(((y % 2.4) < .8)[:, None], (150, 168, 172), np.where((u % 4.6 < .7)[:, None], (176, 186, 186), (104, 128, 138)))
    m.prism(vesica(29.4, 22.4), 7.5, 13, (196, 192, 184), roof=(186, 182, 174)); m.prism(vesica(27.6, 21.2), 12.5, 45.5, skin, top=vesica(24.2, 17.), roof=(170, 184, 188), windows=True)
    m.prism(vesica(24.6, 17.4), 45, 46.4, (196, 204, 204), hollow=True); m.prism(vesica(22, 14.6), 41, 45, 0, cut=True); m.prism(vesica(22.4, 15), 40.6, 41.4, (150, 164, 168)); m.prism(vesica(14, 7.4), 41, 44.4, (168, 186, 192), top=vesica(9, 2.6), roof=(168, 186, 192))
@landmark("sather_tower", (-10195.3, -19866.8), 72.)
def sather_tower(m):
    s = 5.4; W = (214, 211, 202); D = (188, 185, 176); G = (92, 98, 102)
    m.box(-s - .6, s + .6, -s - .6, s + .6, 98, 103, D); m.box(-s, s, -s, s, 98, 163, lambda u, y: np.where(((abs(abs(u) - 2.) < .55) & (y > 7) & (y < 58) & (y % 6 < 3))[:, None], G, np.where((abs(abs(u) - s) < 1)[:, None], W, (206, 202, 192)))); m.box(-s - .5, s + .5, -s - .5, s + .5, 162.4, 163.6, D)
    m.box(-s, s, -s, s, 163.6, 171, bays(W, (52, 56, 60), 3.1, [(.8, 6.4, 1.9, 1)], [(6.8, 7.4, D)]), roof=D); m.prism(rect(-4.2, 4.2, -4.2, 4.2), 171, 187, W, top=rect(-.6, .6, -.6, .6), roof=W); m.box(-1, 1, -1, 1, 185, 188, (196, 170, 96)); m.line([(0, 187, 0), (0, 191.5, 0)], .5, (196, 170, 96))
    for a in (-1, 1):
        for b in (-1, 1): m.prism(rect(a * 4.7 - .8, a * 4.7 + .8, b * 4.7 - .8, b * 4.7 + .8), 171, 177, W, top=rect(a * 4.7 - .2, a * 4.7 + .2, b * 4.7 - .2, b * 4.7 + .2))
    for k in (-1, 1):
        for y in (156.8,): m.box(-2.6, 2.6, *sorted((k * s, k * (s + .5))), y, y + 5, (60, 64, 68)); m.box(*sorted((k * s, k * (s + .5))), -2.6, 2.6, y, y + 5, (60, 64, 68)); m.box(-1.2, 1.2, *sorted((k * s, k * (s + .8))), y + 2.2, y + 2.8, (214, 188, 110)); m.box(*sorted((k * s, k * (s + .8))), -1.2, 1.2, y + 2.2, y + 2.8, (214, 188, 110))
@landmark("oakland_arena", (-5365.5, -6304.), 0.)
def oakland_arena(m):
    n, r = 128, 65.3; bay = 2 * np.pi * r / 32; C = (206, 202, 192)
    def cross(u, y): f = (u % bay) / bay; h = np.clip((y - 1) / 19.5, 0, 1); return np.where(((abs(f - h) < .07) | (abs(1 - f - h) < .07) | (y > 20) | (y < 1))[:, None], C, (62, 74, 84))
    m.prism(circle(r, n), 11, 33.7, cross, roof=(222, 222, 218), windows=True); m.prism(circle(56.5, n), 30.8, 34.5, 0, cut=True); m.prism(circle(57, n), 30, 30.9, (228, 228, 224)); m.prism(circle(48, n), 28.8, 32, 0, cut=True); m.prism(circle(48.5, n), 28, 28.9, (206, 206, 202)); m.prism(circle(41.5, n), 28, 30.9, (228, 228, 224))
