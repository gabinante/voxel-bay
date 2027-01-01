"""Shared tile encoding and 2x downsampling. See tiles.py for the byte layout."""
import gzip, hashlib, json, os
import numpy as np
from geo import *
OUT = TILES; T = 128; PACK = os.environ.get("VOXEL_TILE_LAYOUT") != "1"
def down(g):
    n, w = g["top"].shape[0] // 2, g["top"].shape[1] // 2
    b = lambda a: a.reshape(n, 2, w, 2, *a.shape[2:])
    t, k = b(g["top"]).astype(np.int32), b(g["kind"])
    mx, mean = t.max((1, 3)), t.sum((1, 3)) // 4
    tall = (k == 2).any((1, 3))
    q = t.transpose(0, 2, 1, 3).reshape(n, w, 4).argmax(-1)[..., None]
    kk = np.take_along_axis(k.transpose(0, 2, 1, 3).reshape(n, w, 4), q, -1)[..., 0]
    kk = np.where((k == 1).sum((1, 3)) >= 2, 1, kk).astype(np.uint8)
    o = dict(top=np.where(tall, (mx + mean) // 2, mean).astype(np.int16), kind=kk)
    if "rgb" in g: o["rgb"] = (b(g["rgb"]).astype(np.uint16).sum((1, 3)) // 4).astype(np.uint8)
    return o
def collapse(f, L):
    """Merge 1 m floating voxels (ix, iy, iz, r, g, b) down to level L."""
    f = f.copy(); f[:, :3] >>= L
    _, u = np.unique(f[:, 0].astype(np.int64) << 40 | f[:, 2].astype(np.int64) << 16 | f[:, 1], return_index=True); return f[u]
N, NN, H2, NEW = 130, 130 * 130, 65, 0xFFFFFFFE
def zig(t): d = np.diff(t.astype(np.int32), axis=1, prepend=0); return ((d << 1) ^ (d >> 31)).astype(np.uint16)
def unzig(z): z = z.astype(np.int32); return np.cumsum((z >> 1) ^ -(z & 1), 1)
def pack(top, rgb, kind):
    """The columns of a tile in few bytes: exact heights, brightness in steps of 4, and hue at half the resolution, as JPEG photos have it."""
    z = zig(top); c = rgb.astype(np.int16); g = c[..., 1]; dz = lambda a: np.diff(a.astype(np.int16), axis=1, prepend=0).astype(np.uint8).tobytes()
    hue = [np.round((c[..., q] - g).reshape(H2, 2, H2, 2).mean((1, 3)) / 4) for q in (0, 2)]
    return (z & 255).astype(np.uint8).tobytes() + (z >> 8).astype(np.uint8).tobytes() + kind.astype(np.uint8).tobytes() + dz(g >> 2) + dz(hue[0]) + dz(hue[1])
def unpack(b, o):
    a = lambda i, n: np.frombuffer(b, np.uint8, n * n, i).reshape(n, n); sgn = lambda v: np.cumsum(v, 1, dtype=np.uint8).astype(np.int8).astype(np.int16).repeat(2, 0).repeat(2, 1) * 4
    top = unzig(a(o, N) | a(o + NN, N).astype(np.uint16) << 8).astype(np.int16); kind = a(o + 2 * NN, N).copy(); g = np.cumsum(a(o + 3 * NN, N), 1, dtype=np.uint8).astype(np.int16) * 4 + 2; r, c = (sgn(a(o + 4 * NN + q * H2 * H2, H2)) for q in (0, 1))
    rgb = np.stack([g + r, g, g + c], -1).clip(0, 255).astype(np.uint8); rgb[(kind == 1) | (kind == 5)] = 0; return top, rgb, kind
def head(b):
    """(whether the tile is in the packed layout, number of hanging voxels, where they start)."""
    n = int(np.frombuffer(b, "<u4", 1)[0]); return (True, int(np.frombuffer(b, "<u4", 1, 4)[0]), 8 + 4 * NN + 2 * H2 * H2) if n == NEW else (False, n, 4 + 6 * NN)
def read(p):
    """The columns of a tile: top, rgb, kind. Hanging and detail voxels are left out."""
    b = gzip.decompress(p.read_bytes()); a = lambda t, o, c: np.frombuffer(b, t, c, o)
    if head(b)[0]: return unpack(b, 8)
    return a("<i2", 4, NN).reshape(N, N).copy(), a(np.uint8, 4 + 2 * NN, 3 * NN).reshape(3, N, N).transpose(1, 2, 0).copy(), a(np.uint8, 4 + 5 * NN, NN).reshape(N, N).copy()
def floats(p):
    """The hanging voxels of a tile (x, y, z, r, g, b, way)."""
    b = gzip.decompress(p.read_bytes()); _, n, o = head(b); r = np.frombuffer(b, [("x", "u1"), ("z", "u1"), ("y", "<u2"), ("c", "u1", 4)], n, o)
    return np.column_stack([r["x"], r["y"], r["z"], r["c"]]).astype(np.int32)
def convert(p):
    """Rewrite a tile of the older, larger layout. Returns the bytes saved."""
    o = p.read_bytes(); b = gzip.decompress(o); new, n, at = head(b)
    if new: return 0
    z = gzip.compress(np.array([NEW, n], "<u4").tobytes() + pack(*read(p)) + b[at:], 6, mtime=0); t = p.with_suffix(".part"); s = p.stat(); t.write_bytes(z); os.utime(t, ns=(s.st_atime_ns, s.st_mtime_ns)); t.rename(p); return len(o) - len(z)      # same content, same time: nothing built from it is redone
def write(L, tx, tz, top, rgb, kind, f=None, d=None):
    """Arrays are 130x130 (1-cell apron). f has tile-local x, z; d is detail (x, z, y, len, r, g, b) in detail units. Returns the [lo, hi] height range in dm."""
    rgb = np.where(((kind == 1) | (kind == 5))[..., None], 0, rgb).astype(np.uint8); nf = 0 if f is None else len(f)
    b = (np.array([NEW, nf], "<u4").tobytes() + pack(top, rgb, kind) if PACK else np.uint32(nf).tobytes() + top.astype("<i2").tobytes() + rgb.transpose(2, 0, 1).tobytes() + kind.astype(np.uint8).tobytes()); hi = int(top.max())
    if nf:
        r = np.zeros(nf, [("x", "u1"), ("z", "u1"), ("y", "<u2"), ("c", "u1", 4)])
        r["x"], r["z"], r["y"] = f[:, 0], f[:, 2], f[:, 1]; r["c"][:, :f.shape[1] - 3] = f[:, 3:7]; b += r.tobytes(); hi = max(hi, int(f[:, 1].max() + 1) * int(10 * 2 ** L))
    if d is not None and len(d):
        r = np.zeros(len(d), [("p", "<u4"), ("c", "u1", 4)]); r["p"] = d[:, 0] | d[:, 1] << 10 | np.minimum(d[:, 2], 4095) << 20; r["c"] = d[:, [4, 5, 6, 3]]; b += r.tobytes(); hi = max(hi, int((d[:, 2] + d[:, 3]).max()) * max(10, (10 << L) // 8))
    p = OUT / str(L); p.mkdir(parents=True, exist_ok=True); t = p / f"{tx}_{tz}.part"; q = p / f"{tx}_{tz}.bin"; z = gzip.compress(b, 6, mtime=0)
    if not q.exists() or (o := q.read_bytes())[:4] + bytes(4) + o[8:] != z: t.write_bytes(z); t.rename(q)       # an unchanged tile keeps its time, so nothing built from it is redone
    return [int(top.min()), hi]

SPLIT = 5                                  # a tile of this level is one super-block
def publish(levels):
    """Write the index: index.json, whole, for the scripts here; and for browsers root.json, with the levels from SPLIT up, and
    ix/{x}_{z}.json with what lies under each tile of level SPLIT. Each piece has a version made from its tiles, which the
    browser asks for them by, so that after an update only what changed is downloaded again."""
    lv = {int(k): v for k, v in levels.items()}; when = {}
    for L in lv:
        if (OUT / str(L)).exists(): when[L] = {e.name[:-4]: e.stat().st_mtime_ns for e in os.scandir(OUT / str(L)) if e.name.endswith(".bin")}
    meta = dict(half=HALF, cmx=CMX, cmy=CMY, k=K, tile=T, base=BASE); put = lambda p, d: ((t := p.with_suffix(".part")).write_text(json.dumps(d, separators=(",", ":"))), t.rename(p))
    parts = {}
    for L, d in lv.items():
        if L >= SPLIT: continue
        s = SPLIT - L
        for k, v in d.items(): x, z = map(int, k.split("_")); parts.setdefault(f"{x >> s}_{z >> s}", {}).setdefault(L, {})[k] = v
    ver = lambda d: hashlib.sha1("".join(f"{L}/{k}{v}{when[L].get(k, 0)}" for L in sorted(d) for k, v in sorted(d[L].items())).encode()).hexdigest()[:8]
    (OUT / "ix").mkdir(parents=True, exist_ok=True); vs = {k: ver(d) for k, d in parts.items()}
    for k, d in parts.items(): put(OUT / f"ix/{k}.json", dict(v=vs[k], levels=d))
    for p in (OUT / "ix").glob("*.json"):
        if p.stem not in vs: p.unlink()
    top = {L: d for L, d in lv.items() if L >= SPLIT}; put(OUT / "index.json", dict(meta, levels=lv)); put(OUT / "root.json", dict(meta, v=ver(top), split=SPLIT, min=min(lv), parts=vs, levels=top))
if __name__ == "__main__":                 # tilefmt.py convert: shrink tiles of the older layout; tilefmt.py index: write the index again
    import sys
    from concurrent.futures import ProcessPoolExecutor
    if sys.argv[1:] == ["convert"]:
        with ProcessPoolExecutor(8) as ex: print(f"{sum(ex.map(convert, sorted(OUT.glob('*/*.bin')), chunksize=200)) / 1e9:.1f} GB saved")
    if sys.argv[1:] in (["convert"], ["index"]): publish(json.loads((OUT / "index.json").read_text())["levels"])
    else: sys.exit("usage: tilefmt.py convert | index")
