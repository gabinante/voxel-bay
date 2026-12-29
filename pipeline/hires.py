"""1 m voxels for the built-up East Bay and South Bay, streamed from USGS lidar.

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
HI = ROOT / "data/grid/hires"; EPT = RAW / "ept"; IMG = RAW / "basemap16"
S3 = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public/"
# newest first
SETS = ["CA_CaliforniaGaps_3_B23", "CA_SolanoCounty_1_A23", "CA_ContraCosta_1_2022", "CA_NorthernCA_1_B22", "CA_AlamedaCo_1_2021", "CA_AlamedaCo_2_2021", "CA_AlamedaCo_3_2021", "CA_SantaClaraCounty_2020", "USGS_LPC_CA_NoCAL_Wildfires_B5b_2018", "USGS_LPC_CA_NoCal_Wildfires_B5b_QL1_2018", "ARRA-CA_GoldenGate_2010", "ARRA-CA_SanFranCoast_2010"]
EAST = [(-122.09, 37.455), (-122.13, 37.52), (-122.20, 37.62), (-122.29, 37.72), (-122.36, 37.80), (-122.345, 37.86), (-122.44, 37.925), (-122.44, 37.985), (-122.33, 38.03), (-122.25, 38.075), (-122.13, 38.045), (-121.95, 38.07), (-121.70, 38.045), (-121.55, 38.03), (-121.55, 37.60), (-121.80, 37.45)]
SOUTH = [(-122.215, 37.43), (-122.165, 37.475), (-122.09, 37.47), (-121.93, 37.485), (-121.80, 37.46), (-121.55, 37.30), (-121.50, 37.08), (-121.80, 37.08), (-122.02, 37.20), (-122.12, 37.28), (-122.21, 37.36)]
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
def plan():
    """Blocks to refine: {super-block origin: [block origins]}."""
    kind = np.load(ROOT / "data/grid/bay.npz")["kind"]; n = 2 * HALF // BL; k = BL // 8
    built = (kind == 2).reshape(n, k, n, k).mean((1, 3)); land = (kind != 1).reshape(n, k, n, k).any((1, 3))
    c = np.array([[[-HALF + (i + .5) * BL, -HALF + (j + .5) * BL] for i in range(n)] for j in range(n)])
    area = shapely.union_all([shapely.Polygon([world(*p) for p in P]) for P in (EAST, SOUTH)])
    inside = shapely.contains_xy(area, c[..., 0], c[..., 1])
    pick = ndi.binary_closing((built > .05) & inside, np.ones((3, 3))) & inside & land
    boxes = shapely.box(c[..., 0] - BL / 2, c[..., 1] - BL / 2, c[..., 0] + BL / 2, c[..., 1] + BL / 2)
    for B in BRIDGES: pick |= shapely.intersects(boxes, shapely.LineString([world(*p) for p in B]).buffer(150))
    sf = (c[..., 0] > SF["x0"]) & (c[..., 0] < SF["x0"] + SF["size"]) & (c[..., 1] > SF["z0"]) & (c[..., 1] < SF["z0"] + SF["size"]); pick &= ~sf
    out = {}
    for j, i in np.argwhere(pick): x, z = -HALF + i * BL, -HALF + j * BL; out.setdefault((int(x // SB * SB), int(z // SB * SB)), []).append((int(x), int(z)))
    return out
class Ept:
    def __init__(s, name):
        s.name = name; d = EPT / name; d.mkdir(parents=True, exist_ok=True); s.dir = d; s.h = {}; e = json.loads(s.cached("ept.json", "ept.json")); s.b = e["bounds"]; s.size = s.b[3] - s.b[0]
        s.depth = next(q for q in range(20) if s.size * K / e["span"] / 2 ** q <= 1.1)
    def cached(s, f, path):
        p = s.dir / f
        if not p.exists():
            b = get(S3 + s.name + "/" + path); t = p.with_suffix(f".{time.time_ns()}"); t.write_bytes(b); t.rename(p)
        return p.read_bytes()
    def nodes(s, hit):
        """Occupied node keys whose footprint passes hit(x0, z0, x1, z1) in world metres."""
        out = []; todo = ["0-0-0-0"]; s.h.update(json.loads(s.cached("0-0-0-0.json", "ept-hierarchy/0-0-0-0.json")))
        while todo:
            k = todo.pop(); v = s.h.get(k)
            if v is None: continue
            d, x, y, z = map(int, k.split("-")); w = s.size / 2 ** d; mx, my = s.b[0] + x * w, s.b[1] + y * w
            if not hit((mx - CMX) * K, (CMY - my - w) * K, (mx + w - CMX) * K, (CMY - my) * K): continue
            if v == -1: s.h.update(json.loads(s.cached(f"{k}.json", f"ept-hierarchy/{k}.json"))); v = s.h.get(k, 0)
            if v > 0: out.append(k)
            if d < s.depth: todo += [f"{d+1}-{2*x+a}-{2*y+b}-{2*z+c}" for a in (0, 1) for b in (0, 1) for c in (0, 1)]
        return out
_sets = {}
def points(name, k):
    import laspy
    b = get(f"{S3}{name}/ept-data/{k}.laz")
    if b is None: return None
    p = laspy.read(io.BytesIO(b)); return (np.asarray(p.x) - CMX) * K, (CMY - np.asarray(p.y)) * K, np.asarray(p.z), np.asarray(p.classification), len(b)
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
def block(key, blocks, sets, foot_wkb, foot_h, water_wkb, coarse):
    if shutil.disk_usage(ROOT).free < 25e9: raise RuntimeError("stopped: under 25 GB of disk left")
    t0 = time.time(); X0, Z0 = key[0] - M, key[1] - M; n = SB + 2 * M; mb = 0
    want = np.zeros((n, n), bool)
    for x, z in blocks: i, j = x - key[0], z - key[1]; want[j:j + BL + 2 * M, i:i + BL + 2 * M] = True
    top = np.full(n * n, -9999, np.int16); gsum = np.zeros(n * n, np.float32); gn = np.zeros(n * n, np.uint16); roof = np.zeros(n * n, bool); FI, FH = [], []
    foot = raster(foot_wkb, X0, Z0, n, False); water = raster(water_wkb, X0, Z0, n, True) & ~foot
    cg = np.asarray(Image.fromarray(coarse).resize((n, n), Image.BILINEAR)); sea = water & (cg < 3.5); searav = sea.ravel()
    need = want.copy(); used = []; q = 32
    with ThreadPoolExecutor(12) as ex:
        rgb = imagery(X0, Z0, n, ex)
        for name in sets:
            small = need.reshape(n // q, q, n // q, q).any((1, 3))
            if used and (need & ~sea).mean() < .002: break
            def hit(a, b, c, d):
                i0, i1, j0, j1 = int((a - X0) // q), int((c - X0) // q), int((b - Z0) // q), int((d - Z0) // q)
                if i1 < 0 or j1 < 0: return False
                return bool(small[max(j0, 0):j1 + 1, max(i0, 0):i1 + 1].any())
            E = _sets.get(name) or _sets.setdefault(name, Ept(name)); nod = E.nodes(hit); nr = need.ravel(); got = np.zeros(n * n, bool)
            for f in as_completed([ex.submit(points, name, k) for k in nod]):
                r = f.result(); f._result = None
                if r is None: continue
                x, z, h, c, nb = r; mb += nb / 1e6; ok = (c != 7) & (c != 18) & (x >= X0) & (z >= Z0) & (x < X0 + n) & (z < Z0 + n) & (h > -10) & (h < 1400)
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
    if gap.any(): top = np.where(gap, G + raster(foot_wkb, X0, Z0, n, False, foot_h), top).astype(np.int16)
    # Wires, poles and birds are too thin to be solid columns: drop anything under 3 m wide that is not a building.
    bld = foot | roof.reshape(n, n); op = ndi.grey_opening(top, size=(3, 3)); thin = ~bld & (top - op > 40); top[thin] = np.maximum(op, G)[thin]
    ring = np.ones((3, 3), bool); ring[1, 1] = False; nb = ndi.maximum_filter(top, footprint=ring); top = np.where(top > nb + 150, nb, top); dh = top - G
    r, gg, b = (rgb[..., i].astype(np.int16) for i in range(3)); kind = np.zeros((n, n), np.uint8); kind[dh > 20] = 4; kind[(dh > 20) & ((2 * gg - r - b) > 8)] = 3; kind[bld & (dh > 20)] = 2; kind[water & (dh < 20)] = 5; kind[sea & (dh < 20)] = 1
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
    return dict(key=key, blocks=len(blocks), mb=round(mb), sec=round(time.time() - t0), measured=round(meas, 3), nolidar=round(float((gap & want).sum() / max(1, (want & ~sea).sum())), 3), floats=len(fl), sets=[u.split("_CA_")[-1][:24] for u in used])
def tasks(P):
    import duckdb
    foots = json.loads(get("https://raw.githubusercontent.com/hobuinc/usgs-lidar/master/boundaries/resources.geojson")); poly = {f["properties"]["name"]: shapely.make_valid(shapely.from_geojson(json.dumps(f["geometry"]))) for f in foots["features"] if f["properties"]["name"] in SETS}
    assert set(poly) == set(SETS), set(SETS) - set(poly)
    load = lambda f, w="": [bytes(b) for b in duckdb.sql(f"select wkb from '{RAW}/{f}.parquet' {w}").fetchnumpy()["wkb"]]
    hb = duckdb.sql(f"select height, num_floors, wkb from '{RAW}/buildings.parquet'").fetchnumpy(); B = [bytes(b) for b in hb["wkb"]]; bh, bf = (np.ma.filled(hb[c].astype(float), np.nan) for c in ("height", "num_floors"))
    H = np.where(np.isfinite(bh), bh, np.where(np.isfinite(bf), bf * 3.3, 5.5)).clip(2.5, 330) * 10; W = load("water", "where class is distinct from 'swimming_pool'"); tb, tw = (shapely.STRtree(shapely.from_wkb(a)) for a in (B, W)); cg = np.load(ROOT / "data/grid/bay.npz")["ground"]
    for key, bl in P.items():
        lo0, la1 = lonlat(key[0] - M, key[1] - M); lo1, la0 = lonlat(key[0] + SB + M, key[1] + SB + M); bx = shapely.box(lo0, la0, lo1, la1)
        i, j = (key[0] - M + HALF) // 8, (key[1] - M + HALF) // 8; s = (SB + 2 * M) // 8; c = np.pad(cg, 2, mode="edge")[j + 2:j + 2 + s, i + 2:i + 2 + s].astype(np.float32) / 10
        want = shapely.union_all([shapely.box(*lonlat(x, z + BL), *lonlat(x + BL, z)) for x, z in bl])
        tq = tb.query(bx)
        yield key, bl, [n for n in SETS if poly[n].intersects(want)], [B[q] for q in tq], H[tq], [W[q] for q in tw.query(bx)], c
if __name__ == "__main__":
    P = plan(); nb = sum(map(len, P.values())); print(f"{len(P)} super-blocks, {nb} blocks, {nb * BL * BL / 1e6:.0f} km2", flush=True)
    if sys.argv[1] == "plan": np.save(ROOT / "data/logs/plan.npy", np.array([b for v in P.values() for b in v])); sys.exit()
    if sys.argv[1] == "test":
        x, z = world(float(sys.argv[2]), float(sys.argv[3])); k = (int(x // SB * SB), int(z // SB * SB)); P = {k: P[k]}
    P = {k: v for k, v in P.items() if sys.argv[1] == "test" or not (HI / f"{k[0]}_{k[1]}.npz").exists()}
    # densest first, so the cities appear before the outskirts
    P = dict(sorted(P.items(), key=lambda kv: -len(kv[1]))); tot = len(P); t0 = time.time(); bad = 0; done = gb = 0
    # A fresh pool per batch frees memory. (max_tasks_per_child does the same but deadlocks in Python 3.12.)
    todo = tasks(P)
    while batch := list(itertools.islice(todo, 24)):
        with ProcessPoolExecutor(4) as ex:
            fs = {ex.submit(block, *t): t[0] for t in batch}
            for f in as_completed(fs):
                done += 1
                try: r = f.result(); gb += r["mb"] / 1e3; print(f"{done}/{tot} {gb:.1f} GB {time.time()-t0:.0f}s", r, flush=True)
                except Exception as e: bad += 1; print("FAILED", fs[f], repr(e)[:300], flush=True)
    print("finished, failed:", bad); sys.exit(bad > 0)
