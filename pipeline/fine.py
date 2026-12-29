"""San Francisco at 0.5 m: tile level -1, drawn only close to the camera.

usage: fine.py [X_Z ...]     1024 m blocks by their north-west corner; default: every block with land that has changed.
Run after tiles.py, or let build.py do it.
The finished 1 m tiles decide what stands where, so all their cleanup carries over. Lidar down to 0.5 m spacing
(fetch_lidar.py 8) only refines heights and edges where it agrees with them, and photos (fetch_noaa_imagery.py, then fetch_sf_imagery.py where
those have none) add colour. Near-infrared tells street trees from the other raised things.
Kept in data/grid/fine.json: the height range of every tile, which tiles.py puts into the index.
"""
import functools, hashlib, json, sys, time
from concurrent.futures import ProcessPoolExecutor, as_completed
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from geo import *
import landmarks
from tilefmt import OUT, T, floats, read, write
S, M = 1024, 8                              # block and margin, m
X0, Z0 = SF["x0"], SF["z0"]; IDX = ROOT / "data/grid/fine.json"
@functools.cache
def nodes():
    """Lidar octree nodes: name, and west, south, east, north in Web Mercator."""
    f = RAW / "lidar/nodes8.json"; n = list(json.loads((f if f.exists() else RAW / "lidar/nodes.json").read_text())); k = np.array([list(map(int, a.split("-"))) for a in n]); w = 21110 / 2.0 ** k[:, 0]
    a, b = -13638427 + k[:, 1] * w, 4536043 + k[:, 2] * w; return n, np.column_stack([a, b, a + w, b + w])
def points(x, z, n):
    """Highest return in every 0.5 m cell of a window (dm; -9999 where there is none)."""
    import laspy
    from voxelize import in_lattice
    a, b, c, d = merc_bbox(x, z, n); name, q = nodes(); top = np.full(4 * n * n, -9999, np.int16)
    for i in np.flatnonzero((q[:, 0] < c) & (q[:, 2] > a) & (q[:, 1] < d) & (q[:, 3] > b)):
        p = laspy.read(RAW / f"lidar/{name[i]}.laz"); u, v, h = (np.asarray(p.x) - CMX) * K - x, (CMY - np.asarray(p.y)) * K - z, np.asarray(p.z); k = np.asarray(p.classification)
        ok = (u >= 0) & (v >= 0) & (u < n) & (v < n) & (k != 7) & (k != 18) & (h > -5) & (h < 600); np.maximum.at(top, (v[ok] * 2).astype(np.int64) * 2 * n + (u[ok] * 2).astype(np.int64), (h[ok] * 10).astype(np.int16))
    return top.reshape(2 * n, 2 * n)
def coarse(x, z, n):
    """The finished 1 m surface of a window: top, kind, colour."""
    t = np.zeros((n, n), np.int16); k = np.ones((n, n), np.uint8); c = np.zeros((n, n, 3), np.uint8)
    for j in range((z + HALF) // T, (z + n - 1 + HALF) // T + 1):
        for i in range((x + HALF) // T, (x + n - 1 + HALF) // T + 1):
            p = OUT / f"0/{i}_{j}.bin"
            if not p.exists(): continue
            a = [v[1:-1, 1:-1] for v in read(p)]; u, v = i * T - HALF - x, j * T - HALF - z; r = slice(max(v, 0), min(v + T, n)), slice(max(u, 0), min(u + T, n)); s = slice(r[0].start - v, r[0].stop - v), slice(r[1].start - u, r[1].stop - u)
            t[r], c[r], k[r] = a[0][s], a[1][s], a[2][s]
    return t, k, c
SHOTS = ("noaa05", "sf05")                  # best first
def detail(x, z, n):
    """What the photos add to the 1 m colour: each channel's difference from its 4 m surroundings, 0 where there is no photo.
    Their large-scale colour is left out. It holds shadows, which would run down whole walls, and differs from the map's."""
    o = np.zeros((2 * n, 2 * n, 3), np.uint8)
    for src in SHOTS:
        for j in range((z - Z0) // 512, (z + n - 1 - Z0) // 512 + 1):
            for i in range((x - X0) // 512, (x + n - 1 - X0) // 512 + 1):
                f = RAW / f"{src}/{i}_{j}.jpg"
                if not f.exists(): continue
                a = np.asarray(Image.open(f).convert("RGB")); u, v = 2 * (X0 + i * 512 - x), 2 * (Z0 + j * 512 - z); r = slice(max(v, 0), min(v + 1024, 2 * n)), slice(max(u, 0), min(u + 1024, 2 * n)); a = a[r[0].start - v:r[0].stop - v, r[1].start - u:r[1].stop - u]
                m = (a.max(-1) > 12) & (o[r].max(-1) == 0); o[r][m] = a[m]
    seen = o.max(-1) > 0; w = np.maximum(ndi.uniform_filter(seen.astype(np.float32), 9), 1e-3); d = np.stack([o[..., c] - ndi.uniform_filter(np.where(seen, o[..., c], 0).astype(np.float32), 9) / w for c in range(3)], -1)
    return np.where(ndi.binary_erosion(seen, iterations=3, border_value=1)[..., None], np.clip(d, -45, 45), 0)
up = lambda a: a.repeat(2, 0).repeat(2, 1)
def smooth2(a, m):
    """a at twice the resolution, blended between the cells of m only."""
    w = ndi.uniform_filter(up(m).astype(np.float32), 3); return ndi.uniform_filter(up(np.where(m, a, 0)).astype(np.float32), 3) / np.maximum(w, 1e-3)
def leafy(x, z, n):
    """Where the near-infrared photos show living plants (0.5 m cells); False where there are none."""
    o = np.zeros((2 * n, 2 * n), bool)
    for j in range((z - Z0) // 512, (z + n - 1 - Z0) // 512 + 1):
        for i in range((x - X0) // 512, (x + n - 1 - X0) // 512 + 1):
            f = RAW / f"noaa05/{i}_{j}n.jpg"
            if not f.exists(): continue
            ir = np.asarray(Image.open(f)).astype(np.float32); red = np.asarray(Image.open(RAW / f"noaa05/{i}_{j}.jpg"))[..., 0].astype(np.float32)
            g = ndi.uniform_filter(((ir - red > .15 * (ir + red + 1)) & (ir > 45)).astype(np.float32), 5) > .5
            u, v = 2 * (X0 + i * 512 - x), 2 * (Z0 + j * 512 - z); r = slice(max(v, 0), min(v + 1024, 2 * n)), slice(max(u, 0), min(u + 1024, 2 * n)); o[r] = g[r[0].start - v:r[0].stop - v, r[1].start - u:r[1].stop - u]
    return o
def smooth2c(c): return np.stack([ndi.uniform_filter(up(c[..., q]).astype(np.float32), 3) for q in range(3)], -1)
def refine(t1, k1, raw, ground, h):
    """(top, kind) at 0.5 m. t1, k1: finished 1 m surface; raw: the 1 m surface before cleanup; h: 0.5 m returns."""
    have = h > -9000; H = h.astype(np.float32)
    for _ in range(2):                      # pinholes between returns take their neighbours' height
        w = ndi.uniform_filter(have.astype(np.float32), 3); f = ~have & (w > .3); H[f] = (ndi.uniform_filter(np.where(have, H, 0), 3)[f] / w[f]); have |= f
    T1, K1 = up(t1).astype(np.float32), up(k1); lo, hi = (up(f(t1, 3)).astype(np.float32) for f in (ndi.minimum_filter, ndi.maximum_filter)); same = up(np.abs(t1 - raw) <= 3); top = T1.copy(); kind = K1.copy(); d = H - T1
    m = (K1 == 2) & have; r = np.where(m, H, T1); r, b = ndi.median_filter(r, 5), ndi.median_filter(r, 9); r = np.where(np.abs(r - b) <= 5, b, r)     # roofs: level where they are nearly so
    fits = m & same & (np.abs(r - T1) <= 15) & (r <= hi + 3); top[fits] = r[fits]
    m = np.isin(K1, (3, 4)) & have & same; fits = m & (d > -40) & (H <= hi + 5); top[fits] = H[fits]
    # a cell half on a wall: the part that lies at the height of the ground beside it is ground
    flat = np.isin(k1, (0, 5)); low = np.where(ndi.uniform_filter(flat.astype(np.float32), 3) > .05, smooth2(t1, flat)[::2, ::2], 1e6); g2 = up(low).astype(np.float32); e = np.isin(K1, (2, 3, 4)) & have & (T1 - g2 > 20) & (H < g2 + 10) & (lo < H + 15); top[e] = g2[e]; kind[e] = 0
    z = K1 == 0; thing = up((t1 - ground > 4) & (np.abs(t1 - raw) <= 3)); s = smooth2(t1, k1 == 0); top[z] = s[z]; q = z & thing & have; top[q] = np.clip(H, lo - 5, hi)[q]
    return np.round(top).astype(np.int16), kind
def block(name):
    t0 = time.time(); x, z = map(int, name.split("_")); n = S + 2 * M; a, b = x - M, z - M; t1, k1, c1 = coarse(a, b, n); sf = grids(); ix = np.ix_(np.clip(np.arange(b - Z0, b - Z0 + n), 0, 16383), np.clip(np.arange(a - X0, a - X0 + n), 0, 16383))
    top, kind = refine(t1, k1, sf["top"][ix], sf["ground"][ix], points(a, b, n)); rise = top - up(sf["ground"][ix]).astype(np.float32)
    street = (kind == 4) & (rise > 15) & leafy(a, b, n); kind = np.where(street, 3, kind).astype(np.uint8)     # raised things nobody named, but green: trees
    tall = np.clip(1.3 - rise / 400, .2, 1)         # towers lean in the photos: past 12 m up, trust them less and less
    rgb = np.clip(smooth2c(c1) + 1.2 * detail(a, b, n) * tall[..., None], 1, 255).astype(np.uint8); index = {}; done = 0; marks = [m for m in landmarks.load() if m["x"] < a + n and m["x"] + m["own"].shape[1] > a and m["z"] < b + n and m["z"] + m["own"].shape[0] > b]; mine = np.zeros((n, n), bool); V = [np.zeros((0, 7), np.int32)]
    for m in marks:
        r, q = landmarks.window(mine, m, a, b); mine[r] |= m["own"][q] | m["ring"][q]; v = m["v5"]; V.append(v[(v[:, 0] >= 2 * a) & (v[:, 0] < 2 * (a + n)) & (v[:, 2] >= 2 * b) & (v[:, 2] < 2 * (b + n))] - [2 * a, 0, 2 * b, 0, 0, 0, 0])
    V = np.concatenate(V); big = up(mine); top = np.where(big, up(t1), top); kind = np.where(big, up(k1), kind)          # around landmark models the 1 m surface stands, and the models come in their own 0.5 m voxels
    for j in range(S // T):
        for i in range(S // T):
            u, v = (x + HALF) // T + i, (z + HALF) // T + j; p = OUT / f"0/{u}_{v}.bin"
            if not p.exists(): continue
            f = floats(p); r = slice(M + j * T, M + j * T + T), slice(M + i * T, M + i * T + T)
            if (k1[r] == 1).all() and not len(f): continue
            if len(f) and mine[r].any(): f = f[~mine[r][f[:, 2], f[:, 0]]]
            if len(f): e = np.array([[a, y, c, 0, 0, 0, 0] for a in (0, 1) for y in (0, 1) for c in (0, 1)]); f = (np.concatenate([f[:, :3] * 2, f[:, 3:]], 1)[:, None] + e).reshape(-1, 7)
            w0 = 2 * (M + i * T), 2 * (M + j * T); own = V[(V[:, 0] >= w0[0]) & (V[:, 0] < w0[0] + 2 * T) & (V[:, 2] >= w0[1]) & (V[:, 2] < w0[1] + 2 * T)]
            if len(own): f = np.concatenate([f.reshape(-1, 7), own - [w0[0], 0, w0[1], 0, 0, 0, 0]])
            for q in range(2):
                for w in range(2):
                    y0, x0 = 2 * M + (2 * j + q) * T, 2 * M + (2 * i + w) * T; s = slice(y0 - 1, y0 + T + 1), slice(x0 - 1, x0 + T + 1); g = f[(f[:, 0] // T == w) & (f[:, 2] // T == q)] - [w * T, 0, q * T, 0, 0, 0, 0] if len(f) else None
                    index[f"{2 * u + w}_{2 * v + q}"] = write(-1, 2 * u + w, 2 * v + q, top[s], rgb[s], kind[s], g); done += 1
    return name, index, f"{done} tiles, {int(street.sum()) // 4} m2 of trees found, {time.time() - t0:.0f}s"
@functools.cache
def grids():
    d = np.load(ROOT / "data/grid/sf.npz"); return {k: d[k] for k in ("top", "ground")}
VERSION = 1                                # raise it when this file's results change: every block is then redone
STAMPS = ROOT / "data/grid/fine_stamps.json"
def every():
    k = np.load(ROOT / "data/grid/sf_8m.npz")["kind"]; w = S // 8; return [f"{X0 + i * S}_{Z0 + j * S}" for j in range(16) for i in range(16) if (k[j * w:j * w + w, i * w:i * w + w] != 1).any()]
def stamp(name):
    """What a block is made from: its 1 m tiles and those around it, its photos and the list of lidar."""
    x, z = map(int, name.split("_")); u, v = (x + HALF) // T, (z + HALF) // T; i, j = (x - X0) // 512, (z - Z0) // 512; h = hashlib.sha1(str(VERSION).encode()); n = S // T
    for p in [OUT / f"0/{u + a}_{v + b}.bin" for b in range(-1, n + 1) for a in range(-1, n + 1)] + [RAW / f"{d}/{i + a}_{j + b}{e}.jpg" for d, e in (("noaa05", ""), ("noaa05", "n"), ("sf05", "")) for b in range(-1, 3) for a in range(-1, 3)] + [RAW / "lidar/nodes8.json"] + near(x, z):
        h.update(f"{p.name} {p.stat().st_mtime_ns if p.exists() else 0}".encode())
    return h.hexdigest()
@functools.cache
def boxes(): return [(ROOT / f"data/grid/landmarks/{m['name']}.npz", m["x"], m["z"], *m["own"].shape) for m in landmarks.load()]
def near(x, z): return [p for p, a, b, h, w in boxes() if a < x + S + M and a + w > x - M and b < z + S + M and b + h > z - M]
def stale(): old = json.loads(STAMPS.read_text()) if STAMPS.exists() else {}; return [b for b in every() if old.get(b) != stamp(b)]
def sweep(name, new, ix):
    """Drop the block's old tiles that it no longer has: open water needs none."""
    x, z = map(int, name.split("_")); u, v, n = 2 * ((x + HALF) // T), 2 * ((z + HALF) // T), 2 * S // T
    for k in {f"{u + a}_{v + b}" for a in range(n) for b in range(n)} - new.keys(): (OUT / f"-1/{k}.bin").unlink(missing_ok=True); ix.pop(k, None)
def put(p, d): t = p.with_suffix(".part"); t.write_text(json.dumps(d)); t.rename(p)
if __name__ == "__main__":
    todo = sys.argv[1:] or stale(); made = {b: stamp(b) for b in todo}; old = json.loads(STAMPS.read_text()) if STAMPS.exists() else {}; ix = json.loads(IDX.read_text()) if IDX.exists() else {}; bad = 0
    with ProcessPoolExecutor(3) as ex:
        jobs = {ex.submit(block, b): b for b in todo}
        for i, f in enumerate(as_completed(jobs), 1):
            try: n, d, s = f.result(); sweep(n, d, ix); ix.update(d); old[n] = made[n]; print(f"{i}/{len(todo)}", n, s, flush=True)
            except Exception as e: bad += 1; print(f"{i}/{len(todo)}", jobs[f], "FAILED", repr(e)[:300], flush=True)
            if i % 10 == 0 or i == len(todo): put(IDX, ix); put(STAMPS, old)
    j = json.loads((OUT / "index.json").read_text()); j["levels"]["-1"] = ix; t = OUT / "index.part"; t.write_text(json.dumps(j, separators=(",", ":"))); t.rename(OUT / "index.json"); print(len(ix), "tiles"); sys.exit(bad > 0)
