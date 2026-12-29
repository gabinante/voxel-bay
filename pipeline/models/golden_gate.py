"""The Golden Gate Bridge. a runs along the deck from the south tower to the north, b across it to the east.
Cable, deck and hanger positions are fits to the lidar, within 0.1 to 0.2 m of its returns."""
import numpy as np
from geo import SF
from landmarks import circle, landmark, rect
S, N, H = -10.5, 1274.4, 13.7                                                  # towers, and half the distance between the cables
ORANGE, DEEP, ROAD, WALK, STONE = (178, 76, 52), (160, 66, 46), (88, 90, 94), (140, 136, 130), (172, 166, 154)
main = np.poly1d([1.4934e-11, -3.83991e-8, 3.7782283e-4, -.44631328, 224.595]); south = np.poly1d([3.490297e-4, .59143273, 235.43564]); north = np.poly1d([3.478425e-4, -1.4704197, 1538.7469])
deck = lambda a: np.polyval([-.470969, 2.873367, -3.930131, -.625181, -12.862313, 19.501642, 75.029948], np.asarray(a) / 1000)
A0, A1 = -474., 1730.
AXIS = np.degrees(np.arctan2(1693.4849 - 2974.4384, 3090.1095 - 3218.5743)) + np.degrees(np.arctan(7.93528e-3)); u = np.array([3090.1095 - 3218.5743, 1693.4849 - 2974.4384]); u /= np.hypot(*u)
AT = (3218.5743 + SF["x0"] + u[1] * 9.5822, 2974.4384 + SF["z0"] - u[0] * 9.5822)
@landmark("golden_gate_bridge", AT, AXIS, far="hang", region=np.array([[A0, -27], [-60, -27], [-60, -50], [40, -50], [40, -24], [1230, -24], [1230, -50], [1300, -50], [1300, -24], [A1, -24], [A1, 24], [1300, 24], [1300, 50], [1230, 50], [1230, 24], [40, 24], [40, 50], [-60, 50], [-60, 27], [A0, 27]], float))
def golden_gate(m):
    def ribbon(b0, b1, lo, hi, c, a0=A0, a1=A1, step=4.):
        """A strip that follows the deck: lo and hi are metres from the road surface."""
        x = np.arange(a0, a1 + .1, step)
        for p, q in zip(x[:-1], x[1:]): y = float(deck((p + q) / 2)); m.box(p, q, b0, b1, y + lo, y + hi, c)
    ribbon(-15, 15, -1, 0, ROAD); [ribbon(b * 9.6, b * 14.9, -1, .4, WALK) if b > 0 else ribbon(-14.9, -9.6, -1, .4, WALK) for b in (1, -1)]
    x = np.arange(A0, A1, 7.62); y = deck(x); z = np.zeros(len(x))
    for b in (-H, H):
        rail = 15.1 * np.sign(b); m.line(np.column_stack([x, y + 1.3, z + rail]), .5, ORANGE); m.line(np.column_stack([x, y + .5, z + rail]), .5, ORANGE)
        m.line(np.column_stack([x, y - 1.2, z + b]), 1., ORANGE); m.line(np.column_stack([x, y - 8.6, z + b]), 1., ORANGE)              # the truss: chords, posts and diagonals
        for i in range(len(x) - 1):
            m.line([(x[i], y[i] - 1.2, b), (x[i], y[i] - 8.6, b)], .5, ORANGE); s, e = (-1.2, -8.6) if i % 2 else (-8.6, -1.2); m.line([(x[i], y[i] + s, b), (x[i + 1], y[i + 1] + e, b)], .5, ORANGE)
        for f, a in ((main, np.linspace(S, N, 330)), (south, np.arange(S, -352, -4.)), (north, np.arange(N, 1618, 4.))): m.line(np.column_stack([a, np.maximum(f(a) - .4, deck(a) - 1), np.full(len(a), b)]), 1., ORANGE)
        for f, a in ((main, np.linspace(6., 1257.9, 83)), (south, np.arange(-27.1, -345, -15.24)), (north, np.arange(1290.8, 1610, 15.24))):
            for q in a:
                if f(q) > deck(q) + 1: m.line([(q, f(q), b), (q, float(deck(q)), b)], .5, DEEP)
        if m.r < 1:
            for q in np.arange(A0 + 20, A1, 45.7): m.line([(q, float(deck(q)), .74 * b), (q, float(deck(q)) + 8, .74 * b), (q, float(deck(q)) + 8.4, .6 * b)], .5, DEEP)     # lamps
    for i in range(0, len(x)): m.line([(x[i], y[i] - 1.6, -H), (x[i], y[i] - 1.6, H)], .5, DEEP); m.line([(x[i], y[i] - 8.6, -H), (x[i], y[i] - 8.6, H)], .5, DEEP)
    for i in range(0, len(x) - 2, 2): m.line([(x[i], y[i] - 8.6, -H), (x[i + 2], y[i + 2] - 8.6, H)], .5, DEEP); m.line([(x[i], y[i] - 8.6, H), (x[i + 2], y[i + 2] - 8.6, -H)], .5, DEEP)
    for c in (S, N):
        m.box(c - 10.3, c + 10.3, -20.8, 20.8, 0, 13.4, STONE)
        for b in (-H, H):
            m.prism(rect(c - 9.3, c + 9.3, b - 5.2, b + 5.2), 13.4, 21.5, ORANGE)
            for y0, y1, da, db in ((21.5, 121.5, 7.4, 4.3), (121.5, 162, 6.6, 4.1), (162, 194, 5.4, 3.1), (194, 226, 4., 2.4)):        # each storey steps in, and has a fluted face
                m.box(c - da, c + da, b - db, b + db, y0, y1, ORANGE); m.box(c - da - .6, c + da + .6, b - db * .55, b + db * .55, y0, y1 - 3, ORANGE)
            m.box(c - 5, c + 5, b - 2.8, b + 2.8, 226, 229.5, DEEP); m.line([(c, 229, b), (c, 232, b)], .6, DEEP)
        for y0, y1, da, inner in ((108.5, 123.5, 4.2, 9.4), (145.5, 163.5, 3.8, 9.6), (180, 195, 3.4, 10.6), (212, 225, 3., 11.3)):
            m.box(c - da, c + da, -inner, inner, y0, y1, ORANGE)
            for q in range(1, 6): [m.box(c - da, c + da, *sorted((s * (inner - 3.5 * (1 - q / 6) ** 2), s * inner)), y0 - 7 + q, y0 - 6 + q, ORANGE) for s in (1, -1)]      # rounded corners under each strut
            if m.r < 1: [m.box(c + s * da - .3, c + s * da + .3, b, b + .5, y0 + 2, y1 - 2, DEEP) for s in (1, -1) for b in np.arange(-inner + 1, inner - 1, 1.5)]            # its vertical ribs
        for lo, hi in ((21.5, 43), (43, 65)): [m.line([(c + e, lo, -9.6), (c + e, hi, 9.6)], 1.8, ORANGE) or m.line([(c + e, lo, 9.6), (c + e, hi, -9.6)], 1.8, ORANGE) for e in (-4.5, 4.5)]; m.box(c - 5.5, c + 5.5, -9.6, 9.6, hi - 1.5, hi + 1.5, ORANGE)
    ring = lambda r0, r1: np.column_stack([S + .3 + r0 * np.sign(np.cos(t := np.linspace(0, 2 * np.pi, 72, endpoint=False))) * abs(np.cos(t)) ** .8, r1 * np.sign(np.sin(t)) * abs(np.sin(t)) ** .8])
    before, m.parts = m.parts, []; m.prism(ring(23.7, 44.6), 0, 5.2, STONE); m.prism(ring(19.7, 40.6), 0, 6, 0, cut=True); m.parts = m.parts + before          # the south tower's fender, open to the sea inside
    for c, da, b0, b1, y0 in ((-358.5, 6.5, 12.9, 17.4, 0), (-467.5, 6.5, 12.9, 17.4, 4), (1617, 6, 12.9, 17., 6), (1723.5, 6.5, 15.2, 20., 8)):
        y = float(deck(c)); [m.box(c - da, c + da, *sorted((s * b0, s * b1)), y0, y + 9, STONE) for s in (1, -1)]; m.box(c - da + 1.5, c + da - 1.5, -b0, b0, y - 14, y - 9, STONE)
    q = np.linspace(-463, -366, 25); lo, hi = 41.5 - .0106 * (q + 414.5) ** 2, 49.3 - .0109 * (q + 414.5) ** 2                                     # the arch over Fort Point
    for b in (-12.8, 12.8):
        m.line(np.column_stack([q, lo, q * 0 + b]), 1., ORANGE); m.line(np.column_stack([q, hi, q * 0 + b]), 1., ORANGE)
        for i in range(len(q)):
            m.line([(q[i], lo[i], b), (q[i], hi[i], b)], .5, ORANGE)
            if i < len(q) - 1: m.line([(q[i], (lo, hi)[i % 2][i], b), (q[i + 1], (hi, lo)[i % 2][i + 1], b)], .5, ORANGE)
            if i % 2 == 0: m.line([(q[i], hi[i], b), (q[i], float(deck(q[i])) - 8.6, b)], .7, ORANGE)
    for i in range(0, len(q), 2): m.line([(q[i], hi[i], -12.8), (q[i], hi[i], 12.8)], .5, DEEP)
