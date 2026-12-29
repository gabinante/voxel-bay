"""The San Francisco-Oakland Bay Bridge, as two landmarks: the west span and, east of Yerba Buena Island, the east span.
Decks, cables, hangers and truss panels are fits to the lidar; the cables lie within 0.1 m of its returns."""
import numpy as np
from landmarks import landmark, rect, rounded
STEEL, DARK, ROAD, STONE, PALE = (158, 165, 170), (138, 146, 152), (92, 93, 96), (176, 170, 158), (190, 185, 174)
# --- west span: a runs along the deck from San Francisco to the island, 0 at the second tower ---------------------------
W0, W1, P1, C = -1352., 1819., -1062., 10.                                     # ends, the pier where the cables come down, half the distance between cables
up = lambda a: np.polyval([-.84405, 2.40304, 2.49303, -9.67254, -1.10656, 10.72552, -13.06, 6.5191, 78.33525], np.asarray(a, float) / 1000)
T = np.radians(-49.49463 - .25897); u = np.array([np.cos(T), np.sin(T)]); AT = (-21002.1224 - 1.22 * np.sin(np.radians(-49.49463)), -11347.0888 + 1.22 * np.cos(np.radians(-49.49463)))
# cable height (its hand rope, 1.5 m up) as a cubic of a in km; hangers every so many metres from a phase
SPANS = ((-1058, -708, (15.77188, 654.36292, 1355.99167, 778.34135), 9.245, 4.18), (-703, -2, (-1.62245, 571.72918, 423.29831, 155.29529), 9.22, -2.18), (2, 353, (18.73186, 601.6378, -420.66443, 155.33729), 9.245, 2.53),
         (406, 758, (17.98561, 577.59036, -486.73221, 183.80009), 9.26, -1.62), (762, 1463, (5.8035, 555.0017, -1276.61876, 802.3873), 9.22, -2.86), (1467, 1812, (-8.06159, 653.7753, -2320.1914, 2163.28754), 9.25, -3.38))
TOWERS = ((-705.5, 137., 65., (126.4, 105., 83.5), (27., 49.)), (.1, 150.5, 78.5, (140.4, 119., 97.4), (32.3, 56.)), (760.1, 150.5, 78.4, (140.4, 119., 97.4), (32.3, 56.)), (1465.4, 137., 64.8, (126.4, 105., 83.5), (27., 49.)))
PANELS = ((-1054, -708, 18.445, 2.05), (-703, -3, 18.415, 6.42), (3, 354, 18.48, -6.43), (405, 757, 18.565, 6.28), (763, 1462, 18.43, -2.29), (1468, 1819, 18.525, -5.09))
@landmark("bay_bridge_west_span", AT, np.degrees(T), far="hang", region=np.array([[W0, -17], [-880, -17], [-880, -22], [-752, -22], [-752, -42], [-690, -42], [-690, -22], [-24, -22], [-24, -33], [24, -33], [24, -22], [338, -22], [338, -26], [420, -26], [420, -22], [736, -22], [736, -33], [784, -33], [784, -22], [1441, -22], [1441, -33], [1489, -33], [1489, -22], [1770, -22], [1770, -17], [W1 + 1, -17],
    [W1 + 1, 17], [1770, 17], [1770, 22], [1489, 22], [1489, 33], [1441, 33], [1441, 22], [784, 22], [784, 33], [736, 33], [736, 22], [420, 22], [420, 26], [338, 26], [338, 22], [24, 22], [24, 33], [-24, 33], [-24, 22], [-690, 22], [-690, 38], [-722, 38], [-752, 22], [-880, 22], [-880, 17], [W0, 17]], float))
def west(m):
    for a, b in zip(q := np.arange(W0, W1, 3.), np.append(q[1:], W1)):          # both roadways, in short level steps
        y, h = float(up((a + b) / 2)), 12.3 if a < P1 else 10.9; m.box(a, b, -h, h, y - .8, y, ROAD); [m.box(a, b, *sorted((s * (h - .7), s * h)), y - .8, y + .9, PALE) for s in (1, -1)]
        if a > -1320: m.box(a, b, -9.6, 9.6, y - 8.9, y - 8.2, ROAD)
    def truss(bottoms, w):
        """Warren trusses under the upper deck, with a post at every panel point and beams across."""
        lo, hi = bottoms[0], bottoms[-1]; x = np.linspace(lo, hi, max(int((hi - lo) / 6), 2)); top = lambda a: up(a) - 1.3; low = lambda a: up(a) - 9.7
        for b in (-w, w):
            for f, d in ((top, 1.), (low, 1.)): m.line(np.column_stack([x, f(x), x * 0 + b]), d, STEEL)
            for p, q in zip(bottoms[:-1], bottoms[1:]):
                c = (p + q) / 2; m.line([(p, low(p), b), (c, top(c), b), (q, low(q), b)], 1., STEEL); [m.line([(e, low(e), b), (e, top(e), b)], .5, STEEL) for e in (p, c)]
        for p in np.unique(np.concatenate([bottoms, (bottoms[1:] + bottoms[:-1]) / 2])): m.line([(p, up(p) - 1.6, -w), (p, up(p) - 1.6, w)], .5, DARK, tall=1.); m.line([(p, low(p), -w), (p, low(p), w)], .5, DARK, tall=1.)
        for i, (p, q) in enumerate(zip(bottoms[:-1], bottoms[1:])): m.line([(p, low(p), w), ((p + q) / 2, low((p + q) / 2), -w), (q, low(q), w)], .5, DARK)
    truss(np.array([-1326, -1307, -1288, -1269, -1249.5, -1230, -1210.5, -1196, -1181, -1162, -1143, -1124, -1105, -1086, -1067]), 11.)
    for lo, hi, L, ph in PANELS: b = np.arange(np.ceil((lo - ph - L / 2) / L), (hi - ph - L / 2) / L) * L + ph + L / 2; truss(np.unique(np.concatenate([[lo], b[(b > lo + 5) & (b < hi - 5)], [hi]])), C)
    for lo, hi, c, L, ph in SPANS:
        f = lambda a: np.polyval(c, np.asarray(a, float) / 1000) - 1.55; x = np.linspace(lo, hi, 120); k = np.arange(np.ceil((lo + 6 - ph) / L), (hi - 6 - ph) / L) * L + ph
        for b in (-C, C): m.line(np.column_stack([x, np.maximum(f(x), up(x) - 1), x * 0 + b]), 1., STEEL); [m.line([(a, float(f(a)), b), (a, float(up(a)), b)], .5, DARK) for a in k if f(a) > up(a) + 1.5]
    for b in (-C, C): m.line([(P1, up(P1) + .5, b), (-1180, 36, b), (-1317, 13, b)], .9, STEEL)                                                        # the cables run on under the deck to their anchorage
    if m.r < 1: [m.line([(a, float(up(a)), s * .97 * h), (a, float(up(a)) + 8, s * .97 * h), (a, float(up(a)) + 8.4, s * .75 * h)], .5, DARK) for i, a in enumerate(np.arange(-1307, W1, 19.3)) for s, h in ((1 if i % 2 else -1, 11.4 if a < P1 else 10),)]        # lamps
    for i, (c, top, road, over, under) in enumerate(TOWERS):
        wide = lambda y: 12.1 + (top - y) * .0255; deep = lambda y: 2.3 + (top - y) * .0175; leg = lambda y, s: rect(c - deep(y), c + deep(y), *sorted((s * wide(y), s * (wide(y) - 3.1 - (top - y) * .008))))
        for s in (1, -1): m.prism(leg(12, s), 12, top, STEEL, top=leg(top, s)); m.prism(leg(12, s) * [1, 0] + np.where(abs(leg(12, s)[:, 1:]) > wide(12) - .1, s * (wide(12) - 1), s * (wide(12) - 2.6)) * [0, 1] + (leg(12, s) - [c, 0]) * [.14, 0], 12, top - 3, DARK, top=leg(top, s) * [1, 0] + np.where(abs(leg(top, s)[:, 1:]) > wide(top) - .1, s * (wide(top) - 1), s * (wide(top) - 2.2)) * [0, 1] + (leg(top, s) - [c, 0]) * [.2, 0])
        for y, h in [(v, 10.75) for v in over] + [(v, 11.6) for v in under]:                                                                         # the crosses
            for s in (1, -1): m.line([(c, y - h, -s * 9.8), (c, y + h, s * 9.8)], 2., STEEL, tall=3.); m.box(c - 1.2, c + 1.2, -2.2, 2.2, y - 2.6, y + 2.6, STEEL)
        m.box(c - 2.4, c + 2.4, -12.2, 12.2, top, top + 1, DARK); m.box(c - 1.6, c + 1.6, -9.5, 9.5, top + 1, top + 5.6, STEEL); m.box(c - 1.3, c + 1.3, -10, 10, 14.7, 19, STEEL); m.box(c - 1.6, c + 1.6, -11, 11, road - 9.6, road - 8.4, STEEL)
        for s in (1, -1): m.box(c - 3, c + 3, *sorted((s * 8.4, s * 11.6)), top + 1, top + 6.6, STEEL)
        m.box(c - .5, c + .5, -.5, .5, top + 5.6, top + 8.5, DARK)
        m.box(c - 7.4, c + 7.4, -18.6, 18.6, 0, 10, STONE); [m.box(c - 7.4, c + 7.4, *sorted((s * 7.5, s * 18.6)), 10, 12, STONE) for s in (1, -1)]
        if i: h = np.array([[-16.5, -18], [-8.5, -29], [8.5, -29], [16.5, -18], [16.5, 18], [8.5, 29], [-8.5, 29], [-16.5, 18]]) + [c, 0]; m.prism(h, 0, 6, STONE); m.prism(h, 6, 7.4, STONE, top=(h - [c, 0]) * [.5, .68] + [c, 0])
        else: r = np.array([[-746, -38], [-698, -18.6], [-698, 18.6], [-705, 34], [-714, 34], [-746, 16]], float); own, m.parts = m.parts, []; m.prism(r, 0, 5, STONE); m.prism([[-737, -22], [-713, -14], [-713, 24], [-737, 11]], 0, 6, 0, cut=True); m.parts = m.parts + own      # its open fender
    for a0, a1, b, y0, y1 in ((343, 416, 22, 0, 6), (349.5, 410, 13.6, 6, 21), (350.3, 409, 13.1, 21, 27), (350.8, 408.4, 12.8, 27, 31)): m.box(a0, a1, -b, b, y0, y1, PALE if y0 else STONE)
    m.prism(rect(351.3, 408, -12.6, 12.6), 31, 69.5, PALE, top=rect(352.4, 407, -11.9, 11.9))                                                        # the central anchorage
    for s in (1, -1):
        m.box(355, 404, *sorted((s * 9.4, s * 11.6)), 69.5, 84.6, PALE); [m.box(a - 2, a + 2, *sorted((s * 9.2, s * 11.9)), 69.5, 86, PALE) for a in (360, 373.5, 386.5, 399)]
        m.box(379, 381.4, *sorted((s * 9.4, s * 11)), 84, 89.4, PALE)
    m.box(379, 381.4, -10, 10, 86.4, 89.4, PALE); m.box(355, 404, -9.6, 9.6, 69.5, 71, ROAD)
    y = float(up(P1)); m.box(P1 - 6, P1 + 5, -15.2, 15.2, 3, 14, STONE); m.box(P1 - 5.4, P1 + 4.6, -10, 10, 14, y - 10, STONE); m.box(P1 - 1.6, P1 + 1.6, -10, 10, y + 6, y + 6.8, DARK)           # the pier on the Embarcadero
    for s in (1, -1): m.box(P1 - 5.6, P1 + 5, *sorted((s * 10, s * 14.8)), 14, y + 2.6, STONE); m.line([(P1, y, s * 12.4), (P1, y + 6.4, s * 12.4)], .5, DARK)
    for a in (-1210.5, -1181.):                                                                                                                       # the steel bent
        for s in (1, -1): m.box(a - 1.8, a + 1.8, *sorted((s * 9.4, s * 12.6)), 4, 9, STONE); m.box(a - 1, a + 1, *sorted((s * 10, s * 12)), 9, up(a) - 10, STEEL)
        [m.line([(a, 24 if s < 0 else 37.5, -11), (a, 37.5 if s < 0 else 24, 11)], 1., STEEL) for s in (1, -1)]; m.line([(a, 23.5, -11), (a, 23.5, 11)], 1., STEEL); m.line([(a, 38, -11), (a, 38, 11)], 1., STEEL)
    for s in (1, -1): m.line([(-1210.5, 23.5, s * 11), (-1181, 38, s * 11)], 1., STEEL); m.line([(-1210.5, 37.5, s * 11), (-1181, 23.5, s * 11)], 1., STEEL)
    end = lambda a: rect(W0, a, -14, 14); m.prism(end(-1317.5), 3, 12, STONE); m.prism(end(-1318), 12, 35, STONE, top=end(-1325.5)); m.box(W0, -1326, -13.4, 13.4, 35, float(up(-1340)) - 1.6, STONE)      # Rincon Hill anchorage
    m.prism(rect(1812, W1 + 1, -14.6, 14.6), 14, 42.5, STONE, top=rect(1817, W1 + 1, -14.6, 14.6)); [m.box(1817, W1 + 1, *sorted((s * 11, s * 14.6)), 42.5, 56, STONE) for s in (1, -1)]                       # the pier on the island
    under = lambda P, y, c: m.prism(P, 3, y, facade_shed, roof=c)                                                                                     # what stands beneath: cleared with the region, so drawn again
    under([[-1138.6, -17], [-1097.4, -17], [-1099.6, 17], [-1140.6, 17]], 14.1, (168, 164, 156)); under([[-968, -8], [-957, -17], [-951, -17], [-937, -5], [-925, 3], [-903.5, 17], [-986, 17]], 15.4, (92, 80, 72)); under([[-974, 3.8], [-954, 3.8], [-931, 17], [-955, 17]], 18.1, (100, 88, 80)); under([[-939, -17], [-927, -8], [-916, -4], [-909.5, -17]], 11., (150, 148, 142)); under([[-1263, -17], [-1252, -17], [-1253, 9], [-1263.5, 9]], 9.3, (178, 176, 170))
def facade_shed(u, y): return np.where((((u % 6) < 3.5) & (y > 3) & (y < 7))[:, None], (120, 128, 134), (196, 190, 178))
# --- east span: a runs along the suspension span from the island, 0 near its tower; the skyway curves away to the right ----
from scipy.interpolate import PchipInterpolator
E = np.radians(-35.898160); cut = 2664.; WHITE, DECK, PATH = (226, 226, 220), (128, 129, 126), (160, 156, 146)
# the lidar's edges of both decks: a, north deck b0 b1, south deck b0 b1 (its last 6.5 m are the footpath), road heights north and south
EDGE = np.array([[-193, -39.7, -9.4, 4.4, 39.6, 58.2, 56.2], [-120, -39.7, -9.4, 4.4, 39.6, 57.3, 56], [-60, -39.7, -9.4, 4.4, 39.6, 56.55, 55.65], [0, -39.7, -9.4, 4.4, 39.6, 55.8, 54.95], [120, -39.7, -9.4, 4.4, 39.6, 54.6, 53.7], [240, -39.7, -9.4, 4.4, 39.6, 53.1, 52], [300, -39.7, -9.4, 4.4, 39.6, 52.1, 51.2],
    [362, -39.7, -9.4, 4.4, 41.3, 51.2, 50.15], [382, -42, -9.4, 4.4, 43.8, 50.9, 49.85], [400, -41.6, -9.3, 4.6, 42.3, 50.65, 49.65], [440, -35.6, -7.8, 5.9, 40.7, 50.05, 49.2], [500, -31.3, -3.9, 11.1, 43.4, 49.1, 48.3], [560, -23.3, 4.5, 19.1, 52.2, 48.3, 47.3], [620, -12.1, 16, 30.6, 64.2, 47.3, 46.65], [680, 1.9, 31.3, 45.8, 79.4, 46.45, 45.7],
    [740, 20.6, 50, 64.7, 100.1, 45.6, 45], [800, 42, 72.7, 87.7, 124, 44.8, 43.95], [860, 68.5, 99.4, 114.6, 151.7, 43.6, 42.95], [920, 96.7, 128.3, 143.3, 180.4, 42.7, 42.1], [1000, 134.6, 166.2, 181.2, 218.3, 41.25, 40.8], [1200, 230, 261.4, 276.4, 313.5, 37.63, 37.1], [1400, 324.7, 356.3, 371.3, 408.4, 33.95, 33.45], [1600, 419.8, 451.3, 466.4, 503, 29.95, 29.5],
    [1800, 515, 546.2, 561.5, 598.3, 25.95, 25.4], [2000, 609.6, 641.1, 656.4, 693.5, 21.65, 21.05], [2200, 705.2, 736.6, 751.4, 788.7, 17.37, 16.83], [2300, 754.4, 786.3, 800.8, 838.4, 15.18, 14.55], [2400, 805.9, 838.2, 852, 890.3, 12.9, 12.4], [2500, 860.2, 892.8, 906.6, 944.9, 10.75, 10.25], [2600, 916.5, 949.3, 962.8, 1002, 8.45, 8.15], [2680, 963, 996, 1009, 1049, 6.7, 6.4]])
edge = PchipInterpolator(EDGE[:, 0], EDGE[:, 1:]); PIERS = (543, 693, 842, 990, 1132, 1271, 1415, 1562, 1706, 1850, 1990, 2111, 2219, 2323, 2425)
side = np.arange(-193, 2681, 10.); rim = np.concatenate([np.column_stack([side, edge(side)[:, 0] - 4]), np.column_stack([side, edge(side)[:, 3] + 4])[::-1]])
def west_of(P, x):
    """The part of a convex polygon (a, b) that lies west of world x metres past the tower's meridian."""
    P = np.asarray(P, float); d = P @ [np.cos(E), -np.sin(E)] - x; o = []
    for p, q, i, j in zip(P, np.roll(P, -1, 0), d, np.roll(d, -1)):
        if i <= 0: o.append(p)
        if (i < 0) != (j < 0): o.append(p + (q - p) * i / (i - j))
    return np.array(o)
@landmark("bay_bridge_east_span", (-19052., -13539 + 3.6556), np.degrees(E), far="hang", region=west_of(rim, cut))
def east(m):
    near = lambda a: min(abs(a - p) for p in PIERS)
    st = np.concatenate([np.arange(-193, 430, 12.), np.arange(431, 2680, 8.)])
    for p, q in zip(st[:-1], st[1:]):
        A, B = edge(p), edge(q); c = (p + q) / 2; steel = c < 431
        for i, j, y, foot in ((0, 1, (A[4] + B[4]) / 2, 0), (2, 3, (A[5] + B[5]) / 2, 6.3)):
            w = A[j] - A[i]; body, road = (WHITE, DECK) if steel else (PALE, (146, 144, 136))
            def strip(u0, u1, y0, y1, col):
                """Between u0 and u1 metres from this deck's north edge."""
                P = west_of([[p, A[i] + u0], [q, B[i] + u0], [q, B[i] + u1], [p, A[i] + u1]], cut)
                if len(P) > 2: m.prism(P, y + y0, y + y1, col)
            deep = min(5.4 if steel else 5.2 + 3.2 * max(1 - near(c) / 45, 0) ** 1.6, max(y - 3.4, 1.5)); W = w - foot; last = 0
            for t0, t1, s in ((.0, .14, .8), (.14, .45, 2.8), (.45, .75, 5.5), (.75, 1., 5.5)) if steel else ((.0, .14, 2.2), (.14, .42, 4.4), (.42, .72, 6.6), (.72, 1., 6.6)):      # the box girder's sides, stepping in
                [strip(*sorted((o(u0), o(u1))), -deep * t1, -deep * v, body) for o in (lambda u: u, lambda u: W - u) for u0, u1, v in ((last, last + .6, t0), (last, s + .6, t1 - .5 / deep))]; last = s
            strip(last, W - last, -deep - .1, -deep + .4, body); strip(0, W, min(A[4 + i // 2], B[4 + i // 2]) - y - .8, 0, road); strip(0, .6, 0, 1., body); strip(W - .6, W, 0, 1., body)
            if foot: strip(W + .7, w, -.5, .2, PATH); strip(w - .5, w, 0, 1.4, body); near(c) < 4 and strip(W - 2, w, -2, -1, body)
    for a0, a1 in ((-193, -171), (-143, -130), (-110, -99), (-80, -69), (-50, -39), (-20, -9), (10.5, 21), (40, 51), (70, 81), (100, 111), (130, 141), (160, 171), (190, 201), (220, 231), (250, 261), (280, 291), (310, 321), (339, 351), (380, 391), (415, 425)):       # beams between the decks
        n, s = edge((a0 + a1) / 2)[4:]; m.box(a0, a1, -10, 5, s - 5.2, s - .3, WHITE)
    o = np.array([.8, -3.])                                                                                                                              # the tower: four legs, tied together
    half = lambda y: 4.35 + (162 - y) * .0205
    for sa in (1, -1):
        for sb in (1, -1):
            leg = lambda h: o + np.array([[1., 1.], [h, 1.], [h, h - 2.4], [h - 2.2, h], [1., h]]) * [sa, sb]; m.prism(leg(half(13)), 13, 162, WHITE, top=leg(half(162)))
    for y in [*range(24, 116, 10), *range(116, 156, 4)]: h = half(y) - 1.6; m.prism(o + np.array([[-h, -.9], [h, -.9], [h, .9], [-h, .9]]), y, y + 1.6, (158, 161, 162)); m.prism(o + np.array([[-.9, -h], [.9, -h], [.9, h], [-.9, h]]), y, y + 1.6, (158, 161, 162))
    m.prism(o + rect(-4.4, 4.4, -2.6, 2.6), 155, 158, (196, 198, 196)); m.line([(.8, 158, -3), (.8, 164, -3)], .5, DARK); ox = np.array([[-18, -9], [-10, -20], [10, -20], [18, -9], [18, 9], [10, 20], [-10, 20], [-18, 9]]); m.prism(o + ox, 0, 3.6, STONE); m.prism(o + rect(-9.4, 9.4, -9.6, 9.6), 3.6, 13.5, WHITE, top=o + rect(-7.2, 7.2, -7.4, 7.4))
    main = lambda t: (np.polyval([-.113, 8.63, -59.13, 157.55], t), np.polyval([-.151, -1.95, 18.4, .57], t)); back = lambda t: (np.polyval([.117, 8.62, 71.58, 156.6], t), np.polyval([.352, -1.43, -23.58, .93], t))     # one cable, looped under the west end: height and distance from the axis
    for f, lo, hi, hang in ((main, .04, 3.34, np.arange(10.7, 300, 10)), (back, -1.9, -.03, np.arange(-169.5, -5, 10))):
        t = np.linspace(lo, hi, 90); y, b = f(t)
        for s, d in ((-1, 4), (1, 5)):
            m.line(np.column_stack([t * 100, y, s * b - 3]), 1., WHITE)
            for a in hang:
                y1, b1 = f(a / 100); y0 = edge(a)[d] + .2
                if y1 > y0 + 2: m.line([(a, y1, s * b1 - 3), (a, y0, s * 34.9 - 3)], .5, (206, 207, 203))
    m.line([(-190, 51, -41), (-192, 50.5, -30), (-192, 50.5, 24), (-190, 51, 35)], 1., WHITE)
    for a, y0, foot in ((-179, 3, 0), (386, 0, 1)):                                                                                                      # the piers at either end of the suspension span
        n, s = edge(a)[4:]
        for b, y in ((-25, n), (19, s)): m.prism(rounded(a - 4, a + 4, b - 4.5, b + 4.5, 1.5), y0, y - 5, PALE)
        if foot: [m.prism([[372, b - 6], [378, b - 12], [394, b - 12], [400, b - 6], [400, b + 6], [394, b + 12], [378, b + 12], [372, b + 6]], 0, 3.8, STONE) for b in (-27.5, 17)]; m.box(380, 392, -17, 7, 0, 3.4, STONE)
        else: m.box(a - 7, a + 7, -37, -14, 2, 19.5, STONE)
    for i, a in enumerate(PIERS):                                                                                                                        # the skyway's piers
        v = (edge(a + 1) - edge(a - 1))[1] / 2; t = np.array([1, v]) / np.hypot(1, v); n = np.array([-t[1], t[0]]); mid = edge(a); z = 1. if a < 1900 else .8
        for k, (b, y) in enumerate((((mid[0] + mid[1]) / 2, mid[4]), ((mid[2] + mid[3] - 6.3) / 2, mid[5]))):
            put = lambda P: np.array([a, b]) + np.outer(P[:, 0], t) + np.outer(P[:, 1], n); o8 = np.array([[-12, -7], [-6.5, -14], [6.5, -14], [12, -7], [12, 7], [6.5, 14], [-6.5, 14], [-12, 7]]) * z
            m.prism(put(o8), 0, 3.3, STONE); m.prism(put(rounded(-3, 3, -4, 4, 1.4)), 3.3, max(y - 7, 4), PALE, top=put(rounded(-3, 3, -5, 5, 1.4)))
    if m.r < 1:
        for a in np.arange(-180, 2630, 50.):                                                                                                             # tall lamps along the inner edges
            v = edge(a); [m.line([(a, v[d], v[j] + s * .8), (a, v[d] + 17, v[j] + s * .8), (a, v[d] + 17.3, v[j] + s * 2.6)], .5, (200, 200, 196)) for j, d, s in ((1, 4, -1), (2, 5, 1))]
    shed = lambda u, y: np.where((((u % 5) < 2) & (y > 3) & (y < 6))[:, None], (90, 98, 104), (206, 202, 192)); M = np.array([[-112.5, -14.5], [-90, -14.5], [-82.5, 26.5], [-105, 31]], float); r0, r1 = M[[0, 1]].mean(0), M[[2, 3]].mean(0)        # the old torpedo depot under the west end
    m.prism(M, 3, 11, shed); m.prism(M, 11, 15.8, (128, 112, 100), top=np.array([r0 - [.6, 0], r0 + [.6, 0], r1 + [.6, 0], r1 - [.6, 0]]))
