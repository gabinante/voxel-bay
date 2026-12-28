"""Shared tile encoding and 2x downsampling. See tiles.py for the byte layout."""
import gzip
import numpy as np
from geo import ROOT
OUT = ROOT / "public/tiles"; T = 128
def down(g):
    n, w = g["top"].shape[0] // 2, g["top"].shape[1] // 2
    b = lambda a: a.reshape(n, 2, w, 2, *a.shape[2:])
    t, k = b(g["top"]).astype(np.int32), b(g["kind"])
    mx, mean = t.max((1, 3)), t.sum((1, 3)) // 4
    tall = (k == 2).any((1, 3))
    q = t.transpose(0, 2, 1, 3).reshape(n, w, 4).argmax(-1)[..., None]
    kk = np.take_along_axis(k.transpose(0, 2, 1, 3).reshape(n, w, 4), q, -1)[..., 0]
    kk = np.where((k == 1).sum((1, 3)) >= 2, 1, kk).astype(np.uint8)
    return dict(top=np.where(tall, (mx + mean) // 2, mean).astype(np.int16), kind=kk, rgb=(b(g["rgb"]).astype(np.uint16).sum((1, 3)) // 4).astype(np.uint8))
def collapse(f, L):
    """Merge 1 m floating voxels (ix, iy, iz, r, g, b) down to level L."""
    f = f.copy(); f[:, :3] >>= L
    _, u = np.unique(f[:, 0].astype(np.int64) << 40 | f[:, 2].astype(np.int64) << 16 | f[:, 1], return_index=True); return f[u]
def write(L, tx, tz, top, rgb, kind, f=None):
    """Arrays are 130x130 (1-cell apron). f has tile-local x, z. Returns the [lo, hi] height range in dm."""
    rgb = np.where(((kind == 1) | (kind == 5))[..., None], 0, rgb).astype(np.uint8); nf = 0 if f is None else len(f)
    b = np.uint32(nf).tobytes() + top.astype("<i2").tobytes() + rgb.transpose(2, 0, 1).tobytes() + kind.astype(np.uint8).tobytes(); hi = int(top.max())
    if nf:
        r = np.zeros(nf, [("x", "u1"), ("z", "u1"), ("y", "<u2"), ("c", "u1", 4)])
        r["x"], r["z"], r["y"] = f[:, 0], f[:, 2], f[:, 1]; r["c"][:, :3] = f[:, 3:6]; b += r.tobytes(); hi = max(hi, int(f[:, 1].max() + 1) * (10 << L))
    p = OUT / str(L); p.mkdir(parents=True, exist_ok=True); t = p / f"{tx}_{tz}.part"; t.write_bytes(gzip.compress(b, 5)); t.rename(p / f"{tx}_{tz}.bin")
    return [int(top.min()), hi]
