"""Shared tile encoding and 2x downsampling. See tiles.py for the byte layout."""
import gzip, os, pathlib
import numpy as np
from geo import ROOT
OUT = pathlib.Path(os.environ.get("TILES_OUT", ROOT / "public/tiles")); T = 128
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
def read(p):
    """The columns of a tile: top, rgb, kind. Hanging and detail voxels are left out."""
    b = gzip.decompress(p.read_bytes()); n = 130 * 130; a = lambda t, o, c: np.frombuffer(b, t, c, o)
    return a("<i2", 4, n).reshape(130, 130).copy(), a(np.uint8, 4 + 2 * n, 3 * n).reshape(3, 130, 130).transpose(1, 2, 0).copy(), a(np.uint8, 4 + 5 * n, n).reshape(130, 130).copy()
def floats(p):
    """The hanging voxels of a tile (x, y, z, r, g, b, way)."""
    b = gzip.decompress(p.read_bytes()); r = np.frombuffer(b, [("x", "u1"), ("z", "u1"), ("y", "<u2"), ("c", "u1", 4)], int(np.frombuffer(b, "<u4", 1)[0]), 4 + 6 * 130 * 130)
    return np.column_stack([r["x"], r["y"], r["z"], r["c"]]).astype(np.int32)
def write(L, tx, tz, top, rgb, kind, f=None, d=None):
    """Arrays are 130x130 (1-cell apron). f has tile-local x, z; d is detail (x, z, y, len, r, g, b) in detail units. Returns the [lo, hi] height range in dm."""
    rgb = np.where(((kind == 1) | (kind == 5))[..., None], 0, rgb).astype(np.uint8); nf = 0 if f is None else len(f)
    b = np.uint32(nf).tobytes() + top.astype("<i2").tobytes() + rgb.transpose(2, 0, 1).tobytes() + kind.astype(np.uint8).tobytes(); hi = int(top.max())
    if nf:
        r = np.zeros(nf, [("x", "u1"), ("z", "u1"), ("y", "<u2"), ("c", "u1", 4)])
        r["x"], r["z"], r["y"] = f[:, 0], f[:, 2], f[:, 1]; r["c"][:, :f.shape[1] - 3] = f[:, 3:7]; b += r.tobytes(); hi = max(hi, int(f[:, 1].max() + 1) * int(10 * 2 ** L))
    if d is not None and len(d):
        r = np.zeros(len(d), [("p", "<u4"), ("c", "u1", 4)]); r["p"] = d[:, 0] | d[:, 1] << 10 | np.minimum(d[:, 2], 4095) << 20; r["c"] = d[:, [4, 5, 6, 3]]; b += r.tobytes(); hi = max(hi, int((d[:, 2] + d[:, 3]).max()) * max(10, (10 << L) // 8))
    p = OUT / str(L); p.mkdir(parents=True, exist_ok=True); t = p / f"{tx}_{tz}.part"; q = p / f"{tx}_{tz}.bin"; z = gzip.compress(b, 5, mtime=0)
    if not q.exists() or (o := q.read_bytes())[:4] + bytes(4) + o[8:] != z: t.write_bytes(z); t.rename(q)       # an unchanged tile keeps its time, so nothing built from it is redone
    return [int(top.min()), hi]
