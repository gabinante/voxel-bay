"""1 m voxels, streamed from USGS lidar: in the Bay Area the built-up East Bay, South Bay and Peninsula, elsewhere what
the region's "detail" asks for. Where there is no lidar, map outlines and satellite tree heights stand on coarse ground.

usage: hires.py plan | test LON LAT | run
Works in 4096 m super-blocks. Raw points are discarded; results land in data/grid/hires (resumable) and tiles
for levels 0-2 are written directly. Run tiles.py afterwards to rebuild the coarser levels and the index.
"""
import io, itertools, json, shutil, sys, time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
import numpy as np, shapely
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from geo import *
import tilefmt
SB, BL, M = 4096, 1024, 16                # super-block, block, margin (m)
HI = DATA / "grid/hires"; EPT = RAW / "ept"; IMG = RAW / "basemap16"
S3 = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public/"
SETS = SPEC.get("lidar", [])              # surveys, newest first; world.py survey finds them
LEAN = 3.5                                # returns per m2 after which to look no deeper away from towns, which ends at 5 to 10. Forest has 20 to 50
TOWN = 8                                  # the same in towns. fine.py reads all there is, for 0.5 m
EAST = [(-122.09, 37.455), (-122.13, 37.52), (-122.20, 37.62), (-122.29, 37.72), (-122.36, 37.80), (-122.345, 37.86), (-122.44, 37.925), (-122.44, 37.985), (-122.33, 38.03), (-122.25, 38.075), (-122.13, 38.045), (-121.95, 38.07), (-121.70, 38.045), (-121.55, 38.03), (-121.55, 37.60), (-121.80, 37.45)]
SOUTH = [(-122.215, 37.43), (-122.165, 37.475), (-122.09, 37.47), (-121.93, 37.485), (-121.80, 37.46), (-121.55, 37.30), (-121.50, 37.08), (-121.80, 37.08), (-122.02, 37.20), (-122.12, 37.28), (-122.21, 37.36)]
PENINSULA = [(-122.53, 37.71), (-122.37, 37.71), (-122.35, 37.63), (-122.33, 37.60), (-122.235, 37.59), (-122.09, 37.475), (-122.16, 37.40), (-122.25, 37.42), (-122.31, 37.48), (-122.41, 37.555), (-122.53, 37.56)]
SFO = [(-122.405, 37.633), (-122.378, 37.637), (-122.352, 37.617), (-122.355, 37.601), (-122.375, 37.598), (-122.405, 37.608)]      # runways have too few buildings to be picked
CALTRAIN = [(-122.4018, 37.7075), (-122.4050, 37.6555), (-122.4120, 37.6310), (-122.3868, 37.5997), (-122.3450, 37.5797), (-122.3237, 37.5679), (-122.2973, 37.5378), (-122.2760, 37.5206), (-122.2600, 37.5075), (-122.2319, 37.4854), (-122.1822, 37.4548), (-122.1650, 37.4433)]
BRIDGES = [[(-122.272, 37.567), (-122.13, 37.627)], [(-122.142, 37.488), (-122.075, 37.529)], [(-122.485, 37.944), (-122.395, 37.927)], [(-122.227, 38.07), (-122.225, 38.05)], [(-122.127, 38.052), (-122.12, 38.03)], [(-122.36, 37.815), (-122.30, 37.827)], [(-121.752, 38.035), (-121.75, 38.012)]]
_pool = None
def get(u, tries=10):
    global _pool
    import urllib3, certifi
    if _pool is None: _pool = urllib3.PoolManager(num_pools=4, maxsize=24, ca_certs=certifi.where(), timeout=40)
    for t in range(tries):
        try:
            r = _pool.request("GET", u, retries=False)
            if r.status == 200: return r.data
            if r.status in (403, 404): return None
        except Exception: pass
        time.sleep(min(20, 1 + 2 * t))
    raise RuntimeError("gave up on " + u)
def world(lon, lat): return (math.radians(lon) * 6378137 - CMX) * K, (CMY - math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * 6378137) * K
OAK = [(-122.257, 37.744), (-122.187, 37.744), (-122.187, 37.692), (-122.257, 37.692)]
TIPS = [(-122.286, 37.7655), (-122.255, 37.738)]      # built-up ends of Alameda that are mostly water
INFILL = [(-122.345, 37.69, -122.18, 37.85), (-122.46, 37.56, -122.23, 37.72)]      # around Oakland and down the Peninsula: ports, shores and parks between built-up blocks
def named(names):
    """Outline, in world metres, of places from the map data: counties, cities and so on."""
    import duckdb
    r = duckdb.sql(f"select name, wkb from '{RAW}/areas.parquet'").fetchall(); miss = set(names) - {a for a, _ in r}
    if miss: raise SystemExit(f"no outline called {sorted(miss)} in areas.parquet")
    return shapely.union_all([shapely.make_valid(shapely.transform(shapely.from_wkb(bytes(w)), lambda c: np.array([world(*p) for p in c]))) for a, w in r if a in names])
def wanted(d, built, land, boxes):
    """Blocks a detail rule asks for. within: place names; polygons: lon, lat rings; all: every block with land, or else
    only the built-up ones, where buildings cover over `built` of the ground, and those between them."""
    A = ([named(d["within"])] if d.get("within") else []) + [shapely.Polygon([world(*p) for p in P]) for P in d.get("polygons", [])]; inside = shapely.intersects(boxes, shapely.union_all(A)) if A else np.ones(land.shape, bool)
    return inside & land if d.get("all") else ndi.binary_closing((built > d.get("built", .05)) & inside, np.ones((3, 3))) & inside & land
def spread():
    """Of every 1024 m block of the region: the share under buildings, whether it has land, and its square."""
    kind = np.load(DATA / "grid/bay.npz")["kind"]; n = 2 * HALF // BL; k = BL // 8; q = kind.reshape(n, k, n, k); x, z = np.meshgrid(np.arange(n) * BL - HALF, np.arange(n) * BL - HALF)
    return (q == 2).mean((1, 3)), (~np.isin(q, (1, 5))).mean((1, 3)) > .01, shapely.box(x, z, x + BL, z + BL)
def grouped(pick):
    out = {}
    for j, i in np.argwhere(pick): x, z = -HALF + i * BL, -HALF + j * BL; out.setdefault((int(x // SB * SB), int(z // SB * SB)), []).append((int(x), int(z)))
    return out
def plan():
    """Blocks to refine: {super-block origin: [block origins]}."""
    if REGION != "bay": return grouped(wanted(SPEC.get("detail", {}), *spread()))
    kind = np.load(DATA / "grid/bay.npz")["kind"]; n = 2 * HALF // BL; k = BL // 8
    built = (kind == 2).reshape(n, k, n, k).mean((1, 3)); dry = (kind != 1).reshape(n, k, n, k).mean((1, 3)); land, some = dry > 0, dry > .1
    c = np.array([[[-HALF + (i + .5) * BL, -HALF + (j + .5) * BL] for i in range(n)] for j in range(n)])
    area = shapely.union_all([shapely.Polygon([world(*p) for p in P]) for P in (EAST, SOUTH, PENINSULA)])
    inside = shapely.contains_xy(area, c[..., 0], c[..., 1])
    pick = ndi.binary_closing((built > .05) & inside, np.ones((3, 3))) & inside & land
    boxes = shapely.box(c[..., 0] - BL / 2, c[..., 1] - BL / 2, c[..., 0] + BL / 2, c[..., 1] + BL / 2)
    pick |= shapely.intersects(boxes, shapely.Polygon([world(*p) for p in SFO])) | (shapely.intersects(boxes, shapely.LineString([world(*p) for p in CALTRAIN]).buffer(60)) & land)
    pick |= shapely.intersects(boxes, shapely.Polygon([world(*p) for p in OAK])) & some
    for B in BRIDGES: pick |= shapely.intersects(boxes, shapely.LineString([world(*p) for p in B]).buffer(150))
    sf = (c[..., 0] > SF["x0"]) & (c[..., 0] < SF["x0"] + SF["size"]) & (c[..., 1] > SF["z0"]) & (c[..., 1] < SF["z0"] + SF["size"]); pick &= ~sf
    near = sum(np.roll(pick | sf, (a, b), (0, 1)).astype(int) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b)
    for a, b, c1, d in INFILL: x0, z0 = world(a, d); x1, z1 = world(c1, b); pick |= (dry > .02) & ~sf & (near >= 4 - (dry < .1)) & (c[..., 0] > x0) & (c[..., 0] < x1) & (c[..., 1] > z0) & (c[..., 1] < z1)
    pick |= shapely.intersects(boxes, shapely.MultiPoint([world(*p) for p in TIPS]))
    return grouped(pick)
def half():
    """Blocks to draw at 0.5 m as well (fine.py), as the region's detail.half asks."""
    d = SPEC.get("detail", {}).get("half"); return [] if CITY or not d or not SETS else [b for v in grouped(wanted(d, *spread())).values() for b in v]
class Ept:
    def __init__(s, name, finest=1.1):
        s.name = name; d = EPT / name; d.mkdir(parents=True, exist_ok=True); s.dir = d; s.h = {}; e = json.loads(s.cached("ept.json", "ept.json")); s.b = e["bounds"]; s.size = s.b[3] - s.b[0]
        s.depth = next(q for q in range(20) if s.size * K / e["span"] / 2 ** q <= finest)
    def cached(s, f, path):
        p = s.dir / f
        if not p.exists():
            b = get(S3 + s.name + "/" + path); t = p.with_suffix(f".{time.time_ns()}"); t.write_bytes(b); t.rename(p)
        return p.read_bytes()
    def nodes(s, hit, lean=None):
        """Occupied node keys whose footprint passes hit(x0, z0, x1, z1) in world metres. lean(...) gives the returns per m2 after which to look no deeper there."""
        out = []; todo = ["0-0-0-0"]; s.h.update(json.loads(s.cached("0-0-0-0.json", "ept-hierarchy/0-0-0-0.json"))); had = {}
        for d in range(s.depth + 1):
            nxt = []; w = s.size / 2 ** d; here = {}
            for k in todo:
                v = s.h.get(k)
                if v is None: continue
                _, x, y, z = map(int, k.split("-")); mx, my = s.b[0] + x * w, s.b[1] + y * w; q = (mx - CMX) * K, (CMY - my - w) * K, (mx + w - CMX) * K, (CMY - my) * K
                if not hit(*q): continue
                if v == -1: s.h.update(json.loads(s.cached(f"{k}.json", f"ept-hierarchy/{k}.json"))); v = s.h.get(k, 0)
                if v > 0: out.append(k)
                here[x, y] = here.get((x, y), 0) + max(v, 0); nxt.append((x, y, z, q))
            had = {(x, y): had.get((x // 2, y // 2), 0) + v / (w * K) ** 2 for (x, y), v in here.items()}
            todo = [f"{d+1}-{2*x+a}-{2*y+b}-{2*z+c}" for x, y, z, q in nxt if not (lean and had[x, y] >= lean(*q)) for a in (0, 1) for b in (0, 1) for c in (0, 1)]
        return out
_sets = {}
def points(name, k):
    import laspy
    b = get(f"{S3}{name}/ept-data/{k}.laz")
    if b is None: return None
    p = laspy.read(io.BytesIO(b)); return (np.asarray(p.x) - CMX) * K, (CMY - np.asarray(p.y)) * K, np.asarray(p.z) - BASE, np.asarray(p.classification), len(b)
def raster(wkb, x0, z0, n, holes, vals=None):
    """Mask of polygons, or their values (decimetres, tallest on top) when vals is given."""
    im = Image.new("L" if vals is None else "I;16", (n, n)); d = ImageDraw.Draw(im); geo = shapely.from_wkb(wkb); o = np.argsort(-shapely.area(geo) if vals is None else vals) if len(geo) else []
    geo = geo[o] if len(geo) else geo; vs = np.ones(len(geo), int) if vals is None else np.asarray(vals)[o] if len(geo) else []
    def xy(r):
        c = shapely.get_coordinates(r); return np.column_stack([(np.radians(c[:, 0]) * 6378137 - CMX) * K - x0, (CMY - np.log(np.tan(np.pi / 4 + np.radians(c[:, 1]) / 2)) * 6378137) * K - z0]).ravel().tolist()
    parts, pi = shapely.get_parts(geo, return_index=True)
    for q, i in zip(parts, pi):
        d.polygon(xy(shapely.get_exterior_ring(q)), fill=int(vs[i]))
        if holes:
            for h in range(shapely.get_num_interior_rings(q)): d.polygon(xy(shapely.get_interior_ring(q, h)), fill=0)
    return np.asarray(im) > 0 if vals is None else np.asarray(im).astype(np.int16)
def imagery(x0, z0, n, ex):
    """Colour of a window at 1 m."""
    if SPEC.get("imagery") == "satellite":
        import globe
        f = RAW / f"s2/{x0}_{z0}_{n}.png"
        if not f.exists(): f.parent.mkdir(exist_ok=True); t = f.with_suffix(f".{time.time_ns()}"); Image.fromarray(globe.satellite(merc_bbox(x0, z0, n), n // 4)).save(t, "PNG"); t.rename(f)
        return np.asarray(Image.open(f).resize((n, n), Image.BICUBIC))
    Z = 16; W = 2 * math.pi * 6378137; S = W / 2 ** Z; px = S / 256; IMG.mkdir(exist_ok=True); a, b, c, d = CMX + x0 / K + W / 2, W / 2 - CMY + z0 / K, CMX + (x0 + n) / K + W / 2, W / 2 - CMY + (z0 + n) / K
    i0, i1, j0, j1 = int(a // S), int(c // S), int(b // S), int(d // S); big = Image.new("RGB", ((i1 - i0 + 1) * 256, (j1 - j0 + 1) * 256))
    def one(q):
        i, j = q; f = IMG / f"{i}_{j}.jpg"
        if not f.exists():
            r = get(f"https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer/tile/{Z}/{j}/{i}")
            if r is None: return q, None
            t = f.with_suffix(f".{time.time_ns()}"); t.write_bytes(r); t.rename(f)
        return q, Image.open(f).convert("RGB")
    for (i, j), t in ex.map(one, [(i, j) for i in range(i0, i1 + 1) for j in range(j0, j1 + 1)]):
        if t: big.paste(t, ((i - i0) * 256, (j - j0) * 256))
    return np.asarray(big.resize((n, n), Image.BILINEAR, box=(a / px - i0 * 256, b / px - j0 * 256, c / px - i0 * 256, d / px - j0 * 256)))
def fill_ground(g, have, coarse):
    """Interpolate bare earth under buildings by averaging down and back up."""
    lev = [(np.where(have, g, 0).astype(np.float32), have.astype(np.float32))]
    while lev[-1][0].shape[0] > 33 and lev[-1][0].shape[0] % 2 == 0: lev.append(tuple(a.reshape(a.shape[0] // 2, 2, -1, 2).sum((1, 3)) for a in lev[-1]))
    v, w = lev[-1]; cg = np.asarray(Image.fromarray(coarse.astype(np.float32)).resize(v.shape[::-1], Image.BILINEAR)); est = np.where(w > 0, v / np.maximum(w, 1e-6), cg)
    for v, w in lev[-2::-1]: est = np.asarray(Image.fromarray(est.astype(np.float32)).resize(v.shape[::-1], Image.BILINEAR)); est = np.where(w > 0, v / np.maximum(w, 1e-6), est)
    return est
def write_tiles(key, own, grid, fl):
    """Write tiles for levels 0-2 from 1 m arrays with their margin. Returns the 8 m grids, without margin, and the tile index."""
    index = {}
    for L in range(4):
        if L: grid = tilefmt.down(grid)
        if L == 3: break
        c, m = 1 << L, M >> L; f = tilefmt.collapse(fl, L) if len(fl) else fl
        if len(f): f[:, 0] -= m; f[:, 2] -= m
        for tj in range(SB // c // 128):
            for ti in range(SB // c // 128):
                if not own[tj * 128 * c // BL, ti * 128 * c // BL]: continue
                s = (slice(m + tj * 128 - 1, m + tj * 128 + 129), slice(m + ti * 128 - 1, m + ti * 128 + 129)); F = None
                if len(f): F = f[(f[:, 0] // 128 == ti) & (f[:, 2] // 128 == tj)].copy(); F[:, 0] %= 128; F[:, 2] %= 128
                tx, tz = (key[0] + HALF) // (128 * c) + ti, (key[1] + HALF) // (128 * c) + tj; index[f"{L}/{tx}_{tz}"] = tilefmt.write(L, tx, tz, *(grid[k][s] for k in ("top", "rgb", "kind")), F)
    m = M // 8; s = slice(m, m + SB // 8); return {k: v[s, s] for k, v in grid.items()}, index
def unseen(top, G, wkb, h, have, x0, z0):
    """Buildings on the map where the lidar shows flat ground, so built since: extruded from their outlines. Returns their number."""
    n = len(top); im = Image.new("I", (n, n)); d = ImageDraw.Draw(im); geo = shapely.from_wkb(wkb)
    for i, g in enumerate(geo):
        for q in shapely.get_parts(g): c = shapely.get_coordinates(q.exterior); d.polygon(np.column_stack([(np.radians(c[:, 0]) * 6378137 - CMX) * K - x0, (CMY - np.log(np.tan(np.pi / 4 + np.radians(c[:, 1]) / 2)) * 6378137) * K - z0]).ravel().tolist(), fill=i + 1)
    ids = np.asarray(im).ravel(); m = ids > 0; c = len(geo) + 1; size = np.bincount(ids[m], minlength=c); up = np.bincount(ids[m], (top.ravel() - G.ravel()[...] > 15)[m], c); seen = np.bincount(ids[m], have.ravel()[m], c)
    new = (size >= 40) & (up < .12 * size) & (seen > .7 * size); new[0] = False; r = new[ids]; top.ravel()[r] = (G.ravel()[r] + np.r_[0, h][ids[r]]).astype(np.int16); return int(new.sum())
def block(key, blocks, sets, foot_wkb, foot_h, water_wkb, coarse, town=()):
    if min(shutil.disk_usage(p).free for p in (STORE, TILES.parent if TILES.parent.exists() else ROOT)) < FLOOR: raise RuntimeError(f"stopped: under {FLOOR / 1e9:.0f} GB of disk left")
    t0 = time.time(); X0, Z0 = key[0] - M, key[1] - M; n = SB + 2 * M; mb = 0
    want = np.zeros((n, n), bool)
    for x, z in blocks: i, j = x - key[0], z - key[1]; want[j:j + BL + 2 * M, i:i + BL + 2 * M] = True
    top = np.full(n * n, -9999, np.int16); gsum = np.zeros(n * n, np.float32); gn = np.zeros(n * n, np.uint16); roof = np.zeros(n * n, bool); FI, FH = [], []
    foot = raster(foot_wkb, X0, Z0, n, False); water = raster(water_wkb, X0, Z0, n, True) & ~foot
    cg = np.asarray(Image.fromarray(coarse).resize((n, n), Image.BILINEAR)); sea = water & (cg < 3.5) & SPEC.get("sea", True); searav = sea.ravel()
    need = want.copy(); used = []; q = 32; lo, hi = (max(float(cg.min()) - 90, -900), min(float(cg.max()) + 450, 3270)) if REGION != "bay" else (-10, 1400)
    rich = np.zeros((n // q + 1,) * 2, bool)            # towns, which get more returns
    for x, z in town: i, j = (x - X0 - M) // q, (z - Z0 - M) // q; rich[max(j, 0):j + (BL + 2 * M) // q + 1, max(i, 0):i + (BL + 2 * M) // q + 1] = True
    with ThreadPoolExecutor(6) as ex:          # a few per process: more only adds waiting
        rgb = imagery(X0, Z0, n, ex)
        for name in sets:
            small = need.reshape(n // q, q, n // q, q).any((1, 3))
            if used and (need & ~(water if REGION != "bay" else sea)).mean() < .002: break
            def hit(a, b, c, d):
                i0, i1, j0, j1 = int((a - X0) // q), int((c - X0) // q), int((b - Z0) // q), int((d - Z0) // q)
                if i1 < 0 or j1 < 0: return False
                return bool(small[max(j0, 0):j1 + 1, max(i0, 0):i1 + 1].any())
            def lean(a, b, c, d): return TOWN if rich[max(int((b - Z0) // q), 0):max(int((d - Z0) // q) + 1, 0), max(int((a - X0) // q), 0):max(int((c - X0) // q) + 1, 0)].any() else LEAN
            E = _sets.get(name) or _sets.setdefault(name, Ept(name)); nod = E.nodes(hit, lean if REGION != "bay" else None); nr = need.ravel(); got = np.zeros(n * n, bool)
            for f in as_completed([ex.submit(points, name, k) for k in nod]):
                r = f.result(); f._result = None
                if r is None: continue
                x, z, h, c, nb = r; mb += nb / 1e6; ok = (c != 7) & (c != 18) & (x >= X0) & (z >= Z0) & (x < X0 + n) & (z < Z0 + n) & (h > lo) & (h < hi)
                i = (z[ok] - Z0).astype(np.int64) * n + (x[ok] - X0).astype(np.int64); m = nr[i]; i = i[m]; h = h[ok][m]; c = c[ok][m]
                fl = searav[i] & (h > 2.6); FI.append(i[fl]); FH.append(h[fl].astype(np.float32)); i, h, c = i[~fl], h[~fl], c[~fl]
                np.maximum.at(top, i, (h * 10).astype(np.int16)); got[i] = True; g = c == 2; np.add.at(gsum, i[g], h[g]); np.add.at(gn, i[g], 1); roof[i[c == 6]] = True
            if got.any(): used.append(name); need &= ~got.reshape(n // q, q, n // q, q).any((1, 3)).repeat(q, 0).repeat(q, 1)
    have = (top > -9999).reshape(n, n); top = top.reshape(n, n); gn = gn.reshape(n, n)
    G = fill_ground(gsum.reshape(n, n) / np.maximum(gn, 1), gn > 0, coarse); G[sea] = 0; G = (G * 10).astype(np.int16)
    meas = float(have[want & ~sea].mean()) if (want & ~sea).any() else 1.
    for _ in range(3):
        w = ndi.uniform_filter(have.astype(np.float32), 3); a = ndi.uniform_filter(np.where(have, top, 0).astype(np.float32), 3); f = ~have & (w > .3); top[f] = (a[f] / w[f]).astype(np.int16); have |= f
    top = np.maximum(np.where(have, top, G), G)
    # No lidar here: extrude mapped footprints so towns outside the surveys still have crisp buildings.
    gap = need & ~sea
    if gap.any():
        up = raster(foot_wkb, X0, Z0, n, False, foot_h)
        if SPEC.get("canopy") and (gap & want & ~water).sum() > .004 * want.sum():      # water gives no returns either; and a look at the tree heights downloads over 100 MB
            import globe
            tree = globe.canopy(merc_bbox(X0, Z0, n), n).astype(np.int16) * 10; tree[foot | water | (tree < 25)] = 0; up = np.where(up > 0, up, tree)
        top = np.where(gap, G + up, top).astype(np.int16)
    new = unseen(top, G, foot_wkb, foot_h, have & ~gap, X0, Z0) if len(foot_wkb) else 0
    # Wires, poles and birds are too thin to be solid columns: drop anything under 3 m wide that is not a building.
    bld = foot | roof.reshape(n, n); op = ndi.grey_opening(top, size=(3, 3)); thin = ~bld & (top - op > 40); top[thin] = np.maximum(op, G)[thin]
    ring = np.ones((3, 3), bool); ring[1, 1] = False; nb = ndi.maximum_filter(top, footprint=ring); top = np.where(top > nb + 150, nb, top); dh = top - G
    r, gg, b = (rgb[..., i].astype(np.int16) for i in range(3)); kind = np.zeros((n, n), np.uint8); kind[dh > 20] = 4; kind[(dh > 20) & (((2 * gg - r - b) > 8) | (gap & ~foot))] = 3; kind[bld & (dh > 20)] = 2; kind[water & (dh < 20)] = 5; kind[sea & (dh < 20)] = 1
    flat = (kind == 1) | (kind == 5); top[flat] = G[flat]
    fl = np.zeros((0, 6), np.int32)
    if FI and sum(map(len, FI)):
        fi, fh = np.concatenate(FI), np.concatenate(FH); k = np.unique(fi * 700 + np.clip(fh, 0, 699).astype(np.int64)); cell, iy = k // 700, k % 700
        lab, cnt = ndi.label(ndi.binary_dilation(np.bincount(cell, minlength=n * n).reshape(n, n) > 0, iterations=2)); L = lab.ravel()[cell]; keep = np.bincount(L, minlength=cnt + 1)[L] >= 150; cell, iy = cell[keep], iy[keep]
        iz, ix = cell // n, cell % n; col = rgb[iz, ix].astype(np.int32); col[col.sum(1) < 210] = (150, 154, 158); fl = np.column_stack([ix, iy, iz, col]).astype(np.int32)
    own = np.zeros((SB // BL, SB // BL), bool)
    for x, z in blocks: own[(z - key[1]) // BL, (x - key[0]) // BL] = True
    g8, index = write_tiles(key, own, dict(top=top.astype(np.int16), rgb=rgb, kind=kind), fl)
    fl = fl[(fl[:, 0] >= M) & (fl[:, 0] < M + SB) & (fl[:, 2] >= M) & (fl[:, 2] < M + SB)]; fl = fl[own[(fl[:, 2] - M) // BL, (fl[:, 0] - M) // BL]] if len(fl) else fl
    HI.mkdir(parents=True, exist_ok=True); name = f"{key[0]}_{key[1]}"; tmp = HI / f"{name}.part.npz"
    # 1 m grids are kept so tiles can be restyled without downloading again
    np.savez_compressed(tmp, top=top.astype(np.int16), ground=G, kind=kind, fl=fl, own=own, top8=g8["top"], kind8=g8["kind"], rgb8=g8["rgb"], index=json.dumps(index)); tmp.rename(HI / f"{name}.npz")
    return dict(key=key, blocks=len(blocks), mb=round(mb), sec=round(time.time() - t0), measured=round(meas, 3), new=new, nolidar=round(float((gap & want).sum() / max(1, (want & ~sea).sum())), 3), floats=len(fl), sets=[u.split("_CA_")[-1][:24] for u in used])
def built(k, blocks):
    """Whether a super-block is on disk with all its blocks; one that has gained some is done again in full."""
    p = HI / f"{k[0]}_{k[1]}.npz"
    if not p.exists(): return False
    own = np.load(p)["own"]; return all(own[(z - k[1]) // BL, (x - k[0]) // BL] for x, z in blocks)
def outlines():
    """{survey: where it was flown}, newest first."""
    if not SETS: return {}
    p = {f["properties"]["name"]: f["geometry"] for f in json.loads(get("https://raw.githubusercontent.com/hobuinc/usgs-lidar/master/boundaries/resources.geojson"))["features"]}; return {n: shapely.make_valid(shapely.from_geojson(json.dumps(p[n]))) for n in SETS}
def tasks(P):
    import duckdb
    poly = outlines()
    load = lambda f, w="": [bytes(b) for b in duckdb.sql(f"select wkb from '{RAW}/{f}.parquet' {w}").fetchnumpy()["wkb"]]
    built, _, _ = spread(); busy = ndi.binary_dilation(built > .03)
    hb = duckdb.sql(f"select height, num_floors, wkb from '{RAW}/buildings.parquet'").fetchnumpy(); B = [bytes(b) for b in hb["wkb"]]; bh, bf = (np.ma.filled(hb[c].astype(float), np.nan) for c in ("height", "num_floors"))
    H = mapped_height(bh, bf); H = np.where(np.isfinite(H), H, 5.5).clip(2.5, 330) * 10; W = load("water", "where class is distinct from 'swimming_pool'"); tb, tw = (shapely.STRtree(shapely.from_wkb(a)) for a in (B, W)); cg = np.load(DATA / "grid/bay.npz")["ground"]
    for key, bl in P.items():
        lo0, la1 = lonlat(key[0] - M, key[1] - M); lo1, la0 = lonlat(key[0] + SB + M, key[1] + SB + M); bx = shapely.box(lo0, la0, lo1, la1)
        i, j = (key[0] - M + HALF) // 8, (key[1] - M + HALF) // 8; s = (SB + 2 * M) // 8; c = np.pad(cg, 2, mode="edge")[j + 2:j + 2 + s, i + 2:i + 2 + s].astype(np.float32) / 10
        want = shapely.union_all([shapely.box(*lonlat(x, z + BL), *lonlat(x + BL, z)) for x, z in bl])
        tq = tb.query(bx)
        yield key, bl, [n for n in SETS if poly[n].intersects(want)], [B[q] for q in tq], H[tq], [W[q] for q in tw.query(bx)], c, [(x, z) for x, z in bl if busy[(z + HALF) // BL, (x + HALF) // BL]]
if __name__ == "__main__":
    P = plan(); nb = sum(map(len, P.values())); print(f"{REGION}: {len(P)} super-blocks, {nb} blocks, {nb * BL * BL / 1e6:.0f} km2", flush=True)
    if sys.argv[1] == "plan": (DATA / "logs").mkdir(exist_ok=True); np.save(DATA / "logs/plan.npy", np.array([b for v in P.values() for b in v])); sys.exit()
    if sys.argv[1] == "test":
        x, z = world(float(sys.argv[2]), float(sys.argv[3])); k = (int(x // SB * SB), int(z // SB * SB)); P = {k: P[k]}
    P = {k: v for k, v in P.items() if sys.argv[1] == "test" or not built(k, v)}
    # densest first, so the cities appear before the outskirts
    P = dict(sorted(P.items(), key=lambda kv: -len(kv[1])))
    if REGION != "bay": b = spread()[0]; P = dict(sorted(P.items(), key=lambda kv: -sum(b[(z + HALF) // BL, (x + HALF) // BL] for x, z in kv[1])))
    tot = len(P); t0 = time.time(); bad = 0; done = gb = 0
    # A fresh pool per batch frees memory. (max_tasks_per_child does the same but deadlocks in Python 3.12.)
    for again in (False, True):             # what failed gets a second try: it is mostly the network
        if again:
            P = {k: P[k] for k in lost}; bad = 0
            if not P: break
            print("trying again:", *P, flush=True)
        todo, lost = tasks(P), []
        while batch := list(itertools.islice(todo, 24)):
            with ProcessPoolExecutor(WORKERS) as ex:
                fs = {ex.submit(block, *t): t[0] for t in batch}
                for f in as_completed(fs):
                    try: r = f.result(); done += 1; gb += r["mb"] / 1e3; print(f"{done}/{tot} {gb:.1f} GB {time.time()-t0:.0f}s", r, flush=True)
                    except Exception as e: bad += 1; lost.append(fs[f]); print("FAILED", fs[f], repr(e)[:300], flush=True)
    print("finished, failed:", bad); sys.exit(bad > 0)
