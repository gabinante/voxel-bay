"""Build the region's voxel tile pyramid, {level}/{x}_{y}.bin (gzip).

usage: tiles.py [--all]     only redoes tiles that show a changed super-block, unless --all or its own code changed

Level 0 is 1 m voxels, each level doubles. Every tile is 128x128 columns plus a 1-cell apron.
Layout: u32 0xFFFFFFFE, u32 float_count | top (i16, dm): difference from the cell to the left, zigzag, low bytes then high
        bytes | u8 kind | u8 green / 4, difference from the left | i8 (red - green) / 4, then (blue - green) / 4, each
        65x65 (means of 2x2 cells), difference from the left
        then float_count * (u8 x, u8 z, u16 y, u8 r, g, b, way), y in cell units;
          way: 0, or 1 + the direction a wall faces in 7.5 degree steps from east to south, + 64 if it has windows
        then, to the end of the file, detail runs (u32 x | z<<10 | y<<20, u8 r, g, b, length): thin structures in
        voxels of max(1, cell / 8) m, written into levels 1 to 5 by thin.py. Tiles without them are valid.
Older layout, still read: u32 float_count | i16 top | u8 rgb[3] | u8 kind, all 130x130, then the same.
"""
import glob, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
import build, landmarks, roads
from geo import *
from tilefmt import OUT, T, collapse, down, publish, write
import thin
t0 = time.time()
state = json.dumps(dict(code=build.code(), src=build.sources())); todo = build.changed("--all" in sys.argv); only = None if todo is None else {L: build.touched(todo, L) for L in range(11)}
if only: build.STATE.unlink()             # until this run is through, the tiles match nothing
index = {L: {} for L in range(11)}; X8 = lambda v: (v + HALF) // 8
up = lambda a, k: a.repeat(k, 0).repeat(k, 1)
bay = {k: v for k, v in np.load(DATA / "grid/bay.npz").items() if k in ("top", "kind", "rgb")}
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
    with ThreadPoolExecutor(10) as ex: index[L].update(ex.map(one, [(i, j) for j in range(n) for i in range(n) if L < 3 or only is None or (i, j) in only[L]]))
    print("level", L, "cell", 1 << L, "tiles", len(index[L]), f"{time.time()-t0:.0f}s", flush=True)
# --- San Francisco, 1 m. Skipped when its grids have not changed since the last run.
if CITY:
    stamp = DATA / "grid/sf_index.json"; src = DATA / "grid/sf.npz"; cache = DATA / "grid/sf_8m.npz"
    ox, oz, m = X8(SF["x0"]), X8(SF["z0"]), SF["size"] // 8; win = (slice(oz, oz + m), slice(ox, ox + m)); fl = np.load(DATA / "grid/sf_float.npy")
    fix = sorted((DATA / "grid/clean").glob("sf_*_*[0-9].npz"))      # from clean.py; used once all 16 windows are there
    if len(fix) < 16: fix = []
    if fix: fl = np.concatenate([np.load(p)["fl"] for p in fix])
    if not (stamp.exists() and cache.exists() and (DATA / "grid/sf_hang.npy").exists() and stamp.stat().st_mtime > max(p.stat().st_mtime for p in [src, *fix, *build.models(), Path(__file__), Path(landmarks.__file__)])):
        sf = dict(np.load(src))
        for p in fix:
            d = np.load(p); x, z = map(int, p.stem.split("_")[1:]); w = (slice(z - SF["z0"], z - SF["z0"] + 4096), slice(x - SF["x0"], x - SF["x0"] + 4096))
            for k in ("top", "ground"): sf[k][w] += d["d" + k]
            sf["kind"][w] ^= d["dkind"]
        cov = up(sf["cover"], 64); g = {k: np.where(cov, sf[k], up(bay[k][win], 8)) for k in ("top", "kind")}
        bare = ~cov & (g["kind"] != 2); g["top"][bare] = sf["ground"][bare]     # finer DEM where there are no buildings
        for k in (1, 5): g["kind"][~cov & (sf["kind"] == k)] = k
        g["rgb"] = sf["rgb"]
        solid = g; g, fl, hang, near, hit = landmarks.place(g, sf["ground"], fl, SF["x0"], SF["z0"]); fl = np.concatenate([fl, hang]); g0 = g
        g, decks, low = roads.city(g, sf["ground"], fl, SF["x0"], SF["z0"], sf["cover"], near)        # open bridges for levels 0-2, solid ones further out
        for L in range(3): pyramid(L, g, decks, (SF["x0"] + HALF) // (T << L), (SF["z0"] + HALF) // (T << L)); g = down(g)
        far = {k: v.copy() for k, v in solid.items()}; v = near; tall = np.full(hit.shape, -1, np.int32); np.maximum.at(tall, (v[:, 2], v[:, 0]), v[:, 1] + 1)       # from further away models are solid blocks, with the average colour of their walls
        for m in landmarks.load():
            if m["far"] != "solid": continue
            r, q = landmarks.window(hit, m, SF["x0"], SF["z0"]); a = tall[r] > 0; a &= m["own"][q]; far["top"][r][a] = tall[r][a] * 10; far["kind"][r][a] = 2; far["rgb"][r][a] = np.median(m["v1"][:, 3:6], 0); ring = m["ring"][q]; hit[r] |= a | ring
            for k in ("top", "kind", "rgb"): far[k][r][ring] = g0[k][r][ring]
        for k in far: b = hit & (tall < 0); far[k][b] = g0[k][b]
        mark = hit.reshape(m8 := hit.shape[0] // 8, 8, m8, 8).any((1, 3))
        for _ in range(3): far = down(far)
        for k in low: low[k] = np.where(mark[..., None] if k == "rgb" else mark, far[k], low[k])
        np.save(DATA / "grid/sf_hang.npy", fl); np.savez(cache, cover=sf["cover"], **low); stamp.write_text(json.dumps({L: index[L] for L in range(3)}))
    else:
        for L, d in json.loads(stamp.read_text()).items(): index[int(L)].update(d)
    s8 = np.load(cache); c8 = up(s8["cover"], 8)
    for k in bay: bay[k][win] = np.where(c8[..., None] if k == "rgb" else c8, s8[k], bay[k][win])
    floats.append(np.load(DATA / "grid/sf_hang.npy") + [SF["x0"] + HALF, 0, SF["z0"] + HALF, 0, 0, 0, 0])
# --- 1 m super-blocks from hires.py
for p in sorted(glob.glob(str(DATA / "grid/hires/*_*.npz"))):
    if p.endswith(".part.npz"): continue
    q = p.replace("/hires/", "/roads/"); d = np.load(q if os.path.exists(q) else p); x, z = map(int, p.rsplit("/", 1)[1][:-4].split("_")); w = (slice(X8(z), X8(z) + 512), slice(X8(x), X8(x) + 512)); own = up(d["own"], 128)
    for k in bay: bay[k][w] = np.where(own[..., None] if k == "rgb" else own, d[k + "8"], bay[k][w])
    for k, v in json.loads(str(d["index"])).items(): L, t = k.split("/"); index[int(L)][t] = v
    if len(d["fl"]): floats.append(thin.wide(d["fl"]) + [x + HALF - 16, 0, z + HALF - 16, 0, 0, 0, 0])
f = np.concatenate(floats or [np.zeros((0, 7), np.int32)]); g = bay
for L in range(3, 11): pyramid(L, g, f if L <= 5 else None, 0, 0); g = down(g) if L < 10 else g
thin.patch(index, only)
if only:
    for L, d in json.loads((OUT / "index.json").read_text())["levels"].items():
        if int(L) > 0: index[int(L)].update({k: v for k, v in d.items() if tuple(map(int, k.split("_"))) not in only[int(L)]})
fine = DATA / "grid/fine.json"                                         # 0.5 m tiles, from fine.py
if fine.exists(): index[-1] = json.loads(fine.read_text())
publish(index)
print("fine tiles:", sum(len(index[L]) for L in range(3)))
build.STATE.write_text(state)
