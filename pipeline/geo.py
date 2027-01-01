"""The grid of one region. World metres: X east, Z south, origin at the region's centre.
Web Mercator scaled by cos(lat) so 1 unit is about 1 real metre (under 1.5% error across a region, below 60 degrees).

A region is a 131 km square described by regions/<id>.json (see world.py). Every script works on the one named by the
environment variable VOXEL_REGION, by default the Bay Area. VOXEL_DATA and VOXEL_TILES move the working files and the
finished tiles to another disk."""
import json, math, os, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
REGION = os.environ.get("VOXEL_REGION", "bay")
SPEC = json.loads((ROOT / "regions" / f"{REGION}.json").read_text())
STORE, TILES = pathlib.Path(os.environ.get("VOXEL_DATA", ROOT / "data")), pathlib.Path(os.environ.get("VOXEL_TILES", ROOT / "public"))
if SPEC.get("stored") == "root": DATA, TILES = STORE, TILES / "tiles"            # the Bay Area, which was here before there were regions
else: DATA, TILES = STORE / "regions" / REGION, TILES / "regions" / REGION / "tiles"
if "TILES_OUT" in os.environ: TILES = pathlib.Path(os.environ["TILES_OUT"])
RAW = DATA / "raw"
K = math.cos(math.radians(SPEC["lat0"])); CMX, CMY = SPEC["cmx"], SPEC["cmy"]
BASE = SPEC.get("base", 0)         # metres above sea level of height 0: heights are int16 decimetres, which reach 3276 m
FLOOR = float(os.environ.get("VOXEL_MIN_FREE_GB", 25)) * 1e9      # downloads stop when the disk has less than this
WORKERS = int(os.environ.get("VOXEL_WORKERS", 4))                  # processes for the heavy steps, which take up to 2.5 GB each
HALF = 65536                       # world is 131 km square
BAY = dict(x0=-HALF, z0=-HALF, size=2 * HALF, cell=8)     # 16384^2: the whole region, coarse
# A square with its own survey on disk (San Francisco). Other regions have none: SF is then an empty window off the map.
CITY = "window" in SPEC
SF = dict(SPEC["window"], cell=1) if CITY else dict(x0=-8 * HALF, z0=-8 * HALF, size=0, cell=1)
def merc(lon, lat): return math.radians(lon) * 6378137, math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * 6378137
def merc_bbox(x0, z0, w):
    return (CMX + x0 / K, CMY - (z0 + w) / K, CMX + (x0 + w) / K, CMY - z0 / K)
def lonlat(x, z):
    mx, my = CMX + x / K, CMY - z / K
    return math.degrees(mx / 6378137), math.degrees(2 * math.atan(math.exp(my / 6378137)) - math.pi / 2)
def mapped_height(height, floors):
    """Building heights from the map in metres, NaN where it has none. A height no such number of floors could fill is a slip of the pen."""
    import numpy as np
    f = np.isfinite(floors) & (floors > 0); bad = f & np.isfinite(height) & (height > floors * 12 + 60) | (height > 1000)
    return np.where(np.isfinite(height) & ~bad, height, np.where(f, floors * 3.3, np.nan))
