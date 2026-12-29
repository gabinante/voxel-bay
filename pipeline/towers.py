"""Plain models of San Francisco's other tall buildings: mapped outline, flat tiers and measured floors in place of ragged lidar columns.

usage: towers.py [X_Z ...]     1024 m blocks by their north-west corner; default: every block with buildings over TALL m that has changed

Outlines are Overture's, tier heights the lidar's. Laser returns bunch up at floor edges and piers, so where they show a
regular spacing it becomes the floors and window bays; few returns mean a glass wall, and their strength sets how light
the wall is. Roofs keep the photo's colours; the hues of walls are invented. What the lidar shows beside a tower but outside
every mapped outline, over 12 m up, is the tower's own ragged edge and goes. Buildings that a few flat tiers do not describe are left to the lidar.
Writes data/grid/landmarks/auto_{x}_{z}.npz, which landmarks.load() returns along with the drawn models.
"""
import hashlib, json, sys, time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
import numpy as np, shapely
from scipy import ndimage as ndi
from geo import *
import landmarks
from landmarks import Model, tame
S, TALL, VERSION = 1024, 30, 2
X0, Z0 = SF["x0"], SF["z0"]
def outlines():
    """Footprints near San Francisco in world metres, with mapped heights and floors."""
    import duckdb
    b = duckdb.sql(f"select num_floors, wkb from '{RAW}/buildings.parquet'").fetchnumpy(); g = shapely.from_wkb(np.array([bytes(w) for w in b["wkb"]], object)); f = np.ma.filled(b["num_floors"].astype(float), np.nan)
    p = shapely.transform(g, lambda c: np.column_stack([(np.radians(c[:, 0]) * 6378137 - CMX) * K, (CMY - np.log(np.tan(np.pi / 4 + np.radians(c[:, 1]) / 2)) * 6378137) * K])); q = shapely.bounds(p); ok = (q[:, 0] > X0 + 8) & (q[:, 1] > Z0 + 8) & (q[:, 2] < X0 + 16376) & (q[:, 3] < Z0 + 16376)
    o = [(max(shapely.get_parts(a), key=lambda s: s.area), n) for a, n in zip(p[ok], f[ok])]; return [(a, n) for a, n in o if a.area > 20 and a.is_valid]
def cells(P, x0, z0, h, w): X, Z = np.meshgrid(np.arange(w) + x0 + .5, np.arange(h) + z0 + .5); return shapely.contains_xy(P, X, Z)
def rings(P):
    """One closed outline (n x 2) with the holes tied in by cuts; holes run the other way round."""
    P = shapely.geometry.polygon.orient(P); c = [np.asarray(P.exterior.coords)[:-1]] + [np.asarray(r.coords)[:-1] for r in P.interiors if shapely.Polygon(r).area > 12]
    return c[0] if len(c) == 1 else np.concatenate([c[0], c[0][:1]] + [np.concatenate([r, r[:1], c[0][:1]]) for r in c[1:]])
def period(v, lo, hi, w=.25):
    """Strongest regular spacing in v: (metres, position of its peaks, strength)."""
    if len(v) < 150 or np.ptp(v) < 3 * lo: return 0., 0., 0.
    e = np.arange(v.min(), v.max() + w, w); c = np.histogram(v, e)[0].astype(float); n = int(12 / w); b = ndi.uniform_filter1d(c, n, mode="reflect"); r = np.clip((c - b) / np.sqrt(b + 1), -6, 6); r -= r.mean(); t = e[:-1] + w / 2; f = np.linspace(1 / hi, 1 / lo, 600); q = len(r) * r.var() + 1e-9
    a = np.exp(-2j * np.pi * np.outer(f, t)) @ r; p = np.abs(a) ** 2 / q; i = (p + .5 * np.abs(np.exp(-4j * np.pi * np.outer(f, t)) @ r) ** 2 / q).argmax(); return 1 / f[i], -np.angle(a[i]) / (2 * np.pi * f[i]), p[i]
def tiers(P, h, q, y0, x0, z0):
    """Flat levels of a building, lowest first: [(top, outline)], and how much of the roof lies within 3 m of them."""
    v = h[q]; left = np.sort(v[v > y0 + 6]); T = []; n = q.sum()
    while len(T) < 7 and len(left) > max(.04 * n, 20):
        i = np.searchsorted(left, left + 3.) - np.arange(len(left)); j = i.argmax()
        if i[j] < max(.025 * n, 14): break
        T.append(float(np.percentile(left[j:j + i[j]], 70))); left = np.concatenate([left[:j], left[j + i[j]:]])
    T = sorted(T); T = [t for k, t in enumerate(T) if k + 1 == len(T) or T[k + 1] - t > 2.2]; o = []; model = np.full(h.shape, y0)
    for k, t in enumerate(T):
        e = ndi.generate_binary_structure(2, 1)
        if k == 0:                              # the lowest roof fills the outline, but for real courtyards
            void = q & ~ndi.binary_closing(np.pad(q & (h > y0 + 6), 6), e, 3)[6:-6, 6:-6]; void = ndi.binary_opening(void, e, 3); m = q & ~void if void.sum() > max(110, .06 * n) else q
        else:
            m = q & (h > (t + max(T[k - 1], t - 6)) / 2); m = ndi.binary_opening(ndi.binary_closing(np.pad(m, 6), e, 3), e, 2)[6:-6, 6:-6] & q; hole, c = ndi.label(~m); size = np.bincount(hole.ravel()); m |= (size < 90)[hole] & (hole > 0) & q
        if m.sum() > .86 * n: o.append((t, P.simplify(.3))); model[q] = t; continue
        lab, c = ndi.label(m)
        for a in range(1, c + 1):
            s = lab == a
            if s.sum() < 40: continue
            from rasterio.features import shapes
            U = max((shapely.geometry.shape(g) for g, _ in shapes(s.astype(np.uint8), mask=s)), key=lambda g: g.area); U = shapely.transform(U, lambda c: c + [x0, z0]).buffer(.7, join_style="mitre").simplify(2.).intersection(P); U = max(shapely.get_parts(U), key=lambda g: g.area, default=None)
            if U is not None and U.geom_type == "Polygon" and U.area > 16: o.append((t, U)); model[cells(U, x0, z0, *h.shape)] = t
    return o, float((np.abs(model - h)[q] < 3).mean())
# hues only; how light they are comes from the returns
STONE = ((1.03, 1., .94), (1.05, 1., .9), (1.04, 1., .95), (1.08, .99, .88), (1.02, 1., .96), (1.14, .97, .86)); GLASS = ((98, 126, 146), (92, 128, 134), (104, 118, 130), (84, 110, 138), (108, 126, 126))
def measure(P, pts, lo, hi):
    """Floors, bays, glassiness and brightness from the returns within 1.6 m of the walls between two heights."""
    c = np.asarray(P.simplify(.5).exterior.coords); W = []
    for a, b in zip(c[:-1], c[1:]):
        L = np.hypot(*(b - a))
        if L < 8: continue
        t = (b - a) / L; d = pts[:, [0, 2]] - a; u = d @ t; k = (u > 1) & (u < L - 1) & (np.abs(d @ [-t[1], t[0]]) < 1.6) & (pts[:, 1] > lo) & (pts[:, 1] < hi); W.append((L, u[k] - L / 2, pts[k, 1], pts[k, 3]))
    if not W or hi - lo < 9: return dict(floor=0, bay=0, dense=0, light=0)
    y = np.concatenate([w[2] for w in W]); f, at, s = period(y, 2.6, 5.2); seen = [(len(w[1]) / (w[0] * (hi - lo)), w) for w in W]; B = [(period(w[1], 1.4, 9.5), w[0]) for d, w in seen if d > .8 and w[0] > 14]; B = [(b[2], b[0]) for b, _ in B if b[2] > 11]
    I = np.concatenate([w[3] for w in W]); return dict(floor=f if s > 9 else 0, at=at, bay=max(B)[1] if B else 0, dense=float(np.average([d for d, _ in seen if d > .15 * max(q for q, _ in seen)] or [0], weights=[w[0] for d, w in seen if d > .15 * max(q for q, _ in seen)] or [1])), light=float(np.median(I)) if len(I) > 60 else 0)
def paint(k, seed, floors, h):
    """A facade f(u, y above the foot) from the measurements."""
    r = np.random.default_rng(seed); glassy = k["dense"] < 1.; f = k["floor"] or (h / floors if floors == floors and 2.7 < h / max(floors, 1) < 4.6 else 3.1 if h < 90 and not glassy else 3.7); lit = np.clip((k["light"] or 20000) / 24000, .55, 1.3)
    g = np.array(GLASS[r.integers(len(GLASS))]) * r.uniform(.85, 1.1); bay = k["bay"]
    if 0 < bay < 2.4: bay *= 2
    if glassy: wall = g * 1.28 + 14; band, pier, bay = .7, .5, bay or (3. if r.random() < .5 else 0)
    else: wall = np.array(STONE[r.integers(len(STONE))]) * (150 + 44 * (lit - .55) / .75); g = g * .8; band = f * r.uniform(.36, .46); bay = bay or r.choice([3., 3.6, 4.2]); pier = bay * r.uniform(.34, .46)
    return np.clip(wall, 0, 235), np.clip(g, 0, 235), f, k.get("at", 0) if k["floor"] else 0, max(band, .7), bay, max(pier, .5)
def model(P, floors, tier, pts, y0, seed, photo, a0, b0):
    """The building's voxels at 1 m and 0.5 m."""
    c = np.round(np.array(P.centroid.coords[0])); top = max(t for t, _ in tier); k = measure(P, pts, y0 + 9, max(tier[0][0], y0 + .6 * (top - y0)) - 2 if tier[0][0] - y0 > 25 else top - 3); wall, glass, f, at, band, bay, pier = paint(k, seed, floors, top - y0); out = []; roof = wall * .55 + 62
    for r in (1., .5):
        m = Model(r, c, 0); b = max(band, r); p = max(pier, r)
        def face(base, end):
            def col(u, y):
                Y = y + base; s = ((Y - at + b / 2) % f < b) | (Y > end - 1.6)
                if bay: s = s | ((u + p / 2) % bay < p)
                low = Y < y0 + 5; s = np.where(low, (u % 6 < 1) | (Y > y0 + 4), s); return np.where(s[:, None], wall, glass).astype(int)
            return col
        done = y0
        for t, U in tier: m.prism(rings(U) - c, y0 if t == tier[0][0] or U.area > .9 * P.area else max(done - 2, y0), t, face(y0 if t == tier[0][0] or U.area > .9 * P.area else max(done - 2, y0), t), roof=roof.astype(int), windows=True); done = max(d for d, _ in tier if d <= t)
        v = tame(m.done()); up = v[:, 6] == 0; i = np.clip(np.floor(v[up][:, 2] * r).astype(int) - b0, 0, photo.shape[0] - 1), np.clip(np.floor(v[up][:, 0] * r).astype(int) - a0, 0, photo.shape[1] - 1); v[up, 3:6] = photo[i]; out.append(v)
    return out, k
def returns(x, z, n):
    """All laser returns of a window: x, y, z, intensity."""
    import fine, laspy
    a, b, c, d = merc_bbox(x, z, n); N, q = fine.nodes(); o = []
    for i in np.flatnonzero((q[:, 0] < c) & (q[:, 2] > a) & (q[:, 1] < d) & (q[:, 3] > b)):
        p = laspy.read(RAW / f"lidar/{N[i]}.laz"); u, v, k = (np.asarray(p.x) - CMX) * K, (CMY - np.asarray(p.y)) * K, np.asarray(p.classification); s = (u > x) & (u < x + n) & (v > z) & (v < z + n) & (k != 7) & (k != 18) & (k != 2); o.append(np.column_stack([u, np.asarray(p.z), v, np.asarray(p.intensity)])[s].astype(np.float32))
    return np.concatenate(o)
def stamp(jobs): return hashlib.sha1(repr((VERSION, [(P.wkt, f, round(y, 1)) for P, f, y in jobs])).encode() + (Path(landmarks.__file__)).read_bytes()).hexdigest()
def made():
    """What the whole set was built from."""
    return hashlib.sha1(repr((VERSION, [(p.name, p.stat().st_mtime_ns) for p in (ROOT / "data/grid/sf.npz", RAW / "buildings.parquet", *sorted(q for q in landmarks.OUT.glob("*.npz") if not q.name.startswith("auto_") and not q.name.endswith(".part.npz")))])).encode() + Path(landmarks.__file__).read_bytes()).hexdigest()
def stale(): return not DONE.exists() or DONE.read_text() != made()
DONE = landmarks.OUT / "auto.txt"
def fresh(key, jobs): p = landmarks.OUT / f"auto_{key[0]}_{key[1]}.npz"; return p.exists() and str(np.load(p)["stamp"]) == stamp(jobs)
def frame(jobs):
    """North-west and south-east corner of a block's towers, with a margin."""
    g = np.array([P.bounds for P, _, _ in jobs]); return *(np.floor(g[:, :2].min(0)).astype(int) - 12), *(np.ceil(g[:, 2:].max(0)).astype(int) + 12)
def block(key, jobs, others, top, ground, rgb, kind):
    t0 = time.time(); x, z = key; p = landmarks.OUT / f"auto_{x}_{z}.npz"; st = stamp(jobs)
    a, b, c, d = frame(jobs); h = ndi.median_filter(top / 10., 3); gr = ground / 10.
    pts = returns(a, b, max(c - a, d - b)); pts = pts[np.argsort(pts[:, 0])]; own = np.zeros(h.shape, bool); V, W, log, skip = [], [], [], 0
    for P, floors, _ in sorted(jobs, key=lambda j: -j[0].area):
        u0, w0, u1, w1 = (int(v) for v in (*np.floor(P.bounds[:2]), *np.ceil(P.bounds[2:]))); s = slice(w0 - b - 1, w1 - b + 1), slice(u0 - a - 1, u1 - a + 1); q = cells(P, u0 - 1, w0 - 1, *h[s].shape)
        if own[s][q].mean() > .3: continue
        y0 = float(np.percentile(gr[s][q], 5)); T, fit = tiers(P, h[s], q, y0, u0 - 1, w0 - 1)
        if not T or fit < .6 or max(t for t, _ in T) - y0 < 18: skip += 1; continue
        i, j = np.searchsorted(pts[:, 0], [u0 - 2, u1 + 2]); e = pts[i:j]; e = e[(e[:, 2] > w0 - 2) & (e[:, 2] < w1 + 2)]; (v1, v5), k = model(P, floors, T, e, y0, int(abs(P.centroid.x) * 7 + abs(P.centroid.y) * 13), rgb, a, b); V.append(v1); W.append(v5); own[s] |= q; own[v1[:, 2] - b, v1[:, 0] - a] = True; log.append((*np.round(P.centroid.coords[0], 1), round(max(t for t, _ in T) - y0, 1), len(T), round(fit, 2), round(k["floor"], 2), round(k["bay"], 2), round(k["dense"], 2), round(k["light"])))
    near = own.copy()
    for m in landmarks.load(False):
        i, j = landmarks.window(near, m, a, b)
        if i[0].start < i[0].stop and i[1].start < i[1].stop: near[i] |= m["own"][j]
    near = ndi.binary_dilation(near, iterations=9) & ~near; mapped = np.zeros(h.shape, bool)
    for P in others:
        u0, w0, u1, w1 = (int(v) for v in (*np.floor(P.bounds[:2]), *np.ceil(P.bounds[2:]))); s = slice(max(w0 - b, 0), max(w1 - b, 0)), slice(max(u0 - a, 0), max(u1 - a, 0)); mapped[s] |= cells(P, a + s[1].start, b + s[0].start, *mapped[s].shape)
    stray = near & ~mapped & (h - gr > 12) & (kind != 3); own |= stray
    if not V: V = W = [np.zeros((0, 7), np.int32)]
    t = p.with_name(p.stem + ".part.npz"); np.savez_compressed(t, v1=np.concatenate(V), v5=np.concatenate(W), own=own, corner=[a, b], region=np.zeros((0, 2)), far="solid", clear=3., stamp=st, log=json.dumps(log)); landmarks.same(p, t)
    return f"{x}_{z}: {len(log)} buildings, {int(stray.sum())} m2 of ragged edges cleared, {skip} left to the lidar, {sum(map(len, V))} voxels at 1 m, {sum(map(len, W))} at 0.5 m, {time.time() - t0:.0f}s"
def jobs():
    """{block: [(outline, floors, height)]}: the buildings over TALL m that nobody has drawn."""
    own = np.zeros(TOP.shape, bool); o = {}
    for m in landmarks.load(False): r, s = landmarks.window(own, m, X0, Z0); own[r] |= m["own"][s]
    global TREE; F = outlines(); TREE = [P for P, _ in F]
    for P, f in F:
        if not 150 < P.area < 30000: continue
        a, b, c, d = (int(v) for v in P.bounds); s = slice(b - Z0, d - Z0 + 1), slice(a - X0, c - X0 + 1); q = cells(P, a, b, *TOP[s].shape); t = ((TOP[s].astype(int) - GROUND[s])[q]) / 10
        if q.sum() < 100 or np.percentile(t, 75) < TALL or own[s][q].mean() > .15: continue
        o.setdefault((a // S * S, b // S * S), []).append((P, f, float(np.percentile(t, 75))))
    return o
def beside(jobs):
    """Every mapped outline around a block's towers."""
    global INDEX
    if INDEX is None: INDEX = shapely.STRtree(TREE)
    b = np.array([P.bounds for P, _, _ in jobs]); return [TREE[i] for i in INDEX.query(shapely.box(*(b[:, :2].min(0) - 10), *(b[:, 2:].max(0) + 10)))]
INDEX = None
def grid():
    global TOP, GROUND, RGB, KIND
    d = np.load(ROOT / "data/grid/sf.npz"); TOP, GROUND, RGB, KIND = d["top"], d["ground"], d["rgb"], d["kind"]
if __name__ == "__main__":
    T0 = time.time(); grid(); J = jobs(); only = {tuple(map(int, a.split("_"))) for a in sys.argv[1:]}; print(sum(map(len, J.values())), "buildings in", len(J), "blocks", flush=True)
    if not only:
        for p in landmarks.OUT.glob("auto_*_*.npz"):
            if not p.name.endswith(".part.npz") and tuple(map(int, p.stem.split("_")[1:])) not in J: p.unlink()
    todo = [(k, v) for k, v in sorted(J.items()) if (k in only if only else not fresh(k, v))]
    with ProcessPoolExecutor(3) as ex:
        W = []
        for k, v in todo:
            a, b, c, d = frame(v); w = slice(max(b, Z0) - Z0, d - Z0), slice(max(a, X0) - X0, c - X0); g = [np.ascontiguousarray(q[w]) for q in (TOP, GROUND, RGB, KIND)]; W.append(ex.submit(block, k, v, beside(v), *g))
        print(f"{len(todo)} blocks to do, {time.time() - T0:.0f}s", flush=True)
        for w in as_completed(W): print(w.result(), flush=True)
    if not only: DONE.write_text(made())
