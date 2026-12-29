"""Resumable download of USGS NAIP Plus aerial photos of San Francisco at 0.5 m, in 512 m squares: data/raw/sf05/{i}_{j}.jpg.
Only where NOAA's (fetch_noaa_imagery.py, run first) have gaps."""
import io, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image
from geo import *
D = RAW / "sf05"; D.mkdir(exist_ok=True); W, PX = 512, 1024; N = SF["size"] // W
U = "https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPPlus/ImageServer/exportImage?"
def get(a):
    i, j = a; f = D / f"{i}_{j}.jpg"
    if f.exists(): return True
    q = dict(bbox=",".join(map(str, merc_bbox(SF["x0"] + i * W, SF["z0"] + j * W, W))), bboxSR=3857, imageSR=3857, size=f"{PX},{PX}", f="image", format="jpg", compressionQuality=90)
    for t in range(6):
        try:
            b = urllib.request.urlopen(U + urllib.parse.urlencode(q), timeout=150).read(); im = Image.open(io.BytesIO(b)); im.load()
            if im.size != (PX, PX): raise ValueError(im.size)
            p = f.with_suffix(".part"); p.write_bytes(b); p.rename(f); return True
        except Exception as e: err = e; time.sleep(4 * (t + 1))
    print("FAILED", i, j, str(err)[:120], flush=True); return False
k = np.load(ROOT / "data/grid/bay.npz")["kind"]; o = [(SF[a] + HALF) // 8 for a in ("z0", "x0")]; w = W // 8
jobs = [(i, j) for j in range(N) for i in range(N) if (k[o[0] + j * w:o[0] + (j + 1) * w, o[1] + i * w:o[1] + (i + 1) * w] != 1).any()]
def gap(a):     # squares the sharper NOAA photos (fetch_noaa_imagery.py) do not fill
    f = RAW / f"noaa05/{a[0]}_{a[1]}.jpg"; return not f.exists() or (np.asarray(Image.open(f)).max(-1) <= 12).mean() > .02
jobs = [a for a in jobs if gap(a)]; print(len(jobs), "squares", flush=True)
ok = 0
with ThreadPoolExecutor(6) as ex:
    for n, r in enumerate(ex.map(get, jobs), 1):
        ok += r
        if n % 25 == 0: print(n, ok, flush=True)
print(f"{ok}/{len(jobs)} complete"); sys.exit(ok < len(jobs))
