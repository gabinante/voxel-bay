"""Towers and big buildings south of Market, round Union Square and on Nob Hill. Outlines come from slices of the lidar; heights are above the sea."""
import numpy as np
from landmarks import landmark, circle, facade, rect, rounded
P = lambda *q: np.array(q, float)
arc = lambda a, b, ra, rb, t0, t1, n=14: np.column_stack([a + ra * np.cos(t := np.radians(np.linspace(t0, t1, n))), b + rb * np.sin(t)])
def stack(m, rows, colour, y0, **k):
    """Boxes (a0, a1, b0, b1, top) that all stand on y0."""
    for a0, a1, b0, b1, y in rows: m.box(a0, a1, b0, b1, y0, y, colour, **k)
def sheet(m, a0, a1, b0, b1, f):
    """A surface seen from above: f(a, b) gives its height (nan for none) and colour."""
    s = m.r * .6; a, b = (q.ravel() for q in np.meshgrid(np.arange(a0, a1, s), np.arange(b0, b1, s))); y, c = f(a, b); k = np.isfinite(y); w = m.out(np.column_stack([a, b])[k])
    v, i = np.unique(np.floor(np.column_stack([w[:, 0], y[k], w[:, 1]]) / m.r).astype(int), axis=0, return_index=True); m.put(v, np.broadcast_to(c, (len(a), 3))[k][i])
def tree(m, a, b, y0, y1, w=2.6, c=(74, 104, 58)):
    h = max((y1 - y0) * .72, 2.); m.box(a - .3, a + .3, b - .3, b + .3, y0, y1 - h / 2, (92, 76, 60))
    for q in np.arange(y1 - h, y1, m.r): f = np.sqrt(max(1 - ((q + m.r / 2 - y1 + h / 2) / (h / 2)) ** 2, .05)); m.prism(circle(w * f, 8, a, b), q, q + m.r, tuple(int(v * (.86 + .2 * f)) for v in c))
ROOF, STEEL = (150, 150, 148), (168, 172, 174)
# --- Rincon Hill and Folsom Street ---------------------------------------------------------------------------------------
def rincon(m, flip, y0, wing, main, top):
    """The two towers of One Rincon Hill are one plan turned about (1.4, 0): a curved front, a shoulder that stops early, a drum on top."""
    T = lambda q: np.asarray(q, float) if not flip else P(2.8, 0) - np.asarray(q, float)
    bow = arc(22, 4.4, 39.2, 39.2, 112.4, 67.4, 17)
    f = facade((208, 212, 208), (98, 146, 148), 2.95, .9, 7.5, .6); k = dict(roof=ROOF, windows=True)
    m.prism(T(np.concatenate([bow, P((39, 14), (10.3, 14), (10.3, 18), (4.5, 18), (3, 39.5), (7.3, 39.7))])), y0, wing, f, **k)
    m.prism(T(np.concatenate([bow, P((38.6, 24), (33.8, 22), (33.8, 18), (4.5, 18), (3, 39.5), (7.3, 39.7))])), wing - 1, main, f, **k)
    m.prism(T(np.concatenate([bow, P((36, 37.5), (8.5, 37.5))])), y0, main, facade((222, 222, 216), (104, 148, 152), 14.75, 1., 3.9, .8), roof=ROOF, windows=True)          # the white frame of the curved front
    drum = np.concatenate([arc(21, 30, 15, 10.3, 150, 300, 20), [(38.3, 24)], bow[::-1]]); m.prism(T(drum), main, top, facade((214, 218, 216), (138, 168, 174), 3., .8, 3., .5), hollow=True)
    m.prism(T(drum), main, main + 1, ROOF); m.box(*sorted(T([(14, 0), (28, 0)])[:, 0]), *sorted(T([(0, 34), (0, 43)])[:, 1]), main, top - 1.5, STEEL)
    for a in (8.3, 36.9): m.prism(T(circle(1.1, 8, a, 40.7)), y0, main + 1, (222, 222, 216))
@landmark("one_rincon_south", (37.7861, -122.3921), 41)
def rincon_s(m): rincon(m, False, 31, 183.5, 203.5, 215.5)
@landmark("one_rincon_north", (37.7861, -122.3921), 41)
def rincon_n(m): rincon(m, True, 21, 148.5, 168, 180)
def infinity(m, b0, main, top):
    c = 9.6; lobe = lambda k: arc(c, c, 8.7, 8.7, -25, 115, 14); dip = arc(0, 27.6, 12.2, 12.2, 298, 242, 9); q = np.concatenate([lobe(0), dip[1:-1]]); R = lambda k: q @ np.array([[np.cos(k * np.pi / 2), np.sin(k * np.pi / 2)], [-np.sin(k * np.pi / 2), np.cos(k * np.pi / 2)]])
    O = np.concatenate([R(k) for k in range(4)]) + (-.2, b0); m.prism(O, 3, main, facade((158, 180, 180), (84, 128, 136), 3., .7, 6., .5), roof=ROOF, windows=True)
    for a in (-17.4, 16.9):
        for b in (-11., 10.8): m.box(a - 1.2, a + 1.2, b + b0 - 1.2, b + b0 + 1.2, 3, main + .5, (206, 212, 210))
    if m.r < 1:                                                                                                                  # balconies in the hollows
        for y in np.arange(33, main - 2, 3.):
            for s in (1, -1): m.prism(P((-5, 15.2), (5, 15.2), (5.6, 16.8), (-5.6, 16.8)) * (1, s) + (0, b0), y, y + .5, (206, 212, 210)); m.prism((P((-5, 15.2), (5, 15.2), (5.6, 16.8), (-5.6, 16.8)) * (1, s))[:, ::-1] + (-.2, b0), y, y + .5, (206, 212, 210))
    m.prism(circle(13.8, 48, -.2, b0), main, top - 1, facade((196, 204, 204), (150, 176, 182), 2.4, .6, 3., .5), hollow=True); m.box(-5.6, 5.2, b0 - 7.8, b0 + 7.6, main, top, (176, 178, 176))
@landmark("infinity_1", (37.78942, -122.390632), 45.5)
def infinity1(m): infinity(m, 0, 127.3, 133)
@landmark("infinity_2", (37.789378, -122.391376), 45.5)
def infinity2(m): infinity(m, -.5, 111.5, 117.5)
def lumina(m, a, b, s, y):
    """Shells that peel away with height from two opposite corners (s: which pair), down to a leaf-shaped crown. y: ground, first and second terrace, roof, slab, top."""
    base = rounded(-17.2, 17.2, -17.2, 17.2, 8.5, 8); u, v = P(1, s) / 2 ** .5, P(1, -s) / 2 ** .5; peel = lambda q, k: np.outer(q @ u, u) + np.outer(np.clip(q @ v, -k, k) * .35 + (q @ v) * .65 * min(k / 20.7, 1), v) + (a, b)
    f = facade((136, 162, 178), (92, 130, 158), 3.05, .6, 3.2, .4); rail = (196, 206, 210)
    for i, k in enumerate((20.7, 17.8, 15.6)): m.prism(peel(base, k), y[i], y[i + 1], f, roof=(134, 140, 142), windows=True); m.prism(peel(base, k), y[i + 1] - .8, y[i + 1], rail, roof=(134, 140, 142))
    t = np.linspace(0, 2 * np.pi, 60, endpoint=False); leaf = np.outer(20.8 * np.sign(np.cos(t)) * abs(np.cos(t)) ** 1.12, u) + np.outer(11.4 * np.sin(t), v) + (a, b)
    m.prism(leaf, y[3], y[4], facade((176, 194, 204), (122, 154, 176), 3.05, .5, 3.2, .4), hollow=True); m.prism(leaf, y[3], y[3] + 1, ROOF); m.box(a - 6, a + 6, b - 6, b + 7, y[3], y[4] - .8, STEEL)
    if m.r < 1:                                                                                                                  # stacks of balconies where the shells meet
        for q in np.arange(y[0] + 30, y[2] - 1, 3.05):
            for e in (1, -1):
                for z in (P(e * 17.3, e * s * 9.2), P(e * 9.2, e * s * 17.3)): m.prism(circle(1.9, 10, *(z + (a, b))), q, q + .6, rail)
@landmark("lumina_1", (37.788684, -122.392226), 45)
def lumina1(m): lumina(m, -1.8, 1., -1, (5, 88, 123, 128.7, 136))
@landmark("lumina_2", (37.788665, -122.391511), 45)
def lumina2(m): lumina(m, -.8, -4.6, 1, (5, 79, 108, 114.6, 121.3))
@landmark("399_fremont", (37.78711, -122.392122), 45)
def fremont399(m):
    c = lambda a, b, r, t: arc(a, b, r, r, t, t + 90, 8); body = np.concatenate([c(9, -10.3, 9.2, -90), c(15.2, 6.2, 3, 0), c(-8, .2, 9., 90), c(-14, -16.5, 3, 180)])
    m.prism(body, 16, 144, facade((152, 172, 180), (100, 136, 158), 3.05, .7, 3.4, .5), roof=ROOF, windows=True)
    for a, b in ((-6.8, -19.7), (3.6, -19.7), (-17.3, -8.6), (18.3, -5.8), (-5.8, 9.4)): m.box(a - 1.7, a + 1.7, b - .5, b + .5, 16, 146, (198, 204, 204))
    leaf = np.concatenate([arc(-9, 1, 26, 19.6, -72, 0, 12), [(17, 8.5), (8, 9)], arc(12, -13, 27.6, 21.6, 112, 180, 12), [(-16, -19)]]); m.prism(leaf, 144, 146, ROOF)
    for y in np.arange(146, 157.5, m.r): m.prism(np.column_stack([np.minimum(leaf[:, 0], 17.8 - max(y - 151.5, 0) * 6), leaf[:, 1]]), y, y + m.r, (150, 176, 190) if y % 3 > .8 else (198, 206, 208), roof=(176, 186, 190))
    m.prism(body, 144, 147, (176, 192, 198), hollow=True)
@landmark("the_avery", (37.78774, -122.39456), 45)
def avery(m):
    """OMA's tower: two opposite corners are shaved off by leaning planes, whose faces step in slabs 3.7 m wide."""
    g = facade((96, 124, 156), (70, 104, 142), 3.05, .5, 1.85, .4)
    for y in np.arange(9, 181, 3.05):
        c = np.clip((y - 22) / 54, 0, 1); a0, b0 = -10 - 4.4 * c, -18.4 + 33.2 * c; L = [(-19.3, 14.8), (-19.3, b0)] if c > 0 else [(-19.3, 14.8), (-19.3, -18.4)]
        if 0 < c < 1:
            n = max(int(round((b0 + 18.4) / 3.7)), 1); e = np.linspace(0, 1, n + 1)
            for i in range(n): a = -19.3 + (a0 + 19.3) * e[i + 1]; L += [(a, b0 + (-18.4 - b0) * e[i]), (a, b0 + (-18.4 - b0) * e[i + 1])]
        elif c == 1: L = [(-19.3, 14.8), (a0, -18.4)]
        if y >= 107:
            a1 = 17 - (y - 107) * .1175; e = np.linspace(-18.4, 14.8, 10); R = []
            for i in range(9): a = a1 + (18.8 - a1) * i / 9; R += [(a, e[i]), (a, e[i + 1])]
        else: R = [(19, -18.4), (19, 14.8)]
        m.prism(P(*L, *R), y, min(y + 3.05, 181), g, roof=(120, 130, 140), windows=True)
        if y >= 107 and m.r < 1: [m.box(R[2 * i + 1][0] - .5, R[2 * i + 1][0] + .6, e[i + 1] - .5, e[i + 1], y, y + 3.05, (206, 212, 216)) for i in range(8)]        # the bright edges of the slabs
    crown = P((-19.3, 14.8), (-14.4, -18.4), (8.6, -18.4), (18.8, 14.8)); m.prism(crown, 181, 188.5, facade((150, 164, 178), (92, 122, 154), 3.8, .7, 1.85, .5), hollow=True); m.box(-8.5, 7.5, -8, 14, 181, 188, STEEL)
    for p, q in (((-8.5, -8), (-14, -18)), ((7.5, -8), (8.4, -18)), ((-8.5, 14), (-19, 14)), ((7.5, 4), (15, 3)), ((-8.5, 3), (-17.5, 2)), ((0, -8), (-3, -18))): m.line([(p[0], 187.8, p[1]), (q[0], 187.8, q[1])], .8, STEEL)
@landmark("mira", (37.790092, -122.391465), 45.5)
def mira(m):
    """Bays with pointed fronts that drift sideways a little on every floor, and swell and fade in waves 34 m high."""
    a0, a1, b0, b1 = -19.4, 14.6, -14.2, 15.4; white, glass = (212, 216, 218), (112, 136, 152); per = 2 * (a1 - a0 + b1 - b0); n = 34; T = per / n
    corner = [(a0, b0), (a1, b0), (a1, b1), (a0, b1)]; s = np.arange(0, per, .4); L = np.cumsum([0, a1 - a0, b1 - b0, a1 - a0, b1 - b0]); e = np.searchsorted(L, s, side="right") - 1
    d = np.array([(1, 0), (0, 1), (-1, 0), (0, -1)], float); o = np.array([(0, -1), (1, 0), (0, 1), (-1, 0)], float); base = np.array(corner, float)[e] + d[e] * (s - L[e])[:, None]; edge = np.minimum(s - L[e], L[e + 1] - s)
    for y in np.arange(9.5, 126.5, 3.05):
        saw = 1 - abs(2 * (((s - y * .09) / T) % 1) - 1); env = .35 + .65 * (.5 + .5 * np.cos(2 * np.pi * (y / 34 - (s - L[e]) / 34 - e * .5))); q = base + o[e] * (saw * env * 2.3 * np.clip(edge / 2, .3, 1))[:, None]
        m.prism(q, y, min(y + 3.05, 127), lambda u, v: np.where((v % 3.05 < 1.1)[:, None], white, glass), roof=(196, 200, 202), windows=True)
        if m.r < 1: m.prism(q + o[e] * .3, y, y + .5, white)
    m.box(a0 + 1, a1 - 1, b0 + 1, b1 - 1, 2, 9.5, facade(white, (90, 108, 120), 3.6, .6, 4., .6), windows=True); m.prism(rounded(-15, 10.4, -12.4, 14, 2.5), 126.5, 134, facade((222, 224, 224), (204, 208, 210), 2., .5), hollow=True); m.box(-11, 6, -12, 6.5, 126.5, 133, STEEL)
# --- round Yerba Buena Gardens -------------------------------------------------------------------------------------------
@landmark("marriott_marquis", (37.7853, -122.4043), 46)
def marriott(m):
    W, G, D = (178, 170, 158), (128, 160, 186), (62, 72, 86); f = facade(W, (84, 92, 100), 2.95, 1.4, 4.1, 1.5); gl = facade((104, 128, 148), G, 1.5, .5, 1.5, .5); k = dict(roof=(150, 144, 134), windows=True); pod = facade((184, 176, 164), (92, 102, 112), 5., 2.4, 5.2, 1.6)
    stack(m, ((-51.5, 53.5, -29.5, -7.7, 35), (-51.5, 46.8, 27.4, 47, 35.5), (-10, 53.5, -8, 38, 35), (11, 47, 12, 46, 38.3), (-51.5, -10, -8, 28, 23.5), (-64, -51, -27.6, -8, 40)), pod, 9, **k)
    rear = np.concatenate([arc(8.5, 37.3, 3.4, 7, -90, 90), arc(-26.3, 37.3, 3.4, 7, 90, 270)]); m.prism(rear, 35, 68.8, gl, roof=ROOF, windows=True); m.box(-25.5, 8, 27.2, 47.2, 35, 69, f, **k); m.box(-10, 5, 10, 28, 35, 69, f, **k); m.prism(arc(-9, 69, 1, 1, 0, 1, 3), 69, 69.5, W)
    turn = lambda a0, a1, b0, b1, y: (-11 - a1, -11 - a0, -15.5 - b1, -15.5 - b0, y); wing = ((-45.6, -4.4, -27.4, -8, 100), (-40, -9, -27.4, -8, 105.5), (-37, -13, -27.4, -8, 110.8))
    low = ((-49.4, -45, -27, -8, 62.5), (-53.6, -45, -27, -8, 56.2), (-58, -45, -27, -8, 50), (-64, -45, -27, -8, 45)); low2 = ((34, 38.8, -7.5, 12, 69), (34, 42.8, -7.5, 12, 63), (34, 46.8, -7.5, 12, 56.8), (34, 50.6, -7.5, 12, 50.6))
    stack(m, wing + tuple(turn(*w) for w in wing) + low + low2, f, 34, **k)
    for r in ((-48.5, -45, -21, -13.6, 105), (-52.6, -45, -21, -13.6, 67), (-56.6, -45, -21, -13.6, 61), (-60.4, -45, -21, -13.6, 54.5)): m.box(*r[:4], 34, r[4] - 2, gl, roof=G, windows=True); m.prism(rect(*r[:4]), r[4] - 2, r[4], G, top=rect(r[0] + 1.5, r[1], r[2] + 1.5, r[3] - 1.5))
    for r in ((33, 37.4, -2, 5.4, 105), (33, 41.4, -2, 5.4, 72.6), (33, 45.8, -2, 5.4, 67), (33, 49.6, -2, 5.4, 61), (33, 53, -2, 5.4, 54.5)): m.box(*r[:4], 34, r[4] - 2, gl, roof=G, windows=True); m.prism(rect(*r[:4]), r[4] - 2, r[4], G, top=rect(r[0], r[1] - 1.5, r[2] + 1.5, r[3] - 1.5))
    for a, b, s in ((-33.3, -27.4, -1), (-16.8, -27.4, -1), (-33.3, -8, 1), (5.6, 11.9, 1), (22.3, 11.9, 1), (22.3, -7.5, -1)):                                          # glass columns with round heads
        m.box(a - 2.2, a + 2.2, *sorted((b + s * .7, b - s * 9.6)), 38, 111, facade((104, 128, 148), (112, 142, 166), 2.95, .6, 1.5, .4), windows=True)
        for y in np.arange(111, 114.2, m.r): w = 3.1 * np.sqrt(max(1 - ((y - 111) / 3.2) ** 2, .02)); m.box(a - w, a + w, *sorted((b + s * .7, b - s * 9.6)), y, y + m.r, G)
    c0, c1, d0, d1 = -23.2, 12.3, -17.6, 2.2; m.box(c0, c1, d0, d1, 34, 134, f, **k); m.box(c0, c1, d0, d1, 113, 134.2, facade((104, 128, 148), G, 2.95, .6, 2., .5), roof=ROOF, windows=True); m.box(-18, 7, d0 + 1, d1 - 1, 134, 137.4, W); m.box(c0, -18, d0, d1, 134, 137, G); m.box(7, c1, d0, d1, 134, 137, G)
    for x0, x1 in ((-21, -17), (-13.5, -10.5), (-.5, 2.5), (6, 10)): m.box(x0, x1, d0 - .6, d1 + .6, 34, 121 if abs(x0 + 5.5) > 9 else 118, f, windows=True)
    m.box(-9, -2, d0 - .5, d1 + .5, 34, 120, facade((86, 98, 112), D, 2.95, .5, 1.75, .4), windows=True)
    for y in np.arange(117, 137.6, m.r):                                                                                          # the fans: glass half-domes on all four sides
        h = y + m.r / 2 - 125; w = 12.2 * np.sqrt(max(1 - (h / 12.6) ** 2, .01)) if h > 0 else 12.2 * (1 + h / 14); p = 2.9 * np.sqrt(max(1 - (h / 12.8) ** 2, .02)) if h > 0 else 2.9 * (1 + h / 9); c = lambda u, v, y=y: np.where(((u % 2.4 < .5) | (y % 2.5 < .5))[:, None], (208, 216, 222), G)
        e = np.concatenate([arc(-5.5, d1 - .5, w, p + .5, 0, 180, 20), arc(-5.5, d0 + .5, w, p + .5, 180, 360, 20)]); m.prism(e, y, y + m.r, c, roof=G, windows=True)
        h2 = y + m.r / 2 - 127; w2 = 7.4 * np.sqrt(1 - (h2 / 7.6) ** 2) if 0 < h2 < 7.5 else 7.4 * (1 + h2 / 14) if h2 <= 0 else 0
        if w2 > .5: e = np.concatenate([arc(c1 - .5, -7.7, 2.4 * w2 / 7.4, w2, -90, 90, 14), arc(c0 + .5, -7.7, 2.4 * w2 / 7.4, w2, 90, 270, 14)]); m.prism(e, y, y + m.r, c, roof=G, windows=True)
@landmark("four_seasons_706_mission", (37.78606, -122.40279), 46)
def mission706(m):
    stone, blue = facade((210, 206, 196), (100, 126, 148), 6.7, .8, 2.3, .9), facade((132, 156, 176), (96, 128, 156), 3.35, .5, 2.4, .4); k = dict(roof=ROOF, windows=True)
    m.box(-6.9, 19.6, -19.7, -5, 8, 53.3, facade((156, 124, 94), (84, 80, 76), 4.4, 1.8, 3.4, 1.6), **k)                         # the part of the old Aronson Building beneath the overhang
    stack(m, ((-17.8, 19.7, -5, 22, 27.3),), facade((168, 162, 146), (112, 118, 118), 1.5, .5, 1.5, .5), 8, roof=ROOF, windows=True)
    m.box(-12.7, 18, -17, -4, 53, 148.3, blue, **k); m.box(-12.7, -6.9, -9.5, -4, 27, 60, blue, **k); m.box(-6.7, 15.5, -19.7, -16, 61.5, 141, stone, **k)
    m.box(-18, 19.6, -5, 0, 27, 158.3, blue, **k); m.box(-16.6, 18.4, -1, 15.5, 27, 151.5, blue, **k); m.box(-14.2, 13.8, 14, 18.5, 27, 149.5, stone, **k); m.box(-4, 11, -8, -4, 148, 155.5, blue, **k); m.box(-16.6, 18.4, -.2, 8.7, 151, 164.4, facade((176, 188, 196), (128, 150, 168), 3.35, .6, 2.4, .5), roof=ROOF)
    m.prism(rect(-18, 19.8, 8.6, 15.6), 151.5, 154, (182, 188, 190), hollow=True)
@landmark("st_regis_museum_tower", (37.78635, -122.40133), 45)
def stregis(m):
    f = facade((206, 196, 176), (116, 138, 150), 3.05, 1.1, 3.3, 1.3); k = dict(roof=(172, 168, 158), windows=True)
    q = lambda c, d: P((-13.4, -16.5), (24.9 - c * 5, -16.5), (24.9, -16.5 + c * 7.6), (24.9, 8.6), (19.2, 8.6), (15.4, 15), (-20.5 + d * 4.8, 15), (-20.5, 15 - d * 8.6), (-20.5, -12.6), (-16.6, -12.6), (-16.6, -14.4), (-13.4, -14.4))
    m.prism(q(.01, .01), 7.5, 82, f, **k); m.prism(q(.01, .01), 82, 134, lambda u, y: f(u, y + 74.5), top=q(1, 1), **k); m.box(9.8, 13.2, 14, 17.2, 27, 139, f, **k)
    m.prism(np.minimum(q(1, 1), (17, 99)), 133.5, 141.5, facade((190, 194, 192), (128, 152, 164), 3.05, .7, 3.3, .6), **k); m.prism(q(1, 1), 134, 138, facade((206, 200, 186), (150, 168, 176), 4, .8, 3.3, .8), hollow=True)
    g = facade((190, 202, 208), (140, 166, 180), 3., .5, 3.3, .4); m.box(-16.6, 17, -14.2, 11.7, 141, 146, g, **k); m.prism(rect(-16.6, 17, -14.2, 11.7), 146, 148.7, g, hollow=True); m.box(-9, 9, -7, 5, 146, 150, STEEL)
    for y in np.arange(146, 154.8, m.r):                                                                                          # the butterfly screen on the roof, low in the middle
        for s in (1, -1): x = max((y - 150.5) * 3.2, 0); m.prism(rect(*sorted((.2 + s * x, .2 + s * 13.9)), -11, 8.6), y, y + m.r, (168, 188, 198) if y % 2.5 > .6 else (204, 210, 212), hollow=True) if x < 13.8 else None
        m.box(-.8, 1.2, -11, 8.6, y, y + m.r, (168, 188, 198), hollow=True) if y < 150.5 else None
@landmark("sfmoma", (37.7857, -122.4010), 45.5)
def sfmoma(m):
    B, L = (164, 92, 68), (134, 74, 54); brick = facade(L, B, 1.5, .5); k = dict(roof=(128, 116, 106)); lerp = lambda y, *t: np.interp(y, *zip(*t))
    white = lambda u, y: np.where((((y + .7 * np.sin(u * .16)) % 2.2) < .6)[:, None], (190, 195, 198), (216, 218, 217))                                               # the rippled skin of the extension
    for y in np.arange(8, 71, 1.):
        l = lerp(y, (8, -36), (36, -35.8), (50, -33.2), (63, -31)); d = lerp(y, (8, 0), (40, 0), (47, -1), (53.9, -3), (54.1, -7.5), (70, -10.)); cut = max(l, -31 + (y - 62.2) * 5.9)
        top = [(l, lerp(y, (30, -68.5), (42, -65.5), (55, -67), (70, -68.)) - d), (-14, -71 - d), (6, -72 - d), (30, -71 - d), (72.8, -66.8 - min(d, -.2) * .55)]; top = [(a, b) for a, b in top if a > cut + .5]; top = [(cut, top[0][1])] + top if top[0][0] > cut + .5 else top
        dent = -45.4 if 53 < y < 70 else -41; low = [(72.8, -41), (max(20, cut + 1), -41), (max(-9, cut + .5), dent), (cut, -41)]; m.prism(P(*top, *low), y, min(y + 1, 70.8), lambda u, v, y=y: white(u, v + y), roof=(196, 198, 198))
    m.box(35, 72, -51, -44, 70, 74, (190, 194, 196)); m.box(38, 72, -60, -51, 70, 72, (188, 190, 190))
    for a0, a1, y0, y1 in ((-22, 45, 56.5, 59), (12, 60, 62.5, 65)): m.box(a0, a1, -42.2, -40.7, y0, y1, (96, 122, 142), windows=True); m.box(a0 + 10, min(a1 + 10, 68), -64.6 + (y0 > 60) * 1.4, -60, y0, y1, (96, 122, 142), windows=True)
    m.box(-36, 27, -41.5, -36, 8, 24.5, (120, 112, 106)); m.box(-36, 27, 0, 8.6, 8, 22.6, brick, **k); m.box(-36, 27, -37, .5, 8, 32.6, brick, **k); m.box(-10, .6, -14, 9, 24.5, 33.5, 0, cut=True); m.box(-10, .6, -14, 8.7, 8, 24.5, (74, 66, 64)); m.box(-36, 27, 4, 9, 8, 12.5, (92, 78, 72))
    m.box(-27.2, 17.6, -41, -30, 32, 43, (58, 56, 58)); [m.box(a0, a1, -41, -26.6, 32, 47.3, facade(L, B, 3.6, .5, 3.4, .5), **k) for a0, a1 in ((-27.2, -16.8), (7.6, 17.6))]
    ca, cb, R = -4.7, -23., 9.2; face = lambda b: 36.6 + (-13.8 - b) * .9                                                          # Botta's striped cylinder, cut on a slant
    for y in np.arange(10, 53.5, .5 if m.r < 1 else 1.):
        c = circle(R, 56, ca, cb); c[:, 1] = np.minimum(c[:, 1], -13.8 - (y - 36.6) / .9 if y > 36.6 else 99); m.prism(c, y, y + m.r, (58, 58, 60) if int(y * .75) % 2 else (218, 215, 208)) if np.ptp(c[:, 1]) > 1 else None
    m.box(ca - .9, ca + .9, cb + R - .3, cb + R + .4, 12, 37, (52, 62, 70))
    def eye(a, b):
        d, t = np.hypot(a - ca, b - cb), np.degrees(np.arctan2(b - cb, a - ca)); g = (abs((b - cb) % 2.6 - abs(a - ca) * .6 % 2.6) < .4) | (abs(a - ca) < .4); c = np.where((d > 6.7)[:, None], np.where((t % 15 < 7.5)[:, None], (58, 58, 60), (222, 219, 212)), np.where(g[:, None], (196, 202, 202), (126, 146, 148))); return np.where(d < R, face(b) + (d > 6.7) * .6, np.nan), c
    sheet(m, ca - 10, ca + 10, cb - 10, cb + 10, eye)
# --- Union Square --------------------------------------------------------------------------------------------------------
@landmark("hilton_union_square", (37.78541, -122.41097), 81)
def hilton(m):
    C = (198, 190, 176); f = facade(C, (78, 82, 86), 3.05, 1.2, 3., .9); m.box(-19.2, 23, -11.7, 10.2, 17, 167.4, C, roof=ROOF)
    for s in (1, -1): m.box(-13, 17.2, *sorted((-.75 + s * (8.6 if s > 0 else 9), -.75 + s * 12)), 44, 158.5, 0, cut=True)
    m.box(-13, 17.2, -10.6, 8.1, 44, 158.5, f, windows=True); m.box(-13, 17.2, -11.9, 10.4, 17, 44, facade(C, (84, 88, 92), 4.6, 1.8, 3., 1.), windows=True)
    for a in np.arange(-13, 17.3, 3.02): m.box(a - .4, a + .4, -11, 8.6, 44, 158.5, C)
    m.box(-19.4, 23.2, -11.9, 10.4, 159.4, 163.4, facade(C, (70, 74, 78), 9., 0, 3.05, 1.)); m.prism(rect(-19.4, 23.2, -11.9, 10.4), 163.4, 168, (206, 199, 186), hollow=True)
    m.box(-19, -7.5, -9.5, 8, 167, 172.5, (176, 172, 164)); m.box(12, 20.5, -9.5, 8, 167, 172.5, (176, 172, 164)); m.prism(rect(-7.5, 12, -10, 8.5), 167.4, 171.4, (228, 228, 224), top=rect(-7.5, 12, -1.2, -.4)); m.box(-16, -9, -4, 3, 172, 174, STEEL); m.box(14, 19, -4, 3, 172, 174, STEEL)
@landmark("westin_st_francis", (37.7878, -122.4088), 81)
def stfrancis(m):
    S, G, R = (146, 136, 118), (98, 118, 98), (112, 62, 56); f = facade(S, (62, 66, 70), 3.55, 1.5, 3.4, 1.9); red = dict(roof=R, windows=True)
    m.box(-40, 45.6, -32, 19.2, 20, 32.8, facade((158, 148, 130), (72, 66, 62), 6.4, 1.8, 4.2, 1.7), roof=(120, 112, 100), windows=True)
    m.prism(P((-40, 11), (45.6, 11), (45.6, 52.5), (3, 52.5), (3, 61), (-40, 61)), 20, 40.6, facade(S, (74, 74, 74), 5, 2., 4.2, 1.8), roof=(122, 118, 110), windows=True)
    E = P((-40, -32), (-7, -32), (-7, -14.8), (2.6, -14.8), (2.6, -32), (18.8, -32), (18.8, -14.8), (29, -14.8), (29, -32), (45.6, -32), (45.6, 19.2), (6, 19.2), (6, 11), (-40, 11))
    m.prism(E, 32.8, 78.2, f, **red)
    for y0, y1, o in ((75.6, 76.6, .6), (76.6, 78.6, 1.4), (45, 45.6, .5)):                                                       # copper cornice
        c = E + np.array([(-1, -1), (1, -1), (1, -1), (-1, -1), (-1, -1), (1, -1), (1, -1), (-1, -1), (-1, -1), (1, -1), (1, 1), (-1, 1), (-1, 1), (-1, 1)]) * o; m.prism(c, y0, y1, G if y0 > 50 else (162, 152, 134), roof=R if y0 > 50 else None)
    for a0, a1, b0, b1 in ((-23.4, -18, -17, 11.5), (.2, 6, 0, 11.5), (21.6, 28.6, 0, 19.7)): m.box(a0, a1, b0, b1, 41, 80, 0, cut=True); m.prism(rect(a0 - .5, a1 + .5, b0 - .5, b1), 41, 78, f, hollow=True, windows=True); m.box(a0, a1, b0, b1, 40, 41, ROOF)
    m.box(-37, 33, -14, -1, 78, 82.4, (150, 134, 118), roof=R); m.box(-37, -21, -28, -14, 78, 82.6, (150, 134, 118), roof=R); m.box(-37, -31, -10, -3, 82, 87.5, (150, 134, 118), roof=R); m.box(3, 9, -10, -3, 82, 86.5, (150, 134, 118), roof=R)
    T = P((-39.6, 37), (-9.6, 37), (-9.6, 33.5), (6, 33.5), (6, 41.2), (33.4, 41.2), (33.4, 34.6), (45.8, 34.6), (45.8, 52), (3, 52), (3, 61), (-9.6, 61), (-9.6, 55.8), (-27, 55.8), (-27, 61), (-39.6, 61)); W = (186, 176, 158)
    m.prism(T, 40, 133.6, facade((156, 150, 142), (72, 76, 82), 2.9, 1., 3.75, 1.9), roof=ROOF, windows=True); m.prism(T, 133.6, 138.5, (66, 72, 80), windows=True); m.prism(T, 138.5, 144.2, facade((166, 156, 138), W, 99, 0, 3.75, .6), roof=ROOF)
    for a0, a1, b0, b1 in ((-9.6, -5.4, 32.6, 37), (-2.2, .8, 32.6, 37), (4, 6, 32.6, 37)): m.box(a0, a1, b0, b1, 40, 146, W)
    m.box(-9.4, 5.8, 33, 37, 40, 138, facade((92, 98, 106), (58, 64, 74), 2.9, .5), windows=True); m.box(-9.8, 6.2, 31.6, 45, 138.5, 147, facade((166, 156, 138), W, 99, 0, 3.75, .6), roof=ROOF); m.box(-9.6, 3, 45, 61, 140, 145, W, roof=ROOF)
    for a in (-31.4, 10.7, 37.2): m.line([(a, 78, -29), (a, 90, -29)], .5, (206, 206, 202))
# --- the transit centre --------------------------------------------------------------------------------------------------
TREES = "6-44 34,6-37 34,6 71 35,6 122 37,6 170 35,6 176 34,7 65 37,7 108 37,8-119 37,8-54 36,8-28 38,8 81 35,8 88 36,8 103 36,8 135 38,8 220 39,8 234 32,9-67 36,9-59 36,9-21 38,9-13 38,9 48 36,9 152 36,9 204 34,10-126 36,10-112 36,10 41 35,10 145 35,10 189 34,10 241 33,11-100 37,11 197 34,11 252 37,12 33 33,12 261 33,13 267 34,15-148 37,15-46 38,15 112 33,15 238 34,16-81 33,16 169 40,16 201 34,17-114 34,17-109 35,17-50 38,17 119 33,18-30 37,18 7 37,18 137 33,18 269 34,19-130 35,19-38 38,19 63 37,20-123 34,20-64 38,20-9 34,21 35 37,22 1 38,22 55 36,23 101 34,23-60 38,24 8 36,24 46 36,25-96 37,26-52 38,27 129 38,30-30 37,32-114 34,33 136 38,35 55 37,36 145 38,36 74 38,37-107 34,37 5 37,37 36 36,37 112 37,38-127 35,39-66 37,39-43 38,39 84 38,40 30 36,41-21 36,41-9 37,41 44 37,42-93 36,42-26 37,42 25 38,43-47 37,43 2 38,43 86 38,43 145 34,44 99 35,44 140 34,44 151 34,44 189 34,44 238 33,45-147 37,45 105 34,45 134 35,46 57 34,46 110 34,46 163 34,47 63 33,47 75 34,47 122 34,47 128 35,48 69 34,48 116 34,49-9 33,49 36 34,49 47 33,49 90 33,50-123 36,50-75 34,50 142 33,51-108 34,51-60 35,51 53 33,52 41 34,52 65 32,52 179 32,53 220 32,54 12 34"
@landmark("salesforce_transit_center", (37.7897, -122.3966), 45, clear=3)
def transit(m):
    """a runs across, b along it to the south-west. A white perforated skin in shallow waves hangs over a glass ground floor; First and Fremont Streets go through beneath."""
    B0, B1 = -156., 281.; W, D = (214, 217, 219), (182, 188, 193); wave = lambda b: np.maximum(np.cos(2 * np.pi * (b - 95) / 26.25), -.35) * np.clip((np.minimum(b - B0, B1 - b) - 8) / 10, 0, 1); n = 230; b = np.linspace(B0 + 5, B1 - 5, n)
    def ring(y):
        d = np.interp(y, (11.5, 14, 20, 24, 26.5), (1.6, .6, 0, .2, 1.4)); s = np.interp(y, (11.5, 20, 25, 26.5), (.5, 1, 1, .5)); x = 4. + d - 1.6 * s * wave(b); e = 56.2 - d + 1.4 * s * wave(b); c = lambda ca, cb, t: arc(ca, cb, 5, 5, t, t + 90, 7)
        return np.concatenate([np.column_stack([x, b]), c(9 + d, B1 - 5 - d, 90)[::-1], c(51.5 - d, B1 - 5 - d, 0)[::-1], np.column_stack([e, b])[::-1], c(51.5 - d, B0 + 5 + d, 270)[::-1], c(9 + d, B0 + 5 + d, 180)[::-1]])
    def skin(u, y, o=0): h = (np.sin(u * 2.1 + np.sin((y + o) * 1.7) * 1.3) + np.sin((y + o) * 2.6 + u * .7)) > 1.05; j = u % 13.1 < .35; return np.where((h | j)[:, None], D, W)
    for y in np.arange(11.5, 26.5, m.r): m.prism(ring(y), y, y + m.r, lambda u, v, y=y: skin(u, v, y), hollow=y > 12)
    m.prism(ring(25.5), 25.6, 26.4, (96, 126, 70))
    for p, q in ((B0 + 6, -61), (-35, 39), (64, B1 - 6)):                                                                          # the glass halls between the streets, and the splayed columns outside them
        m.box(11, 49, p + 3, q - 3, 3, 12, facade((176, 180, 182), (104, 126, 136), 4.4, .6, 4.4, .4), windows=True)
        for x in np.arange(p + 3, q - 2, 13.12):
            for s in (-4.4, 4.4): m.line([(9.5, 3, x), (5.8, 12, x + s)], 1., W); m.line([(50.5, 3, x), (54.4, 12, x + s)], 1., W)
    ov = lambda a, b, c, d, ra, rb: np.hypot((a - c) / ra, (b - d) / rb)
    def park(a, b):
        y = np.full(len(a), 26.6); lawn, bed, path = (116, 146, 78), (84, 114, 62), (178, 173, 162); w = 1.6 * np.sin(b / 17.); p = (abs(a - 13.5 - w) < 1.9) | (abs(a - 46 + w) < 1.9) | ((abs(b - 20) < 9) & (a > 12) & (a < 47)) | ((b > 238) & (b < 270) & (a > 13) & (a < 47)) | ((abs(b + 145) < 3) & (a > 12) & (a < 47))
        c = np.where(((a > 16) & (a < 44))[:, None], lawn, bed); e = (np.sin(a * 1.9) * np.sin(b * 1.3 + a) > .55) & ~((a > 20) & (a < 40)); c = np.where(e[:, None], (102, 134, 72), c); c = np.where(p[:, None], path, c); y = y + (~p) * .6
        for d, ra, rb, h in ((-113, 8.5, 14, 2.4), (186, 11, 16, 3.4)): k = ov(a, b, 30, d, ra, rb); y = np.where(k < 1, 27 + h * (1 - k ** 2), y); c = np.where((k < 1)[:, None], lawn, c)
        return np.where((a > 5.6) & (a < 54.6) & (b > B0 + 3) & (b < B1 - 3), y, np.nan), c
    sheet(m, 5, 55, B0, B1, park)
    for d, rb in ((-79, 12.5), (146.2, 12.3)): m.prism(circle(8.4, 40, 30, d, rb), 26, 32.4, (206, 208, 204)); m.prism(circle(5.6, 40, 30, d, rb - 3), 29, 33, 0, cut=True); m.prism(circle(5.8, 40, 30, d, rb - 2.8), 28, 29.5, (124, 152, 164))
    for i in range(7): q = i / 7; m.prism(circle(8.3 * (1 - q * q) ** .5, 40, 30, -13, 12.3 * (1 - q * q) ** .5), 27 + i, 28 + i, (136, 166, 178) if i % 2 else (190, 202, 206))          # the skylight over the grand hall
    wh = (200, 202, 200); gl = facade(wh, (120, 146, 156), 4., .8, 3., .4)
    for a0, a1, b0, b1, y in ((24, 35, -138, -129.5, 33), (23, 37, -46, -33, 32), (24, 34, -39, -33, 34.4), (26, 35, 40.5, 73, 31), (24, 35, 73, 84, 35), (25, 38, 178, 186, 32), (19, 41, 215, 235, 36), (22, 38, 225, 235, 37.6), (22, 38, 276, 281.5, 31)): m.box(a0, a1, b0, b1, 26, y, gl, roof=wh, windows=True)
    for t in TREES.split(","): a, b_, y = int(t[:2] if t[1].isdigit() else t[0]), int(t[(2 if t[1].isdigit() else 1):-2]), int(t[-2:]); tree(m, a + .5, b_ + .5, 26.5, y, 2.3 + (a * 7 + b_) % 4 * .35, ((74, 106, 58), (88, 118, 64), (66, 96, 60), (98, 124, 70))[(a + b_) % 4])
# --- Nob Hill ------------------------------------------------------------------------------------------------------------
@landmark("fairmont", (37.7924, -122.4102), 81)
def fairmont(m):
    W, K = (226, 219, 203), (72, 72, 74); f = facade(W, K, 3.9, 1.9, 3.9, 2.3); base = facade((206, 199, 184), K, 5.2, 2.2, 3.9, 2.); grey = dict(roof=(142, 140, 136), windows=True)
    O = P((-44.6, -28), (39.2, -28), (39.2, -9.5), (37.6, -9.5), (37.6, 20.5), (39.2, 20.5), (39.2, 38.2), (23.6, 38.2), (23.6, 35.6), (-26.6, 35.6), (-26.6, 38.2), (-44.6, 38.2), (-44.6, 20.5), (-43, 20.5), (-43, -9.5), (-44.6, -9.5))
    m.prism(O, 70, 97.4, base, **grey); m.prism(O, 97.4, 117, f, **grey); g = np.where(O > P(-3, 5), 1, -1)
    m.prism(O + g * .5, 97, 97.8, W); m.prism(O + g * .7, 115.6, 117, W); m.prism(O + g * 1.5, 117, 118, W, roof=(142, 140, 136)); m.prism(O + g * 1.3, 118, 119.2, facade((210, 203, 188), W, 9, 0, 1.5, .5), hollow=True)
    m.box(-24, 19.6, -7.6, 17.6, 97, 121, 0, cut=True); m.prism(rect(-24.5, 20.1, -8.1, 18.1), 96, 117, f, hollow=True, windows=True); m.box(-24, 19.6, -7.6, 17.6, 95, 96.2, (160, 156, 148)); [m.prism(circle(5, 20, a, 3), 96, 98.4, (224, 218, 204), top=circle(.5, 20, a, 3)) for a in (-13.5, -2.5, 8)]
    for a0, a1, b0, b1, y in ((-9.5, 14, -25.5, -8.5, 125.8), (20, 37, -25.8, -8, 127), (20, 37, -8, 3.5, 125.5), (-41, -27, -2.5, 4.5, 122.3), (-25, -17, -15.5, -9.5, 122.5), (28, 35, 15, 23, 125.8), (-25, -21, 17, 23, 122), (28, 34, -16, -10, 130.5)): m.box(a0, a1, b0, b1, 117, y, facade(W, (120, 122, 122), 4., 2.6, 3., 1.5), roof=(142, 140, 136))
    m.prism(circle(4.6, 24, 18.5, -15.5), 117, 127, (196, 196, 184)); m.prism(circle(4.8, 24, 18.5, -15.5), 127, 131, (136, 156, 134), top=circle(.6, 24, 18.5, -15.5))
    m.box(-13.2, 9.2, 35, 48, 82, 98, facade((206, 199, 184), (92, 88, 84), 16, 2.4, 4.6, 2.2), roof=(186, 180, 168)); m.prism(rect(-13.8, 9.8, 35, 48.6), 97.4, 99.4, W, hollow=True); m.box(-6, 2, 46, 53, 90, 92.4, (52, 50, 52))
    for a in np.arange(-12.5, 9, 3.9): m.prism(circle(.7, 8, a, 36), 98, 115.6, W)                                                 # the tall half columns over the door
    for a in (-10.5, 6.5): m.line([(a, 118, 34), (a, 132, 34)], .5, (206, 206, 202))
    t = facade((204, 197, 184), (92, 98, 104), 2.95, 1.1, 3.35, 1.); m.box(-44.6, -24.4, -71.6, -42, 66, 163.3, t, roof=ROOF, windows=True); m.box(-44.4, -27, -43, -33.6, 66, 163.3, (204, 197, 184)); m.box(-43.6, -27.4, -48, -33.6, 163, 169.8, (198, 191, 178), roof=ROOF)
    m.box(-36.6, -32.6, -72.6, -69, 88, 168, facade((168, 176, 180), (104, 124, 138), 2.95, .5), windows=True); m.prism(circle(3., 16, -34.6, -69.6), 168, 170.4, (176, 178, 174)); m.prism(circle(2.4, 16, -34.6, -69.6), 170.4, 177, (150, 154, 150), top=circle(.3, 16, -34.6, -69.6)); m.line([(-34.6, 176, -69.6), (-34.6, 187, -69.6)], .5, (206, 206, 202))
@landmark("mark_hopkins", (37.7916, -122.4103), 81.5)
def hopkins(m):
    B, T = (200, 178, 150), (216, 206, 188); f = facade(B, (80, 80, 82), 3.3, 1.5, 3.1, 1.6); k = dict(roof=(196, 192, 184), windows=True)
    O = P((-17, -24.2), (1.8, -24.2), (1.8, -8.4), (18.4, 7.8), (34.6, 7.8), (34.6, 26.8), (5.2, 26.8), (5.2, 21), (-10.6, 5.6), (-17, 5.6)); m.prism(O, 76, 139, f, **k)
    m.prism(P((1.8, -32.4), (35.7, -32.4), (35.7, 7.7), (18.4, 7.7), (1.8, -8.4)), 72, 95.4, facade((204, 190, 168), (86, 86, 86), 4.6, 2., 4., 1.8), **k)
    c = O.mean(0); o = lambda e: O + np.sign(O - np.where(np.arange(10)[:, None] < 5, (-7, -9), (12, 17)) * 1.) * 0 + (O - c) / np.hypot(*(O - c).T)[:, None] * e
    m.prism(o(.5), 131, 132, T); m.prism(o(.7), 137, 139, T); m.prism(o(.6), 139, 140.8, facade(T, B, 9, 0, 2.2, 1.), hollow=True); m.prism(o(.5), 95, 96, T)
    C = P((-.2, -8.7), (2.3, -8.7), (18.9, 7.5), (18.9, 9.8), (7.4, 21.5), (5.2, 21.5), (-11.4, 5), (-11.4, 3)); mid = P(3.8, 6.4); s = lambda q: mid + (C - mid) * q
    m.prism(C, 138, 150.5, facade(B, (80, 80, 82), 3.3, 1.3, 2.6, 1.2), windows=True); m.prism(s(1.03), 150.2, 151.4, T); m.prism(C, 151.4, 154.8, facade(T, (72, 92, 104), 9, 0, 2.6, .5), windows=True); m.prism(s(1.03), 154.8, 156.2, T)                  # the Top of the Mark
    m.prism(s(.95), 156, 163.5, (122, 100, 82), top=s(.34)); [m.prism(circle(.7, 6, *q), 156, 159, T) for q in s(.98)]; m.prism(s(.36), 163.5, 166.5, T, top=s(.2)); m.line([(3.8, 166, 6.4), (3.8, 184, 6.4)], .5, (206, 206, 202)); m.box(4, 7.5, 6.2, 6.6, 180.5, 183, (170, 80, 80)); m.prism(P((15, 12), (20, 17), (17, 19.5), (12, 15)), 139, 146.5, B)
    d = P(-1, 1) / 2 ** .5; e = P(1, 1) / 2 ** .5; q = P(-2.7, 13.3); m.prism(P(q - 7.5 * e - 2 * d, q + 7.5 * e - 2 * d, q + 7.5 * e + 1.2 * d, q - 7.5 * e + 1.2 * d), 80, 97.5, facade((222, 214, 198), (84, 82, 82), 8.7, 2.6, 5., 1.4), roof=T, windows=True)       # white porch in the angle
@landmark("old_mint", (37.7829, -122.4073), 45)
def mint(m):
    S = (172, 164, 148); f = facade(S, (74, 74, 74), 8.6, 2.4, 4.2, 2.4, base=-1.); k = dict(roof=(150, 148, 142)); c = 17.9
    m.box(c - 31.2, c + 31.2, -12.6, 34.6, 8, 25.6, f, **k); stack(m, [(*sorted((c + s * 34.8, c + s * 20.8)), b0, b1, 26) for s in (1, -1) for b0, b1 in ((-16.4, -2.4), (22, 36.2))], f, 8, **k)
    for b0, b1, e in ((-15.6, 11.2, -19.8), (22.6, 35, 39.8)):
        lo, hi = min(b0, e), max(b1, e); m.box(c - 10.4, c + 10.4, lo + (4 if e < 0 else 0), hi - (4 if e > 0 else 0), 8, 25, f); m.box(c - 10.4, c + 10.4, *sorted((e, e - np.sign(e) * 5)), 8, 13.6, S)
        for a in np.arange(c - 9.4, c + 9.5, 3.76): m.prism(circle(.8, 10, a, e - np.sign(e) * 1.2), 13.6, 23.6, (184, 176, 160))
        m.box(c - 10.8, c + 10.8, lo, hi, 23.6, 25.6, S); m.prism(rect(c - 10.8, c + 10.8, lo, hi), 25.6, 29, (156, 152, 144), top=rect(c - .4, c + .4, lo, hi))
    m.prism(rect(c - 31.8, c + 31.8, -13.2, 35.2), 24.6, 25.8, (184, 176, 160), hollow=True); m.box(3, 32.8, 11.2, 22.8, 10, 31, 0, cut=True); m.prism(rect(2.5, 33.3, 10.7, 23.3), 10, 25.6, f, hollow=True); m.box(3, 32.8, 11.2, 22.8, 9, 10.5, (150, 146, 138))
    for a in (11.6, 24.2): m.box(a - 1.9, a + 1.9, 27, 31, 25, 39.6, (164, 124, 100)); m.box(a - 2.4, a + 2.4, 26.5, 31.5, 39.6, 41.2, S)
