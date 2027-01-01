"""Resumable download of USGS 3DEP elevation and NAIP imagery for both grids."""
import sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from geo import *
SF = {**SF, "cell": 2}
SVC = {"dem": ("https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage", dict(format="tiff", pixelType="F32", interpolation="RSP_BilinearInterpolation"), ".tif", 2048),
       "naip": ("https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPImagery/ImageServer/exportImage", dict(format="jpg", compressionQuality="90"), ".jpg", 1024)}
# imagery times out above 1024 px; Bay-wide colour comes from fetch_bay_imagery.py
PXS = {("dem", "sf"): 2048, ("dem", "bay"): 2048, ("naip", "sf"): 1024}
def job(a):
    kind, gname, g, i, j = a
    url, p, ext, _ = SVC[kind]; px = PXS[kind, gname]
    out = RAW / f"{gname}_{kind}_{i}_{j}{ext}"
    if out.exists(): return True
    w = px * g["cell"]
    q = dict(bbox=",".join(map(str, merc_bbox(g["x0"] + i * w, g["z0"] + j * w, w))), bboxSR=3857, imageSR=3857, size=f"{px},{px}", f="image", **p)
    for t in range(5):
        try:
            RAW.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(url + "?" + urllib.parse.urlencode(q), timeout=150) as r: b = r.read()
            if b[:2] not in (b"II", b"MM", b"\xff\xd8"): raise ValueError(b[:120])
            tmp = out.with_suffix(".part"); tmp.write_bytes(b); tmp.rename(out)
            print("ok", out.name, len(b), flush=True); return True
        except Exception as e:
            print("retry", out.name, str(e)[:120], flush=True); time.sleep(3 * (t + 1))
    print("FAILED", out.name, flush=True); return False
kind = sys.argv[1]
if kind == "dem" and SPEC.get("elevation") == "copernicus":
    import globe, numpy as np
    def part(a): i, j = a; return a, globe.elevation(merc_bbox(-HALF + i * 16384, -HALF + j * 16384, 16384), 2048)
    o = np.zeros((16384, 16384), np.float32)
    with ThreadPoolExecutor(6) as ex:
        for (i, j), v in ex.map(part, [(i, j) for j in range(8) for i in range(8)]): o[j * 2048:(j + 1) * 2048, i * 2048:(i + 1) * 2048] = v
    np.save(RAW / "bay_dsm.npy", o); print(f"elevation {o.min():.0f} to {o.max():.0f} m"); sys.exit()
jobs = [(kind, n, g, i, j) for n, g in ((("sf", SF),) if CITY else ()) + (("bay", BAY),) if (kind, n) in PXS for j in range(g["size"] // g["cell"] // PXS[kind, n]) for i in range(g["size"] // g["cell"] // PXS[kind, n])]
with ThreadPoolExecutor(4) as ex: r = list(ex.map(job, jobs))
print(f"{sum(r)}/{len(r)} complete"); sys.exit(0 if all(r) else 1)
