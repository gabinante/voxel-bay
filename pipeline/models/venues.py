"""Oracle Park, Chase Center and Kezar Stadium. Profiles and outlines are read off cross-sections of the lidar; heights are above the sea."""
import numpy as np
from scipy import ndimage as ndi
from landmarks import circle, facade, inside, landmark, rect
def along(L, q, closed=False):
    """Distance of points q from the polyline L, positive on its left going along it (a right, b down: the inner side of a bowl drawn from left field round home to right), and how far along L the nearest point is."""
    L = np.asarray(L, float); A, B = (L, np.roll(L, -1, 0)) if closed else (L[:-1], L[1:]); E = B - A; n = np.hypot(*E.T); s0 = np.concatenate([[0], np.cumsum(n)[:-1]]); best = np.full(len(q), 1e9); u = np.zeros(len(q)); sg = np.ones(len(q))
    for a, e, l, s in zip(A, E, n, s0):
        g = q - a; t = np.clip(g @ e / l ** 2, 0, 1); d = np.hypot(*(g - t[:, None] * e).T); k = d < best - 1e-9; best[k] = d[k]; u[k] = s + t[k] * l; sg[k] = np.where(e[0] * g[k, 1] - e[1] * g[k, 0] < 0, 1, -1)
    return best * sg, u
def terrain(m, P, h, y0, top, side=None, step=3, lit=None):
    """Everything inside polygon P up to the height h(q), solid down to y0. top: colour rgb or f(q, y); side: colour of steps over `step` voxels, rgb or f(q, y). h may return nan for no column. lit(q, y): which cells of the steps have windows."""
    P = np.asarray(P, float); r = m.r; w = m.out(P); lo, hi = np.floor(w.min(0) / r).astype(int) - 2, np.ceil(w.max(0) / r).astype(int) + 3; X, Z = np.meshgrid(np.arange(lo[0], hi[0]), np.arange(lo[1], hi[1])); d = (np.column_stack([X.ravel(), Z.ravel()]) + .5) * r - m.o; q = np.column_stack([d @ m.u, d @ m.n])
    H = np.where(inside(P, q), h(q), np.nan); f0 = round(y0 / r); K = np.where(np.isnan(H), f0, np.round(np.nan_to_num(H) / r)).astype(int).reshape(X.shape); low = np.minimum.reduce([np.roll(K, s, a) for a in (0, 1) for s in (1, -1)]); g = ndi.gaussian_filter(K.astype(float), 1.5); gz, gx = np.gradient(g); way = 1 + np.round(np.arctan2(-gz, -gx) / (np.pi / 24)).astype(int) % 48
    i = np.flatnonzero(K.ravel() > f0); n = np.maximum(K.ravel()[i] - np.maximum(np.minimum(low.ravel()[i], K.ravel()[i] - 1), f0), 1); j = np.repeat(i, n); y = K.ravel()[j] - 1 - (np.arange(len(j)) - np.repeat(np.cumsum(n) - n, n)); up = y == K.ravel()[j] - 1; big = np.repeat(n, n) > step
    col = lambda c: np.asarray(c(q[j], (y + .5) * r)) if callable(c) else np.broadcast_to(c, (len(j), 3)); c = np.where((up | ~big)[:, None], col(top), col(side if side is not None else top)); m.put(np.column_stack([X.ravel()[j], y, Z.ravel()[j]]), c, np.where(big & ~up, way.ravel()[j] + (64 * lit(q[j], (y + .5) * r) if lit else 0), 0))
def pick(*cs):
    """Colour rows by a chain of (mask, colour), the last true one winning."""
    o = np.empty((len(cs[0][0]), 3)); 
    for k, c in cs: o[k] = c[k] if np.ndim(c) == 2 else c
    return o
BRICK, SAND, GREEN, STEEL, CONC, DARK = (150, 88, 70), (206, 194, 170), (60, 92, 78), (70, 98, 88), (176, 174, 166), (66, 72, 74)
# --- Oracle Park ------------------------------------------------------------------------------------------------------
RIM = np.array([(-97, -47), (-106, -40), (-112, -35), (-116, -30), (-120, -24), (-123.5, -17), (-125.5, -10), (-115.5, 9), (-106, 27), (-95.5, 44), (-84, 60.3), (-72, 76), (-62, 88)] + [(67.3 * np.cos(t), 55 + 67.3 * np.sin(t)) for t in np.radians(np.arange(142, 40, -6))] + [(56, 94), (66, 82.7), (79.3, 67), (91.5, 51.3), (95, 46.5)], float)     # outer edge of the canopy
WALL = np.array([(-75, -22)] + [(-10 + 0 * t, 63) for t in (0,)] + [(-6, 66), (0, 67.3), (6, 66), (10, 63), (68, -4)], float)        # foul-side wall of the field
FIELD = np.concatenate([WALL, [(66.5, -15), (42, -57), (37, -66), (-19, -66)]])
@landmark("oracle_park", (37.7784, -122.3893), 85, clear=0)
def oracle(m):
    seat = lambda q, y, u=None: pick((np.ones(len(q), bool), (64, 94, 80)), (np.floor(y / .5) % 2 == 0, (54, 80, 70)), *(((u % 9.2 < 1.1, (158, 156, 148)),) if u is not None else ()))
    bowl = np.concatenate([RIM, [(82, 21), (73, -1), (68, -4), (10, 63), (6, 66), (0, 67.3), (-6, 66), (-10, 63), (-75, -22), (-82, -28)]])
    sx, sy = np.array([0, 1.9, 2, 8, 18, 18.1, 21.8, 22, 26, 26.1, 30, 30.1, 50, 51]), np.array([35.5, 35.5, 35.3, 34, 28.3, 26.4, 26.4, 25.4, 23.8, 14.4, 13.4, 8.3, 4.7, 4.7])
    def rake(q):
        s, u = along(RIM, q); return np.interp(s, sx, sy)
    def tint(q, y):
        s, u = along(RIM, q); return pick((s < 99, seat(q, y, u)), ((s > 18) & (s < 22), CONC), ((s < 2), CONC), ((s > 50), CONC))
    def front(q, y):
        s, u = along(RIM, q); o = np.where((u % 6 < 1)[:, None], SAND, BRICK); o = np.where(((y > 12) & (y < 13))[:, None], SAND, o); o = np.where(((y > 18) & ((y - 18) % 5.4 > 1.2) & (u % 6 > .8))[:, None], DARK, np.where((y > 18)[:, None], STEEL, o)); return np.where(((s > 2))[:, None], np.where((y % 5 < 1.6)[:, None], (184, 182, 172), (52, 60, 62)), o)
    # outer ring and the buildings that lean on the bowl
    blocks = (([(-133.5, -2), (-124, -9), (-90, 50), (-93, 52)], 19.2), ([(-97, -56), (-90, -40), (-98, -47), (-125, -10), (-133, -15), (-145, -21)], 27.5), ([(-105, -57), (-100, -49), (-137, -19), (-143, -25)], 32.3), ([(-60, 90), (-36, 108), (0, 122), (36, 111), (56, 94), (62, 101), (36, 130), (12, 131), (8, 134), (4, 134), (-12, 146), (-20, 141)], 25.8), ([(56, 104), (64, 112), (38, 142), (30, 135)], 31.4),
              ([(56, 94), (91, 52), (100, 58), (104, 78), (92, 90), (76, 102), (66, 110)], 14.6), ([(86, 58), (92, 50), (100, 58), (92, 67)], 24.5))
    for P, y in blocks: m.prism(P, 2.5, y, facade(SAND, BRICK, 5.2, .8, 6., .6) if y < 20 else facade(BRICK, (92, 104, 108), 5.2, 2.2, 5., 2.2), roof=(168, 164, 156), windows=y > 20)
    for a, b, t, top in ((-137, -12, 32, 34.5), (-11, 138, 30, 33)):                                                                # the clock towers at the two gates
        c, s = np.cos(np.radians(t)), np.sin(np.radians(t)); sq = lambda h: np.array([(a + h * (x * c - z * s), b + h * (x * s + z * c)) for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
        m.prism(sq(6), 2.5, top, facade(SAND, BRICK, 8., 1., 3, .8)); m.prism(sq(7), top, top + .8, SAND); m.prism(sq(6.8), top + .8, top + 5.3, (72, 104, 92), top=sq(.4)); m.line([(a, top + 5, b), (a, top + 13, b)], .5, (200, 200, 196))
    terrain(m, bowl, rake, 2.5, tint, front)
    A = RIM; e = np.gradient(A, axis=0); e /= np.hypot(*e.T)[:, None]; inn = np.column_stack([e[:, 1], -e[:, 0]])                                     # the canopy over the top rows, and its posts
    for i in range(len(A) - 1): m.prism([A[i], A[i + 1], A[i + 1] + inn[i + 1] * 7.6, A[i] + inn[i] * 7.6], 40.7, 41.7, (190, 194, 188), roof=(182, 186, 180))
    L = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(A, axis=0).T))])
    for u in np.arange(1, L[-1], 9.2): p, w = [np.array([np.interp(u, L, F[:, i]) for i in (0, 1)]) for F in (A, inn)]; m.line([(p[0] + w[0], 35, p[1] + w[1]), (p[0] + w[0], 41, p[1] + w[1])], .5, STEEL); m.line([(p[0] + w[0] * 6, 41.7, p[1] + w[1] * 6), (p[0] + w[0] * 6, 44, p[1] + w[1] * 6)], .5, STEEL)
    for p, q in (((-111.5, 13), (-93.5, 44)), ((-79, 65), (-57, 90)), ((55, 91), (84.5, 55.5))):                                       # banks of lights
        p, q = np.array(p, float), np.array(q, float); w = q - p; w /= np.hypot(*w); v = np.array([w[1], -w[0]]) * .8
        m.prism([p, q, q + v, p + v], 55, 60.2, lambda u, y: np.where((((u % 1.5) < 1) & (y % 1.6 < 1))[:, None], (236, 236, 226), (120, 126, 124)))
        for t in np.linspace(3, np.hypot(*(q - p)) - 3, 5): c = p + w * t; m.line([(c[0], 41, c[1]), (c[0], 55, c[1])], .7, STEEL); m.line([(c[0], 42, c[1]), (c[0] + w[0] * 5, 55, c[1] + w[1] * 5)], .5, STEEL) if t < 30 else None
    # the field: mown grass, dirt, lines
    home = np.array([0, 53.2])
    def turf(q, y):
        d = q - home; r = np.hypot(*d.T); fa, fb = (d[:, 0] - d[:, 1]) / 2 ** .5, (-d[:, 0] - d[:, 1]) / 2 ** .5; edge = -along(FIELD, q, True)[0]; mow = (np.floor(fa / 6) + np.floor(fb / 6)) % 2 == 0; mound = np.hypot(q[:, 0], q[:, 1] - 34.8); base = np.min([np.hypot(fa - i, fb - j) for i, j in ((27.4, 0), (27.4, 27.4), (0, 27.4))], 0); GR, GR2, DT = (86, 122, 62), (74, 108, 54), (154, 108, 80)
        fair = (fa > -1.2) & (fb > -1.2); infield = (fa > 1.2) & (fb > 1.2) & (fa < 26) & (fb < 26)
        return pick((r < 1e9, GR), (mow, GR2), (abs(edge) < 4.6, DT), (fair & (mound < 29) & ~infield, DT), ((fair & (r < 29) & ((abs(fa) < 1.3) | (abs(fb) < 1.3))), DT), (base < 3.4, DT), (r < 4, DT), (mound < 2.7, DT), ((abs(fa) < .3) & (fb > 0) | (abs(fb) < .3) & (fa > 0), (226, 224, 216)), (base < .5, (232, 230, 224)), (r < .5, (232, 230, 224)))
    terrain(m, FIELD, lambda q: np.where(np.hypot(q[:, 0], q[:, 1] - 34.8) < 1.5, 4.2, 3.8), 2.5, turf)
    # outfield: bleachers in left centre and centre, the promenade, the arcade by the water
    LF = np.array([(-19, -66), (-75, -22)], float); RF = np.array([(68, -4), (66.5, -15), (42, -57), (37, -66)], float)
    left = [(-75, -22), (-96, -49), (-100, -56), (-36, -110), (-32, -94), (-19, -66)]; t0 = np.array([(-56, 44)]) / 71.2
    terrain(m, left, lambda q: np.interp(-along(LF, q)[0], [0, 1, 1.1, 21, 22, 60], [6.3, 6.3, 6.4, 11, 11, 11.2]), 2.5, lambda q, y: pick((np.ones(len(q), bool), seat(q, y, along(LF, q)[1])), ((-along(LF, q)[0] > 21.5), (156, 116, 104))), lambda q, y: np.where((y > 6)[:, None], SAND, np.where((-along(LF, q)[0] < 2)[:, None], (44, 78, 62), BRICK)))
    centre = [(-19, -66), (37, -66), (42, -57), (44, -72), (36, -96), (-32, -96)]
    terrain(m, centre, lambda q: np.where((abs(q[:, 0]) < 12.3) & (q[:, 1] < -87.5) & (q[:, 1] > -92), 3.8, np.interp(-q[:, 1], [66, 67, 67.1, 72, 72.1, 90, 96], [6.5, 6.5, 4, 4, 6.4, 10.7, 10.9])), 2.5, lambda q, y: pick((q[:, 0] < 1e9, seat(q, y, q[:, 0] + 200)), ((-q[:, 1] < 72), CONC), ((abs(q[:, 0]) < 13) & (q[:, 1] < -73), (36, 58, 48)), (q[:, 1] < -92.5, CONC)), (44, 78, 62))
    m.prism([(-36, -110), (-32, -96), (36, -96), (40, -112), (26, -111), (6, -111), (3, -124), (-9, -133), (-14, -131)], 2.5, 10.9, facade(SAND, BRICK, 4.2, .8, 6, .8), roof=(156, 116, 104))
    m.prism([(-36, -110), (-24, -120.5), (-9, -133.4), (-3, -128), (3, -119), (4.5, -112), (-6, -112), (-16, -112)], 10.5, 14.8, facade(SAND, (92, 104, 108), 4, 1, 5, 1.6), roof=(150, 152, 146))
    arc = [(42, -57), (66.5, -15), (68, -4), (73, -1), (84, 22), (97, 52), (101, 56), (87, 11), (73, -28), (39, -118), (33, -116), (36, -96), (42, -72)]
    terrain(m, arc, lambda q: np.interp(along(np.array([(39, -118), (73, -28), (87, 11), (101, 56)], float), q)[0], [0, 1, 1.1, 5, 14, 40], [13, 13, 12, 12, 11, 11]), 2.5, lambda q, y: pick((q[:, 0] < 1e9, (164, 152, 138)), (abs(along(np.array([(39, -118), (73, -28), (87, 11), (101, 56)], float), q)[0] - 8.5) < 3, (64, 94, 80))),
        lambda q, y, w=np.array([(39, -118), (73, -28), (87, 11), (101, 56)], float): (lambda s, u: pick((s < 1e9, BRICK), ((abs(u % 7 - 3.5) < 2.4 - .5 * np.clip(y - 7.5, 0, 9) ** 2) & (y < 9.6) & (s < 3), (58, 58, 58)), ((y > 11.4) & (s < 3), SAND), ((s > 5) & (y < 10), (44, 78, 62)), ((s > 5) & (y > 10), SAND)))(*along(w, q)))
    for b in (-95, -64, -37, -12, 12): a = np.interp(b, [-118, -28, 11, 56], [39, 73, 87, 101]) - 3; m.line([(a, 12, b), (a, 20.5, b)], .5, STEEL)
    for a, b in ((-72.5, -20), (65.5, -15)): m.line([(a, 4, b), (a, 33, b)], .6, (222, 150, 60))                                         # foul poles
    # scoreboard, with the clock and the lights over it
    m.box(-30.5, 30.5, -98.5, -96, 26.7, 29.5, (190, 192, 186)); m.box(-23.5, 23.5, -98.5, -95.6, 27.5, 47, (54, 60, 66)); m.box(-22, 22, -95.6, -95, 28.5, 45.8, (74, 92, 112)); m.box(-23.5, 23.5, -98, -95.6, 46.5, 48, STEEL)
    m.prism(np.array([(-12, -98), (12, -98), (12, -95.5), (-12, -95.5)]), 48, 53, (176, 182, 176), top=np.array([(-7, -98), (7, -98), (7, -95.5), (-7, -95.5)])); 
    for s in (1, -1):
        m.prism(rect(*sorted((s * 24.2, s * 31.2)), -97.6, -95.6), 48.5, 60, lambda u, y: np.where((((u % 1.5) < 1) & (y % 1.6 < 1))[:, None], (236, 236, 226), (120, 126, 124)))
        for a in (6, 16, 26, 30): m.line([(s * a, 10.5, -98), (s * a, 27 if a < 25 else 49, -98)], .9, STEEL)
        m.line([(s * 26, 29, -98), (s * 30, 38, -98), (s * 26, 48, -98)], .5, STEEL)
    m.box(-24, 24, -103, -98.5, 26.7, 28.5, CONC)
    # the Coke bottle, lying on its slides, and the old four-fingered glove
    p, q = np.array([-69, 14., -69]), np.array([-57, 25.5, -90.5]); w = np.linalg.norm(q - p); t = np.arange(0, w, m.r / 2); rad = np.interp(t / w, [0, .03, .3, .42, .62, .78, .9, .97, 1], [1.9, 2.3, 2.0, 2.4, 2.3, 1.1, .8, 1., .9])
    for i, u in enumerate(t): g = np.stack(np.meshgrid(*[np.arange(-3, 3, m.r)] * 3), -1).reshape(-1, 3); g = g[np.linalg.norm(g, axis=1) < rad[i]]; c = p + (q - p) * u / w + g; o = m.out(c[:, [0, 2]]); m.put(np.floor(np.column_stack([o[:, 0], c[:, 1], o[:, 1]]) / m.r), (190, 60, 52) if .4 < u / w < .6 else (206, 206, 200) if u / w > .95 else (112, 148, 122)) if i % 2 == 0 else None
    for u in (.25, .6, .85): c = p + (q - p) * u; m.line([(c[0], 10.5, c[2]), (c[0], c[1], c[2])], .7, (150, 154, 150))
    g = np.array([-47.5, -92.]); w = np.array([.8, -.6])
    for i, (o, h0, h1, d) in enumerate(((0, 11, 18.5, 5.), (-2.6, 16, 22.8, 1.8), (-.8, 17, 23.6, 1.8), (1., 17, 23.4, 1.8), (2.8, 16, 22.2, 1.8), (-4.6, 13, 19.5, 1.8))): c = g + w * o; e = w * d * (.85 if i == 0 else .5); z = np.array([w[1], -w[0]]) * 1.1; m.prism([c - e - z, c + e - z, c + e + z, c - e + z], h0, h1, (168, 118, 74) if i else (152, 102, 62))
# --- Chase Center -----------------------------------------------------------------------------------------------------
C0 = np.array([24.5, 17.])                                                     # outline: distance from C0 every 5 degrees from -180, with the two steps where the spiral wall ends
HULL = np.array([(-49.6, 17), (-48.9, 10.6), (-47.5, 4.3), (-46, -1.9), (-43.7, -7.8), (-41.2, -13.6), (-38.4, -19.3), (-35.1, -24.7), (-31.8, -30.2), (-27.8, -35.3), (-23.3, -40), (-18.6, -44.5), (-13.4, -48.7), (-7.9, -52.4), (-2, -55.8), (4.2, -58.9), (10.7, -61.5), (17.4, -63.6), (24.5, -65), (31.7, -65.6), (39.2, -66.2), (46.8, -66.1), (54.4, -65.1), (62, -63.4), (69.4, -60.7), (76.7, -57.5), (83.7, -53.5), (90.4, -48.9), (97, -43), (99, -41.5), (86.5, -33.5), (90.2, -29), (93.7, -22.9), (96.6, -16.6), (99.2, -10.2), (101.3, -3.6), (103, 3.2), (104.6, 10), (105.8, 17), (106.2, 24.2), (106.2, 31.4),
                 (105.5, 38.7), (104.2, 46), (102.2, 53.2), (99.6, 60.4), (96.4, 67.3), (92.6, 74.1), (88.2, 81), (72.5, 70), (70.4, 71.7), (65.7, 75.8), (60.5, 79.4), (55.1, 82.7), (49.5, 85.6), (43.5, 88.1), (37.4, 90.1), (31, 91.7), (24.5, 92.6), (17.9, 92.9), (11.2, 92.6), (4.5, 91.8), (-2.1, 90.1), (-8.5, 87.8), (-14.6, 84.8), (-20.5, 81.2), (-26, 76.9), (-31, 72), (-35, 66.9), (-38.8, 61.3), (-42, 55.4), (-44.6, 49.2), (-46.5, 42.8), (-47.9, 36.4), (-48.8, 29.9), (-49.2, 23.4)])
# the white ribbons that wind up the wall: (angle, foot, top) along each; what lies between them is glass
RIBBONS = (((-180, 37, 41), (-155, 36.6, 41), (-105, 32, 41), (-47, 30.7, 41), (-41, 30.7, 41), (33, 37.2, 41), (47, 38, 41), (47.1, 34.4, 41), (80, 37.5, 41), (180, 37.5, 41)), ((-180, 31, 36), (-118, 24, 30), (-95, 20.9, 21)), ((47, 28.6, 33), (80, 31.6, 36.5), (100, 32.7, 37.5), (160, 32.2, 37.5), (180, 31, 36)),
           ((47, 22.3, 27.3), (95, 22.6, 31.5), (130, 22.6, 32.6), (180, 22.6, 30)), ((-180, 26, 30), (-150, 22.5, 26.5), (-122, 20, 22.6), (-110, 19, 19)), ((-41, 20.4, 25), (-12, 20.6, 25.8), (-11.9, 24, 26.5), (12, 28, 30), (33, 34, 34.4)))
FONT = dict(C="01110 10001 10000 10000 10000 10001 01110", H="10001 10001 10001 11111 10001 10001 10001", A="01110 10001 10001 11111 10001 10001 10001", S="01111 10000 10000 01110 00001 00001 11110", E="11111 10000 10000 11110 10000 10000 11111", N="10001 11001 10101 10101 10011 10001 10001", T="11111 00100 00100 00100 00100 00100 00100", R="11110 10001 10001 11110 10100 10010 10001")
@landmark("chase_center", (37.7680, -122.3877), 0, clear=1)
def chase(m):
    W, W2, G, G2 = (222, 222, 218), (204, 205, 202), (96, 122, 148), (84, 108, 134); path = np.concatenate([HULL, HULL[:1]])
    def skin(q, y, lamp=False):
        s, u = along(path, q); d = q - C0; th = np.degrees(np.arctan2(d[:, 1], d[:, 0])); white = np.zeros(len(q), bool); seam = np.zeros(len(q), bool)
        for R in RIBBONS: R = np.array(R, float); on = (th >= R[0, 0] - .5) & (th <= R[-1, 0] + .5); lo, hi = np.interp(th, R[:, 0], R[:, 1]), np.interp(th, R[:, 0], R[:, 2]); white |= on & (y >= lo) & (y <= hi); seam |= on & ((y - lo) % 2.6 < .5)
        if lamp: return ~white & (y > 9)
        glass = np.where((((y - 3) % 4.2 < .7) | (u % 4 < .5))[:, None], (150, 160, 166), np.where((u % 8 < 4)[:, None], G, G2)); base = (y < 9) & (th > -140) & (th < 40)
        return np.where(white[:, None], np.where((seam)[:, None], W2, W), np.where(base[:, None], (176, 172, 162), glass))
    c1 = np.array([23.5, 16.5])
    def roof(q):
        r = np.hypot(*(q - c1).T); s = along(path, q)[0]; return np.where(r < 66, 45 - 3.6 * (r / 66) ** 2, np.where(abs(s) < 1.2, 41.2, 39.6))
    def cover(q, y):
        r = np.hypot(*(q - c1).T); o = np.where((r < 66)[:, None], (214, 215, 212), np.where((abs(r - 67) < 1.2)[:, None], (150, 154, 156), (188, 187, 180))); t = np.radians(-19); e, f = np.array([np.cos(t), np.sin(t)]), np.array([-np.sin(t), np.cos(t)])
        for word, at, c in (("CHASE", (1, 21), (44, 54, 78)), ("CENTER", (3.5, 38), (170, 173, 172))):
            x, z = (q - np.array(at)) @ e, (q - np.array(at)) @ f; i, j = np.floor(x / 1.7).astype(int), np.floor(z / 1.7).astype(int); ok = (i >= 0) & (i < 6 * len(word)) & (j >= 0) & (j < 7) & (i % 6 < 5); g = np.array([[ [int(b) for b in row] for row in FONT[l].split()] for l in word]); k = np.flatnonzero(ok); hit = g[i[k] // 6, j[k], i[k] % 6] == 1; o[k[hit]] = c
        d = q - np.array([15.5, -3.5]); ro = np.hypot(*d.T); o[(ro < 10) & (np.abs(d).max(1) > 3.6)] = (40, 96, 160); return o
    terrain(m, HULL, roof, 2, cover, lambda q, y: np.where((y > 40.9)[:, None], W, skin(q, y)), lit=lambda q, y: skin(q, y, True) & (y < 40))
    m.prism([(-57, -3), (-50.5, -5), (-49.5, 21), (-56, 20)], 22.6, 24.5, W); m.prism([(-52.5, -2), (-49.5, -3), (-49, 19.5), (-51.5, 19.5)], 10.5, 23, lambda u, y: np.where((abs(u) < 11)[:, None] & (y > .8)[:, None], (58, 92, 140), (40, 44, 50)), windows=True)      # the video screen over the plaza
    for a, b in ((82, -44), (90, 5), (76, 71)): m.box(a - 3, a + 3, b - 2, b + 2, 40, 44, (176, 178, 176))
@landmark("chase_center_offices", (37.7680, -122.3877), 0, clear=1)
def chase_offices(m):
    f = facade((206, 208, 206), (82, 106, 134), 4.35, .9, 6, .5)
    for low, high, ya in (([(-110, -80), (-94, -83), (-30, -53), (-30, -51), (-47, -31), (-103, -26.5), (-110, -48)], [(-94, -85), (-46, -89), (-39, -87), (-35, -80), (-30, -56), (-32, -53), (-86, -50), (-91, -55), (-94, -80)], -70),
                          ([(-108, 42), (-104, 39), (-53, 35), (-50, 55), (-45, 66), (-37, 78), (-30, 86), (-30, 92), (-47, 93), (-60, 80), (-109, 62)], [(-110, 64), (-104, 60), (-60, 58.5), (-53, 60), (-49, 66), (-47, 94), (-94, 98), (-100, 96), (-105, 88)], 78)):
        m.prism(low, 3, 31.3, f, roof=(142, 152, 122), windows=True); m.prism(high, 3, 54.2, f, roof=(196, 194, 186), windows=True); c = np.mean(high, 0); m.prism(c + (np.asarray(high, float) - c) * .72, 54, 57.8, facade((150, 156, 158), (120, 126, 130), 2, 1), roof=(158, 160, 160))
# --- Kezar Stadium ----------------------------------------------------------------------------------------------------
@landmark("kezar_stadium", (37.7670, -122.4560), 0, clear=0)
def kezar(m):
    oval = lambda h, r, w=0: np.concatenate([[(62 * np.sign(np.cos(t)) - 2 + (h - 0) * 0 + (r) * np.cos(t), 14.5 + r * np.sin(t))] for t in np.linspace(-np.pi / 2 + 1e-3, 1.5 * np.pi - 1e-3, 73)])
    track = np.concatenate([[(43 + 45.5 * np.cos(t), 14.5 + 45.5 * np.sin(t)) for t in np.linspace(-np.pi / 2, np.pi / 2, 30)], [(-45 + 45.5 * np.cos(t), 14.5 + 45.5 * np.sin(t)) for t in np.linspace(np.pi / 2, np.pi * 1.5, 30)]])
    def ground(q, y):
        d = along(track, q, True)[0]; d = abs(d); a, b = q[:, 0], q[:, 1]; grass = (a > -58) & (a < 57) & (b > -17.5) & (b < 49); g = np.where((np.floor((a + 58) / 5.75) % 2 == 0)[:, None], (88, 124, 64), (78, 112, 56)); red = np.where((d % 1.22 < .5)[:, None], (178, 118, 104), (164, 102, 90)); line = (abs(abs(a + .5) - 45.7) < .3) & (abs(b - 15.7) < 24.4) | (abs(a + .5) < .3) & (abs(b - 15.7) < 24.4) | (abs(abs(b - 15.7) - 24.4) < .3) & (abs(a + .5) < 45.7)
        return pick((a < 1e9, (160, 100, 90)), (d < 9.9, red), (grass, g), (grass & line, (214, 218, 206)), ((a >= 57) & (d > 9.9), (196, 168, 118)), (d < .6, (196, 190, 180)))
    terrain(m, track, lambda q: np.full(len(q), 78.6), 77, ground)
    for s, b0, a0, a1 in ((-1, -34.5, -70, 68), (1, 63, -70, 68)):                                                                          # the two banks of benches
        P = rect(a0, a1, *sorted((b0, b0 + s * 14.5))); red = lambda a: (a > -39) & (a < 37)
        terrain(m, P, lambda q: 79.2 + np.floor(np.abs(q[:, 1] - b0) / 1.0) * .335, 77, lambda q, y: np.where((((q[:, 0] - a0) % 15.3 < 1.3))[:, None], (180, 176, 168), np.where((np.abs(q[:, 1] - b0) % 1 < .5)[:, None], np.where(red(q[:, 0])[:, None], (170, 62, 60), (156, 150, 146)), np.where(red(q[:, 0])[:, None], (150, 54, 54), (138, 134, 130)))), CONC)
        P = rect(a0, a1, *sorted((b0 + s * 14.5, b0 + s * 18.5))); m.prism(P, 80, 84 if s < 0 else 84.8, CONC); m.line([(a0, 85, b0 + s * 18.4), (a1, 85, b0 + s * 18.4)], .5, (120, 124, 124))
    m.box(-15, 14, -61.5, -54.5, 82, 87.4, facade((196, 190, 178), (92, 100, 104), 5.4, 3, 4, 1.4), roof=(170, 166, 158)); m.box(-15, 14, -55.5, -54.5, 87, 88.6, (196, 190, 178)); m.prism([(-9, -55), (8, -55), (8, -54), (-9, -54)], 87, 90.5, (196, 190, 178), top=[(-3, -55), (3, -55), (3, -54), (-3, -54)])
    m.box(-13, 14, 82.5, 92, 83, 88.3, facade((196, 190, 178), (92, 100, 104), 5.4, 3, 4, 1.4), roof=(170, 166, 158)); m.box(-8, 10, 84, 90, 88, 92.5, facade((196, 190, 178), (104, 116, 122), 4.5, 1.5, 2, .5), roof=(170, 166, 158))
    for a, b, y in ((-27.8, -55, 83), (26.3, -55.3, 83), (-26.5, 85, 84), (28, 85.8, 84)): m.line([(a, y, b), (a, 110, b)], .8, (120, 126, 124)); m.box(a - 3, a + 3, b - .5, b + .5, 110, 115, lambda u, v: np.where(((u % 1.5 < 1) & (v % 1.7 < 1))[:, None], (232, 232, 222), (126, 130, 128)))
    for a in (-56, 54.5): m.line([(a, 78, 12.9), (a, 81, 12.9), (a, 81, 18.5)], .5, (226, 204, 96)); [m.line([(a, 81, b), (a, 87.5, b)], .5, (226, 204, 96)) for b in (12.9, 18.5)]
