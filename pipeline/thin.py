"""Thin structures (masts, spires, lamp posts, cables, lattice towers) at their true size in the coarser tiles.

usage: thin.py        rewrites, in place, only the tiles of levels 1 to 5 that hold such things. Safe to run again.
A line one voxel across vanishes when columns are averaged, or swells to the size of the coarse block. Here it is taken
out of the columns and blocks and stored after them as `detail` voxels (see tiles.py), max(1, cell / 8) m wide.
roads.py finds them in the finished grids: once with open bridges for levels 1 and 2, once with solid ones beyond.
"""
import json, time
import numpy as np
from scipy import ndimage as ndi
from geo import *
from tilefmt import OUT, T, collapse, down, read, write
LV = range(1, 6); M = 16
def poles(top, ground, kind):
    """Columns under 3 m wide, over 6 m tall (4 m on roofs) and clear of everything within 3 m. Returns the mask and the surface without them."""
    op = ndi.grey_opening(top, size=(3, 3)); t = ((kind == 2) & (top - op > 40)) | ((kind == 4) & (top - op > 60))
    lab, n = ndi.label(t, np.ones((3, 3))); t &= (np.bincount(lab.ravel(), minlength=n + 1) <= 9)[lab]       # longer ones are wires and walls
    ring = np.ones((7, 7), bool); ring[1:6, 1:6] = False; t &= ndi.maximum_filter(top, footprint=ring) < op + 30
    return t, np.where(t, np.maximum(op, ground), top).astype(np.int16)
def area(top, ground, kind, rgb, ok, x0, z0, core, levels):
    """One window (margin M) -> pole runs (x, z, y0, y1 in m, r, g, b) and, per level, the coarse cells they were removed from."""
    t, base = poles(top, ground, kind); t &= ok; base = np.where(t, base, top); s = slice(M, M + core); z, x = np.nonzero(t[s, s]); a, b = base[s, s][z, x], top[s, s][z, x]
    runs = np.column_stack([x + x0, z + z0, np.maximum(a // 10, 0), np.maximum(np.round(b / 10).astype(int), 1), rgb(z, x)]).astype(np.int32); k = kind[s, s].copy()
    old, new, cells = dict(top=top[s, s], kind=k), dict(top=base[s, s], kind=np.where(t[s, s] & (base[s, s] - ground[s, s] < 20), 0, k).astype(np.uint8)), {}
    for L in range(1, max(levels) + 1):
        old, new = down(old), down(new); j, i = np.nonzero(old["top"] != new["top"])
        if L in levels: cells[L] = np.column_stack([i + (x0 >> L), j + (z0 >> L), new["top"][j, i]]).astype(np.int32)
    return runs, cells
def split(fl, runs, L):
    """Hanging voxels at level L: blocks that are well filled stay blocks, the rest and all poles become detail runs (x, z, y, len, r, g, b)."""
    p = min(L, 3); q = L - p; f = collapse(fl, q); c = f[:, :3] >> p; key = c[:, 0].astype(np.int64) << 40 | c[:, 2].astype(np.int64) << 16 | c[:, 1]
    _, i, n = np.unique(key, return_inverse=True, return_counts=True); full = n[i] >= (0, 3, 10, 32)[p]
    blocks = f[full].copy(); blocks[:, :3] >>= p; _, u = np.unique(key[full], return_index=True); d = f[~full]
    up = min(1 << L, 4) // 2; r = runs[runs[:, 3] - runs[:, 2] >= 1.5 * (1 << L)];  r[:, :2] >>= q; r[:, 2] = np.maximum(r[:, 2] - up, 0) >> q; r[:, 3] = np.maximum(r[:, 3] + (1 << q) - 1 >> q, r[:, 2] + 1)     # sunk into the coarser surface so none hover
    n = r[:, 3] - r[:, 2]; j = np.repeat(np.arange(len(r)), n); y = r[j, 2] + np.arange(len(j)) - np.repeat(np.cumsum(n) - n, n)
    v = np.concatenate([d[:, [0, 2, 1, 3, 4, 5]], np.column_stack([r[j, :2], y, r[j, 4:]])]) if len(j) else d[:, [0, 2, 1, 3, 4, 5]]
    v = v[np.lexsort((v[:, 2], v[:, 1], v[:, 0]))]; v = v[np.r_[True, (np.diff(v[:, :3], axis=0) != 0).any(1)]] if len(v) else v
    if not len(v): return blocks[u], np.zeros((0, 7), np.int32)
    new = np.r_[True, (v[1:, :2] != v[:-1, :2]).any(1) | (v[1:, 2] != v[:-1, 2] + 1) | (v[1:, 3:] != v[:-1, 3:]).any(1)]; st = np.flatnonzero(new); ln = np.diff(np.r_[st, len(v)])
    out = np.column_stack([v[st, :3], ln, v[st, 3:]])
    while (out[:, 3] > 255).any(): b = out[out[:, 3] > 255].copy(); b[:, 2] += 255; b[:, 3] -= 255; out[:, 3] = np.minimum(out[:, 3], 255); out = np.concatenate([out, b])
    return blocks[u], out
def by_tile(a, x, z):
    k = x.astype(np.int64) * 65536 + z; o = np.argsort(k, kind="stable"); a, k = a[o], k[o]; u, st = np.unique(k, return_index=True)
    return {(int(q) >> 16, int(q) & 65535): v for q, v in zip(u, np.split(a, st[1:]))} if len(a) else {}
NEAR, FAR = (1, 2), (3, 4, 5)
def both(grid, solid, ground, rgb, ok, x0, z0, core):
    """area() for both sets of levels, as arrays to save. grid and solid are (top, kind) with margin M; x0, z0 in world-grid metres."""
    o = {}
    for name, (top, kind), lv in (("near", grid, NEAR), ("far", solid, FAR)): r, c = area(top, ground, kind, rgb, ok, x0, z0, core, lv); o[f"runs_{name}"] = r; o.update({f"c{L}": c[L] for L in lv})
    return o
def wide(f): f = f.reshape(-1, 7 if f.shape[-1] == 7 else 6); return f if f.shape[1] == 7 else np.column_stack([f, np.zeros(len(f), f.dtype)])
def sources():
    """What roads.py saved of San Francisco and of every super-block, in world-grid metres: fl hangs at every level, land (bridge decks) only at levels 1 and 2."""
    for p in [ROOT / "data/grid/thin_sf.npz", *sorted((ROOT / "data/grid/roads").glob("*_*[0-9].npz"))]:
        if not p.exists(): continue
        d = np.load(p); o = [0] * 7
        if p.stem != "thin_sf": x, z = map(int, p.stem.split("_")); o = [x + HALF - M, 0, z + HALF - M, 0, 0, 0, 0]
        yield {k: wide(d[k]) + o for k in ("fl", "land")} | {k: d[k] for k in ("runs_near", "runs_far", *(f"c{L}" for L in LV))}
def patch(index, only=None):
    """Write the thin structures into levels 1 to 5; only: the tiles to do, by level."""
    t0 = time.time(); S = list(sources()); cat = lambda k: np.concatenate([d[k] for d in S]).astype(np.int32); sea, land = cat("fl"), cat("land"); fl = np.concatenate([sea, land]); runs = cat("runs_near")
    print(f"thin: {len(runs)} poles, {len(fl)} hanging voxels, {time.time()-t0:.0f}s", flush=True)
    for L in LV:
        f, d = split(*((fl, runs) if L in NEAR else (sea, cat("runs_far"))), L); w = 7 + min(L, 3); c = cat(f"c{L}"); n = 0
        fb, db = by_tile(f, f[:, 0] // T, f[:, 2] // T), by_tile(d, d[:, 0] >> w, d[:, 1] >> w)
        c = np.concatenate([np.column_stack([c, c[:, 0] // T + a, c[:, 1] // T + b])[((c[:, 0] % T == (0 if a < 0 else T - 1)) | (a == 0)) & ((c[:, 1] % T == (0 if b < 0 else T - 1)) | (b == 0))] for a in (-1, 0, 1) for b in (-1, 0, 1)])     # aprons too
        cb = by_tile(c, c[:, 3], c[:, 4])
        for t in sorted(set(fb) | set(db) | set(cb)):
            p = OUT / str(L) / f"{t[0]}_{t[1]}.bin"
            if not p.exists() or f"{t[0]}_{t[1]}" not in index[L] or (only and t not in only[L]): continue
            top, rgb, kind = read(p); g, e, h = fb.get(t), db.get(t), cb.get(t)
            if h is not None: top[h[:, 1] - t[1] * T + 1, h[:, 0] - t[0] * T + 1] = h[:, 2]
            if g is not None: g = g.copy(); g[:, 0] %= T; g[:, 2] %= T
            if e is not None: e = e.copy(); e[:, :2] &= (1 << w) - 1
            index[L][f"{t[0]}_{t[1]}"] = write(L, *t, top, rgb, kind, g, e); n += 1
        print(f"thin: level {L}, {len(f)} blocks, {len(d)} runs, {n} tiles, {time.time()-t0:.0f}s", flush=True)
if __name__ == "__main__":
    p = OUT / "index.json"; j = json.loads(p.read_text()); ix = {int(k): v for k, v in j["levels"].items()}; patch(ix)
    j["levels"] = ix; q = OUT / "index.part"; q.write_text(json.dumps(j, separators=(",", ":"))); q.rename(p)
