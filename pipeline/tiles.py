"""Build the voxel tile pyramid in public/tiles/{level}/{x}_{y}.bin (gzip).

Level 0 is 1 m voxels, each level doubles. Every tile is 128x128 columns plus a 1-cell apron.
Layout: u32 float_count | i16 top[130*130] (dm) | u8 rgb[3][130*130] | u8 kind[130*130]
        then float_count * (u8 x, u8 z, u16 y, u8 r, g, b, pad), y in cell units.
"""
import glob, json, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from geo import *
from tilefmt import OUT, T, collapse, down, write
t0 = time.time()
index = {L: {} for L in range(11)}; X8 = lambda v: (v + HALF) // 8
up = lambda a, k: a.repeat(k, 0).repeat(k, 1)
bay = {k: v for k, v in np.load(ROOT / "data/grid/bay.npz").items() if k in ("top", "kind", "rgb")}
floats = []                                         # 1 m voxels in world-grid coordinates
def pyramid(L, g, f, tx0, tz0):
    """Write one level from full arrays; tx0, tz0 is the first tile's index."""
    P = {k: np.pad(g[k], [(1, 1), (1, 1)] + ([(0, 0)] if k == "rgb" else []), mode="edge") for k in g}; by = {}
    if f is not None and len(f):
        f = collapse(f, L); key = (f[:, 0] // T) * 4096 + f[:, 2] // T; o = np.argsort(key, kind="stable"); f, key = f[o], key[o]; ks, st = np.unique(key, return_index=True)
        by = {(k // 4096, k % 4096): a for k, a in zip(ks.tolist(), np.split(f, st[1:]))}
    def one(a):
        i, j = a; s = (slice(j * T, j * T + T + 2), slice(i * T, i * T + T + 2)); F = by.get((i, j))
        if F is not None: F = F.copy(); F[:, 0] %= T; F[:, 2] %= T
        return f"{i + tx0}_{j + tz0}", write(L, i + tx0, j + tz0, P["top"][s], P["rgb"][s], P["kind"][s], F)
    n = g["top"].shape[0] // T
    with ThreadPoolExecutor(10) as ex: index[L].update(ex.map(one, [(i, j) for j in range(n) for i in range(n)]))
    print("level", L, "cell", 1 << L, "tiles", len(index[L]), f"{time.time()-t0:.0f}s", flush=True)
# --- San Francisco, 1 m. Skipped when its grids have not changed since the last run.
stamp = ROOT / "data/grid/sf_index.json"; src = ROOT / "data/grid/sf.npz"; cache = ROOT / "data/grid/sf_8m.npz"
ox, oz, m = X8(SF["x0"]), X8(SF["z0"]), SF["size"] // 8; win = (slice(oz, oz + m), slice(ox, ox + m)); fl = np.load(ROOT / "data/grid/sf_float.npy")
if not (stamp.exists() and cache.exists() and stamp.stat().st_mtime > src.stat().st_mtime):
    sf = dict(np.load(src)); cov = up(sf["cover"], 64); g = {k: np.where(cov, sf[k], up(bay[k][win], 8)) for k in ("top", "kind")}
    bare = ~cov & (g["kind"] != 2); g["top"][bare] = sf["ground"][bare]     # finer DEM where there are no buildings
    for k in (1, 5): g["kind"][~cov & (sf["kind"] == k)] = k
    g["rgb"] = sf["rgb"]
    for L in range(3): pyramid(L, g, fl, (SF["x0"] + HALF) // (T << L), (SF["z0"] + HALF) // (T << L)); g = down(g)
    np.savez(cache, cover=sf["cover"], **g); stamp.write_text(json.dumps({L: index[L] for L in range(3)}))
else:
    for L, d in json.loads(stamp.read_text()).items(): index[int(L)].update(d)
s8 = np.load(cache); c8 = up(s8["cover"], 8)
for k in bay: bay[k][win] = np.where(c8[..., None] if k == "rgb" else c8, s8[k], bay[k][win])
floats.append(fl + [SF["x0"] + HALF, 0, SF["z0"] + HALF, 0, 0, 0])
# --- 1 m super-blocks from hires.py
for p in sorted(glob.glob(str(ROOT / "data/grid/hires/*_*.npz"))):
    if p.endswith(".part.npz"): continue
    d = np.load(p); x, z = map(int, p.rsplit("/", 1)[1][:-4].split("_")); w = (slice(X8(z), X8(z) + 512), slice(X8(x), X8(x) + 512)); own = up(d["own"], 128)
    for k in bay: bay[k][w] = np.where(own[..., None] if k == "rgb" else own, d[k + "8"], bay[k][w])
    for k, v in json.loads(str(d["index"])).items(): L, t = k.split("/"); index[int(L)][t] = v
    if len(d["fl"]): floats.append(d["fl"] + [x + HALF - 16, 0, z + HALF - 16, 0, 0, 0])
f = np.concatenate(floats); g = bay
for L in range(3, 11): pyramid(L, g, f if L <= 5 else None, 0, 0); g = down(g) if L < 10 else g
tmp = OUT / "index.part"; tmp.write_text(json.dumps(dict(half=HALF, cmx=CMX, cmy=CMY, k=K, tile=T, levels=index), separators=(",", ":"))); tmp.rename(OUT / "index.json")
print("fine tiles:", sum(len(index[L]) for L in range(3)))
