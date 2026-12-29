"""Civic Center, churches, museums and other old San Francisco landmarks. Frames follow the streets; heights are above the sea, read off survey.py."""
import numpy as np
from landmarks import circle, facade, landmark, rect
from models.venues import along, pick, terrain
GRANITE, SHADE, PANE, SLATE, GOLD, WHITE, LEAF = (208, 203, 191), (188, 182, 168), (84, 92, 100), (112, 120, 124), (198, 162, 84), (224, 220, 210), (100, 118, 66)
def inset(P, d):
    """Polygon P with every side moved in by d (out if negative)."""
    P = np.asarray(P, float); s = np.sign(np.sum(P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1])); E = np.roll(P, -1, 0) - P; E /= np.hypot(*E.T)[:, None]; N = np.column_stack([-E[:, 1], E[:, 0]]) * s; p, n = np.roll(N, 1, 0), N; return P + (p + n) / (1 + (p * n).sum(1))[:, None] * d
def depth(P, q): return abs(along(P, q, True)[0])
def hip(P, eave, slope, cap=1e9):
    """Roof heights that rise from every side of P at `slope`, up to a flat top at cap."""
    return lambda q: np.minimum(cap, eave + slope * depth(P, q))
def gable(at, eave, ridge, half, axis=0): return lambda q: ridge - (ridge - eave) * np.minimum(abs(q[:, axis] - at) / half, 1)
def bays(wall, glass, bay, rows, bands=(), off=0.):
    """Wall colours: an opening in the middle of each bay for every row (foot, head, width, arched), then bands (foot, head, colour); off slides the bays."""
    def f(u, y):
        x = abs((u + off + bay / 2) % bay - bay / 2); o = np.broadcast_to(np.array(wall, float), (len(u), 3)).copy()
        for lo, hi, w, arch in rows: o[(x < w / 2) & (y > lo) & (y < (hi - w / 2 + np.sqrt(np.maximum((w / 2) ** 2 - x ** 2, 0)) if arch else hi))] = glass
        for lo, hi, c in bands: o[(y >= lo) & (y < hi)] = c
        return o
    return f
def dome(m, a, b, prof, y0, colour, side=None, n=48):
    """A round roof through the profile [(radius, height)] from the rim to the middle; colour rgb or f(angle, y, r)."""
    p = np.array(prof, float)[::-1]; rt = lambda q: (np.degrees(np.arctan2(q[:, 1] - b, q[:, 0] - a)), np.hypot(q[:, 0] - a, q[:, 1] - b)); f = (lambda q, y: colour(rt(q)[0], y, rt(q)[1])) if callable(colour) else colour
    terrain(m, circle(p[-1, 0], n, a, b), lambda q: np.interp(rt(q)[1], p[:, 0], p[:, 1]), y0, f, side or f)
def beaux(m, P, g, base, cap, top, bay, w, order=1.2, wall=GRANITE, glass=PANE, arch=False, edges=None, roof=SLATE, low=2., rows=None, recess=1.4):
    """A classical block on footprint P: a rusticated ground floor up to `base`, a tall storey set back behind columns up to `cap`, and an entablature up to `top`."""
    h = base - g; P = np.asarray(P, float); m.prism(P, g, base, bays(wall, glass, bay, [(h * .28, h * .8, low, arch)], [(h - 1, h, SHADE)]), windows=True); I = inset(P, recess)
    H = cap - base; m.prism(I, base, cap, bays(wall, glass, bay, rows or [(.8, H - 1.6, w, arch)]), windows=True, roof=wall); m.prism(inset(P, -.5), base - .5, base, wall)
    m.prism(P, cap, top, bays(wall, wall, bay, [], [(0, .5, SHADE), (top - cap - 1.6, top - cap - 1.1, SHADE)]), roof=roof); m.prism(inset(P, -.6), cap + 1.4, cap + 2, wall)
    for i, (p, q) in enumerate(zip(P, np.roll(P, -1, 0))):
        L = np.hypot(*(q - p))
        if L < 8 or edges is not None and i not in edges: continue
        s = np.sign(np.sum(P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1])); e = (q - p) / L; o = np.array([-e[1], e[0]]) * s * order * .55; k = np.arange(-20, 21) * bay + bay / 2; k = k[abs(k) < L / 2 - .8]
        for t in k: a, b = p + e * (L / 2 + t) + o; m.prism(circle(order / 2, 10, a, b), base, cap, wall); m.prism(circle(order * .72, 8, a, b), cap - 1.2, cap, wall)
# --- City Hall --------------------------------------------------------------------------------------------------------
@landmark("city_hall", (37.7793, -122.4193), 81)
def city_hall(m):
    c, d, g = 3.8, -6.2, 18.5
    beaux(m, rect(-57.5, 65.3, -48.5, 37.3), g, 29, 38.7, 42.6, 4.9, 2.4)
    for a0, a1 in ((-59.7, -51), (59, 67.3)):                                                                                           # corner pavilions
        for b0, b1 in ((-46.5, -29), (16, 33.5)): beaux(m, rect(a0, a1, b0, b1), g, 29, 38.7, 43, 4.9, 2.4)
    R = rect(-56.8, 64.6, -47.8, 36.6); terrain(m, R, lambda q: np.where(depth(R, q) < 8, 43.1 + .31 * depth(R, q), 44), 42, lambda q, y: np.where(((depth(R, q) > 2) & (depth(R, q) < 8))[:, None], np.where((np.floor(along(R, q, True)[1] / 1.5) % 2 == 0)[:, None], (118, 148, 150), (134, 162, 162)), (128, 126, 122)), GRANITE)       # a glazed ring over the top floor
    for a0, a1 in ((-33, -16.5), (24.2, 40.2)): m.prism(rect(a0, a1, -25, 12), 28, 47, 0, cut=True); m.prism(rect(a0 - .5, a1 + .5, -25.5, 12.5), 28, 44.5, bays(GRANITE, PANE, 4, [(1, 5, 2, 0), (6.5, 10.5, 2, 0), (12, 15, 2, 0)]), hollow=True, windows=True); terrain(m, rect(a0, a1, -25, 12), gable((a0 + a1) / 2, 28.5, 30.5, 8), 27, (124, 152, 152))
    for b0, b1, bf in ((-52, -26, -53.4), (12, 42, 43.6)):                                                                              # the two centre bays, with steps, columns and pediment
        s = np.sign(bf); m.box(c - 15.8, c + 15.8, b0, b1, g, 44.5, bays(GRANITE, PANE, 5.2, [(2, 8, 2.6, 1), (11, 18.5, 2.6, 0)], [(9.5, 10.5, SHADE), (20.2, 20.7, SHADE)]), windows=True); beaux(m, rect(c - 12.6, c + 12.6, *sorted((bf, bf - s * 6))), g, 29, 39.2, 42.5, 4.2, 2.4, 1.4, recess=2.4)
        P = rect(c - 13.4, c + 13.4, *sorted((bf, bf - s * (abs(bf) - 13)))); terrain(m, P, gable(c, 44.6, 50.2, 13.4), 42.5, lambda q, y, s=s, bf=bf: np.where((abs(q[:, 1] - bf) < 1.2)[:, None], GRANITE, SLATE), GRANITE)
        [m.box(c - 7 - i * .7, c + 7 + i * .7, *sorted((bf, bf + s * (1.5 + i * .8))), g - 1, g + 4 - i * .8, GRANITE) for i in range(5)]
    m.line([(c, 50, -50), (c, 60, -50)], .5, (190, 190, 186)); m.line([(c, 50, 41), (c, 60, 41)], .5, (190, 190, 186))
    sq = lambda h, k: np.array([(c + x, d + z) for x, z in ((-h, -k), (-k, -h), (k, -h), (h, -k), (h, k), (k, h), (-k, h), (-h, k))])
    m.box(c - 20.4, c + 20.4, d - 20, d + 20, 40, 47.5, GRANITE); m.prism(sq(20.2, 13), 47.5, 51.6, GRANITE); m.prism(sq(18.6, 11), 51.6, 53.2, SHADE, roof=GRANITE)
    for r, y0, y1, col in ((17.6, 53, 55, GRANITE), (16.9, 55, 58.2, bays(GRANITE, SHADE, 4, [(.6, 2.4, 1.6, 0)])), (12.9, 58.2, 66.5, GRANITE), (17.1, 66.4, 67.6, SHADE), (17.6, 67.6, 68.8, GRANITE), (14.9, 68.8, 73.4, GRANITE), (15.4, 73.2, 74, SHADE)): m.prism(circle(r, 72, c, d), y0, y1, col)
    for k in range(24):
        t = np.radians(k * 15 + 7.5); m.prism(circle(.62, 8, c + 16 * np.cos(t), d + 16 * np.sin(t)), 58.2, 66.6, GRANITE); u = t + np.radians(7.5); e = np.array([np.cos(u), np.sin(u)]); n = np.array([-e[1], e[0]]); o = np.array([c, d])
        for r, w, y0, y1 in ((13., .9, 59, 65.4), (15., .7, 69.8, 72.6)): m.prism([o + e * (r - 1) - n * w, o + e * (r + .1) - n * w, o + e * (r + .1) + n * w, o + e * (r - 1) + n * w], y0, y1, PANE)
        if k % 2 == 0: m.line([(c + 16.4 * np.cos(t), 68.5, d + 16.4 * np.sin(t)), (c + 16.4 * np.cos(t), 71.5, d + 16.4 * np.sin(t))], 1., GRANITE)
    def skin(th, y, r): rib = abs((th + 11.25) % 22.5 - 11.25) * np.pi / 180 * r < .5; swag = (y < 77.2) & (abs(abs((th) % 22.5 - 11.25) * r * np.pi / 180 - 1.4) < .45) | (abs(y - 77.4) < .3) & ~rib | (y > 87.4); return np.where((rib | swag)[:, None], GOLD, (112, 124, 130))
    dome(m, c, d, [(14.2, 74), (13.6, 77), (12.5, 80.5), (10.8, 83.8), (8.4, 86.5), (6.2, 88), (0, 88.8)], 73, skin, n=72)
    m.prism(circle(5.4, 32, c, d), 88, 89.4, GOLD); m.prism(circle(2.2, 16, c, d), 89, 97, (120, 116, 104)); m.prism(circle(4.3, 32, c, d), 92, 92.8, GOLD); m.prism(circle(3.4, 24, c, d), 96, 97.4, GOLD)
    for k in range(8): t = k * np.pi / 4 + .39; m.line([(c + 3.2 * np.cos(t), 89, d + 3.2 * np.sin(t)), (c + 3.2 * np.cos(t), 96, d + 3.2 * np.sin(t))], .7, GOLD)
    m.prism(circle(2.4, 16, c, d), 97.4, 104, GOLD, top=circle(.9, 16, c, d)); m.prism(circle(.8, 12, c, d), 104, 110, GOLD, top=circle(.2, 12, c, d))
# --- the War Memorial twins, Davies Hall, the Civic Auditorium ------------------------------------------------------------
def memorial(m, c, f, back, tail=None):
    """The Opera House and the Veterans Building share one front: c is its middle, f the line of the front steps, back the far wall."""
    g = 19; W = 36.4; P = [(c - 23.6, f), (c + 23.6, f), (c + 23.6, f + 3), (c + 28, f + 3), (c + 28, f + 7.6), (c + W, f + 7.6), (c + W, f + 23.6), (c + 28.3, f + 23.6), (c + 28.3, back), (c - 28.3, back), (c - 28.3, f + 23.6), (c - W, f + 23.6), (c - W, f + 7.6), (c - 28, f + 7.6), (c - 28, f + 3), (c - 23.6, f + 3)]
    if tail: P[8:10] = [(c + 28.3, back - tail), (c + 23.8, back - tail), (c + 23.8, back), (c - 23.8, back), (c - 23.8, back - tail), (c - 28.3, back - tail)]
    beaux(m, P, g, 28.7, 38.8, 42.6, 6.3, 3., 1.3, wall=(204, 197, 182), arch=True, low=2.6); I = inset(P, 1.8); terrain(m, I, hip(I, 43.2, 1.05, 49.6), 42, lambda q, y: np.where((y < 49)[:, None], np.where((np.floor(along(I, q, True)[1] / 1.6) % 2 == 0)[:, None], (100, 110, 118), (108, 118, 126)), (158, 156, 148)))
    for i in range(5): m.box(c - 20 - i * .4, c + 20 + i * .4, f - 1.5 - i, f, g - .5, g + 2.6 - i * .5, (204, 197, 182))
@landmark("opera_house", (37.7786, -122.4209), 81)
def opera(m):
    memorial(m, 3.3, -49.8, 54, 18); S = (204, 197, 182); P = rect(-17.8, 24.7, 8.4, 31.6); m.prism(P, 42, 59.5, bays(S, SHADE, 7, [(9, 16, 4.6, 0)], [(8, 8.6, SHADE)])); m.prism(inset(P, -.6), 59.3, 60.6, S); terrain(m, P, hip(P, 60.6, 1.25, 65.4), 60, (104, 114, 122))
    for a in (-2, 9): Q = rect(a - 4.5, a + 4.5, 14, 26); terrain(m, Q, hip(Q, 65, .42), 64, (150, 160, 162))
    for R, y in ((rect(0, 7, -13, -1), 52.8), (rect(0, 6.5, 3, 8), 52.5), (rect(-9, 8, 34, 42), 51)): m.prism(R, 49, y, (170, 168, 160))
@landmark("veterans_building", (37.7797, -122.4207), 81)
def veterans(m):
    memorial(m, 13., -13.2, 73.2); P = rect(1.5, 24.3, 23, 46.4); terrain(m, P, hip(P, 50, .36), 49, (150, 178, 176)); m.prism(rect(-2, 29, 1.5, 61), 49, 50.2, (170, 168, 160), roof=(176, 174, 166))
    for R in (rect(5, 21, 47, 49.5), rect(14, 16.5, 2, 12), rect(9, 17, 12, 21)): m.prism(R, 49, 51.8, (150, 160, 158))
@landmark("davies_hall", (37.7776, -122.4206), 81)
def davies(m):
    C, D, G = (198, 190, 176), (180, 172, 158), (92, 116, 124); arc = [(-11 - 31.3 * np.sin(t), -18.5 - 31.3 * np.cos(t)) for t in np.linspace(0, np.pi / 2, 16)]; P = [(22.5, -49.8)] + arc + [(-42.3, 14.3), (-4, 14.3), (13, 21), (28.5, 5.5), (22.5, -11)]; g = 18
    for y0, y1, d, col, lit in ((g, 23.5, -.6, bays(C, G, 9, [(.5, 3.6, 4, 0)], [(i, i + .5, D) for i in (1.6, 3.2, 4.8)]), False), (23.5, 30, .8, bays(G, D, 3, [(0, 7, .5, 0)]), True), (30, 31.8, -.4, C, False), (31.8, 37.4, .4, bays(C, G, 3.2, [(.3, 5.2, 2.1, 0)]), True), (37.4, 39, -.9, C, False), (39, 42.6, .2, bays(C, PANE, 1.6, [(1, 2.6, .9, 0)]), True)): m.prism(inset(P, d), y0, y1, col, windows=lit, roof=C)
    q0 = np.array(P); terrain(m, P, lambda q: np.where((np.hypot((q[:, 0] + 6) / 27, (q[:, 1] + 13) / 27) < .86) | (q[:, 0] + q[:, 1] > 0) & (q[:, 0] + q[:, 1] < 26) & (abs(q[:, 0] - q[:, 1] - 8) < 26), np.where(np.hypot(q[:, 0] + 6, q[:, 1] + 13) < 21.4, 46.5, 47.6), np.minimum(49.7, 42.2 + np.minimum(along(np.array([(22.5, -49.8)] + arc + [(-42.3, 14.3)]), q)[0].__abs__() * .76, 9))), 42, lambda q, y: np.where((y > 47.8)[:, None], (126, 120, 112), np.where(((np.floor((q[:, 0] - q[:, 1]) / 2.4) % 2 == 0) & (y > 45) & (np.hypot(q[:, 0] + 5, q[:, 1] + 12) < 22))[:, None], (62, 72, 92), (206, 202, 192))), C)
    for a, b in ((15.8, -49.8), (-42.3, 8)): m.prism(circle(6, 24, a, b), g, 38.8, bays(C, D, 1.2, [(1, 19.5, .5, 0)]), roof=C)
    for R, y, lit in ((rect(22, 34.5, -40, 27), 30.8, 1), (rect(-33, 22, 14, 27), 31, 1), (rect(1, 35, 25.5, 62), 36.9, 1)): m.prism(R, g, y, bays(C, PANE, 4.5, [(y - g - 5, y - g - 2.5, 2.2, 0), (2, 5, 2.2, 0)]), windows=True, roof=(120, 116, 110))
@landmark("bill_graham", (37.7783, -122.4176), 81)
def bill_graham(m):
    g = 18.2; c, d = 36, -20.3; P = [(-7.6, -81.3), (67, -81.3), (67, 40.2), (-7.6, 40.2)]
    m.prism(P, g, 40.4, bays(GRANITE, PANE, 9.4, [(11.6, 19, 5, 1), (2, 6, 5, 0)], [(9.6, 10.6, SHADE), (20.4, 20.9, SHADE)], off=0), windows=True, roof=(160, 158, 150)); m.prism(inset(P, -.7), 38.8, 40, GRANITE); m.prism(inset(P, 1.2), 40, 40.5, (150, 148, 140))
    m.box(-8, -7, -49, 8.6, 25, 40, bays(GRANITE, PANE, 16.4, [(3.6, 13.2, 7.4, 1)], [(.2, .8, SHADE)]), windows=True)                       # three great arched windows over the doors, between pairs of columns
    for b in (-44.9, -28.5, -12.1, 4.3):
        for e in (-1.5, 1.5): m.prism(circle(.75, 10, -8.6, b + e), 28, 39.6, GRANITE)
        m.box(-9.6, -7, b - 2.6, b + 2.6, 25, 28, GRANITE)
    for b0, b1 in ((-61.8, -49), (8.6, 21.4)): m.box(-11, 3.8, b0, b1, g, 43, bays(GRANITE, PANE, 13, [(12, 19, 4, 1), (1, 6.5, 3.4, 0)], [(9.6, 10.6, SHADE), (20.4, 20.9, SHADE), (24, 24.6, SHADE)]), windows=True, roof=(166, 164, 156)); m.box(-11.6, 4.4, b0 - .5, b1 + .5, 39.6, 41, GRANITE); m.box(-10.5, 3, b0 + 1, b1 - 1, 43, 44, GRANITE)
    m.box(-8.4, -6.4, -49, 8.6, 39.6, 43.8, bays(GRANITE, SHADE, 8.2, [(1.2, 3, 5.6, 0)])); m.box(-15.8, -7, -47.5, 7.4, 23.6, 24.9, (120, 104, 72), roof=(96, 98, 98))              # attic and the marquee
    for b in (-46, -42.5, -30.5, -27, -13.5, -10, 2.5, 6): m.line([(-8, 44, b), (-8, 55, b)], .5, (196, 196, 190))
    t = np.radians(22.5 + 45 * np.arange(8)); o = np.column_stack([c + 34.6 * np.cos(t), d + 34.6 * np.sin(t)]); terrain(m, o, hip(o, 41.6, .4, 53.2), 40.4, (78, 82, 90), (110, 112, 114)); o = np.column_stack([c + 6.8 * np.cos(t), d + 6.8 * np.sin(t)]); m.prism(o, 52, 53.4, (190, 190, 184)); terrain(m, o, hip(o, 53.2, .33), 53, (84, 88, 96))
    for R, y in ((rect(8, 18, -67, -61), 46), (rect(8.5, 14.5, 20, 26.5), 46), (rect(23, 31, 27.5, 33.5), 46), (rect(54, 62, 20, 26.5), 46), (rect(56, 61.5, -67, -58), 46), (rect(23, 33, 39, 44), 36), (rect(37.5, 48, 39, 44), 36)): m.prism(R, 40 if y > 40 else g, y - 2.4 if y > 40 else y, GRANITE, roof=(170, 168, 160))
# --- Palace of Fine Arts ------------------------------------------------------------------------------------------------
OCHRE, ROSE, CREAM = (208, 178, 136), (188, 124, 104), (218, 200, 168)
@landmark("palace_rotunda", (37.8029, -122.4484), 38, far="hang", region=circle(27.5, 40, -1.7, -1.6))
def rotunda(m):
    c = np.array([-1.7, -1.6]); T = np.tan(np.pi / 8)
    def wedge(k, r0, r1, t0, t1, y0, y1, col, **kw):
        """A block in the frame of side k: r0..r1 outwards, t0..t1 along the side."""
        s = k * np.pi / 4; e, n = np.array([np.cos(s), np.sin(s)]), np.array([-np.sin(s), np.cos(s)]); m.prism([c + e * r + n * t for r, t in ((r0, t0), (r1, t0), (r1, t1), (r0, t1))], y0, y1, col, **kw)
    octa = lambda r, off=22.5: np.array([c + r * np.array([np.cos(a), np.sin(a)]) for a in np.radians(off + 45 * np.arange(8))])
    m.prism(octa(25), 2.4, 3.4, (170, 160, 144))
    for k in range(8):
        s = np.radians(22.5 + 45 * k); e, n = np.array([np.cos(s), np.sin(s)]), np.array([-np.sin(s), np.cos(s)]); q = lambda r0, r1, w: [c + e * r0 - n * w, c + e * r1 - n * w, c + e * r1 + n * w, c + e * r0 + n * w]
        m.prism(q(16.5, 21.6, 3.3), 3, 27.6, bays(OCHRE, CREAM, 7, [(5, 19, 2.4, 0)])); m.prism(q(15.6, 24.6, 3.6), 3, 6.4, OCHRE)                                                          # a pier, and the pedestal of its columns
        for w in (-2.4, 2.4):
            for r in (23.2,): p = c + e * r + n * w; m.prism(circle(.95, 12, *p), 6.4, 26, ROSE); m.prism(circle(1.35, 12, *p), 24.4, 26.6, CREAM)
            p = c + e * 16. + n * w; m.prism(circle(.8, 12, *p), 6.4, 24, ROSE)
        m.prism(q(18, 25.2, 4), 26.6, 31.4, bays(OCHRE, CREAM, 3, [], [(1.2, 1.8, ROSE), (3.6, 4.8, CREAM)])); m.prism(q(18, 23.6, 3.6), 31.4, 38, bays(OCHRE, CREAM, 7.2, [(1, 5.6, 4, 0)])); m.prism(q(18, 24, 3.9), 37.6, 38.8, CREAM); p = c + e * 23; m.prism(circle(.9, 10, *p), 38.8, 41, OCHRE)
        for y in np.arange(18.5, 25, .5):                                                                                               # the arch between two piers
            w = np.sqrt(max(5.3 ** 2 - (y + .25 - 18.5) ** 2, 0)); [wedge(k, 16.6, 20, *sorted((z * w, z * 7)), y, y + .5, OCHRE) for z in (1, -1)]
        wedge(k, 15.6, 20, -8, 8, 24, 27.6, OCHRE); wedge(k, 16, 20.6, -8.4, 8.4, 27, 31.4, bays(OCHRE, CREAM, 3, [], [(3.4, 4.4, CREAM)])); wedge(k, 15.6, 20.6, -8.4, 8.4, 31.4, 38, bays(OCHRE, ROSE, 17, [(1, 5.4, 11, 0)])); wedge(k, 20.4, 20.9, -5, 5, 32.6, 36.6, lambda u, y: np.where((((u * 1.3 + y) % 2.3 < 1))[:, None], CREAM, (196, 166, 126)))
    m.prism(octa(22.6), 37.6, 38.8, CREAM); m.prism(circle(17, 48, *c), 36.6, 37.6, (186, 160, 124))
    for i, (r, y) in enumerate(((20.4, 40.4), (18.7, 42.2), (17.6, 43.4), (16.6, 44.4), (15.4, 45.4))): m.prism(circle(r, 64, *c), 38, y, OCHRE if i % 2 else CREAM)
    dome(m, *c, [(14.4, 45.3), (12.6, 47.2), (10, 49.1), (7, 50.4), (3.5, 51.3), (0, 51.6)], 45, lambda th, y, r: np.where((abs((th + 7.5) % 15 - 7.5) * r * np.pi / 180 < .3)[:, None], (206, 178, 146), (222, 200, 172)), n=64)
def colonnade(name, path, boxes, alone):
    """The curved walk behind the rotunda: path of its beam, the planter-topped pylons on it (a, b, half length, half width, turn)."""
    path = np.array(path, float); g = np.gradient(path, axis=0); g /= np.hypot(*g.T)[:, None]; w = np.column_stack([-g[:, 1], g[:, 0]]) * 5; reg = np.concatenate([path + w, (path - w)[::-1]])
    @landmark(name, (37.8029, -122.4484), 38, far="hang", region=reg)
    def f(m):
        L = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(path, axis=0).T))]); at = lambda s: np.array([np.interp(s, L, path[:, 0]), np.interp(s, L, path[:, 1])])
        for p, q in zip(path[:-1], path[1:]): e = (q - p) / np.hypot(*(q - p)); n = np.array([-e[1], e[0]]) * 2.1; m.prism([p - n, q - n, q + n, p + n], 17.8, 20.6, bays(OCHRE, CREAM, 3, [], [(2, 2.8, CREAM)]), roof=CREAM); m.prism([p - n * 1.3, q - n * 1.3, q + n * 1.3, p + n * 1.3], 2.6, 3.6, (176, 164, 146))
        for s in np.arange(2.2, L[-1] - 1, 4.4):
            p, q = at(s - .5), at(s + .5); e = (q - p) / max(np.hypot(*(q - p)), .1); n = np.array([-e[1], e[0]])
            for z in (1.5, -1.5): o = at(s) + n * z; m.prism(circle(.7, 10, *o), 3.6, 17.8, ROSE); m.prism(circle(1.05, 10, *o), 16.4, 17.8, CREAM); m.prism(circle(1.05, 10, *o), 3.6, 4.6, OCHRE)
        for a, b, t in boxes:
            t = np.radians(t); R = lambda h, k, y0, y1, c, **kw: m.prism([(a + x * h * np.cos(t) - z * k * np.sin(t), b + x * h * np.sin(t) + z * k * np.cos(t)) for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))], y0, y1, c, **kw)
            R(3.4, 3.1, 2.6, 4.6, OCHRE); R(3.4, 3.1, 17.8, 20.8, OCHRE); R(3, 2.7, 20.8, 25, bays(OCHRE, ROSE, 6, [(.8, 3.4, 3.6, 0)], [(3.6, 4.2, CREAM)]), roof=(150, 128, 98))
            for x in (-1, 1):
                for z in (-1, 1): p = (a + x * 2.5 * np.cos(t) - z * 2.2 * np.sin(t), b + x * 2.5 * np.sin(t) + z * 2.2 * np.cos(t)); m.prism(circle(.8, 10, *p), 4.6, 17.8, ROSE); m.prism(circle(1.15, 10, *p), 16.4, 17.8, CREAM); m.line([(p[0] * 1. + 0, 20.8, p[1]), (p[0], 24, p[1])], 1.2, CREAM)
    return f
colonnade("palace_colonnade_north", [(-64, -97.5), (-57, -96.5), (-39.5, -77), (-51, -65.5), (-54.5, -55), (-56, -44), (-55.3, -33), (-52.8, -22), (-49, -11), (-44, -1)], ((-62.3, -97, 0), (-56, -96.6, 25), (-39.5, -78.8, 48), (-39.3, -75, 48), (-52, -66, 20), (-47, -64.6, 20), (-56, -44, 0), (-52.8, -22.3, 14), (-44.6, -2, 25)), 0)
colonnade("palace_colonnade_south", [(0, 40.5), (11, 45), (22, 47.3), (33, 49), (44, 48.7), (55, 46.3), (65.5, 41.5), (76, 29.3), (96.8, 47), (97.6, 54)], ((1.6, 41, 20), (22.3, 47.3, 10), (44, 48.7, -5), (65, 43, -40), (66.8, 38, -40), (73.6, 29.6, 0), (78.4, 29.4, 0), (96.5, 46, 60), (97.4, 51.4, 60)), 0)
# --- churches -----------------------------------------------------------------------------------------------------------
@landmark("grace_cathedral", (37.7919, -122.4131), 81)
def grace(m):
    C, D, G, R = (188, 181, 168), (166, 158, 146), (72, 78, 92), (92, 92, 96); lancet = lambda bay, lo, hi, w=2.2: bays(C, G, bay, [(lo, hi, w, 1)], [(hi + 1.2, hi + 1.7, D)])
    for s in (1, -1): P = rect(*sorted((s * 8.5, s * 14.4)), -1, 42.5); terrain(m, P, lambda q: 113.6 - .18 * (abs(q[:, 0]) - 8.5), 111, (150, 148, 142), C); m.prism(P, 89, 112, lancet(7.3, 8, 18, 2.6), windows=False)
    apse = [(-8.6, 42), (8.6, 42), (8.6, 77), (5, 83.5), (-5, 83.5), (-8.6, 77)]; m.box(-8.4, 8.4, -9.5, 56, 89, 122, bays(C, G, 7.3, [(25.5, 31.8, 1.4, 1)])); m.prism(apse, 89, 122, lancet(7.3, 10, 29, 2.2)); terrain(m, rect(-8.6, 8.6, -9, 77), gable(0, 122, 132.3, 8.6), 121, R, C); P = np.array(apse[2:]); terrain(m, P, lambda q: np.minimum(132.3 - abs(q[:, 0]) * 1.2, 122 + np.minimum(depth(np.array(apse), q), 9) * 1.2), 121, R)
    m.box(-22.4, 22.4, 42.5, 55.8, 89, 121.6, lancet(6.4, 10, 28, 2.2)); terrain(m, rect(-22.6, 22.6, 42.3, 56), gable(49.2, 121.6, 130.2, 6.9, 1), 121, R, C)
    for a in (-22.6, 22.6):                                                                                                                 # transept ends, their buttresses and lancets
        m.prism([(a - .3, 46.5), (a + .3, 46.5), (a + .3, 52), (a - .3, 52)], 98, 120, bays(C, G, 1.9, [(1, 21, 1.1, 1)]))
        for b in (42.6, 55.8): m.prism(rect(a - 1.7, a + 1.7, b - 1.7, b + 1.7), 89, 126, C, roof=D); m.prism(circle(1.7, 8, a, b), 126, 131, D, top=circle(.2, 8, a, b))
    for a0, a1, b0, y in ((-22.5, -8.6, 56, 108.4), (8.6, 22.5, 59.5, 114.2)): m.box(a0, a1, b0, 81.5, 89, y - 4, lancet(5, 7, 12, 1.8)); terrain(m, rect(a0, a1, b0, 81.5), gable((a0 + a1) / 2, y - 4, y, 7), y - 4.5, R, C)
    m.box(8.6, 22.5, 56, 59.5, 89, 107, C)
    for s in (1, -1):
        for b in (6.6, 13.9, 21.2, 28.5, 35.8): m.box(*sorted((s * 14.2, s * 16)), b - .7, b + .7, 89, 110.5, C); m.box(*sorted((s * 8.4, s * 9.8)), b - .5, b + .5, 113, 122.8, C); m.box(*sorted((s * 14, s * 15.2)), b - .6, b + .6, 110, 115, C)
        t = s * 12; m.box(t - 4.7, t + 4.7, -10.4, -.8, 89, 137, bays(C, G, 3., [(8, 19, 1.3, 1), (23, 32, 1.3, 1), (36, 46, 1.7, 1)], [(20.6, 21.2, D), (33.4, 34, D)]), roof=D)
        for x in (-4.6, 4.6):
            for z in (-10.3, -.9): m.prism(rect(t + x - 1.2, t + x + 1.2, z - 1.2, z + 1.2), 89, 138.4, C); m.prism(circle(1.1, 8, t + x, z), 138, 139.8, D)
        for x in np.arange(-3.4, 3.5, 1.7): [m.box(t + x - .4, t + x + .4, z - .3, z + .3, 137, 138.4, C) for z in (-10.4, -.8)]
        P = rect(t - 4, t + 4, -9.6, -1.6); terrain(m, P, hip(P, 138.6, .75), 137, R)
    for dx in np.arange(-6, 6.01, m.r / 2):                                                                                                 # the rose window
        for y in np.arange(114, 126, m.r / 2):
            r = np.hypot(dx, y - 119.8)
            if r < 5.6: th = np.degrees(np.arctan2(y - 119.8, dx)); m.box(dx, dx + m.r / 2, -9.9, -9.4, y, y + m.r / 2, D if r > 5 or (r > 1.4 and abs((th + 11.25) % 22.5 - 11.25) * r < 14) or 1. < r < 1.5 else (76, 92, 138))
    terrain(m, rect(-6.2, 6.2, -14.2, -9), gable(0, 100, 109, 6.2), 89, D, C); m.box(-2, 2, -14.5, -13.9, 91, 99, (150, 118, 66)); m.box(-13, 13, -17, -9, 88.5, 93.6, D)
    m.prism(circle(2.7, 8, 0, 49), 129, 137.4, bays(R, D, 2, [(2, 7, .8, 1)])); m.prism(circle(3, 8, 0, 49), 137, 137.8, D); m.prism(circle(2.3, 8, 0, 49), 137.8, 142, (104, 120, 116)); m.prism(circle(2.6, 8, 0, 49), 142, 143, (104, 120, 116)); m.prism(circle(1.9, 8, 0, 49), 143, 151, (108, 124, 120), top=circle(1.1, 8, 0, 49)); m.prism(circle(1.1, 8, 0, 49), 151, 165, (108, 124, 120), top=circle(.3, 8, 0, 49)); m.line([(0, 164, 49), (0, 168, 49)], .5, GOLD); m.line([(-1.2, 166.7, 49), (1.2, 166.7, 49)], .5, GOLD)
@landmark("saints_peter_paul", (37.8016, -122.4104), 79.5)
def peter_paul(m):
    W, S, G, R = (226, 222, 212), (204, 198, 186), (92, 104, 122), (132, 122, 108); g = 20.5
    m.box(-20.6, 28, -32.8, -1.2, g, 45.4, bays(W, G, 6, [(4, 12, 2, 1), (15, 21, 2, 1)], [(13, 13.5, S), (23.6, 24.6, S)]), roof=R); m.box(-11, 28, -23.6, -9.8, 45, 47.4, W, roof=R); m.box(-20.4, -14.4, -14, -8, 45, 50.5, W, roof=R)
    f = lambda u, y: bays(W, G, 7.2, [(1, 7.5, 3.4, 1), (17, 21.5, 1.4, 1)], [(10.5, 11, S), (15, 15.5, S)])(u, y); m.box(27.6, 28.8, -33.4, -.8, g, 46, f)
    terrain(m, rect(19, 28.8, -22.4, -10.6), lambda q: np.maximum(gable(-16.6, 46.4, 52.6, 5.9, 1)(q) - (28.8 - q[:, 0]) * .5, 47.4), 45, S, W); m.line([(28, 52, -16.6), (28, 56, -16.6)], .5, S); m.line([(28, 55, -17.4), (28, 55, -15.8)], .5, S)
    for y in np.arange(38, 45.5, m.r / 2):
        for b in np.arange(-20.2, -13, m.r / 2):
            r = np.hypot(b + 16.6, y - 41.6)
            if r < 3.3: m.box(28.5, 29.2, b, b + m.r / 2, y, y + m.r / 2, S if r > 2.8 or r > .8 and abs((np.degrees(np.arctan2(y - 41.6, b + 16.6)) + 15) % 30 - 15) * r < 14 else (86, 98, 140))
    for i, b in enumerate((-24, -16.6, -9.2)): terrain(m, rect(28, 29.8, b - 2.7, b + 2.7), gable(b, 30, 34, 2.7, 1), g, S, W); m.box(29.3, 30, b - 1.3, b + 1.3, g + 1, 29, (112, 84, 60))
    for c in (-27, -6.2):
        a = 23.5; sq = lambda h: rect(a - h, a + h, c - h, c + h); pin = lambda h, w, y0, y1, y2: [(m.box(a + x * h - w, a + x * h + w, c + z * h - w, c + z * h + w, y0, y1, W), m.prism(circle(w * 1.1, 8, a + x * h, c + z * h), y1, y2, S, top=circle(.1, 8, a + x * h, c + z * h))) for x in (-1, 1) for z in (-1, 1)]
        m.prism(sq(4.9), g, 48.6, bays(W, G, 9.8, [(2, 8, 2.2, 1), (12, 19, 2.6, 1), (21.5, 25, 1.4, 1)], [(10.5, 11, S), (20, 20.5, S)])); m.prism(sq(5.3), 48.4, 49.8, S); m.prism(sq(3.7), 49.8, 59, bays(W, G, 7.8, [(1, 7.6, 3.4, 1)])); pin(4.2, .6, 49.8, 52.6, 55.6); m.prism(sq(4.1), 58.4, 59.2, S)
        for k in range(4): x, z = ((1, 0), (-1, 0), (0, 1), (0, -1))[k]; P = rect(a + x * 3.4 - (.7 if x else 2.6), a + x * 3.4 + (.7 if x else 2.6), c + z * 3.4 - (.7 if z else 2.6), c + z * 3.4 + (.7 if z else 2.6)); terrain(m, P, gable(c if x else a, 58.6, 61.2, 2.6, 1 if x else 0), 58, W)
        o = lambda r: circle(r, 8, a, c); m.prism(o(3.2), 59, 65.2, bays(W, G, 2.45, [(1, 5, 1, 1)])); pin(2.9, .5, 59, 61.6, 64); m.prism(o(3.4), 65, 65.8, S)
        for t in np.arange(8) * np.pi / 4: m.line([(a + 2 * np.cos(t), 65.5, c + 2 * np.sin(t)), (a + 2 * np.cos(t), 70.4, c + 2 * np.sin(t))], .6, W)
        m.prism(circle(.9, 8, a, c), 65.5, 70.4, G); m.prism(o(2.6), 70, 71, S); m.prism(o(2.3), 71, 80.4, facade(S, W, 2.4, .5), top=o(.2)); m.line([(a, 80, c), (a, 83, c)], .5, GOLD); m.line([(a, 82, c - 1), (a, 82, c + 1)], .5, GOLD)
@landmark("st_marys_cathedral", (37.7842, -122.4254), 80.5)
def st_marys(m):
    W, S, G = (226, 223, 214), (198, 194, 184), (70, 84, 96); a, b, L, T, B = -2.9, -3.4, 20.2, 125.8, 83.3; sq = lambda h: rect(a - h, a + h, b - h, b + h)
    m.prism(sq(40), 58, 66.6, bays((186, 178, 164), PANE, 8, [(2, 5, 4, 0)]), roof=(172, 156, 142)); m.prism(sq(29.5), 66, 78.6, bays(G, S, 5.6, [(0, 12.6, .7, 0)], [(6, 6.5, S)]), windows=True)
    for x in (-1, 1):                                                                                                                       # four great piers carry it all
        for z in (-1, 1): o = np.array([a, b]) + np.array([x, z]) * 27; m.prism(o + np.array([(-2, -2), (2, -2), (2, 2), (-2, 2)]), 66, 78.6, W, top=o + np.array([(-6, -6), (6, -6), (6, 6), (-6, 6)]))
    P = sq(35.8); m.prism(P, 78.2, 79.7, S, roof=S); terrain(m, P, lambda q: np.minimum(np.where(depth(P, q) < 5, 79.7, 80.2 + (depth(P, q) - 5) * .3), B), 79, lambda q, y: np.where((depth(P, q) < 5)[:, None], (150, 148, 144), W))
    def saddle(q):
        x, z = abs(q - [a, b]).T; X, Z = np.minimum(np.maximum(x, z) / 19, 1), np.maximum(np.minimum(x, z) - 1.7, 0) / 17.3; f = (1 - X) / np.maximum(1 - X + Z, 1e-6); return np.where(np.minimum(x, z) < 1.9, T, B + f * (T - B))
    terrain(m, sq(L), saddle, 82.5, lambda q, y: np.where((np.minimum(*abs(q - [a, b]).T) < 1.3)[:, None], (120, 108, 92), W), lambda q, y: (lambda x, z: np.where(((np.minimum(x, z) < 1.) & (np.maximum(x, z) > L - 1.2))[:, None], np.where((y % 3 < 1)[:, None], (170, 120, 66), np.where((y % 3 < 2)[:, None], (96, 110, 150), (150, 86, 80))), W))(*abs(q - [a, b]).T), step=9)
    m.prism(circle(1.4, 12, a, b), T, T + 2, S); m.line([(a, T, b), (a, 142.5, b)], .6, (206, 192, 150)); m.line([(a, 139, b - 2), (a, 139, b + 2)], .6, (206, 192, 150))
@landmark("mission_dolores", (37.7644, -122.4268), 85)
def dolores(m):
    C, S, G, R = (212, 184, 158), (226, 206, 182), (84, 82, 84), (152, 86, 70); tile = lambda q, y: np.where((np.floor(q[:, 0] / .75) % 2 == 0)[:, None], R, (138, 76, 62)); g = 23.6; f = bays(C, G, 5.4, [(2, 6, 1.8, 1), (9.5, 14, 1.4, 1)], [(7.6, 8.2, S), (15.6, 16.4, S)])
    m.box(-8, 13, -11, 4, g, 32, f, roof=(196, 190, 178)); m.box(-12.3, 16.5, 3.6, 40, g, 32, f, roof=(196, 190, 178)); m.box(-4.6, 9.4, -13, 15, g, 37.6, f); terrain(m, rect(-5.2, 10, -13, 15), gable(2.3, 37.4, 41.2, 7.6), 37, tile, C)
    ap = [(-5, 28), (9, 28), (9, 36), (6, 40.2), (-1.5, 40.8), (-5, 36)]; m.prism(ap, g, 37.6, f); terrain(m, ap, hip(ap, 37.4, .52, 41.2), 37, tile); o = [(-11.6, 13.5), (-6, 9.4), (9.6, 9.4), (15.6, 13.5), (15.6, 26), (9.6, 30.4), (-6, 30.4), (-11.6, 26)]; m.prism(o, g, 38, f); terrain(m, o, hip(o, 38, .42, 42), 37.6, tile, C)
    for a in (-11.6, 15.2): m.box(a - .8, a + .8, 13, 26.4, 36, 42.2, C, roof=S)
    m.prism(circle(8, 40, 1.8, 19.8), 40, 44.6, bays(C, G, 4.2, [(1.4, 3.6, 1.2, 1)])); m.prism(circle(8.3, 40, 1.8, 19.8), 44, 44.8, S); dome(m, 1.8, 19.8, [(7.6, 44.8), (6, 46.3), (4, 47.6), (2, 48.4), (0, 48.8)], 44, lambda th, y, r: np.where((np.floor(th / 7.5) % 2 == 0)[:, None], R, (138, 76, 62))); m.prism(circle(1, 10, 1.8, 19.8), 48.5, 50.4, S); m.line([(1.8, 50, 19.8), (1.8, 52.8, 19.8)], .5, GOLD)
    for a, b, h, ys in ((-6.7, -13.2, 3.6, ((g, 43.4, 0), (43.4, 50.2, .4), (50.2, 56, .9), (56, 61.2, 1.5))), (11, -12.8, 3.6, ((g, 43.4, 0), (43.4, 50, 1.)))):    # two unequal towers
        for y0, y1, d in ys: w = h - d; H = y1 - y0; m.box(a - w, a + w, b - w, b + w, y0, y1, bays(C, G, 2 * w, [(H - 5 if H < 10 else H - 9, H - 1.4, 1.9 if H < 10 else 1.4, 1)] + ([(2, 6, 1.4, 1)] if H > 10 else [])), roof=S); m.box(a - w - .5, a + w + .5, b - w - .5, b + w + .5, y1 - .7, y1, S); [m.line([(a + x * (w - .2), y1 - .5, b + z * (w - .2)), (a + x * (w - .2), y1 + 1.6, b + z * (w - .2))], .7, S) for x in (-1, 1) for z in (-1, 1)]
        y = ys[-1][1]; r = h - ys[-1][2] + .2; dome(m, a, b, [(r, y), (r * .86, y + 1.4), (r * .55, y + 2.4), (0, y + 3)], y - .5, (164, 120, 84), n=24); m.prism(circle(.6, 8, a, b), y + 2.6, y + 4.4, S); m.line([(a, y + 4, b), (a, y + 6.4, b)], .5, GOLD)
    m.box(-3.6, 7.6, -16.4, -12, g, 41, bays(C, G, 11, [(2, 9.6, 4, 1), (11.5, 15.8, 2.6, 1)], [(10.4, 11, S), (16.6, 17.2, S)])); P = rect(-3.6, 7.6, -16.4, -14.4); terrain(m, P, lambda q: 41 + np.maximum(6.4 * np.cos(np.clip(abs(q[:, 0] - 2) / 5.6, 0, 1) * np.pi / 2) ** .8, 1), 40, S, C)
    m.box(-3, 7, -18.6, -16.2, g, 33.6, bays(S, G, 3.3, [(.6, 6.4, 1.8, 1)], [(8, 8.6, C)]), roof=S)
@landmark("old_mission_dolores", (37.7644, -122.4268), 85)
def old_mission(m):
    W, R = (228, 222, 208), (146, 84, 68); g = 23.4; m.box(17.4, 29.4, -20.6, 25, g, 31, bays(W, (92, 80, 70), 11, [(4.6, 6.2, 1, 0)])); terrain(m, rect(16.6, 30.4, -20.4, 25.2), gable(23.4, 30.4, 34.6, 7), 30, lambda q, y: np.where((np.floor(q[:, 1] / .75) % 2 == 0)[:, None], R, (132, 74, 60)), W)
    m.box(17.2, 29.6, -21.2, -19.8, g, 31.2, bays(W, (96, 66, 48), 12.4, [(.5, 4.6, 2, 1)], [(5.2, 5.7, (196, 186, 168))])); terrain(m, rect(17, 29.8, -21.2, -19.8), gable(23.4, 31, 34.4, 6.4), 30.8, R, W); [m.prism(circle(.55, 10, 23.4 + x, -21.8), g, 28.6, W) for x in (-5.4, -2.6, 2.6, 5.4)]; m.box(17.4, 29.4, -22.5, -21, 28.6, 29.4, (120, 84, 62)); [m.prism(circle(.4, 8, 23.4 + x, -21.6), 29.4, 31.4, W) for x in (-5, -3, -1, 1, 3, 5)]
# --- Golden Gate Park ------------------------------------------------------------------------------------------------------
@landmark("de_young", (37.7714, -122.4686), 48)
def de_young(m):
    K, K2, G = (126, 96, 76), (110, 86, 70), (72, 84, 90); P = rect(-50.4, 26.3, -71, 74.5); holes = ([(1, -54), (9.4, -33), (6.6, -17.6), (-4, -17.6), (-6.2, -33)], [(1.4, 30), (8.8, 70.4), (-6, 70.4)], [(-22, -71.5), (-16, -71.5), (-16, -34), (-21.2, -2), (-22, -40)], [(-21.6, 11), (-27, 23), (-27, 69), (-21.4, 60)])
    from landmarks import inside
    def h(q):
        o = np.interp(q[:, 1], [-71, -40, -10, 5, 25, 38, 60, 74.5], [87.3, 88.3, 89.1, 89.8, 90.4, 90.3, 88.7, 87.2])
        for H in holes: o[inside(np.array(H, float), q)] = np.nan
        return o
    sky = ((-41, -37, 2, 47), (-4.4, -1.6, -4, 30), (.8, 3.6, -4, 30), (13, 16, 3, 44), (18.6, 24, 5, 44), (-9.6, -7, 19, 30))
    def top(q, y):
        o = np.where((np.floor(q[:, 0] / 1.5) % 2 == 0)[:, None], (108, 94, 86), (100, 88, 80))
        for a0, a1, b0, b1 in sky: o[(q[:, 0] > a0) & (q[:, 0] < a1) & (q[:, 1] > b0) & (q[:, 1] < b1)] = (176, 198, 196)
        return o
    dots = lambda q, y: np.where(((np.sin(q[:, 0] * .31 + q[:, 1] * .23) + np.sin(y * .7 + q[:, 1] * .11) > .7))[:, None], (118, 112, 92), np.where(((np.floor((q[:, 0] + q[:, 1])) + np.floor(y)) % 2 == 0)[:, None], K, K2))
    glass = lambda q, y: ((q[:, 0] > 25) & (abs(q[:, 1] + 6) < 26) | (abs(q[:, 1]) < 70) & (q[:, 0] > -30) & (q[:, 0] < 12)) & (y < 82.5) & (y > 75)
    terrain(m, P, h, 71.5, top, lambda q, y: np.where((glass(q, y) & (np.floor(q[:, 1] + q[:, 0]) % 5 > 0))[:, None], G, dots(q, y)), lit=glass)
    lo, hi = np.array([(-50.5, -71), (-22, -71), (-22, -57.6), (-50.5, -57.6)]), np.array([(-50.5, -79), (-22, -64), (-22, -50.2), (-50.5, -66)]); at = lambda y: lo + (hi - lo) * np.clip((y - 78) / 33, 0, 1); tw = lambda u, y: np.where((((np.floor(u * 1.) + np.floor(y)) % 2 == 0))[:, None], K, K2)      # the tower turns from the museum's grid to the streets'
    m.prism(at(71), 71, 78, tw); m.prism(at(78), 78, 111.4, tw, top=at(111)); m.prism(inset(at(111), .8), 111, 114, facade(K, (120, 140, 150), 9, .5, 3, .4), windows=True); m.prism(at(111), 113.8, 120, tw, hollow=True); m.prism(inset(at(111), .6), 118, 119.2, K, roof=(150, 116, 84))
@landmark("academy_of_sciences", (37.7699, -122.4661), 48, clear=1)
def academy(m):
    P = [(-43.6, -73.5), (-40.4, -76.5), (56, -76.5), (59.4, -73.5), (59.4, 81.5), (56, 84.5), (-40.4, 84.5), (-43.6, 81.5)]; I = rect(-33, 49, -66, 74); S, G = (190, 186, 174), (116, 140, 148)
    m.prism(rect(-34, 50, -67, 75), 73.5, 87.6, bays(S, G, 24, [(1, 13.4, 14, 0)], [(6.6, 7, S)]), windows=True, roof=S); m.prism(P, 87.8, 88.4, (128, 146, 154), roof=(150, 168, 172))
    for a in np.arange(-41, 58, 8.2): [m.line([(a, 73.5, b), (a, 88, b)], .5, S) for b in (-74.5, 82.5)]
    for b in np.arange(-70, 80, 8.2): [m.line([(a, 73.5, b), (a, 88, b)], .5, S) for a in (-41.6, 57.4)]
    hills = ((4.3, -24.8, 14.5, 7.4), (4.3, 33.4, 15, 7.6), (30.4, 4, 11.5, 5.4), (30.4, -17.4, 8.5, 2.2), (30.4, 27, 8.5, 2.2), (-14, -6, 8, 2.4), (-14, 13.6, 8, 2.4)); pz = lambda q: (abs(q[:, 0] - 4.4) < 13.8) & (abs(q[:, 1] - 4.4) < 13)
    def h(q):
        o = np.full(len(q), 88.9)
        for a, b, r, z in hills: o = np.maximum(o, 88.7 + z * np.cos(np.clip(np.hypot(q[:, 0] - a, q[:, 1] - b) / r, 0, 1) * np.pi / 2) ** 1.4)
        return np.where(pz(q), 86.6 + .9 * np.clip(1 - abs(q[:, 0] - 4.4) / 14, 0, 1), o)
    def top(q, y):
        n = np.sin(q[:, 0] * .37 + 2 * np.sin(q[:, 1] * .19)) + np.sin(q[:, 1] * .43 + 1.7 * np.sin(q[:, 0] * .23)); o = np.where((n > .7)[:, None], (112, 118, 68), np.where((n < -.8)[:, None], (104, 106, 68), (98, 114, 64)))
        for a, b, r, z in hills[:3]:
            d = np.hypot(q[:, 0] - a, q[:, 1] - b); t = np.arctan2(q[:, 1] - b, q[:, 0] - a)
            for i, (R, k) in enumerate(((2.2, 5), (5, 10), (7.8, 14))): u = ((t + i * .3) % (2 * np.pi / k) - np.pi / k) * R; o[(np.hypot(d - R, u) < .85) & (d < r * .8)] = (206, 214, 214)
        o[pz(q)] = np.where((np.minimum(q[pz(q), 0] % 2.5, q[pz(q), 1] % 2.5) < .5)[:, None], (200, 204, 200), (138, 160, 168)); o[(q[:, 0] > -29) & (q[:, 0] < -17) & (q[:, 1] > 22) & (q[:, 1] < 45)] = (176, 170, 158); return o
    terrain(m, I, h, 87, top, S); m.box(-22, -17.6, 24.6, 29.4, 88, 92.4, S, roof=(170, 176, 176))
    for R in (rect(-34, -28, -9, 18), rect(-14, 24, -67, -60), rect(-14, 24, 68, 75)): m.prism(R, 88, 89.4, (150, 168, 172))
@landmark("conservatory_of_flowers", (37.7726, -122.4601), 84.5)
def conservatory(m):
    W, G, c, d = (230, 232, 226), (190, 206, 204), -2.3, 10.4; g = 75; glass = lambda q, y: np.where(((np.floor(q[:, 0] / .75) + 0 * y) % 3 == 0)[:, None] | (np.floor(q[:, 1] / .75) % 3 == 0)[:, None], W, G); wall = lambda q, y: np.where((y < g + 1.4)[:, None], (214, 212, 200), glass(q, y))
    barrel = lambda at, half, axis: lambda q: np.where(abs(q[:, axis] - at) < 1., 80.9, 77.4 + 2.9 * np.sqrt(np.clip(1 - (abs(q[:, axis] - at) / half) ** 2, 0, 1)))
    terrain(m, rect(c - 5.2, c + 5.8, d - 36.6, d + 36.6), barrel(c, 5.8, 0), g, glass, wall)
    for s in (1, -1): b = d + s * 31; terrain(m, rect(c - 5.2, 9.4, b - 5.7, b + 5.7), barrel(b, 5.7, 1), g, glass, wall); m.box(9, 11.4, b - 1.6, b + 1.6, g, 79, W); m.prism(circle(1.4, 12, c, b), 80.5, 82, W); m.prism(circle(1.4, 12, c, b), 82, 84.6, G, top=circle(.2, 12, c, b))
    terrain(m, rect(c + 6, 14.2, d - 3.8, d + 3.8), gable(d, 78.2, 81, 3.8, 1), g, glass, wall); m.box(13.6, 14.6, d - 1.5, d + 1.5, g, 78.4, (150, 164, 166))
    ch = lambda h, k: np.array([(c + x, d + z) for x, z in ((-h, -k), (-k, -h), (k, -h), (h, -k), (h, k), (k, h), (-k, h), (-h, k))]); m.prism(ch(9.7, 6), g, 81.6, bays(W, G, 2.2, [(1.4, 6, 1.5, 1)])); m.prism(ch(10, 6.2), 81.4, 82, (196, 188, 160))
    for i in range(6): t0, t1 = np.sin(i / 6 * np.pi / 2), np.sin((i + 1) / 6 * np.pi / 2); w = lambda t: 9.7 - 3.9 * t; m.prism(ch(w(1 - np.cos(i / 6 * np.pi / 2)), w(1 - np.cos(i / 6 * np.pi / 2)) * .62), 81.6 + 2.8 * t0, 81.6 + 2.8 * t1 + .01, bays(G, W, 2.2, [(0, 9, .5, 0)]), top=ch(w(1 - np.cos((i + 1) / 6 * np.pi / 2)), w(1 - np.cos((i + 1) / 6 * np.pi / 2)) * .62), roof=W)
    for x, z in ((1, 0), (-1, 0), (0, 1), (0, -1)): P = rect(c + x * 7.6 - 1.7, c + x * 7.6 + 1.7, d + z * 7.6 - 1.7, d + z * 7.6 + 1.7); terrain(m, P, gable(d if x else c, 84, 85.2, 1.7, 1 if x else 0), 81.5, W, G)
    m.prism(ch(5.2, 3.1), 84.2, 87, bays(G, W, 1.5, [(0, 2.8, .5, 0)])); m.prism(ch(5.5, 3.2), 86.6, 87.2, W); R = [(5.2, 87.2), (4.9, 88.6), (4.2, 90), (3., 91.2), (1.2, 92)]
    for (r0, y0), (r1, y1) in zip(R[:-1], R[1:]): m.prism(ch(r0, r0 * .6), y0, y1, bays(G, W, 1.5, [(0, 2.8, .5, 0)]), top=ch(r1, r1 * .6), roof=W)
    m.prism(circle(1.2, 12, c, d), 91.8, 93.4, W); m.prism(circle(.7, 8, c, d), 93.4, 95.6, W, top=circle(.1, 8, c, d))
@landmark("dutch_windmill", (37.7705, -122.5094), 0)
def windmill(m):
    a, b = -.4, 6.4; o = lambda r: circle(r, 16, a, b); m.prism(o(4.9), 8, 17, bays((178, 166, 148), PANE, 4.4, [(4, 6.4, 1.2, 0), (0, 2.6, 1.6, 0)])); m.prism(circle(9.4, 32, a, b), 16.6, 17.2, (96, 82, 70)); [m.line([(a + 9 * np.cos(t), 17, b + 9 * np.sin(t)), (a + 9 * np.cos(t), 18.2, b + 9 * np.sin(t))], .5, (110, 94, 80)) for t in np.arange(0, 6.28, .26)]
    for t in np.arange(8) * np.pi / 4: m.line([(a + 4.8 * np.cos(t), 13, b + 4.8 * np.sin(t)), (a + 9 * np.cos(t), 16.7, b + 9 * np.sin(t))], .5, (96, 82, 70))
    m.prism(o(4.4), 17.2, 30.6, bays((156, 138, 114), PANE, 3.8, [(5.4, 7, 1, 0), (10, 11.2, 1, 0)], [(i, i + .5, (142, 124, 102)) for i in np.arange(1, 13, 1.5)]), top=o(3.4), roof=(150, 134, 112)); m.prism(circle(4.2, 24, a, b), 30.4, 31.2, (132, 116, 96)); dome(m, a, b, [(3.9, 31.2), (3.7, 32.6), (2.9, 33.8), (1.6, 34.5), (0, 34.8)], 31, (146, 132, 112))
    f = np.array([-1, .065]); s = np.array([.065, 1]); H = np.array([a, b]) + f * 4.7; m.line([(a, 33, b), (H[0], 33, H[1])], 1., (120, 84, 62)); q = np.array([a, b]) - f * 7.6; m.line([(a, 32.6, b), (q[0], 32.2, q[1])], .6, WHITE)
    for t in np.arange(8) * np.pi / 4: m.line([(q[0], 33.6, q[1]), (q[0] - f[0] * 2.4 * np.cos(t), 33.6 + 2.6 * np.sin(t), q[1] - f[1] * 2.4 * np.cos(t))], .5, WHITE)                    # the fantail that turns the cap
    for k in range(4):                                                                                                                       # four sails, a little off the upright, leaning back as they rise
        t = np.radians(8 + 90 * k); e, n = np.array([np.cos(t), np.sin(t)]), np.array([-np.sin(t), np.cos(t)]); P = lambda r, w: (H[0] + s[0] * (e[0] * r + n[0] * w) - f[0] * .19 * (e[1] * r + n[1] * w), 33 + e[1] * r + n[1] * w, H[1] + s[1] * (e[0] * r + n[0] * w) - f[1] * .19 * (e[1] * r + n[1] * w))
        m.line([P(0, 0), P(15.4, 0)], .7, (132, 78, 58)); m.line([P(2.5, 2.2), P(15.4, 2.2)], .5, WHITE); m.line([P(2.5, 1.1), P(15.4, 1.1)], .5, WHITE); [m.line([P(r, -.5), P(r, 2.2)], .5, WHITE) for r in np.arange(2.5, 15.6, 1.)]
# --- Steiner Street and Ghirardelli Square ----------------------------------------------------------------------------------
@landmark("painted_ladies", (37.7762, -122.4328), 80.5)
def ladies(m):
    T = (238, 232, 218); houses = ((-20, 75.6, 61.8, (120, 146, 168), (68, 88, 116)), (-12.8, 76.4, 62.6, (206, 188, 140), (128, 94, 66)), (-5.6, 77., 63.4, (150, 172, 150), (70, 98, 84)), (1.5, 77.6, 64.1, (222, 200, 150), (150, 88, 70)), (8.6, 78.2, 64.8, (168, 188, 204), (84, 100, 136)), (15.6, 78.5, 65.6, (190, 152, 140), (118, 70, 66)))
    for a, y, g, C, D in houses:
        lo, h = a - 3.55, 3.55; front = lambda u, v, C=C, D=D, y=y, g=g: bays(C, PANE, 3.55, [(6.4, 8.8, 1.3, 0), (9.8, 11.6, 1.2, 0)], [(4.6, 5.1, T), (9.1, 9.6, T), (0, 2.6, D)], 1.8)(u, v); ev = y - 3.5; m.box(lo + .1, a + h - .1, -13.6, 2.6, g - 4, ev, lambda u, v, C=C: bays(C, PANE, 3.5, [(8, 10, 1., 0), (11.4, 13.2, 1., 0)])(u, v), windows=True)
        terrain(m, rect(lo, a + h, -13.8, 3), gable(a, ev, y, 3.55), ev - .5, lambda q, v: np.where((q[:, 1] > 2.4)[:, None], T, (92, 88, 90)), lambda q, v, C=C: np.where((abs(q[:, 0] - a) < .7)[:, None] & (v < y - 1.4)[:, None] & (v > ev + .4)[:, None], PANE, C))
        m.box(lo + .1, a + h - .1, 2.4, 3, g - 2, ev, front, windows=True); bay = [(a - 3.3, 2.6), (a + .5, 2.6), (a - .2, 4.4), (a - 2.6, 4.4)]; m.prism(bay, g - 2, ev - .8, lambda u, v, C=C, D=D, f=ev - .8 - g + 2: np.where(((v % 3.4 > 1.) & (v % 3.4 < 2.8) & (abs(u) % 1.5 > .4) & (v > 4.5))[:, None], PANE, np.where((v % 3.4 < .5)[:, None], T, np.where((v < 3)[:, None], D, C))), windows=True, roof=T); m.box(lo, a + h, 2.4, 3.4, ev - .6, ev, T)
        m.box(a + 1, a + 3.2, 2.8, 4.6, g - 2, g + 2.6, D, roof=T); m.box(a + 1, a + 3.2, 3, 4.8, g + 5.4, g + 6, T); [m.line([(a + x, g + 2.6, 4.4), (a + x, g + 5.6, 4.4)], .5, T) for x in (1.2, 3)]; [m.box(a + 1.2, a + 3, 4.6 + i * .6, 5.2 + i * .6, g - 2, g + 2.4 - i * .5, (196, 188, 176)) for i in range(5)]; m.box(a - .5, a + .5, -9, -8, y - 1, y + 1, (150, 96, 78))
    C = (222, 208, 168); g = 60.4; m.box(-33.4, -23.8, -14, 1, g - 3, 72.6, bays(C, PANE, 3.2, [(5, 7.4, 1.4, 0), (9.4, 11.6, 1.4, 0), (12.8, 14, 1.4, 0)], [(8, 8.5, T), (4, 4.5, T)]), windows=True); terrain(m, rect(-33.9, -23.9, -14.4, 1.4), gable(-28.7, 72.4, 76.4, 5.2), 72, (92, 88, 90), C); m.prism(circle(2, 8, -31.4, 1.), g - 3, 73.6, bays(C, PANE, 1.6, [(5, 7.4, 1, 0), (9.4, 11.6, 1, 0)]), windows=True); m.prism(circle(2.4, 8, -31.4, 1.), 73.6, 77, (92, 88, 90), top=circle(.2, 8, -31.4, 1.))
@landmark("ghirardelli_square", (37.8059, -122.4229), 81, clear=1)
def ghirardelli(m):
    B, B2, T, RT = (150, 88, 70), (132, 78, 64), (212, 200, 178), (158, 88, 66); grade = lambda a: 9 + np.clip((a + 40) / 85, 0, 1) * 10; brick = lambda h: bays(B, PANE, 3.4, [(h - 1.6 - 4 * k - 2.2, h - 1.6 - 4 * k, 1.6, 0) for k in range(int(h // 4))], [(h - .7, h, T)])
    def block(a0, a1, b0, b1, y, roof=(150, 146, 140), teeth=False):
        g = grade(a0) - 1.5; m.box(a0, a1, b0, b1, g, y, brick(y - g), windows=True, roof=roof)
        if teeth: P = rect(a0 + .3, a1 - .3, b0 + .3, b1 - .3); [m.box(a - .5, a + .5, b - .5, b + .5, y, y + 1.2, T) for p, q in zip(P, np.roll(P, -1, 0)) for a, b in (p + (q - p) * t for t in np.linspace(0, 1, max(int(np.hypot(*(q - p)) / 2.6), 2)))]
    for R in ((-40, -15, -43, 4, 19.4), (-35, -19.5, 4, 17, 19.4)): block(*R); P = rect(R[0] - .5, R[1] + .5, R[2] - .5, R[3] + .5); terrain(m, P, hip(P, 19.4, .62, 22.6), 19, lambda q, y: np.where((np.floor((q[:, 0] + q[:, 1]) / 1.) % 2 == 0)[:, None], RT, (142, 78, 58)))                                      # the woolen mill and what was built to match
    block(-15, -1, -21.5, 15, 22.4, (150, 92, 76)); block(-5, 19, -5.5, 5, 24.9, (150, 92, 76)); block(7, 19.5, 5, 22.5, 24.8, (150, 92, 76)); block(-6.8, 7.8, -58, -46, 26, (150, 66, 58)); block(17, 28, -18.5, -8, 26.4); block(22.5, 28.5, -37.5, 4, 26, (140, 136, 130))
    t = np.radians(12.6); u, n = np.array([np.cos(t), np.sin(t)]), np.array([-np.sin(t), np.cos(t)]); c = np.array([-9, 43.5]); W = lambda h, k: np.array([c + u * x * h + n * z * k for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))]); m.prism(W(8.2, 21), 11, 25, brick(14), windows=True); terrain(m, W(8.6, 21.4), lambda q: 28 - abs((q - c) @ u) * .36, 24.5, lambda q, y: np.where((np.floor((q - c) @ n) % 2 == 0)[:, None], (150, 84, 66), (134, 74, 60)), B)
    block(-39, -20.5, 38, 66, 16.6); terrain(m, rect(-39.4, -20, 38, 66.4), gable(-29.6, 16.6, 19.4, 9.7), 16, (128, 64, 58), B); block(-39, -29, 29, 38, 16.6, RT)
    block(19.5, 45.4, -55.5, -38, 30.4, teeth=True); block(29, 45.6, -38, -35, 30); block(28.5, 45.6, -35, 7, 35.2, teeth=True); block(23, 46, 7, 49, 39.4, teeth=True); block(10.4, 46, 49, 66.4, 40, teeth=True); block(21.5, 28.5, 4, 7, 34); block(21, 23.5, 20, 24.5, 39); block(15, 23, 45, 49, 36.4)
    terrain(m, rect(29.5, 44.6, -34, 6), gable(37, 35, 37.2, 7.5), 34.5, (150, 146, 140)); terrain(m, rect(24, 45, 8, 48), gable(34.5, 39.2, 41.4, 10.5), 38.5, (150, 146, 140))
    a, b, h = 42, -52.8, 3.6; sq = lambda k: rect(a - k, a + k, b - k, b + k); m.prism(sq(h), 17, 41, bays(T, PANE, 3.6, [(14, 16, 1.4, 0), (18.4, 21.6, 1.4, 1)], [(0, 13, B), (17, 17.6, B2)])); m.prism(sq(h + .5), 40.6, 41.6, T); m.prism(sq(3), 41.6, 45.4, T)                                                                          # the clock tower, after Blois
    for x, z in ((1, 0), (-1, 0), (0, 1), (0, -1)): m.box(a + x * 3 - (.3 if x else 1.1), a + x * 3 + (.3 if x else 1.1), b + z * 3 - (.3 if z else 1.1), b + z * 3 + (.3 if z else 1.1), 42.6, 44.8, (238, 236, 226)); terrain(m, rect(a + x * 2.8 - (.6 if x else 1.6), a + x * 2.8 + (.6 if x else 1.6), b + z * 2.8 - (.6 if z else 1.6), b + z * 2.8 + (.6 if z else 1.6)), gable(b if x else a, 45, 47.2, 1.6, 1 if x else 0), 44.6, T)
    m.prism(sq(3), 45.4, 51, (110, 104, 100), top=sq(.5)); m.line([(a, 50.6, b), (a, 53, b)], .5, GOLD)
    glyph = dict(G="01110 10001 10000 10111 10001 10001 01110", H="10000 10000 10110 11001 10001 10001 10001", I="00100 00000 01100 00100 00100 00100 01110", R="00000 00000 10110 11001 10000 10000 10000", A="00000 00000 01110 00001 01111 10001 01111", D="00001 00001 01101 10011 10001 10001 01111", E="00000 00000 01110 10001 11111 10000 01110", L="01100 00100 00100 00100 00100 00100 01110")
    for i, l in enumerate("GHIRARDELLI"):                                                                                                     # the sign, read from the bay
        for r, row in enumerate(glyph[l].split()):
            for k, bit in enumerate(row):
                if bit == "1": b = -17 + i * 4.32 + k * .75; m.box(31, 31.8, b, b + .9, 46.9 - r * .95, 47.9 - r * .95, (236, 232, 218))
    for b in np.arange(-17, 30.5, 5.2): m.line([(33.6, 35, b), (33.6, 46.5, b)], .5, (110, 108, 104)); m.line([(37, 36, b), (33.6, 46, b)], .5, (110, 108, 104))
    for y in (40.6, 46.4): m.line([(33.6, y, -17), (33.6, y, 30)], .5, (110, 108, 104))
    m.prism(circle(4.6, 8, -22.8, -55.5), 9, 20.4, bays((92, 92, 88), (120, 140, 144), 3.6, [(5, 10, 2.8, 0)]), windows=True, roof=(96, 116, 104)); m.prism(circle(5, 8, -22.8, -55.5), 20.4, 22.4, (96, 116, 104), top=circle(.8, 8, -22.8, -55.5))
