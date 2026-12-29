"""San Francisco's waterfront and hills: Sutro Tower, Coit Tower, the Ferry Building, Alcatraz and the Mission Creek drawbridges.
Shapes are read off the lidar in each model's frame; heights are above the sea."""
import numpy as np
from landmarks import circle, landmark, rect
def arches(wall, glass, bay, wide, rows, off=0.):
    """A wall with an arched opening `wide` across in every bay: rows of (foot, springing) heights above the wall's foot."""
    w, g = np.array(wall), np.array(glass)
    def f(u, y):
        d = abs((u + off) % bay - bay / 2); o = np.zeros(len(u), bool)
        for lo, hi in rows: o |= (y > lo) & (d < wide / 2) & (y < hi + np.sqrt(np.maximum((wide / 2) ** 2 - d ** 2, 0)))
        return np.where(o[:, None], g, w)
    return f
# --- Sutro Tower ------------------------------------------------------------------------------------------------------
RED, PALE = (176, 78, 60), (218, 212, 204); FOOT, TIP = 254.7, 552.
band = lambda y: RED if int((y - FOOT) / (TIP - FOOT) * 7) % 2 == 0 else PALE                                              # seven bands, red at both ends
def leg(k, y):
    """Where the middle of leg k is at height y: in to the waist, out again to the arms, then upright. The survey files the upper half as noise (class 7 and 18), but it is there."""
    y = min(y, 492.); foot, waist = (((-29.4, -4.1), (-13.2, -3.8)), ((10.7, 18.8), (2.3, 5.6)), ((10.6, -27.0), (2.0, -13.3)))[k]; t = (y - FOOT) / (424 - FOOT); p = np.array(foot) + (np.array(waist) - foot) * min(t, 1)
    if y > 424: d = np.array(waist) - (-3., -3.8); p = p + d / np.hypot(*d) * (y - 424) * .1
    return p
@landmark("sutro_tower", (37.7552, -122.4528), 0, far="hang", region=np.array([[-32, -7], [-32, 1], [4, 23.5], [14, 23.5], [14, -20], [21, -26], [18, -31.5], [8, -31.5], [-4.5, -25], [-13, -18.5], [-22, -11.5]], float))
def sutro(m):
    P = lambda k, y: (*leg(k, y)[:1], y, *leg(k, y)[1:]); cuts = [FOOT + (TIP - FOOT) * i / 7 for i in range(8)]
    ys = sorted({FOOT - 2, 424., 492., *cuts[1:-1], *np.arange(260, 545, 12.)})
    for k in range(3):
        for a, b in zip(ys, ys[1:] + [None]):
            if b is None or a >= 492: continue
            w = lambda y: 1.75 - .45 * min((y - FOOT) / 170, 1); sq = lambda y: leg(k, y) + rect(-w(y), w(y), -w(y), w(y)); m.prism(sq(a), a, b, band((a + b) / 2), top=sq(b))
        top = (552, 547, 550)[k]; p = leg(k, 492); s = sorted({492., 516., float(top), *[c for c in cuts if 492 < c < top]})
        for a, b in zip(s, s[1:]): m.line([(p[0], a, p[1]), (p[0], b, p[1])], 1.5 if b <= 516 else .8, band((a + b) / 2))
        for a in np.arange(496, 514, 5.): m.line([(p[0] - 1.2, a, p[1]), (p[0] + 1.2, a, p[1])], .5, PALE)                    # antenna panels
    for i, j in ((0, 1), (1, 2), (2, 0)):
        for y0, y1 in ((306.5, 311.9), (366.4, 371.6), (419.8, 425.)):                                                       # the clad cross trusses
            p, q = leg(i, y0), leg(j, y0); d = (q - p) / np.hypot(*(q - p)); n = np.array([-d[1], d[0]]) * 1.4; Q = [p + n, q + n, q - n, p - n]; m.prism(Q, y0, y1, band(y0 + 2)); m.prism([v + (v - (p + q) / 2) * 0 for v in Q], y1 - .6, y1, (150, 146, 142))
        for lo, hi in ((FOOT + 2, 306.5), (312, 366.4), (371.6, 419.8), (425, 450.5), (455, 482.5)): m.line([P(i, lo), P(j, hi)], .5, (166, 120, 108)); m.line([P(j, lo), P(i, hi)], .5, (166, 120, 108))         # stays
        for y0, h, out in ((450.7, 4., 0), (482.8, 4.2, 11.5)):                                                 # the open arms, the upper ones reaching past the masts
            p, q = leg(i, y0), leg(j, y0); d = (q - p) / np.hypot(*(q - p)); p, q = p - d * out, q + d * out; n = np.array([-d[1], d[0]]) * .9; c = band(y0 + 1); N = int(np.hypot(*(q - p)) / 3.2); x = [p + (q - p) * t for t in np.linspace(0, 1, N + 1)]
            for s, e in ((n, 0), (-n, 0), (n * 0, h)): m.line([(*(p + s)[:1], y0 + e, *(p + s)[1:]), (*(q + s)[:1], y0 + e, *(q + s)[1:])], .7, c)
            for u, (v, w) in enumerate(zip(x, x[1:])): a, b = (0, h) if u % 2 else (h, 0); [m.line([(v[0] + s[0] * (a == 0), y0 + a, v[1] + s[1] * (a == 0)), (w[0] + s[0] * (b == 0), y0 + b, w[1] + s[1] * (b == 0))], .5, c) for s in (n, -n)]
        for y0, y1 in ((512, 487),): p, q = leg(i, 492), leg(j, 492); d = (q - p) / np.hypot(*(q - p)) * 11.5; m.line([(p[0], y0, p[1]), (p[0] - d[0], y1, p[1] - d[1])], .5, (150, 140, 136)); m.line([(q[0], y0, q[1]), (q[0] + d[0], y1, q[1] + d[1])], .5, (150, 140, 136))
    m.line([(-2.5, 371, -3.8), (-2.5, 420, -3.8)], 1.2, (190, 184, 178)); m.line([(-4, 256, -3.8), (-4, 307, -3.8)], 1.2, (190, 184, 178))
    m.prism([[8, 15.5], [14, 15.5], [14, 23], [8, 23], [6.6, 19.3]], 253, 268, (196, 190, 180), roof=(120, 120, 120))                                               # end of the transmitter building, round the south-east leg
# --- Coit Tower -------------------------------------------------------------------------------------------------------
@landmark("coit_tower", (37.8024, -122.4058), 38, clear=1)
def coit(m):
    a, b, W, S = .17, 3.57, (226, 220, 206), (202, 195, 180); ring = lambda r, n=72: circle(r, n, a, b); rot = lambda P, d: (np.asarray(P, float) @ [[np.cos(d), np.sin(d)], [-np.sin(d), np.cos(d)]]) + [a, b]
    win = lambda u, y: np.where((((u % 5.8) < 1.6) & (y > 4.4) & (y < 7.2))[:, None], (96, 104, 110), W)
    m.prism(ring(11.2), 87, 95.6, win, roof=(176, 158, 144)); m.prism(ring(11.2), 95.6, 96.8, W, hollow=True); m.prism([[-6, -6], [-2.5, -2], [-7.2, 1.8], [-10.8, -1.6]], 87, 98, W)
    sq = np.array([[-.5, -4.3], [8.4, 3], [1.5, 12], [-7.5, 4.7]]); m.prism(sq, 90, 99.6, W)
    flute = lambda u, y: np.where((((u % 1.38) < .5) | (y % 9.6 < .3))[:, None], S, W)
    m.prism(ring(5.6), 99.6, 128.4, flute, top=ring(5.2)); m.prism(ring(5.35), 128.4, 130.2, W); m.prism(ring(3.4), 130, 137, (104, 104, 102))
    for t in np.arange(10) * np.pi / 5 + .15: m.prism(rot([[3.4, -.85], [4.95, -.85], [4.95, .85], [3.4, .85]], t), 130, 136, W)                                      # the open loggia
    for t in np.arange(10) * np.pi / 5 + .15 + np.pi / 10: m.prism(rot([[4.2, -1.1], [4.95, -1.1], [4.95, 1.1], [4.2, 1.1]], t), 135, 136, W)
    port = lambda u, y: np.where((((u % 1.55) < .7) & (y > 1.2) & (y < 2.6))[:, None], (92, 96, 100), W)
    m.prism(ring(4.95), 136, 139.6, port); m.prism(ring(5.1), 139, 139.6, S); m.prism(ring(4.3), 139.6, 143.3, arches(W, (120, 122, 122), 2.7, 1.2, [(.5, 1.8)]), hollow=True)
# --- The Ferry Building -------------------------------------------------------------------------------------------------
@landmark("ferry_building", (37.7955, -122.3937), 54)
def ferry(m):
    W, D, R, T = (186, 181, 169), (88, 96, 104), (92, 95, 101), (208, 204, 194); A0, A1 = -90., 113.; r = m.r
    prof = np.array([(-49.6, 12), (-46.7, 12), (-46.6, 17), (-44.5, 16.8), (-41.8, 17.9), (-38, 16.6), (-29.5, 20), (-22.2, 16.9), (-22.1, 19), (-15, 21.8), (-7.9, 18.8), (-7.8, 16.8), (-3.9, 18.4), (0, 16.8), (.1, 17.4), (1.4, 17.4)]); q = np.arange(round(-49.5 / r), round(1.5 / r)) * r
    for b in q:                                                                                                                 # the long roof: three naves side by side
        y = np.interp(b + r / 2, *prof.T); c = (168, 178, 182) if -17.5 < b < -12.5 else R; m.box(A0, A1, b, b + r, 3, y, c)
        for a in (A0, A1 - r): m.box(a, a + r, b, b + r, 3, y, W)
    m.box(-38, 32, -17.5, -12.5, 21, 22.5, (150, 160, 166)); m.box(-38, 32, -15.6, -14.4, 22.5, 23, (150, 160, 166))
    m.box(A0, A1, .4, 1.6, 3, 17.4, arches(W, D, 9.2, 6.2, [(0, 3.2), (6.2, 8.8)], off=2.3), windows=True); m.box(A0 - .4, A1 + .4, .4, 2.2, 16.6, 17.5, T); m.box(A0, A1, .4, 1.9, 8.2, 8.7, T)
    m.box(A0, A1, -49.6, -49, 3, 12, arches(W, D, 7.6, 5, [(0, 4.6)])); m.box(A0, A1, -46.8, -46.2, 12, 17, arches(W, D, 7.6, 5, [(.6, 1.4)]), windows=True); m.box(A0, A1, -49.6, -46.8, 11.6, 12.1, R)
    for a in (A0, A1 - .6): m.box(a, a + .6, -46.8, 1.6, 3, 15.8, arches(W, D, 8, 5, [(0, 3.4), (6.2, 8.4)]), windows=True)
    m.box(-11.3, 33, 1.4, 10.2, 3, 18.9, arches(W, D, 9.2, 6, [(0, 3.4), (6.2, 8.8)], off=0), roof=R, windows=True); m.box(-12, 33.6, 1.4, 10.9, 16.6, 17.6, T); m.box(-11.3, 33, 1.4, 10.4, 8.2, 8.7, T)          # the entrance pavilion
    for a in np.arange(-11.3 + 4.4 - 4.6, 34, 9.2): m.box(a - .5, a + .5, 10, 10.9, 3, 16.6, T)
    m.box(-11.3, 33, 9.6, 10.2, 18.9, 19.6, T); m.box(3, 19.4, 1.4, 9, 18.9, 21, W); m.box(33.6, 39, 2.4, 7, 3, 23.8, (196, 194, 188))
    a, b = 11.1, -3.6; half = lambda h, x=0.: rect(a - h - x, a + h + x, b - h + .5, b + h - .5)                                          # the clock tower
    m.prism(half(7.2), 16, 45, lambda u, y: np.where((((y - .4) % 2 < .5) | (abs(u) > 5.2))[:, None], T, np.where(((abs(u) < 2.2) & (y > 8) & (y < 26) & (u % 1.5 < .8))[:, None], (112, 118, 122), (190, 186, 176))))
    m.prism(half(7.5), 45, 46, T); m.prism(half(7.2), 46, 54, T); m.prism(half(7.8), 54, 55, T); m.prism(half(7.3), 55, 57, arches(T, (120, 124, 126), 2.1, 1.1, [(.3, 1.)])); m.prism(half(7.6), 57, 58.6, T, top=half(7.2))
    m.prism(half(5.6), 58.6, 60.5, T)
    for u in range(4):                                                                                                                   # the four dials
        s, n = ((0, 1), (1, 0), (0, -1), (-1, 0))[u], .5; d = np.arange(-3.4, 3.41, r / 2); X, Y = np.meshgrid(d, d); k = np.hypot(X, Y) < 3.4; X, Y = X[k], Y[k]; f = (7.2 if s[0] else 6.7) + r / 2
        rim = np.hypot(X, Y) > 2.8; hand = (abs(X) < .3) & (Y > -.3) & (Y < 2.5) | (abs(Y) < .3) & (X * (s[0] - s[1] or 1) > -.3) & (X < 1.9) & (X > -1.9); c = np.where((rim | hand)[:, None], (54, 56, 58), (236, 234, 224)); P = np.column_stack([a + s[0] * f + (s[1] != 0) * X, b + s[1] * f + (s[0] != 0) * X]); w = m.out(P)
        m.put(np.floor(np.column_stack([w[:, 0], 50 + Y, w[:, 1]]) / r).astype(int), c)
    m.prism(circle(3.2, 32, a, b), 60, 69.6, (120, 122, 122)); [m.box(a + x * 3.7 - .7, a + x * 3.7 + .7, b + z * 3.7 - .7, b + z * 3.7 + .7, 60.5, 66.5, T) for x in (-1, -.33, .33, 1) for z in (-1, -.33, .33, 1) if max(abs(x), abs(z)) == 1]      # columns of the belfry
    m.prism(rect(a - 4.5, a + 4.5, b - 4.4, b + 4.4), 66.5, 69.6, T); m.prism(circle(3.7, 24, a, b), 69.6, 71.6, T); m.prism(circle(2.6, 24, a, b), 71.6, 74, arches(T, (120, 124, 126), 2.4, 1.2, [(.2, 1.)])); m.prism(circle(3., 24, a, b), 74, 74.6, T); m.prism(circle(2.6, 24, a, b), 74.6, 77, (172, 174, 168), top=circle(.6, 24, a, b))
    m.line([(a, 77, b), (a, 83, b)], .5, (190, 190, 186)); m.box(a + .3, a + 2.6, b - .25, b + .25, 80.6, 82.4, (150, 70, 70))
# --- Alcatraz -----------------------------------------------------------------------------------------------------------
ALCATRAZ = (37.8267, -122.4230), 46.7
@landmark("alcatraz_cellhouse", *ALCATRAZ, clear=1)
def cellhouse(m):
    W, G, R, S = (204, 194, 170), (96, 106, 108), (146, 144, 138), (58, 66, 84)
    for a0, a1, b0, b1, y0, roof in ((-61.6, -55.4, -15.2, 3.4, 31, 50.8), (-55.5, -10, -15.4, 6.9, 31, 50.6), (-10, 39.4, -21.2, 19.2, 34, 51.3), (6.6, 55.8, -31.9, 7.7, 34, 51.3), (39.4, 70.7, -32.2, 4.5, 36, 51.3)):
        tall = lambda u, y, o=y0: np.where((((u % 3.7) > 2.) & (((y + o > 42.6) & (y + o < 49.2)) if o > 31 else (((y + o > 37.5) & (y + o < 40.5)) | ((y + o > 43.6) & (y + o < 48.8)))) & ((y + o) % 1.6 > .35))[:, None], G, W)
        m.box(a0, a1, b0, b1, y0, roof, tall, roof=R); m.box(a0, a1, b0, b1, roof - 1., roof - .4, (214, 206, 186)); m.prism(rect(a0, a1, b0, b1), roof, 52.3, W, hollow=True)
    for a0, a1, b0, b1 in ((-54, -11, -14, 5.6), (-8, 6, -19.6, 17.6), (6, 38, -30.4, 17.6), (38, 54, -30.4, 6.2)): m.box(a0 - .1, a1 + .1, b0, b1, 50.5, 51.4 if a0 > -20 else 50.7, R)      # one flat roof inside the parapets
    for b in (-28, -23.5, -17, -12.5, -8, -3.5, 3.5, 8, 12.5):
        lo, hi = (9, 53) if b < -20 else (-7, 53) if b < 5 else (-7, 37); m.box(lo, hi, b, b + 3.4, 51.4, 51.9, S)                                                                         # solar panels
    for b in (-12.5, -8, 0): m.box(-53, -13, b, b + 3.6, 50.7, 51.2, S)
    m.box(55, 69.4, -23.6, -4, 51, 52.2, S); m.box(7, 48, -18.6, -17.6, 51.3, 53, (166, 164, 156)); m.box(-8, 48, -5, -4, 51.3, 52.8, (166, 164, 156)); m.box(67.5, 71.2, -20, -9, 38, 53.2, W)          # skylights and the entrance front
@landmark("alcatraz_lighthouse", *ALCATRAZ, clear=1)
def lighthouse(m):
    a, b, W = 90.26, -19.68, (218, 214, 202); o = lambda r: circle(r, 8, a, b); f = lambda u, y: np.where(((abs(u % 3.7 - .9) < .45) & (y % 6.2 > 3) & (y % 6.2 < 4.6))[:, None], (92, 98, 100), W)
    m.prism(o(2.9), 38, 41.5, W); m.prism(o(2.5), 41.5, 49, f, top=o(2.45)); m.prism(o(2.75), 48.8, 49.4, W); m.prism(o(2.3), 49.4, 62.4, f, top=o(1.9)); m.prism(circle(2.6, 24, a, b), 62.4, 63.2, (196, 192, 182)); m.prism(o(1.7), 63.2, 65.2, W)
    m.prism(circle(2.6, 24, a, b), 65.2, 65.7, (70, 74, 76)); m.prism(circle(2.6, 24, a, b), 65.7, 66.5, (110, 114, 116), hollow=True); m.prism(circle(1.2, 16, a, b), 65.7, 67.4, (176, 196, 196)); m.prism(circle(1.7, 16, a, b), 67.4, 68.7, (74, 78, 80), top=circle(.4, 16, a, b)); m.line([(a, 68.6, b), (a, 69.8, b)], .5, (74, 78, 80))
@landmark("alcatraz_water_tower", *ALCATRAZ, far="hang", region=np.array([-118.05, -12.14]) + circle(9.6, 24))
def water_tower(m):
    o, S, T = np.array([-118.05, -12.14]), (142, 150, 158), (176, 180, 180); r = lambda y: 7.7 - (y - 30) * .062; at = lambda k, y: ((q := o + r(y) * np.array([np.cos(k * np.pi / 3 + .52), np.sin(k * np.pi / 3 + .52)]))[0], y, q[1])
    for k in range(6):
        m.line([at(k, 28), at(k, 53.4)], .8, S); m.line([at(k, 41.8), at(k + 1, 41.8)], .6, S)
        for lo, hi in ((30, 41.8), (41.8, 52)): m.line([at(k, lo), at(k + 1, hi)], .5, S); m.line([at(k + 1, lo), at(k, hi)], .5, S)
    c = lambda r: circle(r, 40, *o); m.line([(o[0], 29, o[1]), (o[0], 48, o[1])], 1., S)
    for y0, y1, r0, r1 in ((47.4, 49, 2.5, 4.4), (49, 51, 4.4, 5.8), (51, 53.4, 5.8, 6.5), (53.4, 58.6, 6.5, 6.5)): m.prism(c(r0), y0, y1, T, top=c(r1))
    m.prism(c(7.3), 53, 53.5, S); m.prism(c(7.3), 54, 54.5, S, hollow=True); m.prism(c(7.1), 58.5, 61.2, (198, 200, 198), top=c(.5)); m.line([(o[0], 61, o[1]), (o[0], 61.8, o[1])], .5, S)
    a = np.linspace(.5, 2.2, 16); m.line(np.column_stack([o[0] + 6.6 * np.cos(a), a * 0 + 56.4, o[1] + 6.6 * np.sin(a)]), .5, (168, 84, 74))                                            # the red lettering of 1969
# --- drawbridges over Mission Creek ----------------------------------------------------------------------------------------
def pony(m, x, low, top, bs, c, d=.8):
    """A truss on each of the lines b in bs: nodes at x, chords low(x) and top(x), posts and alternating diagonals."""
    for b in bs:
        for f in (low, top): m.line([(a, f(a), b) for a in x], d, c)
        for i, a in enumerate(x):
            m.line([(a, low(a), b), (a, top(a), b)], .6, c)
            if i: p, q = (low, top) if i % 2 else (top, low); m.line([(x[i - 1], p(x[i - 1]), b), (a, q(a), b)], .8, c)
@landmark("lefty_odoul_bridge", (37.7768, -122.3902), 57.8, far="hang", region=rect(-49.5, 20.5, -8, 18))
def lefty(m):
    C, D, B, P = (74, 82, 84), (90, 91, 93), (-5., 11.6), (184, 178, 164); mid = 3.3
    m.box(-33, 20.5, -4.6, 11.2, 3.3, 4.1, D); [m.box(-33, 20.5, *s, 3.3, 4.3, (134, 128, 116)) for s in ((-7.6, -5.4), (12, 17.6))]; [m.box(a, a + .6, -7.2, 17.2, 2.2, 3.3, C) for a in np.arange(-32, 20, 4)]
    for a in (-24., 18.): m.box(a - 2, a + 2, -8 if a < 0 else -6, 14.4 if a < 0 else 13, 0, 2.4, P)
    top = lambda a: float(np.interp(a, (-28, -5, 19), (15.4, 13.1, 13.1))); x = [-28, -20.5, -12.8, -5, 3, 11, 19]; pony(m, x, lambda a: 4.6, top, B, C)                                  # the leaf
    for a in x[3:]: m.line([(a, top(a), B[0]), (a, top(a), B[1])], .7, C)
    for p, q in zip(x[3:], x[4:]): m.line([(p, 13, B[0]), (q, 13, B[1])], .5, C); m.line([(p, 13, B[1]), (q, 13, B[0])], .5, C)
    tip, elbow, tail, pin = (-21.5, 29.4), (-37, 29), (-47.5, 25.2), (-31, 21.6)
    for b in B:
        m.line([(tip[0], tip[1], b), (*elbow, b), (*tail, b), (-47.5, 23, b), (*pin, b), (tip[0], 28.4, b)], 1.1, C); m.line([(*elbow, b), (*pin, b)], .9, C); m.line([(-41.5, 27.4, b), (-39.5, 22.4, b), (*elbow, b)], .7, C); m.line([(-27, 28.8, b), (-26.5, 25, b), (*elbow, b)], .7, C)          # the rocking arm overhead
        m.line([(*tip, b), (-4.5, 13.4, b)], 1., C); m.line([(-32, 4, b), (-31, 21.6, b), (-27, 4, b)], 1.3, C); m.line([(-32, 13.4, b), (-26, 13.4, b)], 1., C); m.line([(-31, 21, b), (-26, 14, b), (-22, 5, b)], .8, C)                                                         # its link to the leaf, and the tower
    for a, y in ((-21.5, 29.4), (-29, 29.2), (-37, 29), (-31, 21.6), (-31, 16.6), (-47.5, 25)): m.line([(a, y, B[0]), (a, y, B[1])], .9, C)
    m.line([(-37, 29, B[0]), (-21.5, 29.4, B[1])], .5, C); m.line([(-37, 29, B[1]), (-21.5, 29.4, B[0])], .5, C); m.box(-33, -26, -6, 12.6, 13.2, 13.8, C); m.box(-31, -27, -2, 8.6, 13.8, 16.4, (98, 104, 104))
    for b0, b1 in ((-4.4, -1), (7.2, 11)): m.box(-47.8, -41, b0, b1, 15, 22.6, P); m.prism(rect(-46.6, -41, b0, b1), 12.4, 15, P, top=rect(-47.8, -41, b0, b1)); m.prism(rect(-47.8, -41, b0, b1), 22.6, 23.6, P)      # counterweights
@landmark("fourth_street_bridge", (37.7748, -122.3922), 45.5, far="hang", region=rect(-58.5, -17.5, -16.2, 6.2))
def fourth(m):
    C, D, P = (120, 128, 130), (92, 93, 95), (190, 184, 170); B = (-12.9, 1.2)
    m.box(-46, -17.5, -15.9, 4.6, 2.8, 3.6, D); [m.box(-46, -17.5, *s, 2.8, 3.9, (150, 146, 136)) for s in ((-15.9, -13.4), (1.8, 4.6))]; [m.box(a, a + .6, -13, 1.4, 1.8, 2.8, C) for a in np.arange(-44, -20, 4)]; [m.box(a - 1.8, a + 1.8, -15, 4, 0, 1.8, P) for a in (-45., -21.)]
    top = lambda a: float(np.interp(a, (-57, -51.5, -47, -25, -21.5), (4, 7, 6.7, 6.4, 4))); pony(m, [-57, -51.5, -47, -42.6, -38.2, -33.8, -29.4, -25, -21.5], lambda a: 3.8, top, B, C)                       # low trusses either side of the road
    m.box(-55.8, -52, -12.8, 1.3, 10, 15.4, P); m.prism(rect(-55.8, -52, -12.8, 1.3), 15.4, 16.4, P, top=rect(-55.8, -54, -12.8, 1.3))                                                                    # the counterweight on its frame
    for b in B: m.line([(-55, 3.6, b), (-55, 10, b)], 1., C); m.line([(-52, 3.6, b), (-52, 10, b)], 1., C); m.line([(-55, 4, b), (-50, 15.8, b)], .7, C); m.line([(-50, 16.4, b), (-47, 6.8, b)], .7, C); [m.line([(a, 3.6, b), (a, 9.8, b)], .6, C) for a in (-21, -19)]
    m.line([(-50, 16.4, B[0]), (-50, 16.4, B[1])], .8, C); m.line([(-53.5, 15.8, B[0]), (-50, 16.4, B[0])], .7, C); m.line([(-53.5, 15.8, B[1]), (-50, 16.4, B[1])], .7, C); [m.line([(a, 9.8, B[0]), (a, 9.8, B[1])], .8, C) for a in (-21, -19)]
    m.box(-51.6, -47.4, 2, 5.6, 2, 9.8, lambda u, y: np.where(((y > 5.4) & (y < 7.2) & (u % 1.4 > .4))[:, None], (92, 104, 112), (200, 194, 180))); m.prism(rect(-52, -47, 1.6, 6), 9.8, 10.8, (132, 92, 78), top=rect(-50, -49, 3.4, 4.2))                                        # the tender's house
