"""Towers of the Financial District and South of Market. Outlines, floor heights and window bays are read off the lidar's
returns, sliced by height; heights are above the sea, not the street. Colours are by eye, from photos on Wikimedia Commons."""
import numpy as np
from landmarks import circle, landmark, rect, rounded
def spots(m):
    """Where the voxels of the last part are, in the model's frame (a, y, b), and the way their walls face (radians, nan inside)."""
    p = m.parts[-1]; d = (p[:, [0, 2]] + .5) * m.r - m.o; w = p[:, 6] % 64; t = (w - 1) * np.pi / 24 - np.arctan2(m.u[1], m.u[0]); return d @ m.u, (p[:, 1] + .5) * m.r, d @ m.n, np.where(w > 0, t, np.nan)
def tint(m, k, rgb): m.parts[-1][k, 3:6] = rgb
def clad(m, wall, glass, floor=4., at=0., band=1.2, bay=0., pier=1., off=(0, 0), lo=0., hi=999., diag=False, span=None):
    """Glaze the last part between lo and hi, on a grid fixed in the model and not in each wall: a band of wall from height `at` and every
    floor from there; piers centred on off (along a, along b) and every bay from there. span: another colour for the bands."""
    a, y, b, t = spots(m); s = ~np.isnan(t) & (y > lo) & (y < hi); c, n = np.abs(np.cos(t)), np.abs(np.sin(t)); g = np.where(n > c, a - off[0], b - off[1])
    if diag: g = np.where(np.minimum(c, n) > .5, (b * np.cos(t) - a * np.sin(t)), g)
    e = max(pier, m.r * (abs(m.u[0]) + abs(m.u[1]))); fine = bay and e < .6 * bay          # a pier no thinner than the rows of voxels in a turned wall; too close together for this grid, they blend into the glass
    if bay and not fine: glass = tuple(np.add(np.array(glass) * (1 - pier / bay), np.array(wall) * pier / bay).astype(int))
    f = (y - at) % floor < max(band, m.r); q = (g + e / 2) % bay < e if fine else np.zeros(len(y), bool); tint(m, s & ~q & ~f, glass); tint(m, s & f & ~q, span or wall); tint(m, s & q, wall)
def tower(m, P, y0, y1, wall, glass, roof=(136, 134, 130), cap=0., **k): m.prism(P, y0, y1, wall, roof=roof, windows=True); clad(m, wall, glass, **{"hi": y1 - cap, **k})
def pts(*v): return np.array(v, float).reshape(-1, 2)

# --- 555 California: bay windows folded like a paper fan, and corners that stand while the middle steps back ----------------
@landmark("california_555", (37.79211, -122.40377), 81)
def california_555(m):
    wall, glass = (116, 98, 91), (60, 60, 68); W, E, N, S = -20.7, 23.2, -37.8, 36.2; sb, ea = 6.1, 6.13; bs, as_ = -31.2 + sb * np.arange(11), -14. + ea * np.arange(6)
    def side(q, dep, out, sign):
        """Peaks at q with their depth, valleys between; next to a corner that stays, the wall runs straight to the first valley."""
        o = [(q[0], out)]
        for i in range(len(q) - 1):
            d = max(dep[i], dep[i + 1])
            if not (d and (i == 0 or i == len(q) - 2)): o.append(((q[i] + q[i + 1]) / 2, out - sign * (d + 2.1)))
            if i < len(q) - 2 and not (dep[i + 1] and (i == 0 or i == len(q) - 3)): o.append((q[i + 1], out - sign * dep[i + 1]))
        return o + [(q[-1], out)]
    def plan(y):
        f = np.zeros(11); f[5:7] = 2.1 * (y > 194); f[7:10] = 2.1 * (y > 202); f[1:5] = 2.1 * (y > 214); f[1:10] += 2. * (y > 222)
        s = np.array([0, y > 202, y > 194, y > 194, y > 202, 0]) * 4.; n = np.array([0, y > 214, y > 206, y > 206, y > 214, 0]) * 4.
        A = [(u, v) for u, v in side(as_, n, N, -1)]; B = [(v, u) for u, v in side(bs, f, E, 1)]; C = [(u, v) for u, v in side(as_, s, S, 1)][::-1]; D = [(v, u) for u, v in side(bs, f, W, -1)][::-1]
        return pts(*A, (20.6, -35.3), *B, (20.6, 33.8), *C, (-18.2, 33.8), *D, (-18.2, -35.3))
    L = (9, 194, 202, 206, 214, 222, 241)
    for y0, y1 in zip(L[:-1], L[1:]):
        m.prism(plan(y0 + 1), y0, y1, wall, roof=(110, 100, 95), windows=True); clad(m, wall, glass, 4.005, 124.7, 1.4, 6.1, 1.3, (1.1, -3.9), lo=30)
        clad(m, wall, (74, 66, 66), 40, 176.5, 1, 6.1, 1.3, (1.1, -3.9), lo=170, hi=177.4); clad(m, wall, (70, 74, 82), 50, 29, 2, 6.1, 1.6, (1.1, -3.9), hi=30); clad(m, wall, (72, 66, 66), 50, 0, 0, 6.1, 1.3, (1.1, -3.9), lo=236, hi=239.5)
    z = lambda q, o, s: [v for i in range(len(q) - 1) for v in ((q[i], o), ((q[i] + q[i + 1]) / 2, o + s))]; k, e = np.linspace(-24, 22.6, 9), np.linspace(-7, 9.4, 4)
    m.prism(pts(*z(e, -26.5, 1.8), *[(v, u) for u, v in z(k, 12, -1.8)], *z(e[::-1], 25, -1.8), *[(v, u) for u, v in z(k[::-1], -9.5, 1.8)]), 241, 252, wall, hollow=True); m.box(-7.6, 10, -24.4, 23, 241, 246.3, (110, 104, 100)); m.box(-5, 7.6, -22.5, -4.5, 246, 252, (124, 116, 112)); m.box(0, 7.5, 7, 20.5, 252, 253.7, (126, 120, 116))

# --- 181 Fremont: a folded, tapering glass tower with its braces outside ------------------------------------------------------
@landmark("fremont_181", (37.78974, -122.39535), 45)
def fremont_181(m):
    M, F, G = (208, 213, 215), (184, 196, 198), (112, 150, 152); Y = np.array([3, 35, 84, 149, 157, 218.5, 234.])
    C = np.array([[(-16.2, 15), (22, 15), (22, -15.5), (-16.2, -15.5)], [(-16, 15), (21.6, 14.6), (22, -15.5), (-15.8, -15.5)], [(-15.7, 14.9), (20.4, 13.1), (21.8, -15.4), (-14.9, -15.5)], [(-14.4, 13), (20, 13), (20, -15.5), (-14.4, -15.5)], [(-14.4, 13), (20, 13), (20, -15.5), (-14.4, -15.5)], [(-14.4, 12.7), (18.2, 11.4), (17.6, -13.2), (-12.2, -13.6)], [(-14.3, 12.7), (17.8, 11), (17, -12.6), (-11.6, -13.1)]], float)      # corners: sw, se, ne, nw
    at = lambda i, y: np.array([np.interp(y, Y, C[:, i, j]) for j in (0, 1)])
    V = ((3, 35, (-16, -26.4, 8.4), (-15.6, -25.4, 7.6)), (35, 84, (-15.6, -25.4, 7.6), (-14.2, -22.9, 5.7)), (84, 149, (-14.2, -22.9, 5.7), (-14.4, -15.6, 2.9)))
    for y0, y1, p, q in V: m.prism(rect(p[0], p[2], p[1], -14), y0, y1, M, top=rect(q[0], q[2], q[1], -14), windows=True, roof=(150, 154, 156)); clad(m, F, G, 3.8, .1, .5, 1.525, .5, (1.3, 1.3), lo=12)      # the north wing leans on the tower
    for i in range(5):
        if i == 3: m.prism(C[3] * .86, 149, 157, (74, 92, 100)); continue
        m.prism(C[i], Y[i], Y[i + 1], M, top=C[i + 1], windows=True, roof=(150, 154, 156)); clad(m, F, G, *((3.8, .1) if i < 3 else (3.49, .5)), .5, 1.525, .5, (1.3, 1.3), lo=12)
    m.prism(C[5], 218.5, 234, F, top=C[6], hollow=True); clad(m, F, (138, 166, 168), 99, 0, 0, 1.525, .5, (1.3, 1.3)); a, y, b, _ = spots(m); u, v = np.clip((a + 14.3) / 32, 0, 1), np.clip((12.7 - b) / 26, 0, 1)
    m.parts[-1] = m.parts[-1][y < (1 - u) * ((1 - v) * 234 + v * 219) + u * ((1 - v) * 219 + v * 229)]; m.box(-8, 14, -10, 7, 218, 226, (150, 154, 156)); m.box(3, 13, -9.5, -1.5, 226, 230, (160, 163, 165))      # the crown rises to two corners
    def brace(p, y0, q, y1, d=1.6):
        """From corner p (or a point) at height y0 to q at y1, on the face between them."""
        f = lambda c, y: at(c, y) if isinstance(c, int) else np.array(c, float); m.line([((g := f(p, y0 + (y1 - y0) * t) * (1 - t) + f(q, y0 + (y1 - y0) * t) * t)[0], y0 + (y1 - y0) * t, g[1]) for t in np.linspace(0, 1, 50)], d, M)
    for c, e in ((0, 234), (1, 219), (2, 229), (3, 219)): m.line([(at(c, y)[0], y, at(c, y)[1]) for y in (3, 35, 84, 149, 157, 218.5, e)], 1.8, M)
    for v in ((1, 149, 0, 84), (0, 84, 1, 12), (1, 149, 2, 84), (2, 84, 1, 12), ((3, -15.6), 149, 2, 84), (3, 149, 0, 84), (0, 84, (-15.6, -16), 24), (1, 157, 0, 234), (1, 157, 2, 229), (3, 157, 2, 229), (3, 157, 0, 234)): brace(*v)
    m.line([(2.9, 149, -15.6), (5.7, 84, -22.9), (8.4, 3, -26.4)], 1.4, M); m.line([(-14.4, 149, -15.6), (-14.2, 84, -22.9), (-16, 3, -26.4)], 1.6, M)
    for i in range(4):                                                                                              # the open floor between offices and flats
        p, q = C[3][i], C[3][(i + 1) % 4]; o = (p + q) / 2; [m.line([(*p[:1], y, p[1]), (q[0], y, q[1])], 1.2, M) for y in (149, 156.8)]; [m.line([(o[0], 149, o[1]), (e[0], 156, e[1])], 1.2, M) for e in (p, q)]
    for i in range(40): t = i / 39; m.line([(-14.2, 234 + 18.7 * t, 12.7), (-14.2 + 2. * (1 - t), 234 + 18.7 * t, 12.7)], .5, M)                                                                      # the spire is a thin blade

# --- 345 California Center: two diamonds joined by a glass bridge, each with a tall mast ---------------------------------------
@landmark("california_345", (37.7926, -122.40045), 81, clear=1)
def california_345(m):
    wall, glass = (158, 154, 150), (78, 88, 102); A = .4; k = dict(floor=3.87, at=111.7, band=1.7, bay=3.9, pier=1.5, off=(.4, -2.4), diag=True); arrow = lambda b: pts((-10, b), (A, b + (13 if b < 0 else -13)), (10.8, b))
    m.box(-20.4, 22, -41.8, 41.2, 3, 23.5, (176, 164, 148), roof=(160, 154, 146), windows=True); clad(m, (176, 164, 148), (84, 88, 94), 4.6, 4, 1.4, 4.2, 1.6)
    for b in (-42.5, 42): m.prism(arrow(b), 8, 30, 0, cut=True); m.prism(arrow(b), 3, 8, (150, 142, 132))                                                          # entrances cut into the podium
    m.prism(pts((A, -35), (14.3, -21.2), (13.1, -20.2), (15.8, -18), (15.8, 17), (13.1, 19.2), (14.3, 20.3), (A, 34.2), (-13.4, 20.3), (-12.3, 19.2), (-14.8, 17), (-14.8, -18), (-12.3, -20.2), (-13.4, -21.2)), 3, 144.5, wall, roof=(140, 136, 132), windows=True); clad(m, wall, glass, lo=20, **k)
    m.prism(rect(-10.8, 11.8, -17, 16), 144.5, 151, wall, top=rect(-10.8, 11.8, -12, 11), roof=(112, 110, 110)); m.box(-7, 8, -11, 10, 151, 157.6, (110, 108, 108))
    for s, c in ((-1, -21.2), (1, 20.3)):
        tower(m, pts((A - 13.8, c), (A, c - 13.8), (A + 13.8, c), (A, c + 13.8)), 140, 188.7, wall, glass, cap=1.5, **k); i = (-10.4, 9.5)[s > 0]
        m.prism(pts((A - 7.6, i), (A, i - 6.6), (A + 7.6, i), (A, i + 6.6)), 151, 193.3, wall, roof=(140, 136, 132), windows=True); clad(m, wall, glass, lo=151, hi=191, **k)
        m.prism(circle(8.2, 4, A, i + s * 5), 188.7, 191, (146, 142, 138)); q = (-4.5, 3.7)[s > 0]; m.box(A - 1.7, A + 1.7, q - 1.7, q + 1.7, 193, 205, (196, 196, 194)); p = (-3.8, 2.7)[s > 0]; m.box(A - .9, A + .9, p - .9, p + .9, 205, 214.8, (200, 200, 198)); m.line([(A, 214, p), (A, 222.5, p)], .5, (190, 190, 190))
    m.box(-1.4, 2.2, -5.5, 4.6, 157.6, 188.2, (196, 200, 202), windows=True); clad(m, (196, 200, 202), (120, 168, 178), 3.87, 111.7, .5, 1.8, .5)

# --- Millennium Tower: fins on one side of a long diagonal, bare glass on the other, and a slanting crown -----------------------
@landmark("millennium_tower", (37.79042, -122.3962), 45)
def millennium(m):
    fin, line, glass = (168, 176, 182), (150, 164, 178), (84, 108, 136); P = pts((-20.8, -14.6), (-10.3, -14.6), (-10, -16.5), (10.5, -16.5), (11.6, -14.6), (23.3, -14.6), (23.3, 2), (22.2, 2), (22.2, 13.4), (11.6, 13.4), (10.5, 15.4), (-9.6, 15.4), (-10.2, 13.4), (-21.8, 13.4), (-21.8, -2), (-20.8, -2))
    m.prism(P, 2, 184.8, fin, roof=(146, 150, 152), windows=True); clad(m, line, glass, 3.12, 3.7, .6); a, y, b, t = spots(m); S = np.abs(np.sin(t)) > .7; q = np.where(b > 0, a, -a); w = ~np.isnan(t) & (y > 14)
    z = w & np.where(S, (q < 44 - .3 * y) & (q > 3 - .3 * y), y > 122 - 1.7 * abs(b)); u = np.where(S, a, b); tint(m, z, (92, 110, 128)); tint(m, z & (u % 1.5 < .72), fin) if m.r < .9 else tint(m, z, (130, 143, 155))
    m.prism(P, 184.8, 192.3, line, hollow=True); clad(m, line, glass, 3.12, 3.7, .6, 1.5, .5); m.box(-9.6, 10.5, -15.8, 14.8, 184, 188.4, (140, 144, 146))
    H = pts((-21.8, -3.2), (9, -14.6), (23.3, -14.6), (23.3, 3.2), (-6, 13.4), (-21.8, 13.4)); m.prism(H, 184, 191.5, line); m.prism(H, 191.5, 199.9, (166, 178, 188), top=pts((-21.8, 10.4), (17, -14.6), (23.3, -14.6), (23.3, -11.8), (-16, 13.4), (-21.8, 13.4)), roof=(128, 144, 158))       # a louvred roof, folded up to a ridge from corner to corner
    a, y, b, _ = spots(m); tint(m, (a * .88 - b * .48) % 3 > 1, (118, 138, 156))

# --- 50 Fremont (Salesforce West): white granite between glass corners cut in steps ---------------------------------------------
def notched(a0, a1, b0, b1, n, s=2.25):
    """A rectangle whose corners go in by n steps of s."""
    k = [(i * s, (n - j) * s) for i in range(n + 1) for j in ((i, i + 1) if i < n else (i,))]; f = lambda sa, sb, o: [((a0 + u) if sa else (a1 - u), (b0 + v) if sb else (b1 - v)) for u, v in o]
    return pts(*f(1, 1, k), *f(0, 1, k[::-1]), *f(0, 0, k), *f(1, 0, k[::-1]))
@landmark("fremont_50", (37.79052, -122.39726), 45)
def fremont_50(m):
    wall, glass = (208, 206, 200), (92, 118, 144); k = dict(floor=3.97, at=153, band=2.1, bay=4.65, pier=1.6, off=(-10.6, -8.9))
    for y0, y1, n in ((2, 119.5, 2), (119.5, 177.6, 4)):
        tower(m, notched(-24.9, 27.1, -18.3, 20.2, n), y0, y1, wall, glass, cap=2 * (y0 > 9), lo=9, **k); a, y, b, t = spots(m); c = (np.abs(a - 1.1) > 26 - 2.25 * n - 1.2) & (np.abs(b - .95) > 19.2 - 2.25 * n - 1.2) & ~np.isnan(t) & (y > 9)
        tint(m, c, (112, 146, 174)); tint(m, c & ((y - 153) % 3.97 < .5), (170, 182, 192)); e = ~np.isnan(t) & ~c & (y > 67.3) & (y < 75.4) & (((np.where(np.abs(np.sin(t)) > .7, a + 10.6, b + 8.9)) + .8) % 4.65 > 1.6); tint(m, e, (128, 112, 106))
    tower(m, notched(-22.6, 24.8, -16.1, 17.9, 4), 177.6, 185, wall, glass, floor=9, at=183.5, band=2, bay=2.25, pier=.8); m.prism(notched(-20.3, 22.5, -13.8, 15.6, 4), 185, 187.5, wall, roof=(170, 168, 162))

# --- Park Tower: three stacked blocks with gardens cut out of the corners --------------------------------------------------------
@landmark("park_tower", (37.7904, -122.39426), 45.5)
def park_tower(m):
    line, glass = (146, 172, 194), (92, 132, 168); k = dict(floor=3.95, at=3.6, band=.5, bay=4.5, pier=.5, lo=4)
    tower(m, pts((-29.3, -16.2), (24.5, -30), (24.5, 26), (-29.3, 26)), 2.5, 49.2, line, glass, roof=(150, 156, 146), **k); tower(m, rect(-20.4, 24.3, -16.1, 26), 49.2, 110.8, line, glass, roof=(148, 152, 144), **k); tower(m, rect(-20.4, 24.3, -16.1, 16.6), 110.8, 183, line, glass, **k)
    for ys, c in (((52.6, 64.2, 75.8, 87.4, 98.9), (-21, -14.4, 10.8, 27)), ((110.6, 122, 133.6, 145.2, 156.6, 168.2), (16.4, 25, -17, -4))):
        for y in ys:
            top = 183.5 if y > 168 else y + 7.7; m.box(*c, y, top, 0, cut=True); a0, a1, b0, b1 = np.clip(c[:2], -20.4, 24.3).tolist() + np.clip(c[2:], -16.1, 26).tolist(); m.box(a0, a1, b0, b1, y - .6, y, (164, 168, 158), roof=(120, 134, 104)); d = (76, 88, 98)
            m.box(*((a1, a1 + .5) if a0 < 0 else (a0 - .5, a0)), b0, b1, y, top, d); m.box(a0, a1, *((b0 - .5, b0) if b0 > 0 else (b1, b1 + .5)), y, top, d); m.box(a0, a1, b0, b1, top, top + .5, (120, 134, 146)) if y < 168 else 0
    m.prism(rect(-20.4, 24.3, -16.1, 16.6), 183, 190, line, hollow=True); clad(m, line, (112, 148, 180), 99, 0, 0, 1.5, .5); a, y, b, _ = spots(m); m.parts[-1] = m.parts[-1][(y < 181.6 + (b + 16.1) * .225) & ~((a > 16) & (b < -4))]                    # a screen that slopes to the north
    m.box(-15, 4.5, -14, -5, 182.8, 184, (170, 170, 166)); m.box(-12, 15, 3, 9, 183, 185, (172, 172, 168))

# --- 101 California: a cylinder of thin saw-toothed piers, with one flat notch ----------------------------------------------------
@landmark("california_101", (37.79287, -122.39796), 34)
def california_101(m):
    wall, glass = (182, 166, 154), (84, 112, 136); A = 1.95; bay = 2 * np.pi / 64
    def plan(R): t = np.radians(np.arange(-180, 180, 3.) + 1.5); P = np.column_stack([A + R * np.cos(t), R * np.sin(t)]); P = P[~((P[:, 0] < -19.9) & (P[:, 1] < -.7))]; j = int(np.argmin(np.where(P[:, 1] < -.7, P[:, 0], 99))); return np.concatenate([P[j:], P[:j], pts((-26.2 + 28.2 - R, -.7), (-19.9, -.7))])
    m.prism(circle(24.5, 48, A), 2, 31, (112, 134, 146), windows=True); clad(m, (150, 150, 146), (112, 136, 150), 4.5, 4, .5)
    for i in range(32): t = (i + .5) * 2 * bay; x, z = A + 27.3 * np.cos(t), 27.3 * np.sin(t); m.box(x - .9, x + .9, z - .9, z + .9, 2, 31, wall) if not (x < -19 and z < -.7) else 0                      # it stands on tall columns over a glass lobby
    for y0, y1, R in ((30.5, 141, 28.3), (141, 160, 28.), (160, 175, 27.7), (175, 187.6, 27.3)):
        m.prism(plan(R), y0, y1, wall, roof=(120, 118, 116), windows=True); a, y, b, t = spots(m); g = ~np.isnan(t) & (y > 32) & (y < y1 - 1); q = np.arctan2(b, a - A) % bay * R < 1.1; q = np.where((a < -18) & (b < 0) & (a > -20.8), b % 2.75 < .5, np.where((abs(b + .7) < .8) & (a < -19), a % 2.75 < .5, q))
        tint(m, g & ~q, glass); tint(m, g & ~q & ((y - 1.7) % 3.76 < .5), (112, 134, 150))
    m.box(-8.4, 12.4, -10.4, 10.6, 187, 190.4, (150, 146, 142), roof=(120, 118, 116)); m.prism(rect(-7.5, 11.5, -9.5, 9.7), 190, 192.6, (160, 158, 156), hollow=True)

# --- Embarcadero Center: four slabs of narrow concrete ribs, stepped at the ends and at the top -------------------------------------
EC = dict(     # name: (centre, [(outline, top)])
    embarcadero_center_1=((37.79448, -122.39964), [(pts((-11, -32), (-5.5, -32), (-5.5, -33), (.2, -33), (.2, -38.2), (5.8, -38.2), (5.8, -39.4), (10.8, -39.4), (10.8, 28.3), (5, 28.3), (5, 29.5), (-.6, 29.5), (-.6, 34.5), (-6, 34.5), (-6, 35.7), (-11, 35.7)), 162.2), (rect(10, 16.9, -21.2, 17.3), 136.6), (rect(-16.9, -10, -21.2, 23.4), 114.6), (pts((-5.5, -33), (.2, -33), (.2, -38.2), (5, -38.2), (5, 29.5), (-.6, 29.5), (-.6, 34.5), (-5.5, 34.5)), 177)]),
    embarcadero_center_2=((37.7948, -122.3983), [(pts((-40.6, -25.8), (-30, -25.8), (-30, -21.9), (-17.6, -21.9), (-17.6, -25.8), (-6.5, -25.8), (-6.5, 40.8), (-12.3, 40.8), (-12.3, 45.8), (-18, 45.8), (-18, 47), (-23.9, 47), (-23.9, 51.9), (-29.4, 51.9), (-29.4, 53.2), (-34.6, 53.2), (-34.6, 46.9), (-40.6, 46.9)), 118.3), (pts((-29.1, -21.9), (-17.9, -21.9), (-17.9, 47), (-23.9, 47), (-23.9, 51.9), (-29.1, 51.9)), 129.9)]),
    embarcadero_center_3=((37.79505, -122.3972), [(pts((-28.2, -20.5), (-22.4, -20.5), (-22.4, -26.8), (-17.2, -26.8), (-17.2, -25.5), (-11.8, -25.5), (-11.8, -20.6), (-6, -20.6), (-6, -19.4), (-.2, -19.4), (-.2, -14.5), (5.6, -14.5), (5.6, 52), (-5.1, 52), (-5.1, 48.2), (-17.4, 48.2), (-17.4, 52), (-28.2, 52)), 118.3), (pts((-16.9, -25.5), (-11.8, -25.5), (-11.8, -20.6), (-5.7, -20.6), (-5.7, 48.3), (-16.9, 48.3)), 129.9)]),
    embarcadero_center_4=((37.7953, -122.39619), [(pts((-12.9, -25), (-6.6, -25), (-6.6, -29.9), (0, -29.9), (0, -31.1), (5.6, -31.1), (5.6, -29.9), (12.4, -29.9), (12.4, 25.8), (5.7, 25.8), (5.7, 30.5), (-.6, 30.5), (-.6, 31.7), (-6.6, 31.7), (-6.6, 30.5), (-12.9, 30.5)), 162.2), (rect(-19.6, 19.1, -23.8, 24.4), 154.6), (pts((-6.6, -29.9), (0, -29.9), (0, -31.1), (5.6, -31.1), (5.6, 30.5), (-.6, 30.5), (-.6, 31.7), (-6.6, 31.7)), 176.8)]))
def embarcadero(m, blocks):
    wall, glass, span = (178, 166, 148), (88, 88, 92), (156, 145, 130)
    for P, y1 in blocks:
        m.prism(P, 2, y1, wall, roof=(158, 158, 154), windows=True); clad(m, wall, glass, 3.655, 68.4, 1.5, 2.44, 1.2, (.3, .6), lo=14, hi=y1 - 1.6, span=span); a, y, b, t = spots(m); tint(m, ~np.isnan(t) & (y > 4) & (y < 10) & (np.where(np.abs(np.sin(t)) > .7, a, b) % 7.3 > 2), (82, 80, 80))
    P, y1 = blocks[-1]; c = P.mean(0); m.box(c[0] - 3.5, c[0] + 3.5, c[1] - 7, c[1] + 7, y1, y1 + 1.5, (150, 150, 148))
for _n, (_at, _b) in EC.items(): landmark(_n, _at, 81)(lambda m, b=_b: embarcadero(m, b))

# --- plainer neighbours: a table and one helper -----------------------------------------------------------------------------------------
B77 = pts((-17.2, -29.7), (20.8, -29.7), (20.8, -23.6), (23.9, -23.6), (23.9, 24), (21.1, 24), (21.1, 30), (-17, 30), (-17, 24), (-20.2, 24), (-20.2, -23.6), (-17.2, -23.6))
PLAIN = dict(  # name: (centre, turn, outline, foot, top, wall, glass, cladding, [boxes on the roof: a0, a1, b0, b1, y0, y1])
    market_575=((37.78956, -122.40036), 45.5, rect(-23.7, 23.7, -13.4, 12.3), 6, 176.6, (204, 198, 186), (76, 84, 96), dict(floor=3.96, at=141.8, band=2., bay=2.8, pier=1.3, off=(-11.1, -3.2), lo=14, cap=7.5), [(-19.7, 19.6, -9.2, 8.1, 176, 183.9)]),
    montgomery_44=((37.78981, -122.40184), 81, pts((-20.4, -31.7), (.2, -31.7), (.2, -2), (30.2, -2), (30.2, 18.6), (-20.4, 18.6)), 8, 181.7, (212, 212, 210), (84, 100, 118), dict(floor=3.805, at=149.8, band=1.6, bay=2.72, pier=1., off=(-11.2, -1.1), span=(134, 140, 146), lo=20, cap=1.5), [(-9, -3.5, -7, 6, 181, 189), (-17, -11, -12, 8, 181, 184)]),
    sansome_1=((37.79042, -122.40126), 81, rounded(-18.1, 18.1, -21.4, 22.3, 3.6), 7, 167.4, (200, 197, 192), (92, 128, 142), dict(floor=3.815, at=138.1, band=2.3, bay=6.15, pier=1.4, off=(-.2, .7), lo=24), [(-13.5, 12.8, -12, 13.2, 179, 184.8)]),
    spear_tower=((37.79329, -122.39452), 45.5, rect(-26.4, 26.6, -17.9, 17.8), 2, 176.8, (220, 214, 202), (62, 72, 84), dict(floor=3.81, at=143.9, band=1., bay=8.65, pier=1.6, off=(.1, 0), lo=9, cap=8.5), [(-11.2, 11.6, -6, 6, 176, 180.7), (-22, -12, -12, 12, 176, 177.8)]),
    beale_77=((37.79179, -122.39576), 45.5, B77, 1, 148.7, (178, 171, 160), (70, 76, 84), dict(floor=3.96, at=113.8, band=1.5, bay=4.63, pier=1.3, off=(1.5, -.3), lo=15, cap=11.7), [(-8, 11.7, -14.4, 14.6, 148, 151.7), (-6, 9.5, -7.3, 7.5, 151, 153.4)]),
    market_525=((37.79052, -122.39917), 45, rect(-22.3, 25.2, -28.6, 28.2), 2, 166.9, (206, 193, 176), (78, 76, 80), dict(floor=3.92, at=69.8, band=1., bay=3.04, pier=1.5, span=(120, 112, 106), lo=16, cap=8.5), [(-7, 8.4, -3.5, 3.4, 166, 168.8)]))
def plain(m, P, y0, y1, wall, glass, c, tops):
    tower(m, P, y0, y1, wall, glass, **c); a, y, b, t = spots(m); g = np.where(np.abs(np.sin(t)) > .7, a - c.get("off", (0, 0))[0], b - c.get("off", (0, 0))[1]); lo = c["lo"]; w = c["bay"] * max(1, round(5 / c["bay"]))
    tint(m, ~np.isnan(t) & (y > y0 + 2) & (y < lo - 1.5) & ((g + 1) % w > 2), (70, 74, 78))                       # a tall open ground floor
    for v in tops: m.box(*v, (168, 165, 158), roof=(150, 148, 143))
    return a, y, b, t, g
def sansome(m, *v):
    wall, glass = v[3:5]; plain(m, *v); m.box(-18.1, 18.1, -18.4, 19.4, 167.4, 179.4, wall, roof=(150, 150, 146)); m.prism(rect(-13, 13, -21.4, 22.3), 167.4, 179.4, wall, top=rect(-13, 13, -18.4, 19.4)); a, y, b, t = spots(m); tint(m, ~np.isnan(t) & (y > 168.5) & (y < 175.5) & ((a + .9) % 6.15 > 1.4) & (np.abs(np.sin(t)) > .7), glass)      # sloping skylights
    [m.box(*sorted((s * 18.1, s * 16.8)), -18.4, 19.4, 179, 184.9, wall) for s in (1, -1)]
def beale(m, *v):
    wall = v[3]; a, y, b, t, g = plain(m, *v); g = ~np.isnan(t) & (y > 137.2) & (y < 147.5) & ((g + .65) % 4.63 > 1.3); m.parts[0][g, 3:6] = (58, 60, 64); m.parts[0][g, 6] %= 64; m.prism(v[0], 148.7, 151, wall, hollow=True)                # the open gallery at the top
    for i in (0, 1):
        for s in (-1.4, 1.4): m.line([(1.9 + (s if i else 0), 153, .2 + (0 if i else s)), (1.9 + (s if i else 0) * .8, 170.5, .2 + (0 if i else s) * .8)], .5, (176, 120, 100))
    [m.line([(1.9 - 1.4 * k, y, .2 - 1.4 * (1 - k)), (1.9 + 1.4 * k, y, .2 + 1.4 * (1 - k))], .5, (176, 120, 100)) for y in range(155, 171, 3) for k in (0, 1)]; m.prism(circle(2.8, 12, 1.9, .2), 170, 172.5, (206, 204, 198)); m.line([(1.9, 172, .2), (1.9, 175.5, .2)], .5, (180, 180, 180))
for _n, _v in PLAIN.items(): landmark(_n, _v[0], _v[1])(lambda m, v=_v, f={"sansome_1": sansome, "beale_77": beale}.get(_n, plain): f(m, *v[2:]) and None)
