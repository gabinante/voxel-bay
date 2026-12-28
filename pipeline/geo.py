"""Shared grid. World metres: X east, Z south, origin at the quadtree centre.
Web Mercator scaled by cos(lat) so 1 unit is about 1 real metre (under 1% error Bay-wide)."""
import math, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
K = math.cos(math.radians(37.7749))
CMX = -13627872 + 24576 / K
CMY = 4546598 - 8192 / K
HALF = 65536                       # world is 131 km square
BAY = dict(x0=-HALF, z0=-HALF, size=2 * HALF, cell=8)     # 16384^2
SF = dict(x0=-32768, z0=-16384, size=16384, cell=1)       # 16384^2 (rasters are fetched at 2 m)
def merc_bbox(x0, z0, w):
    return (CMX + x0 / K, CMY - (z0 + w) / K, CMX + (x0 + w) / K, CMY - z0 / K)
def lonlat(x, z):
    mx, my = CMX + x / K, CMY - z / K
    return math.degrees(mx / 6378137), math.degrees(2 * math.atan(math.exp(my / 6378137)) - math.pi / 2)
