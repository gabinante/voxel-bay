"""Turn raw lidar / DEM / imagery / footprints into full-resolution grids.

usage: voxelize.py sf | bay   (bay: the whole region at 8 m; sf: San Francisco at 1 m)
Writes data/grid/{name}.npz with
  ground, top : int16 decimetres (NAVD88)
  rgb         : uint8 x3
  kind        : 0 ground, 1 water, 2 building, 3 vegetation, 4 other structure
and, for sf, data/grid/sf_float.npy: rows (ix, iy, iz, r, g, b), 1 m voxels hanging
over water (bridge decks, towers, cables), which a heightfield cannot represent.
"""
import json, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from PIL import Image
import tifffile
from scipy import ndimage as ndi
from geo import *

OUT = DATA / "grid"; OUT.mkdir(exist_ok=True, parents=True)

def mosaic(name, g, kind):
    n = g["size"] // max(g["cell"], 2)
    a = np.zeros((n, n, 3), np.uint8) if kind == "naip" else np.zeros((n, n), np.float32)
    px = 1024 if kind == "naip" else 2048
    for j in range(n // px):
        for i in range(n // px):
            f = RAW / f"{name}_{kind}_{i}_{j}{'.jpg' if kind == 'naip' else '.tif'}"
            t = np.asarray(Image.open(f).convert("RGB")) if kind == "naip" else tifffile.imread(f)
            a[j*px:(j+1)*px, i*px:(i+1)*px] = t
    if kind == "dem": a[~np.isfinite(a) | (a < SPEC.get("low", -100)) | (a > 9000)] = BASE; a -= BASE   # nodata is open ocean
    if g["cell"] == 1: a = np.array(Image.fromarray(a).resize((2 * n, 2 * n), Image.BILINEAR))
    return a

def raster(geo, vals, g, cell, holes=False):
    """Paint polygons (lon/lat) into an integer grid, in the order given."""
    import shapely
    from PIL import ImageDraw
    n = g["size"] // cell; im = Image.new("I;16", (n, n)); d = ImageDraw.Draw(im)
    parts, pi = shapely.get_parts(geo, return_index=True); vals = np.asarray(vals)[pi]
    def xy(r):
        c = shapely.get_coordinates(r)
        x = ((np.radians(c[:, 0]) * 6378137 - CMX) * K - g["x0"]) / cell
        y = ((CMY - np.log(np.tan(np.pi / 4 + np.radians(c[:, 1]) / 2)) * 6378137) * K - g["z0"]) / cell
        return np.column_stack([x, y]).ravel().tolist() if len(c) > 2 else None
    for q, v in zip(parts, vals.tolist()):
        e = xy(shapely.get_exterior_ring(q))
        if e: d.polygon(e, fill=int(v))
        if holes:
            for h in range(shapely.get_num_interior_rings(q)):
                e = xy(shapely.get_interior_ring(q, h))
                if e: d.polygon(e, fill=0)
    return np.asarray(im)

def load(name, cols, g):
    import duckdb, shapely
    r = duckdb.sql(f"select {cols}, wkb from '{RAW}/{name}.parquet'").fetchnumpy()
    geo = shapely.from_wkb([bytes(b) for b in r.pop("wkb")])
    lo0, la1 = lonlat(g["x0"], g["z0"]); lo1, la0 = lonlat(g["x0"] + g["size"], g["z0"] + g["size"])
    b = shapely.bounds(geo); m = (b[:, 0] < lo1) & (b[:, 2] > lo0) & (b[:, 1] < la1) & (b[:, 3] > la0)
    return {k: v[m] for k, v in r.items()}, geo[m]

def water_mask(g):
    import shapely
    r, geo = load("water", "class", g)
    m = np.asarray(r["class"]) != "swimming_pool"; geo = geo[m]
    geo = geo[np.argsort(-shapely.area(geo))]
    return raster(geo, np.ones(len(geo)), g, g["cell"], holes=True) > 0

# Open lattice towers: kept as true 3D voxels. The survey labels Sutro's upper half "noise".
LATTICE = [(-122.4528, 37.7552, 45, 556)]     # lon, lat, radius m, top m
def in_lattice(x, z):
    m = np.zeros(len(x), bool)
    for lo, la, r, _ in LATTICE:
        X = (np.radians(lo) * 6378137 - CMX) * K - SF["x0"]; Z = (CMY - np.log(np.tan(np.pi / 4 + np.radians(la) / 2)) * 6378137) * K - SF["z0"]
        m |= np.hypot(x - X, z - Z) < r
    return m

def read_node(k):
    import laspy
    p = laspy.read(RAW / f"lidar/{k}.laz")
    c = np.asarray(p.classification)
    x = (np.asarray(p.x) - CMX) * K - SF["x0"]; z = (CMY - np.asarray(p.y)) * K - SF["z0"]
    h = np.asarray(p.z)
    lat = in_lattice(x, z)
    ok = (((c != 7) & (c != 18)) | (lat & (h < LATTICE[0][3]))) & (x >= 0) & (z >= 0) & (x < SF["size"]) & (z < SF["size"]) & (h > -5) & (h < 600)
    n = SF["size"] // SF["cell"]
    idx = z[ok].astype(np.int64) * n + x[ok].astype(np.int64)
    return idx, (h[ok] * 10).astype(np.int16), lat[ok]

def match_colour(rgb, ref):
    """Shift the sharp SF imagery onto the Bay basemap's palette so there is no seam between them."""
    k = rgb.shape[0] // ref.shape[0]; small = rgb[k // 2::k, k // 2::k]; out = np.empty_like(rgb); q = np.linspace(0, 100, 65)
    land = small.astype(int).sum(-1) > 60
    for c in range(3):
        lut = np.interp(np.arange(256), np.maximum.accumulate(np.percentile(small[..., c][land], q) + q * 1e-6), np.percentile(ref[..., c][land], q))
        out[..., c] = lut.astype(np.uint8)[rgb[..., c]]
    return out

def sf():
    g = SF; n = g["size"] // g["cell"]
    ground, rgb = mosaic("sf", g, "dem"), mosaic("sf", g, "naip")
    water = water_mask(g); sea = water & (ground < 3.5); ground[sea] = 0
    # The survey has no building class, so footprints label what the lidar measured.
    _, geo = load("buildings", "height", g)
    foot = raster(geo, np.ones(len(geo)), g, 1) > 0
    sea &= ~foot; water &= ~foot                       # buildings on piers are solid, not floating
    gdm = (ground * 10).astype(np.int16).ravel()
    nodes = list(json.loads((RAW / "lidar/nodes.json").read_text()))
    top = np.full(n * n, -9999, np.int16)
    seen = np.zeros(n * n, bool); fidx, fh = [], []
    wr = sea.ravel()
    with ProcessPoolExecutor(12) as ex:
        for m, (i, h, lat) in enumerate(ex.map(read_node, nodes, chunksize=8), 1):
            fl = (wr[i] & (h > 26))| (lat & (h - gdm[i] > 250))     # above any tide, or in a lattice tower
            fidx.append(i[fl]); fh.append(h[fl])
            i, h = i[~fl], h[~fl]
            np.maximum.at(top, i, h); seen[i] = True
            if m % 2500 == 0: print(m, len(nodes), flush=True)
    top = np.where(seen, top, gdm).reshape(n, n)
    # Survey footprint in 64 m blocks: outside it the tile builder falls back to the Bay grid.
    blk = seen.reshape(n // 64, 64, n // 64, 64).any((1, 3))
    cover = ndi.binary_erosion(ndi.binary_closing(blk, iterations=4), iterations=1)
    # Thinned points leave pinholes in roofs: fill each from its measured neighbours.
    have = seen.reshape(n, n)
    for _ in range(3):
        w = ndi.uniform_filter(have.astype(np.float32), 3); a = ndi.uniform_filter(np.where(have, top, 0).astype(np.float32), 3)
        fill = ~have & (w > .3); top[fill] = (a[fill] / w[fill]).astype(np.int16); have = have | fill
    print(f"cells measured {seen.mean():.3f}, after filling {have.mean():.3f}", flush=True); del have, w, a, fill
    # Birds and stray returns: isolated spikes well above every neighbour.
    ring = np.ones((3, 3), bool); ring[1, 1] = False
    nb = ndi.maximum_filter(top, footprint=ring)
    top = np.where(top > nb + 150, nb, top)
    G = gdm.reshape(n, n); top = np.maximum(top, G)
    dh = top - G
    r, gg, b = (rgb[..., i].astype(np.int16) for i in range(3))
    green = (2 * gg - r - b) > 8
    kind = np.zeros((n, n), np.uint8)
    kind[dh > 20] = 4
    kind[(dh > 20) & green] = 3
    kind[foot & (dh > 20)] = 2
    kind[water & (dh < 20)] = 5                       # lakes and ponds, at their own elevation
    kind[sea & (dh < 20)] = 1
    flat = (kind == 1) | (kind == 5); top[flat] = G[flat]
    print("kinds", np.bincount(kind.ravel()))
    fidx, fh = np.concatenate(fidx), np.concatenate(fh)
    key = np.unique(fidx * 700 + np.clip(fh // 10, 0, 699))
    cell, iy = key // 700, key % 700
    iz, ix = cell // n, cell % n
    ref = np.load(RAW / "bay_rgb.npy"); ox, oz = (SF["x0"] + HALF) // 8, (SF["z0"] + HALF) // 8; m = SF["size"] // 8
    ref = ref[oz:oz + m, ox:ox + m]; rgb = match_colour(rgb, ref)
    hole = rgb.astype(np.uint16).sum(-1) < 40          # no-data strips along the bridges
    rgb[hole] = ref.repeat(8, 0).repeat(8, 1)[hole]
    # Keep only dense structures; single returns over water are birds and noise.
    occ = np.zeros((n, n), np.int32); np.add.at(occ, (iz, ix), 1)
    keep = ndi.uniform_filter(occ.astype(np.float32), 9)[iz, ix] * 81 >= 6
    ix, iy, iz = ix[keep], iy[keep], iz[keep]
    lab, cnt = ndi.label(ndi.binary_dilation(np.bincount(iz * n + ix, minlength=n * n).reshape(n, n) > 0, iterations=2))
    big = np.bincount(lab[iz, ix], minlength=cnt + 1) >= 150; keep = big[lab[iz, ix]]; del lab
    ix, iy, iz = ix[keep], iy[keep], iz[keep]
    col = rgb[iz, ix].astype(np.int32)
    col[col.sum(1) < 210] = (150, 154, 158)          # imagery has no data under the Bay Bridge
    gate = (ix > 2950) & (ix < 3450) & (iz > 1500) & (iz < 3500) & sea[iz, ix]                            # Golden Gate Bridge
    col[gate] = (168, 88, 66)                        # International Orange, weathered
    col[~sea[iz, ix]] = (176, 112, 104)                # Sutro Tower, red and white from a distance
    gate_map = np.zeros((n, n), bool); gate_map[iz[gate], ix[gate]] = True
    near = ndi.binary_dilation(gate_map[:, :5200], iterations=14) & (((dh[:, :5200] > 120) & np.isin(kind[:, :5200], (2, 4))) | (dh[:, :5200] > 600))
    rgb[:, :5200][near] = (168, 88, 66)              # tower legs and approaches that stand on land
    np.save(OUT / "sf_float.npy", np.column_stack([ix, iy, iz, col]).astype(np.int32))
    print("floating voxels", len(ix))
    np.savez(OUT / "sf.npz", ground=G, top=top.astype(np.int16), rgb=rgb, kind=kind, cover=cover)

def bay():
    import shapely
    g = BAY; n = g["size"] // g["cell"]
    rgb = np.load(RAW / "bay_rgb.npy"); dsm = RAW / "bay_dsm.npy"; ground = np.load(dsm) - BASE if dsm.exists() else mosaic("bay", g, "dem")
    if ground.max() > 3270 or ground.min() < -990: sys.exit(f"heights {ground.min():.0f} to {ground.max():.0f} m do not fit; set \"base\" in regions/{REGION}.json to about {ground.min() + BASE + 900:.0f}")
    rows, geo = load("buildings", "height, num_floors", g)
    hgt, fl = (np.ma.filled(rows[k].astype(float), np.nan) for k in ("height", "num_floors"))
    h = mapped_height(hgt, fl)
    area = shapely.area(geo) * (111319 * K) * 111319
    h = np.where(np.isfinite(h), h, np.where(area > 1500, 9.0, 5.5)).clip(2.5, 330)
    print("buildings", len(geo), "with height", int(np.isfinite(hgt).sum()), flush=True)
    # Rasterise at 4 m then average, so small houses keep their real massing at 8 m.
    o = np.argsort(h); im = raster(geo[o], h[o] * 10, g, 4)
    b = np.asarray(im).astype(np.float32).reshape(n, 2, n, 2)
    cover = (b > 0).mean((1, 3)); mean = b.sum((1, 3)) / np.maximum((b > 0).sum((1, 3)), 1)
    built = cover >= 0.5
    water = water_mask(g); tree = np.load(RAW / "canopy8.npy").astype(np.float32) if (RAW / "canopy8.npy").exists() else None
    if dsm.exists():
        import globe
        ground = globe.ground(ground, (cover > .2) | (tree >= 3 if tree is not None else False), g["cell"]).astype(np.float32)
    sea = water & (ground < 3.5) & SPEC.get("sea", True); ground[sea] = 0; built &= ~sea
    G = (ground * 10).astype(np.int16)
    top = G + np.where(built, mean, 0).astype(np.int16)
    kind = np.zeros((n, n), np.uint8); kind[water] = 5; kind[built] = 2; kind[sea] = 1
    if tree is not None: t = (kind == 0) & (tree >= 3); top[t] += (tree[t] * 10).astype(np.int16); kind[t] = 3       # satellite tree heights, where there is no lidar
    print("kinds", np.bincount(kind.ravel()))
    np.savez(OUT / "bay.npz", ground=G, top=top, rgb=rgb, kind=kind)

if __name__ == "__main__":
    Image.MAX_IMAGE_PIXELS = None
    {"sf": sf, "bay": bay}[sys.argv[1]]()
