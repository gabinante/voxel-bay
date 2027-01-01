"""Bay-wide colour from the USGS cached imagery basemap (z14, ~7.5 m/px), resampled to the 8 m grid."""
import io, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image
from geo import *
Z = 14; W = 2 * math.pi * 6378137; S = W / 2 ** Z
x0, y0, x1, y1 = merc_bbox(BAY["x0"], BAY["z0"], BAY["size"])
i0, i1 = int((x0 + W / 2) // S), int((x1 + W / 2) // S); j0, j1 = int((W / 2 - y1) // S), int((W / 2 - y0) // S)
if SPEC.get("imagery") == "satellite":
    import globe
    def part(a): i, j = a; return a, globe.satellite(merc_bbox(-HALF + i * 16384, -HALF + j * 16384, 16384), 2048)
    big = np.zeros((16384, 16384, 3), np.uint8)
    with ThreadPoolExecutor(6) as ex:
        for (i, j), v in ex.map(part, [(i, j) for j in range(8) for i in range(8)]): big[j * 2048:(j + 1) * 2048, i * 2048:(i + 1) * 2048] = v
    RAW.mkdir(parents=True, exist_ok=True); np.save(RAW / "bay_rgb.npy", big); print("black", (big.max(-1) == 0).mean()); sys.exit()
D = RAW / "basemap"; D.mkdir(exist_ok=True, parents=True)
def get(a):
    i, j = a; f = D / f"{i}_{j}.jpg"
    for t in range(5):
        if f.exists(): break
        try:
            b = urllib.request.urlopen(f"https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer/tile/{Z}/{j}/{i}", timeout=30).read()
            Image.open(io.BytesIO(b)).load(); f.write_bytes(b)
        except Exception as e: err = e; time.sleep(1 + t)
    if not f.exists(): print("FAILED", i, j, err, flush=True); return None
    return i, j, np.asarray(Image.open(f).convert("RGB"))
jobs = [(i, j) for j in range(j0, j1 + 1) for i in range(i0, i1 + 1)]; print(len(jobs), "tiles", flush=True)
big = np.zeros(((j1 - j0 + 1) * 256, (i1 - i0 + 1) * 256, 3), np.uint8); bad = 0
with ThreadPoolExecutor(12) as ex:
    for r in ex.map(get, jobs):
        if r is None: bad += 1; continue
        i, j, a = r; big[(j - j0) * 256:(j - j0 + 1) * 256, (i - i0) * 256:(i - i0 + 1) * 256] = a
n = BAY["size"] // BAY["cell"]; px = S / 256; c = (np.arange(n) + .5) * BAY["cell"] / K
u = ((x0 + W / 2 + c) / px - i0 * 256).astype(int); v = ((W / 2 - y1 + c) / px - j0 * 256).astype(int)
np.save(RAW / "bay_rgb.npy", big[np.ix_(v, u)]); print("missing", bad); sys.exit(bad > 0)
