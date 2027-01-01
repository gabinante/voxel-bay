"""Clean models of landmarks, in place of what the lidar makes of them.

usage: landmarks.py [build] [names]     voxelise the models that changed (all, or the named ones)
       landmarks.py check NAME [out]    score a model against the raw lidar and draw both side by side
       landmarks.py list

Models live in models/*.py as functions marked @landmark. Each draws into a Model in its own frame: a and b in metres on
the ground (a points `turn` degrees clockwise from east, b a quarter turn further), y in metres above the sea (NAVD88).
data/grid/landmarks/{name}.npz keeps the voxels at 1 m and 0.5 m; tiles.py and fine.py put them into the map. Models outside
San Francisco go to data/grid/towers instead, and roads.py puts those into their super-blocks.
Nothing is copied from anyone's 3D model: shapes are fitted to USGS lidar, colours chosen by eye.
"""
import functools, hashlib, importlib, json, sys, time
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
from geo import *
OUT = DATA / "grid/landmarks"; REG = DATA / "grid/towers"; HERE = Path(__file__).parent; ALL = {}; BAD = []
def world(lat, lon): return (math.radians(lon) * 6378137 - CMX) * K, (CMY - math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * 6378137) * K
def landmark(name, at, turn=0., far="solid", clear=2., region=None):
    """at: (lat, lon) or world (x, z) of the frame's origin. far: "solid" keeps the lidar's columns in the zoomed-out views,
    "hang" draws the model there too (bridges, lattice towers). clear: metres around the model where the lidar's version is
    taken away. region: polygon (a, b) to clear instead, for things with air under them; hanging voxels go from all of it."""
    def f(fn): ALL[name] = dict(fn=fn, at=world(*at) if abs(at[0]) < 90 and abs(at[1]) < 181 and (at[1] < -100 or REGION != "bay") else at, turn=turn, far=far, clear=clear, region=region, file=Path(fn.__code__.co_filename)); return fn
    return f
def circle(r, n=48, a=0., b=0., rb=None): t = np.arange(n) * 2 * np.pi / n; return np.column_stack([a + r * np.cos(t), b + (rb or r) * np.sin(t)])
def rect(a0, a1, b0, b1): return np.array([[a0, b0], [a1, b0], [a1, b1], [a0, b1]], float)
def rounded(a0, a1, b0, b1, r, n=6):
    q = np.linspace(0, np.pi / 2, n + 1); return np.concatenate([np.column_stack([ca + r * np.cos(q + k * np.pi / 2), cb + r * np.sin(q + k * np.pi / 2)]) for k, (ca, cb) in enumerate(((a1 - r, b1 - r), (a0 + r, b1 - r), (a0 + r, b0 + r), (a1 - r, b0 + r)))])
def facade(wall, glass, floor=4., band=1.2, bay=0., pier=.6, base=0.):
    """Colours of a wall by distance along it (u, from the middle of sides over 4 m long) and height above its foot (y): a band of wall colour at each floor and, with bay, a pier every bay metres."""
    w, g = np.array(wall), np.array(glass)
    def f(u, y):
        s = (y - base) % floor < band
        if bay: s = s | (u % bay < pier)
        return np.where(s[:, None], w, g)
    return f
def inside(P, q):
    """Even-odd test of points q against polygon P."""
    o = np.zeros(len(q), bool); A, B = P, np.roll(P, -1, 0)
    for (x0, y0), (x1, y1) in zip(A, B):
        if y0 != y1: o ^= ((y0 > q[:, 1]) != (y1 > q[:, 1])) & (q[:, 0] < (x1 - x0) * (q[:, 1] - y0) / (y1 - y0) + x0)
    return o
class Model:
    def __init__(self, r, at, turn): self.r, self.o = r, np.array(at, float); t = math.radians(turn); self.u, self.n = np.array([math.cos(t), math.sin(t)]), np.array([-math.sin(t), math.cos(t)]); self.parts = []
    def out(self, q): return self.o + np.outer(q[:, 0], self.u) + np.outer(q[:, 1], self.n)
    def put(self, c, rgb, way=0): self.parts.append(np.column_stack([c, np.broadcast_to(rgb, (len(c), 3)), np.broadcast_to(way, len(c))]).astype(np.int32)) if len(c) else None
    def prism(self, P, y0, y1, colour, top=None, roof=None, windows=False, hollow=False, cut=False):
        """A footprint P (n x 2) from y0 to y1, narrowing or widening to `top` (same number of corners) if given. colour: rgb or f(u, y).
        hollow: walls only, with neither roof nor floor. cut: take this volume out of everything drawn so far."""
        P = np.asarray(P, float); Q = P if top is None else np.asarray(top, float); r = self.r; k0, k1 = round(y0 / r), max(round(y1 / r), round(y0 / r) + 1); same = top is None
        w = self.out(np.concatenate([P, Q])); lo, hi = np.floor(w.min(0) / r).astype(int) - 1, np.ceil(w.max(0) / r).astype(int) + 1; X, Z = np.meshgrid(np.arange(lo[0], hi[0] + 1), np.arange(lo[1], hi[1] + 1)); sh = X.shape
        d = (np.column_stack([X.ravel(), Z.ravel()]) + .5) * r - self.o; q = np.column_stack([d @ self.u, d @ self.n]); rows = []; masks = {}
        def layer(k):
            j = 0 if same else k
            if j not in masks: f = 0 if same else min(max(((k + .5) * r - y0) / (y1 - y0), 0), 1); V = P + (Q - P) * f; masks[j] = (inside(V, q).reshape(sh), V)
            return masks[j]
        edge = {}
        for k in range(k0, k1):
            m, V = layer(k)
            if cut: i = np.flatnonzero(m); rows.append(np.column_stack([X.ravel()[i], np.full(len(i), k), Z.ravel()[i]])); continue
            side = m & ~ndi.binary_erosion(m); ends = np.zeros(sh, bool)
            if not hollow: ends = m if same and k in (k0, k1 - 1) else m & ~(layer(max(k - 1, k0))[0] & layer(min(k + 1, k1 - 1))[0]) if not same else ends
            if not hollow and not same and k in (k0, k1 - 1): ends = m
            i = np.flatnonzero(side | ends)
            if not len(i): continue
            if not same or k == k0 or len(edge.get("i", ())) != len(i) or not np.array_equal(edge["i"], i):
                A, E = V, np.roll(V, -1, 0) - V; L = np.maximum(np.hypot(*E.T), 1e-6); g = q[i][:, None] - A; t = np.clip((g * E).sum(2) / L ** 2, 0, 1); dist = np.hypot(*np.moveaxis(g - t[..., None] * E, 2, 0)); e = np.where(L > .05, dist, 1e9).argmin(1)
                u = np.where(L > 4, -L / 2, np.cumsum(L) - L)[e] + t[np.arange(len(i)), e] * L[e]; area = np.sum(V[:, 0] * np.roll(V[:, 1], -1) - np.roll(V[:, 0], -1) * V[:, 1]); nn = np.column_stack([E[e, 1], -E[e, 0]]) * np.sign(area)
                w = nn[:, :1] * self.u + nn[:, 1:] * self.n; way = 1 + np.round(np.arctan2(w[:, 1], w[:, 0]) / (np.pi / 24)).astype(int) % 48; edge = dict(i=i, u=u, way=way, s=side.ravel()[i])
            c = colour(edge["u"], np.full(len(i), (k + .5) * r - y0)) if callable(colour) else np.broadcast_to(colour, (len(i), 3))
            if roof is not None: c = np.where((ends.ravel()[i] & ~(edge["s"] & (k < k1 - 1)))[:, None], roof, c)
            rows.append(np.column_stack([X.ravel()[i], np.full(len(i), k), Z.ravel()[i], c, np.where(edge["s"], edge["way"] + (64 if windows else 0), 0)]))
        if not rows: return
        a = np.concatenate(rows).astype(np.int32)
        if cut:
            key = lambda v: (v[:, 0].astype(np.int64) + 2 ** 20 << 42) + (v[:, 2].astype(np.int64) + 2 ** 20 << 20) + v[:, 1] + 1000; gone = np.unique(key(a)); self.parts = [p[~np.isin(key(p), gone)] for p in self.parts]
        else: self.parts.append(a)
    def box(self, a0, a1, b0, b1, y0, y1, colour, **k): self.prism(rect(a0, a1, b0, b1), y0, y1, colour, **k)
    def line(self, p, d, colour, tall=None):
        """A rod of width d (at least one voxel) through the points p (a, y, b). tall: its height where that differs."""
        p = np.asarray(p, float); r = self.r; s = []
        for a, b in zip(p[:-1], p[1:]): m = max(int(np.linalg.norm(b - a) / r * 3), 1); s.append(a + (b - a) * np.linspace(0, 1, m + 1)[:, None])
        s = np.concatenate(s); w = self.out(s[:, [0, 2]]); c = np.column_stack([w[:, 0], s[:, 1], w[:, 1]]); v = np.unique(np.round(c / r * 4), axis=0) * r / 4
        def spread(t): n = max(int(round(t / r)), 1); return (np.arange(n) - (n - 1) / 2) * r
        h, e = spread(tall or d), spread(d); g = np.array([(x, y, z) for x in e for y in h for z in e if d < 3 * r or math.hypot(x, z) <= d / 2 + r * .3]); self.put(np.unique(np.floor((v[:, None] + g) / r).reshape(-1, 3), axis=0), colour)
    def done(self, trim=True):
        """Voxels (x, y, z, r, g, b, way): what was drawn last wins, and what nobody can see is left out."""
        a = np.concatenate(self.parts)[::-1]; a = a[a[:, 1] >= 0]; o = a[:, :3].min(0) - 1; s = a[:, :3].max(0) - o + 2; key = ((a[:, 0] - o[0]).astype(np.int64) * s[2] + a[:, 2] - o[2]) * s[1] + a[:, 1] - o[1]; k, i = np.unique(key, return_index=True); hid = np.ones(len(k), bool)
        for d in (1, -1, s[1], -s[1], s[1] * s[2], -s[1] * s[2]): j = np.minimum(np.searchsorted(k, k + d), len(k) - 1); hid &= k[j] == k + d
        a = a[i[~hid]]
        if trim and np.prod(s.astype(np.int64)) < 4e8:          # floors between storeys, walls inside walls: whatever no air from outside reaches (long bridges have none, and too big a box)
            q = a[:, :3] - o; full = np.zeros(s, bool); full[tuple(q.T)] = True; air = ~full; air[:, 0] = False; n = ndi.label(air)[0]; a = a[ndi.binary_dilation(n == n[0, -1, 0])[tuple(q.T)]]
        return a
def home(d):
    """The folder a model belongs in: San Francisco's, or everyone else's."""
    x, z = d["at"]; return OUT if 0 <= x - SF["x0"] < SF["size"] and 0 <= z - SF["z0"] < SF["size"] else REG
def models():
    if not ALL:
        sub = "" if REGION == "bay" else REGION.replace("-", "_")                          # the Bay's are in models/, another region's in models/<region>/
        for p in sorted((HERE / "models" / sub).glob("*.py")):
            try: importlib.import_module(".".join(filter(None, ("models", sub, p.stem))))
            except Exception as e: BAD.append(p.stem); print(f"models/{p.stem}.py left out: {e!r}", file=sys.stderr)
    return ALL
def stamp(d): return hashlib.sha1(Path(__file__).read_bytes() + d["file"].read_bytes()).hexdigest()
def draw(name, r): d = models()[name]; m = Model(r, d["at"], d["turn"]); d["fn"](m); return m
def tame(v):
    """The renderer livens up the dull colours of aerial photos (world.ts: 1.45 times, then a film curve); take that out of ours beforehand."""
    c = v[:, 3:6].astype(np.float32); l = c @ np.array([.3, .6, .1], np.float32); v[:, 3:6] = np.clip(np.round(l[:, None] + (c - l[:, None]) / 2.3), 0, 255); return v
def build(names=()):
    OUT.mkdir(parents=True, exist_ok=True); REG.mkdir(parents=True, exist_ok=True); L = models()
    for p in [*OUT.glob("*.npz"), *REG.glob("*.npz")]:
        if (p.stem not in L or home(L[p.stem]) != p.parent) and not BAD and not p.name.endswith(".part.npz") and not p.stem.startswith("auto_"): p.unlink()     # a model that is no more
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(4) as ex:
        for r in ex.map(make, names or L, [bool(names)] * len(names or L)):
            if r: print(r, flush=True)
def same(p, t):
    """Put file t in place of p. If the voxels are the same it keeps its time, so nothing built from it is redone."""
    import os
    if p.exists():
        a, b = np.load(p), np.load(t)
        if all(k in a.files and np.array_equal(a[k], b[k]) for k in b.files if k not in ("stamp", "log")): q = p.stat(); os.utime(t, ns=(q.st_atime_ns, q.st_mtime_ns))
    t.rename(p)
def make(name, force):
    L = models(); p = home(L[name]) / f"{name}.npz"; st = stamp(L[name])
    if not force and p.exists() and str(np.load(p)["stamp"]) == st: return
    t0 = time.time(); m = draw(name, 1.); v1 = tame(m.done()); v5 = tame(draw(name, .5).done()); reg = L[name]["region"]; reg = np.zeros((0, 2)) if reg is None else m.out(np.asarray(reg, float))
    t = p.with_name(name + ".part.npz"); np.savez_compressed(t, v1=v1, v5=v5, region=reg, far=L[name]["far"], clear=L[name]["clear"], stamp=st); same(p, t); return f"{name}: {len(v1)} voxels at 1 m, {len(v5)} at 0.5 m, {time.time() - t0:.1f}s"
def around(key, S=4096):
    """Files of the models outside San Francisco that may reach into a super-block."""
    o = []
    for p in sorted(REG.glob("*.npz")):
        if p.name.endswith(".part.npz"): continue
        if p.stem.startswith("auto_"): x, z = map(int, p.stem.split("_")[1:]); x, z, w = x - 150, z - 150, 1324
        else: x, z = home_at(p); x, z, w = x - 700, z - 700, 1400
        if x < key[0] + S + 40 and x + w > key[0] - 40 and z < key[1] + S + 40 and z + w > key[1] - 40: o.append(p)
    return o
def home_at(p): return models()[p.stem]["at"]
def load(auto=True, files=None):
    """Every built model, with its plan as a mask: [dict(v1, v5, far, x, z (north-west corner), own (under the model or in its region), ring)]."""
    o = []
    for p in sorted(OUT.glob("*.npz")) if files is None else files:
        if p.name.endswith(".part.npz") or (p.stem.startswith("auto_") and not auto): continue
        d = dict(np.load(p)); v = d["v1"]
        if "own" in d:                         # a block of towers.py brings its plan along
            c = int(d["clear"]); own = np.pad(d["own"], c + 1); o.append(dict(name=p.stem, v1=v, v5=d["v5"], far=str(d["far"]), x=int(d["corner"][0]) - c - 1, z=int(d["corner"][1]) - c - 1, own=own, ring=ndi.binary_dilation(own, iterations=c) & ~own, region=d["region"], cranes=d.get("cranes"))); continue
        c = int(math.ceil(float(d["clear"]))); w = [v[:, [0, 2]]] + ([np.floor(d["region"]).astype(int)] if len(d["region"]) else []); lo = np.min([a.min(0) for a in w], 0) - c - 1; hi = np.max([a.max(0) for a in w], 0) + c + 2; own = np.zeros(hi[::-1] - lo[::-1], bool); own[v[:, 2] - lo[1], v[:, 0] - lo[0]] = True
        if len(d["region"]): Z, X = np.mgrid[:own.shape[0], :own.shape[1]]; own = inside(d["region"], np.column_stack([X.ravel() + lo[0] + .5, Z.ravel() + lo[1] + .5])).reshape(own.shape); ring = np.zeros_like(own)
        else: own = ndi.binary_fill_holes(own); ring = ndi.binary_dilation(own, iterations=c) & ~own if c else np.zeros_like(own)
        o.append(dict(name=p.stem, v1=v, v5=d["v5"], far=str(d["far"]), x=int(lo[0]), z=int(lo[1]), own=own, ring=ring, region=d["region"]))
    return o
def window(a, m, x0, z0):
    """Slices of a mask of m and of a grid whose corner is x0, z0 where they overlap; empty ones where they do not."""
    h, w = m["own"].shape; u, v = m["x"] - x0, m["z"] - z0; j, i = max(v, 0), max(u, 0); r = slice(j, max(j, min(v + h, a.shape[0]))), slice(i, max(i, min(u + w, a.shape[1]))); return r, (slice(r[0].start - v, r[0].stop - v), slice(r[1].start - u, r[1].stop - u))
PAINT, ROCK = (168, 88, 66), (112, 104, 92)
def place(g, ground, fl, x0, z0, models=None):
    """Take the lidar's landmarks out of 1 m grids: (grids, floating voxels, model voxels that hang at every level, model voxels for the near levels only, cells that changed).
    Columns under a model drop to the ground, and a rim around it to whatever stands next to it."""
    g = {k: v.copy() for k, v in g.items()}; fl = np.column_stack([fl, np.zeros((len(fl), 7 - fl.shape[1]), np.int32)]) if fl.shape[1] < 7 else fl; hang, near = [np.zeros((0, 7), np.int32)], [np.zeros((0, 7), np.int32)]; hit = np.zeros(ground.shape, bool); gone = hit.copy()
    # voxelize.py painted what stood near the Golden Gate Bridge orange. The bridge has its own model now, so what is left is shore
    dye = (g["rgb"] == PAINT).all(-1) if models is None else hit.copy(); hit |= dye; f = (fl[:, 3:6] == PAINT).all(1) & (models is None); fl = fl.copy(); fl[f, 3:6] = ROCK
    if dye.any(): z, x = np.nonzero(dye); r = slice(max(z.min() - 40, 0), z.max() + 40), slice(max(x.min() - 40, 0), x.max() + 40); i = ndi.distance_transform_edt(dye[r], return_distances=False, return_indices=True); g["rgb"][r] = g["rgb"][r][i[0], i[1]]
    for m in load() if models is None else models:
        r, s = window(ground, m, x0, z0); own, ring = m["own"][s], m["ring"][s]
        if r[0].start >= r[0].stop or r[1].start >= r[1].stop: continue
        t, k, e, c = g["top"][r], g["kind"][r], ground[r], g["rgb"][r]; wet = (k == 1) | (k == 5); both = own | ring; dry = own & ~wet; t[dry] = e[dry]; k[dry] = 0
        if m.get("cranes") is not None and len(m["cranes"]):
            j, i, y = (m["cranes"] - [z0, x0, 0]).T; q = (j >= 0) & (i >= 0) & (j < ground.shape[0]) & (i < ground.shape[1]); j, i, y = j[q], i[q], y[q]; g["top"][j, i] = np.maximum(y, ground[j, i]); g["kind"][j, i] = np.where(y - ground[j, i] > 20, 2, 0)
        hit[r] |= both if m["far"] == "hang" else False
        if ring.any() and (~both).any(): i = ndi.distance_transform_edt(both, return_distances=False, return_indices=True); q = ring & ~wet & (t > t[i[0], i[1]] + 10); a, b = i[0][q], i[1][q]; t[q] = np.maximum(t[a, b], e[q]); k[q] = np.where(np.isin(k[a, b], (1, 5)), 0, k[a, b]); c[q] = c[a, b]
        gone[r] |= both
        if m["far"] == "hang":                  # over water nothing else floats, so what does beside a bridge is its own ragged scan
            q = dict(own=ndi.binary_dilation(np.pad(m["own"], 15), iterations=15), x=m["x"] - 15, z=m["z"] - 15); r, s = window(ground, q, x0, z0); w = q["own"][s] & (g["kind"][r] == 1); gone[r] |= w; hit[r] |= w
        w = m["v1"] - np.array([x0, 0, z0, 0, 0, 0, 0]); w = w[(w[:, 0] >= 0) & (w[:, 2] >= 0) & (w[:, 0] < ground.shape[1]) & (w[:, 2] < ground.shape[0])]; (hang if m["far"] == "hang" else near).append(w)
    fl = fl[~gone[fl[:, 2], fl[:, 0]]]
    return g, fl, np.concatenate(hang), np.concatenate(near), hit
def solid(far, near, models, x0, z0):
    """Zoomed-out grids (top, kind, rgb) with the near-only models as solid blocks in the average colour of their walls."""
    top, kind, rgb = (a.copy() for a in far); tall = np.full(top.shape, -1, np.int32); np.maximum.at(tall, (near[:, 2], near[:, 0]), near[:, 1] + 1)
    for m in models:
        if m["far"] != "solid" or not len(m["v1"]): continue
        r, q = window(top, m, x0, z0)
        if r[0].start >= r[0].stop or r[1].start >= r[1].stop: continue
        a = (tall[r] > 0) & m["own"][q]; top[r][a] = tall[r][a] * 10; kind[r][a] = 2; rgb[r][a] = np.median(m["v1"][:, 3:6], 0)
    return top, kind, rgb
# --- checking a model against the lidar ------------------------------------------------------------------------------
def survey(name, m, pad=12):
    """Raw returns in and around a model, in its own frame: a, y, b."""
    import laspy, fine
    from concurrent.futures import ThreadPoolExecutor
    v = m.done(); p = OUT.parent / f"landmarks/pts_{name}.npy"; lo, hi = v[:, [0, 2]].min(0) * m.r - pad, v[:, [0, 2]].max(0) * m.r + pad; x, z = lo; n = max(hi - lo)
    if p.exists(): P = np.load(p)
    else:
        a, b, c, d = merc_bbox(x, z, n); N, q = fine.nodes()
        def rd(i): f = laspy.read(RAW / f"lidar/{N[i]}.laz"); X, Z, k = (np.asarray(f.x) - CMX) * K, (CMY - np.asarray(f.y)) * K, np.asarray(f.classification); o = (X > lo[0]) & (X < hi[0]) & (Z > lo[1]) & (Z < hi[1]) & (k != 7) & (k != 18); return np.column_stack([X, np.asarray(f.z), Z])[o].astype(np.float32)
        with ThreadPoolExecutor(6) as ex: P = np.concatenate(list(ex.map(rd, np.flatnonzero((q[:, 0] < c) & (q[:, 2] > a) & (q[:, 1] < d) & (q[:, 3] > b)))))
        OUT.mkdir(parents=True, exist_ok=True); np.save(p, P)
    d = P[:, [0, 2]] - m.o; return np.column_stack([d @ m.u, P[:, 1], d @ m.n])
def check(name, out):
    from PIL import Image, ImageDraw
    from scipy.spatial import cKDTree
    m = draw(name, .5); v = m.done(False); P = survey(name, m); c = (v[:, :3] + .5) * .5; d = c[:, [0, 2]] - m.o; Q = np.column_stack([d @ m.u, c[:, 1], d @ m.n]); t = cKDTree(Q); up = P[P[:, 1] > np.percentile(P[:, 1], 1) + 4]; up = up[:: max(len(up) // 400000, 1)]
    near = t.query(up, distance_upper_bound=6)[0]; own = near < 6; back = cKDTree(P[::max(len(P) // 3000000, 1)]).query(Q[::max(len(Q) // 200000, 1)], distance_upper_bound=20)[0]; top = Q[:, 1].max(), np.percentile(P[cKDTree(Q[:, [0, 2]]).query(P[:, [0, 2]], distance_upper_bound=1.5)[0] < 1.5][:, 1], 99.95)
    res = dict(name=name, returns_near_model=int(own.sum()), within_1m=round(float((near[own] < 1).mean()), 3), within_2m=round(float((near[own] < 2).mean()), 3), model_with_returns_within_3m=round(float((back < 3).mean()), 3), top_model=round(float(top[0]), 1), top_lidar=round(float(top[1]), 1)); print(json.dumps(res))
    lo, hi = np.minimum(Q.min(0), 1e9) - 8, Q.max(0) + 8; s = min(4., 900 / max(hi - lo)); V = []
    for i, j, dep, sg in ((0, 1, 2, 1), (2, 1, 0, 1), (0, 2, 1, 1)):
        W, H = int((hi[i] - lo[i]) * s) + 1, int((hi[j] - lo[j]) * s) + 1; pair = []
        for A, C in ((P, None), (Q, v[:, 3:6])):
            k = np.all((A > lo) & (A < hi), 1); A2 = A[k]; im = np.full((H, W, 3), 250, np.uint8); o = np.argsort(A2[:, dep] * sg); x, y = ((A2[o, i] - lo[i]) * s).astype(int), ((A2[o, j] - lo[j]) * s).astype(int); y = H - 1 - y if j == 1 else y; sh = np.interp(A2[o, dep], (lo[dep], hi[dep]), (.55, 1.))[:, None]; col = (np.array([[70, 90, 130]]) if C is None else C[k][o]) * sh
            q = max(int(np.ceil(s * .5)), 1) if C is not None else 1
            for e in range(q):
                for f in range(q): im[np.clip(y - e, 0, H - 1), np.clip(x + f, 0, W - 1)] = col
            pair.append(im)
        V.append(np.concatenate([pair[0], np.full((H, 12, 3), 200, np.uint8), pair[1]], 1) if W < 900 / 1.2 else np.concatenate([pair[0], np.full((8, W, 3), 200, np.uint8), pair[1]], 0))
    W = max(a.shape[1] for a in V); I = Image.fromarray(np.concatenate([np.pad(a, ((0, 10), (0, W - a.shape[1]), (0, 0)), constant_values=255) for a in V])); ImageDraw.Draw(I).text((4, 2), f"{name}: lidar, then model", fill=(0, 0, 0)); f = f"{out}/{name}.png"; I.save(f); print(f)
if __name__ == "__main__":
    import landmarks as me                 # the models register with the imported copy of this file
    a = sys.argv[1:]
    if a[:1] == ["check"]: me.check(a[1], a[2] if len(a) > 2 else ".")
    elif a[:1] == ["list"]: print(*me.models(), sep="\n")
    else: me.build(a[1:] if a[:1] == ["build"] else a); sys.exit(bool(me.BAD) and not a[1:])
