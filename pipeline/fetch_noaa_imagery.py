"""0.5 m colour and near-infrared photos (NOAA, August 2022, public domain) on the map's grid.

usage: fetch_noaa_imagery.py [i_j ...]     512 m squares of the San Francisco window; default: all with land
They follow the shoreline, so squares can be partly or wholly empty. data/raw/noaa05/{i}_{j}.jpg has the colour,
{i}_{j}n.jpg the near-infrared, black where there is no photo.
"""
import os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image
from geo import *
os.environ |= dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MULTIRANGE="YES", GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES", GDAL_HTTP_MAX_RETRY="5", GDAL_HTTP_RETRY_DELAY="2", GDAL_HTTP_TIMEOUT="60", VSI_CACHE="TRUE")
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import transform_bounds
from rasterio.vrt import WarpedVRT
from rasterio.transform import from_bounds
U = "https://coastalimagery.blob.core.windows.net/digitalcoast/SanFranciscoCA_RGBN_2022_9784/"
D = RAW / "noaa05"; D.mkdir(exist_ok=True); W, PX = 512, 1024; N = SF["size"] // W
def files():
    f = D / "files.txt"
    if not f.exists(): f.write_text("\n".join(sorted(set(re.findall(r"\d{6}e\d{7}n\.tif", urllib.request.urlopen(U + "index.html", timeout=60).read().decode())))))
    return f.read_text().split()
def get(a):
    i, j = a; out = D / f"{i}_{j}.jpg"
    if out.exists(): return "kept"
    box = merc_bbox(SF["x0"] + i * W, SF["z0"] + j * W, W); w, s, e, n = transform_bounds("EPSG:3857", "EPSG:6339", *box); o = np.zeros((4, PX, PX), np.uint8)
    for f in FILES:
        x, y = int(f[:6]), int(f[7:14])
        if x >= e or x + 3000 <= w or y - 3000 >= n or y <= s: continue      # named by the north-west corner
        for t in range(4):
            try:
                with rasterio.open("/vsicurl/" + U + f) as d, WarpedVRT(d, crs="EPSG:3857", transform=from_bounds(*box, PX, PX), width=PX, height=PX, resampling=Resampling.average) as v: b = v.read(indexes=(1, 2, 3, 4))
                break
            except Exception as e2:
                if t == 3: return f"FAILED {f} {e2!r}"[:200]
                time.sleep(3 * (t + 1))
        m = (b[:3].max(0) > 0) & (o[:3].max(0) == 0); o[:, m] = b[:, m]
    Image.fromarray(o[3]).save(D / f"{i}_{j}n.jpg", quality=88); Image.fromarray(o[:3].transpose(1, 2, 0)).save(out.with_suffix(".part"), "JPEG", quality=92); out.with_suffix(".part").rename(out); return f"{(o[:3].max(0) > 0).mean():.2f}"
FILES = files()
if __name__ == "__main__":
    k = np.load(ROOT / "data/grid/bay.npz")["kind"]; o = [(SF[a] + HALF) // 8 for a in ("z0", "x0")]; w = W // 8; bad = 0
    jobs = [tuple(map(int, a.split("_"))) for a in sys.argv[1:]] or [(i, j) for j in range(N) for i in range(N) if (k[o[0] + j * w:o[0] + (j + 1) * w, o[1] + i * w:o[1] + (i + 1) * w] != 1).any()]
    with ThreadPoolExecutor(8) as ex:
        for n, (a, r) in enumerate(zip(jobs, ex.map(get, jobs)), 1): bad += r.startswith("FAILED"); print(f"{n}/{len(jobs)}", *a, r, flush=True)
    sys.exit(bad > 0)
