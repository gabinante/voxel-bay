"""Coastlines for the globe: src/assets/coast.dat, from Natural Earth's 1:50 million outlines (public domain).

Little endian: u32 lines, u16 points in each, padding to 4 bytes, then i16 lon, lat of every point, 32767 = 180 degrees.
"""
import json, urllib.request
from pathlib import Path
import numpy as np
u = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_coastline.geojson"; L = []
for f in json.loads(urllib.request.urlopen(u, timeout=90).read())["features"]:
    g = f["geometry"]; L += [np.array(c)[:, :2] for c in (g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]])]
n = np.array([len(c) for c in L], "<u2"); p = np.round(np.concatenate(L) / 180 * 32767).clip(-32767, 32767).astype("<i2")
b = np.uint32(len(L)).tobytes() + n.tobytes(); b += b"\0" * (-len(b) % 4); o = Path(__file__).parents[1] / "src/assets/coast.dat"; o.parent.mkdir(exist_ok=True); o.write_bytes(b + p.tobytes()); print(len(L), "lines", len(p), "points", o.stat().st_size, "bytes")
