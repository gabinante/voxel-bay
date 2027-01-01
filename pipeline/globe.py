"""Readers for open data that covers the whole Earth, and for US aerial photos. All are public files read in place, without keys.

Each takes a Web Mercator box (west, south, east, north) and a size in pixels, and returns an array, row 0 in the north.
elevation   Copernicus DEM GLO-30, 30 m. It is a surface model: see ground() for what is done about roofs and trees
satellite   ESA WorldCover's cloud-free Sentinel-2 composite of 2021, 10 m (CC BY 4.0)
canopy      Meta and WRI tree heights, 1 m grid, whole metres (CC BY 4.0)
naip        USDA NAIP, 0.6 m, red, green, blue and near-infrared, newest first, from Microsoft's Planetary Computer
"""
import functools, json, math, os, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np
os.environ |= dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MULTIRANGE="YES", GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES", GDAL_HTTP_MAX_RETRY="5", GDAL_HTTP_RETRY_DELAY="2", GDAL_HTTP_RETRY_CODES="ALL", GDAL_HTTP_TIMEOUT="60", VSI_CACHE="TRUE", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif")
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import from_bounds
from rasterio.vrt import WarpedVRT
from rasterio.windows import Window
R = 6378137; WORLD = 2 * math.pi * R
def degrees(box): f = lambda y: math.degrees(2 * math.atan(math.exp(y / R)) - math.pi / 2); return math.degrees(box[0] / R), f(box[1]), math.degrees(box[2] / R), f(box[3])
def warp(url, box, n, how, bands=(1,), nodata=None, tries=6):
    """One file resampled onto the box, or None where there is no such file: open sea, mostly."""
    for t in range(tries):                  # GDAL remembers a failed read, so further tries go round its cache
        try:
            with rasterio.Env(**({"CPL_VSIL_CURL_NON_CACHED": "/vsicurl/"} if t else {})), rasterio.open("/vsicurl/" + url) as d,       WarpedVRT(d, crs="EPSG:3857", transform=from_bounds(*box, n, n), width=n, height=n, resampling=how, src_nodata=nodata, nodata=nodata) as v: return v.read(indexes=bands)
        except rasterio.errors.RasterioIOError as e:
            if "404" in str(e) or "not recognized" in str(e) or "does not exist" in str(e): return None
            if t == tries - 1: raise
            time.sleep(3 * (t + 1))
def name(la, lo, w=3): return f"{'N' if la >= 0 else 'S'}{abs(la):02d}", f"{'E' if lo >= 0 else 'W'}{abs(lo):03d}"
def squares(box): w, s, e, n = degrees(box); return [(la, lo) for la in range(math.floor(s), math.floor(n) + 1) for lo in range(math.floor(w), math.floor(e) + 1)]
def elevation(box, n):
    """Metres; 0 over the sea."""
    o = np.zeros((n, n), np.float32)
    for la, lo in squares(box):
        a, b = name(la, lo); f = f"Copernicus_DSM_COG_10_{a}_00_{b}_00_DEM"; v = warp(f"https://copernicus-dem-30m.s3.amazonaws.com/{f}/{f}.tif", box, n, Resampling.cubic, nodata=-9999)
        if v is not None: m = v[0] > -9000; o[m] = v[0][m]
    return o
def ground(dsm, up, cell):
    """Bare earth guessed from a surface model: where buildings or trees stand (up), the surface around them instead."""
    from scipy import ndimage as ndi
    k = max(int(240 / cell) | 1, 3); low = ndi.uniform_filter(ndi.grey_opening(dsm, size=(k, k)), k); near = ndi.binary_dilation(up, iterations=max(int(30 / cell), 1)); w = ndi.uniform_filter(near.astype(np.float32), max(int(60 / cell) | 1, 3))
    return np.where(dsm - low < 45, dsm + np.minimum(low - dsm, 0) * w, dsm)         # over 45 m is a hill, not a house
def satellite(box, n):
    """Colour, as uint8."""
    o = np.zeros((3, n, n), np.float32)
    for la, lo in squares(box):
        a, b = name(la, lo); v = warp(f"https://esa-worldcover-s2.s3.eu-central-1.amazonaws.com/rgbnir/2021/{a}/ESA_WorldCover_10m_2021_v200_{a}{b}_S2RGBNIR.tif", box, n, Resampling.bilinear, (1, 2, 3), 0)
        if v is not None: m = v.max(0) > 0; o[:, m] = v[:, m]
    return (255 * np.clip(o / 3200, 0, 1) ** (1 / 1.7)).astype(np.uint8).transpose(1, 2, 0)
CHM = "https://dataforgood-fb-data.s3.amazonaws.com/forests/v1/alsgedi_global_v6_float/chm/"; Q = WORLD / 512
def quads(box): return [(i, j) for j in range(int((WORLD / 2 - box[3]) // Q), int((WORLD / 2 - box[1]) // Q) + 1) for i in range(int((box[0] + WORLD / 2) // Q), int((box[2] + WORLD / 2) // Q) + 1)]
def quadkey(i, j): return "".join(str((i >> b & 1) + 2 * (j >> b & 1)) for b in range(8, -1, -1))
def canopy(box, n):
    """Tree heights in metres, 0 where there are none or no data."""
    o = np.zeros((n, n), np.uint8)
    for i, j in quads(box):
        v = warp(f"{CHM}{quadkey(i, j)}.tif", box, n, Resampling.nearest)
        if v is not None: o = np.maximum(o, np.where(v[0] < 120, v[0], 0))
    return o
def canopy_coarse(box, n, threads=48):
    """The same, much coarser than the files. They are stored line by line with no overviews, so only one line per row is read."""
    import threading
    o = np.zeros((n, n), np.uint8); px = Q / 65536; ys = box[3] - (np.arange(n) + .5) * (box[3] - box[1]) / n; xs = box[0] + (np.arange(n + 1)) * (box[2] - box[0]) / n
    for i, j in quads(box):
        u = f"/vsicurl/{CHM}{quadkey(i, j)}.tif"; north, west = WORLD / 2 - j * Q, i * Q - WORLD / 2; rows = [r for r in range(n) if north - Q < ys[r] < north]; c = np.clip((xs - west) / px, 0, 65536).astype(int); k = np.flatnonzero(c[1:] > c[:-1]); mine = threading.local()
        try: rasterio.open(u).close()
        except rasterio.errors.RasterioIOError: continue
        def one(r):
            for t in range(5):
                try:
                    if not hasattr(mine, "d"): mine.d = rasterio.open(u)
                    v = mine.d.read(1, window=Window(0, min(int((north - ys[r]) / px), 65535), 65536, 1))[0].astype(np.float32); break
                except rasterio.errors.RasterioError:
                    if t == 4: raise
                    del mine.d; time.sleep(1 + t)
            v[v > 120] = 0; s = np.r_[0, np.cumsum(v)]; o[r, k] = np.round((s[c[k + 1]] - s[c[k]]) / (c[k + 1] - c[k]))
        with ThreadPoolExecutor(threads) as ex: list(ex.map(one, rows))
        print("canopy", quadkey(i, j), len(rows), "lines", flush=True)
    return o
PC = "https://planetarycomputer.microsoft.com/api/"
def ask(u, d=None):
    for t in range(6):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(u, d and json.dumps(d).encode(), {"Content-Type": "application/json", "User-Agent": "voxel-map"}), timeout=60))
        except OSError:
            if t == 5: raise
            time.sleep(3 * (t + 1))
_token = [0, ""]
def token():
    if time.time() > _token[0]: _token[:] = time.time() + 1500, ask(PC + "sas/v1/token/naip")["token"]
    return _token[1]
def naip_list(box):
    """Photos that touch the box: [(west, south, east, north, date, url)], newest first."""
    w, s, e, n = degrees(box); o = []; r = ask(PC + "stac/v1/search", dict(collections=["naip"], bbox=[w, s, e, n], limit=250, datetime="2016-01-01/2035-01-01"))
    while True:
        o += [(*f["bbox"], f["properties"]["datetime"][:10], f["assets"]["image"]["href"]) for f in r["features"]]; nxt = next((l for l in r.get("links", []) if l["rel"] == "next"), None)
        if not nxt: break
        r = ask(nxt["href"], nxt.get("body"))
    return sorted(o, key=lambda a: a[4], reverse=True)
def naip(box, n, files):
    """Red, green, blue, near-infrared (4, n, n); 0 where there is none."""
    w, s, e, nn = degrees(box); o = np.zeros((4, n, n), np.uint8)
    for a, b, c, d, _, u in files:
        if a >= e or c <= w or b >= nn or d <= s: continue
        v = warp(u + "?" + token(), box, n, Resampling.average, (1, 2, 3, 4))
        if v is not None: m = (v[:3].max(0) > 0) & (o[:3].max(0) == 0); o[:, m] = v[:, m]
        if (o[:3].max(0) > 0).mean() > .999: break
    return o
