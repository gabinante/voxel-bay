"""Clears the aprons of SFO, Oakland and San Jose of the aircraft, jet bridges and vehicles that stood there when the lidar was flown: live ones are drawn instead."""
import functools
import numpy as np, shapely
from scipy import ndimage as ndi
from geo import *
VERSION = 2
def world(g): return shapely.transform(g, lambda c: np.column_stack([(np.radians(c[:, 0]) * 6378137 - CMX) * K, (CMY - np.log(np.tan(np.pi / 4 + np.radians(c[:, 1]) / 2)) * 6378137) * K]))
@functools.lru_cache(1)
def grounds():
    """The airports' outlines in world metres."""
    import duckdb
    g = [shapely.from_wkb(bytes(w)) for w, in duckdb.sql(f"select wkb from '{RAW}/infra.parquet' where class='international_airport'").fetchall()]; return [world(p) for p in g if p.area > 0]
def here(x0, z0, n): b = shapely.box(x0, z0, x0 + n, z0 + n); return [p for p in grounds() if p.intersects(b)]
def mask(g, x0, z0, n):
    from PIL import Image, ImageDraw
    im = Image.new("L", (n, n)); d = ImageDraw.Draw(im); o = [x0, z0]
    for p in shapely.get_parts(np.atleast_1d(g)).ravel():
        if p.geom_type != "Polygon": continue
        d.polygon((shapely.get_coordinates(p.exterior) - o).ravel().tolist(), fill=1); [d.polygon((shapely.get_coordinates(r) - o).ravel().tolist(), fill=0) for r in p.interiors]
    return np.asarray(im) > 0
def clear(top, ground, kind, x0, z0):
    """(top, kind, m2 cleared) with everything loose on the airfields taken away: what is up to 25 m high, not trees, not mapped as
    a building, not on or by a main road, bridge or railway, and not part of something over 25 m across; and floodlight masts."""
    import clean
    n = top.shape[0]; P = here(x0, z0, n)
    if not P: return top, kind, 0
    field = np.zeros((n, n), bool)
    for p in P: field |= mask(p, x0, z0, n)
    h = top.astype(int) - ground; loose = field & (h > 3) & (h < 250) & (kind != 1) & (kind != 5)
    lo, la = lonlat(x0, z0 + n); lo1, la1 = lonlat(x0 + n, z0); D = clean.shapes(); q = D["bt"].query(shapely.box(lo, la, lo1, la1)); R = ways(x0, z0, n)
    if len(q): loose &= ~mask(shapely.union_all(shapely.buffer(world(D["b"][q]), 1.5)), x0, z0, n)
    if R is not None: loose &= ~mask(R, x0, z0, n)
    e = ndi.generate_binary_structure(2, 1); lab, c = ndi.label(loose, np.ones((3, 3)))       # what is mostly foliage is trees; a jet has only specks of it
    loose &= (np.bincount(lab.ravel(), (kind == 3).ravel(), c + 1) < .5 * np.bincount(lab.ravel(), minlength=c + 1))[lab]
    loose &= ~ndi.binary_dilation(ndi.binary_opening(loose, e, 15), e, 6)
    top, kind = top.copy(), kind.copy(); top[loose] = ground[loose]; kind[loose] = 0
    # floodlight masts, which the lidar turns into pillars, go down to what they stand on
    low = ndi.grey_opening(top, size=(7, 7)); lab, c = ndi.label(field & (top.astype(int) - low > 80), np.ones((3, 3))); box = ndi.find_objects(lab)
    slim = np.array([False] + [max(q.stop - q.start for q in s) <= 5 and (top[s] - ground[s])[lab[s] == i + 1].max() > 150 for i, s in enumerate(box)])
    m = ndi.binary_dilation(slim[lab], np.ones((3, 3))) & (top.astype(int) - low > 20); top[m] = low[m]; kind[m & (top - ground < 15)] = 0; return top, kind, int(loose.sum() + m.sum())
_W = None
def ways(x0, z0, n):
    """Main roads, bridges and railways of a window, 14 m to either side."""
    global _W
    if _W is None:
        import duckdb
        r = duckdb.sql(f"select wkb from '{RAW}/streets.parquet' where subtype='rail' or class in ('motorway','trunk','primary','secondary') or cast(flags as varchar) like '%is_bridge%'").fetchall(); _W = shapely.STRtree(world(shapely.from_wkb(np.array([bytes(w) for w, in r], object))))
    q = _W.query(shapely.box(x0, z0, x0 + n, z0 + n)); return shapely.union_all(shapely.buffer(_W.geometries[q], 14)) if len(q) else None
