# Adapted from Warsaw/Portland in voxels, (c) 2026 Piotr Migdał, MIT
"""Remove lidar artifacts from the saved 1 m grids. Nothing is downloaded again.

usage: clean.py run [X_Z ...] | sf [X_Z ...] | raw [X_Z ...]
run   the super-blocks in data/grid/hires, or only those named. roads.py does this itself, and writes the tiles
sf    San Francisco, in 4096 m windows; tiles.py applies them
raw   undo: rewrite the tiles of super-blocks from the untouched grids
Always starts from the untouched grids and saves only the differences in data/grid/clean, so running again changes
nothing. A block is redone when its grid, a neighbour's or VERSION changes.
"""
import functools, hashlib, json, math, sys, time, zipfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
import numpy as np, shapely
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from geo import *
import hires
from hires import SB, BL, M, HI
OUT = DATA / "grid/clean"
# Decisions about a whole building or pond need all of it in view. Neighbouring blocks each load PAD m of the other, and
# anything longer than SPAN gets no such decision, so both sides of a seam always reach the same result.
SPAN, PAD = 384, 448
W = SB + 2 * PAD
N8 = [(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b]
SEA = ("ocean", "bay", "strait", "fjord"); FLOWS = ("river", "stream", "canal", "drain", "ditch")
HOUSES = ("house", "detached", "semidetached_house", "residential", "garage", "garages", "shed", "bungalow", "terrace", "cabin", "carport", "hut", "static_caravan")

# --- windows of raw data ---------------------------------------------------------------------------------------------
@functools.lru_cache(9)
def raw(key):
    p = HI / f"{key[0]}_{key[1]}.npz"
    return {k: v for k, v in np.load(p).items() if k in ("top", "ground", "kind", "fl", "own")} if p.exists() else None
def near(key): return [(key[0] + a * SB, key[1] + b * SB) for a in (-1, 0, 1) for b in (-1, 0, 1)]
def window(key):
    """Raw grids with PAD m on every side. A block's own cells win over a neighbour's margin."""
    g = dict(top=np.zeros((W, W), np.int16), ground=np.zeros((W, W), np.int16), kind=np.zeros((W, W), np.uint8)); fl = [np.zeros((0, 6), np.int32)]
    R = [(k, r) for k in near(key) if (r := raw(k)) is not None]
    def paint(k, r, x, z, a, b, w, h):          # cells (a, b, w, h) of block k, which start at world x, z
        i, j = x - key[0] + PAD, z - key[1] + PAD; i0, j0, i1, j1 = max(i, 0), max(j, 0), min(i + w, W), min(j + h, W)
        if i0 < i1 and j0 < j1:
            for n in g: g[n][j0:j1, i0:i1] = r[n][b + j0 - j:b + j1 - j, a + i0 - i:a + i1 - i]
    for wide in (SB + 2 * M, None, 0):
        for k, r in R:
            if wide: paint(k, r, k[0] - M, k[1] - M, 0, 0, wide, wide); continue
            for j, i in np.argwhere(r["own"]):
                m = 0 if wide == 0 else M; paint(k, r, k[0] + i * BL - m, k[1] + j * BL - m, M + i * BL - m, M + j * BL - m, BL + 2 * m, BL + 2 * m)
    for k, r in R: fl.append(r["fl"] + np.array([k[0] - M - key[0] + PAD, 0, k[1] - M - key[1] + PAD, 0, 0, 0], np.int32))
    fl = np.concatenate(fl); return g, fl[(fl[:, 0] >= 0) & (fl[:, 0] < W) & (fl[:, 2] >= 0) & (fl[:, 2] < W)]
def members(p):
    """Memory-map the arrays of an uncompressed npz."""
    out = {}
    with zipfile.ZipFile(p) as z, open(p, "rb") as f:
        for i in z.infolist():
            f.seek(i.header_offset + 26); a, b = np.frombuffer(f.read(4), "<u2"); f.seek(i.header_offset + 30 + int(a) + int(b))
            v = np.lib.format.read_magic(f); s, o, d = (np.lib.format.read_array_header_1_0 if v == (1, 0) else np.lib.format.read_array_header_2_0)(f)
            out[i.filename[:-4]] = np.memmap(p, d, "r", f.tell(), s, "F" if o else "C")
    return out
def sf_window(key):
    z = members(DATA / "grid/sf.npz"); n = SF["size"]; i, j = key[0] - PAD - SF["x0"], key[1] - PAD - SF["z0"]
    i0, j0, i1, j1 = max(i, 0), max(j, 0), min(i + W, n), min(j + W, n); g = {}
    for k in ("top", "ground", "kind", "rgb"):
        g[k] = np.zeros((W, W) + z[k].shape[2:], z[k].dtype); g[k][j0 - j:j1 - j, i0 - i:i1 - i] = z[k][j0:j1, i0:i1]
    fl = np.load(DATA / "grid/sf_float.npy") - np.array([i, 0, j, 0, 0, 0], np.int32)
    return g, fl[(fl[:, 0] >= 0) & (fl[:, 0] < W) & (fl[:, 2] >= 0) & (fl[:, 2] < W)]

# --- map data --------------------------------------------------------------------------------------------------------
@functools.lru_cache(1)
def shapes():
    import duckdb
    b = duckdb.sql(f"select height, num_floors, class, wkb from '{RAW}/buildings.parquet'").fetchnumpy(); w = duckdb.sql(f"select class, wkb from '{RAW}/water.parquet' where class is distinct from 'swimming_pool'").fetchnumpy()
    num = lambda a: np.ma.filled(a.astype(float), np.nan); txt = lambda a: np.ma.filled(a, "").astype(str); geo = lambda a: shapely.from_wkb([bytes(q) for q in a])
    B, V = geo(b["wkb"]), geo(w["wkb"])
    return dict(b=B, bt=shapely.STRtree(B), h=num(b["height"]), f=num(b["num_floors"]), c=txt(b["class"]), w=V, wt=shapely.STRtree(V), wc=txt(w["class"]))
def paint_ids(geo, x0, z0, n, cell=1, holes=False):
    """Raster of 1-based polygon numbers, smallest polygon on top."""
    im = Image.new("I", (n, n)); d = ImageDraw.Draw(im); o = np.argsort(-shapely.area(geo), kind="stable"); parts, pi = shapely.get_parts(geo[o], return_index=True)
    def xy(r):
        c = shapely.get_coordinates(r); return np.column_stack([((np.radians(c[:, 0]) * 6378137 - CMX) * K - x0) / cell, ((CMY - np.log(np.tan(np.pi / 4 + np.radians(c[:, 1]) / 2)) * 6378137) * K - z0) / cell]).ravel().tolist()
    for q, i in zip(parts, pi):
        d.polygon(xy(shapely.get_exterior_ring(q)), fill=int(o[i]) + 1)
        if holes:
            for h in range(shapely.get_num_interior_rings(q)): d.polygon(xy(shapely.get_interior_ring(q, h)), fill=0)
    return np.array(im)
def spans(geo):
    b = shapely.bounds(geo); return np.maximum(np.radians(b[:, 2] - b[:, 0]), (b[:, 3] - b[:, 1]) * math.pi / 180) * 6378137 * K if len(geo) else np.zeros(0)
def box(key, pad=PAD): return shapely.box(*lonlat(key[0] - pad, key[1] + SB + pad), *lonlat(key[0] + SB + pad, key[1] - pad))

# --- fixes: heights are int16 decimetres, changed in place -----------------------------------------------------------
def shift(a, dj, di): return np.roll(a, (-dj, -di), (0, 1))
def solid(top, tol=10):
    """Cells of a surface at least 3 m wide both ways."""
    return ndi.binary_dilation(ndi.maximum_filter(top, 3) - ndi.minimum_filter(top, 3) <= tol, np.ones((3, 3)))
def join_roofs(top, G, kind, ids):
    """Footprints sit a metre or three off the lidar, so a strip of roof along one side was labelled tree or structure.
    Such cells are smooth and level with the roof beside them; crowns at that height are not,
    and low down, where they could be, green cells get less reach."""
    cand = ((kind == 3) | (kind == 4)) & (top - G > 25); like = np.zeros(top.shape, np.uint8)
    for a, b in N8: like += np.abs(shift(top, a, b) - top) <= 6
    like = like >= 4; cand &= like; more = (kind != 3) | (top - G > 120); n = 0
    for step in range(4):
        b = (kind == 2) & like; jj, ii = np.nonzero(cand & (kind != 2) & (more | (step < 2)) & ndi.binary_dilation(b)); hit = np.zeros(len(jj), bool); own = np.zeros(len(jj), np.int32)
        for a, c in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            j, i = (jj + a) % len(top), (ii + c) % len(top); m = ~hit & b[j, i] & (np.abs(top[j, i] - top[jj, ii]) <= 8); own[m] = ids[j[m], i[m]]; hit |= m
        jj, ii = jj[hit], ii[hit]; kind[jj, ii] = 2; ids[jj, ii] = own[hit]; n += len(jj)
    return n
def walls(top, G, kind, ids):
    """Returns off a facade leave 1 m columns that end partway up it. Each goes to the nearer of roof and street."""
    lo, hi = ndi.minimum_filter(top, 5), ndi.maximum_filter(top, 5); mix = (kind == 2) & (hi - lo >= 100) & (top - lo >= 30) & (hi - top >= 30) & ~solid(top)
    # only under a broad roof, so spires, lanterns and stepped crowns stay
    mix &= ndi.maximum_filter(ndi.grey_opening(top, size=(7, 7)), 5) >= hi - 30
    jj, ii = np.nonzero(mix); jj, ii = (a[(np.minimum(jj, ii) > 3) & (np.maximum(jj, ii) < len(top) - 4)] for a in (jj, ii)); v, l, h = top[jj, ii], lo[jj, ii], hi[jj, ii]; two = np.zeros(len(jj), np.uint8); high = two.copy()
    # and between two level surfaces: on a steep face such as a pyramid's, most cells are at neither
    for a in range(-2, 3):
        for b in range(-2, 3): t = top[jj + a, ii + b]; q = t >= h - 25; high += q; two += q | (t <= l + 25)
    ok = (two >= 16) & (high >= 5); jj, ii, v, l, h = (a[ok] for a in (jj, ii, v, l, h)); up = v - l >= h - v
    return snap(top, G, kind, ids, jj, ii, np.where(up, h, l), up)
def snap(top, G, kind, ids, jj, ii, to, up):
    g = G[jj, ii]; low = ~up & (to - g < 20); top[jj, ii] = np.where(low, g, np.maximum(to, g)); kind[jj, ii] = np.where(low, 0, 2); ids[jj[low], ii[low]] = 0; return len(jj)
def slivers(top, G, kind, ids):
    """'Trees' and structures up against a wall, over half its height or 12 m, and thinner than a crown, are the wall's own returns."""
    b = kind == 2; bh = ndi.maximum_filter(np.where(b, top, -9999), 7); lo = ndi.minimum_filter(top, 5); up = ~b & (top - G > 40) & (bh - G > 60) & (top - G > np.minimum(.5 * (bh - G), 120)); n = 0
    flat = ndi.maximum_filter(np.where(b & solid(top, 15), top, -9999), 7); up &= (flat == bh) | (bh - G > 250)        # low rough 'roofs' are trees themselves
    # beside a low wall anything joined to a crown is spared; no crown over 12 m is under 5 m wide, so tall walls allow a stricter test
    for size, tall, wide in ((3, 60, ~b & (top - G > 25)), (5, 200, up & (bh - G > 200))):
        jj, ii = np.nonzero(up & (bh - G > tall) & ~ndi.binary_opening(wide, np.ones((size, size))) & ndi.binary_dilation(b, np.ones((3, 3)), iterations=size - 1))
        h = bh[jj, ii]; m = top[jj, ii] >= h - 30; n += snap(top, G, kind, ids, jj, ii, np.where(m, h, lo[jj, ii]), m); up[jj, ii] = False
    return n
def crowns(top, G, kind):
    """Against a wall the highest return is often the wall's. Within 2 m of a building a tree is no taller than the canopy
    away from it allows."""
    veg = kind == 3; b = ndi.binary_dilation(kind == 2, iterations=2); by = veg & b; far = veg & ~b; dh = (top - G).astype(np.float32)
    w = ndi.gaussian_filter(far.astype(np.float32), 3, truncate=3); h = ndi.gaussian_filter(np.where(far, dh, 0), 3, truncate=3)
    cap = np.where(w > .05, h / np.maximum(w, 1e-3) * 1.25 + 20, 120); m = by & (dh > cap); top[m] = (G[m] + cap[m]).astype(np.int16); return int(m.sum())
def median5(top, ids):
    """5x5 median over building cells; cells outside count as very high and very low in turn, so they cancel out."""
    n = len(top); o = np.where(np.indices((n, n), np.uint8).sum(0) & 1, 30000, -30000).astype(np.int16); a = np.where(ids > 0, top, o)
    with ThreadPoolExecutor(2) as ex:
        c = n // 8; return np.concatenate(list(ex.map(lambda i: ndi.median_filter(a[max(0, i * c - 2):(i + 1) * c + 2 if i < 7 else n], 5)[2 if i else 0:][:c if i < 7 else None], range(8))))
def groups(ids, kind):
    """Cell indices sorted by building, and where each building starts and ends."""
    I = np.flatnonzero((kind == 2) & (ids > 0)); d = ids.ravel()[I]; o = np.argsort(d, kind="stable"); I, d = I[o], d[o]; c = np.flatnonzero(np.diff(d)) + 1; st = np.r_[0, c][:len(d)]; return I, zip((d[st] - 1).tolist(), st.tolist(), np.r_[c, len(d)].tolist())
def houses(top, G, kind, ids, ok, info, green):
    """Houses under trees were given the height of the trees."""
    # a crown is bumpy in most directions, a steep roof in at most one, across its ridge
    bumps = np.zeros(top.shape, np.uint8)
    for a, b in ((0, 1), (1, 0), (1, 1), (1, -1)): bumps += np.abs((shift(top, a, b) >> 1) + (shift(top, -a, -b) >> 1) - top) > 3
    rough = ndi.uniform_filter((bumps >= 3).astype(np.float32), 5); rough = (rough > .4) | green & (rough > .25)
    # and joins trees of about its height beside the house. Without that test narrow downtown towers were cut to 10 m
    dh = top - G; tree = ndi.maximum_filter(np.where(ndi.binary_opening((kind == 3) & (dh > 40), np.ones((3, 3))) & rough, dh, 0), 13); joins = (tree > 0) & (tree >= dh - 30)
    I, each = groups(ids, kind); T, R, N, g = (a.ravel()[I] for a in (top, rough, joins, G)); n = c = 0
    for k, s, e in each:
        if not ok[k] or not 20 <= e - s < 800: continue
        q = slice(s, e); h = canopy(T[q] - g[q], R[q], N[q], e - s, *(info[x][k] for x in ("h", "f", "c")))
        if h is not None: m = T[q] - g[q] > h; T[q][m] = g[q][m] + h; n += 1; c += int(m.sum())
    top.ravel()[I] = T; return dict(canopy=n, canopy_cells=c)
def roofs(top, G, kind, ids, ok):
    """Flat roofs become flat. Pitched roofs, setbacks and rooftop structures of 15 cells or more stay."""
    b = (kind == 2) & (ids > 0); med = median5(top, np.where(b, ids, 0)); hi, lo = ndi.maximum_filter(np.where(b, med, -9999), 5), ndi.minimum_filter(np.where(b, med, 30000), 5); flat = b & (hi - lo <= 8)
    I, each = groups(ids, kind); T, D, F = (a.ravel()[I] for a in (top, med, flat)); level = np.full(len(I), -9999, np.int16); n = 0
    for k, s, e in each:
        c = e - s; q = slice(s, e); f = F[q]
        if not ok[k] or c < 30 or f.sum() < .4 * c: continue
        t, v, L = T[q], D[q].astype(np.int32), level[q]; b0 = int(v.min()); H = np.bincount((v - b0) // 2, minlength=5); need = max(30, .06 * c); done = False
        while H.any():
            C = np.convolve(H, np.ones(5, int), "same"); p = int(C.argmax()); a = slice(max(0, p - 7), p + 8)
            if C[p] < need: break
            if C[p] >= .7 * H[a].sum():             # a real level, not a slice of a slope
                x = b0 + 2 * p + 1; x = int(np.median(v[np.abs(v - x) <= 5])); L[(np.abs(v - x) <= 12) & (np.abs(t - x) <= 12) & (L == -9999)] = x; done = True
            H[a] = 0
        n += done
    top.ravel()[I] = np.where(level > -9999, level, T); lev = np.full(top.size, -9999, np.int16); lev[I] = level
    return dict(flat=n, snapped=int((level > -9999).sum()), speckle=speckle(top, G, kind, ids, lev.reshape(top.shape)))
def canopy(dh, crown, joins, c, h, f, cls):
    """The height a house-sized building should be cut to when most of what stands over its roof is tree, or None."""
    small = c < 250 or (c < 400 and cls in HOUSES + ("",)) or cls in HOUSES
    if not small or f >= 4 or h >= 20: return None
    if h > 3.5 * (f if f == f else 2) + 6: h = float("nan")          # the mapped height measured the trees too
    calm = dh[~crown & (dh > 20)]; cap = 35 * f + 50 if f == f else 120
    roof = float(np.percentile(calm, 75)) if len(calm) >= max(6, .15 * c) else None
    if roof is not None and roof > cap: return None                  # a smooth roof up there is a real one
    base = roof if roof is not None else max(h * 10, 45) if h == h else 32 * (f if f == f else 2) + 15
    over = dh > base + 30
    if over.sum() < 6 or crown[over].mean() < .7 or joins[over].mean() < .6 or np.percentile(dh[over], 90) < base + 40: return None
    return int(base + 10)
def speckle(top, G, kind, ids, lev):
    """Blobs under 15 cells inside a level roof join it: clutter, and slots where an edge return came low."""
    off = (ids > 0) & (lev == -9999) & (kind == 2) | (lev == -9999) & ndi.binary_closing(lev > -9999, np.ones((3, 3)))
    lab, n = ndi.label(off); size = np.bincount(lab.ravel()); jj, ii = np.nonzero(off & (size[lab] < 15)); m = (np.minimum(jj, ii) > 0) & (np.maximum(jj, ii) < len(top) - 1); jj, ii = jj[m], ii[m]; l = lab[jj, ii]
    P, V = [], []; out = np.zeros(n + 1, np.int32)
    for a, b in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        j, i = jj + a, ii + b; v = lev[j, i]; m = v > -9999; P.append(l[m]); V.append(v[m]); m = (v == -9999) & (lab[j, i] != l); out += np.bincount(l[m], minlength=n + 1)
    P, V = np.concatenate(P), np.concatenate(V); o = np.lexsort((V, P)); P, V = P[o], V[o]; cnt = np.bincount(P, minlength=n + 1); at = np.r_[0, np.cumsum(cnt)[:-1]]
    if not len(V): return 0
    mid = V[np.minimum(at + cnt // 2, len(V) - 1)]; good = (cnt >= 3) & (cnt >= 2 * out)
    tall = np.zeros(n + 1, bool); tall[l[top[jj, ii] - mid[l] > 40]] = True          # masts, flues and small lanterns are not clutter
    m = good[l] & ~tall[l]; jj, ii, l = jj[m], ii[m], l[m]; t = mid[l]; m = t - G[jj, ii] > 20; jj, ii, t = jj[m], ii[m], t[m]; top[jj, ii] = t; kind[jj, ii] = 2; return len(jj)
def water(top, G, kind, key, S, bay):
    """One level per pond or lake. Creeks and rivers slope, so they stay. Strips of open-sea polygon that lie above the
    tide are shore."""
    q = np.sort(S["wt"].query(box(key))); n = dict(ponds=0, shore=0)
    if not len(q) or not (kind == 5).any(): return n
    geo, cls = S["w"][q], S["wc"][q]; w = paint_ids(geo, key[0] - PAD, key[1] - PAD, W, holes=True); m = kind == 5; size = spans(geo); w[~m] = 0
    for i in np.unique(w[m]):
        if i == 0: continue
        sl = ndi.find_objects((w == i).astype(np.uint8))[0]; mm = w[sl] == i; g = G[sl][mm]
        if cls[i - 1] in SEA: kind[sl][mm] = np.where(g > 12, 0, 1); top[sl][mm] = G[sl][mm] = np.where(g > 12, g, 0); n["shore"] += int(mm.sum()); continue
        if cls[i - 1] in FLOWS:
            if not SPEC.get("lidar"): L = river_level(key, bay)[sl][mm]; top[sl][mm] = G[sl][mm] = L
            continue
        if size[i - 1] > SPAN: L = big_level(int(q[i - 1]), S, bay)
        else:
            a, b = np.percentile(g, [10, 90]); P = geo[i - 1]; L = None if b - a > 20 and 4 * math.pi * P.area / P.length ** 2 < .15 else int(np.percentile(g, 25))
        if L is None: continue
        top[sl][mm] = G[sl][mm] = L; n["ponds"] += 1
    return n
def river_level(key, bay, R=512):
    """Water height for rivers where the ground is only a 30 m survey, which slopes across them: the lowest nearby, smoothed along
    the river. Worked out from the 8 m map with a margin, so neighbouring blocks agree."""
    if river_level.key != key:
        m = (PAD + R) // 8; i, j = ((key[a] + HALF) // 8 - m for a in (0, 1)); n = SB // 8 + 2 * m; k = members(DATA / "grid/bay.npz")["kind"]
        cut = lambda a: a[np.ix_(np.arange(j, j + n).clip(0, a.shape[0] - 1), np.arange(i, i + n).clip(0, a.shape[1] - 1))].astype(np.float32)
        g, w = cut(bay), cut(k) == 5; low = ndi.minimum_filter(np.where(w, g, 32767), 25); low = np.where(low > 32000, g, low); u = w.astype(np.float32); s = ndi.gaussian_filter(u, 12, truncate=3)
        v = np.where(s > 1e-4, ndi.gaussian_filter(low * u, 12, truncate=3) / np.maximum(s, 1e-4), g); q = R // 8; v = ndi.zoom(v[q:-q, q:-q], 8, order=1, grid_mode=True, mode="nearest"); river_level.key, river_level.v = key, v.round().astype(np.int16)
    return river_level.v
river_level.key = None
_levels = {}
def big_level(i, S, bay):
    """Level of a lake too long for one window, from the 8 m survey, which is the same whichever block asks."""
    if i not in _levels:
        p = S["w"][i]; b = p.bounds; x0, z0 = hires.world(b[0], b[3]); x0, z0 = int(x0 // 8 * 8), int(z0 // 8 * 8); n = int(spans(np.array([p]))[0] // 8 + 3); m = ndi.binary_erosion(paint_ids(np.array([p]), x0, z0, n, 8, True) > 0); jj, ii = np.nonzero(m); jj, ii = jj + (z0 + HALF) // 8, ii + (x0 + HALF) // 8
        ok = (jj >= 0) & (ii >= 0) & (jj < bay.shape[0]) & (ii < bay.shape[1]); v = bay[jj[ok], ii[ok]]; _levels[i] = None
        if len(v) > 20: a, c, b = np.percentile(v, [10, 50, 90]); _levels[i] = int(c) if b - a <= 20 else None
    return _levels[i]
def clumps(p):
    """Number the 26-connected groups of voxels."""
    from scipy.sparse import coo_matrix, csgraph
    o = p.min(0) - 1; d = p.max(0) - o + 2; u, inv = np.unique((p - o) @ np.array([d[1] * d[2], d[2], 1]), return_inverse=True); I, J = [], []
    for a, b, c in np.ndindex(3, 3, 3):
        e = (a - 1) * d[1] * d[2] + (b - 1) * d[2] + c - 1
        if e > 0: j = np.minimum(np.searchsorted(u, u + e), len(u) - 1); m = np.flatnonzero(u[j] == u + e); I.append(m); J.append(j[m])
    I, J = np.concatenate(I), np.concatenate(J); return csgraph.connected_components(coo_matrix((np.ones(len(I)), (I, J)), (len(u), len(u))), False)[1][inv]
def debris(fl, top):
    """Voxels over water. Clumps under 100 in mid-air go, unless they touch land or belong to a bridge: its cables come in
    pieces. Clumps near the surface are boats and quays whose lowest returns were taken for water: they get hulls."""
    if not len(fl): return fl, 0, 0
    p = fl[:, :3].astype(np.int64); x, y, z = p.T; l = clumps(p); far = clumps(p // 6); n = np.bincount(l); low = np.full(len(n), 999); np.minimum.at(low, l, y)
    guard = np.zeros(far.max() + 1, bool); guard[far[np.bincount(l, y >= 12)[l] >= 500]] = True
    land = ndi.maximum_filter(top, 3)[z, x]; hold = np.zeros(len(n), bool); hold[l[(np.minimum(x, z) < 1) | (np.maximum(x, z) > W - 2) | (land > 15) & (land >= y * 10 - 10)]] = True
    keep = guard[far] | hold[l] | (n[l] >= np.where(low[l] > 4, 100, 6)); f = fl[keep]
    b = keep & ~guard[far] & (low[l] <= 4) & (n[l] < 2000); q = fl[b]; o = np.lexsort((q[:, 1], q[:, 0], q[:, 2])); q = q[o]; q = q[np.r_[True, (np.diff(q[:, 0]) != 0) | (np.diff(q[:, 2]) != 0)][:len(q)]]; q = q[(q[:, 1] <= 4) & (q[:, 1] > 0)]
    hull = q.repeat(q[:, 1], 0); hull[:, 1] = np.arange(len(hull)) - np.repeat(np.cumsum(q[:, 1]) - q[:, 1], q[:, 1]); return np.concatenate([f, hull]).astype(np.int32), int((~keep).sum()), len(hull)

# --- one window ------------------------------------------------------------------------------------------------------
@functools.lru_cache(1)
def coarse(): return members(DATA / "grid/bay.npz")["ground"]
def fix(key, g, fl, rgb, S, bay):
    top, G, kind = (g[k].copy() for k in ("top", "ground", "kind")); q = np.sort(S["bt"].query(box(key))); geo = S["b"][q]; n = {}
    ids = paint_ids(geo, key[0] - PAD, key[1] - PAD, W); ids[kind != 2] = 0
    r, a, b = (rgb[..., i].astype(np.int16) for i in range(3)); green = 2 * a - r - b > 12
    ok = spans(geo) <= SPAN; n |= houses(top, G, kind, ids, ok, {k: S[k][q] for k in "hfc"}, green); n["joined"] = join_roofs(top, G, kind, ids); n["walls"] = walls(top, G, kind, ids); n["slivers"] = slivers(top, G, kind, ids)
    n |= roofs(top, G, kind, ids, ok); n["crowns"] = crowns(top, G, kind)
    n |= water(top, G, kind, key, S, bay); f, n["debris"], n["hulls"] = debris(fl, top); return dict(top=top, ground=G, kind=kind), f, n
VERSION = 1                                # raise it when this file's results change: every block is then redone
def stamp(paths):
    h = hashlib.sha1(str(VERSION).encode())
    for p in paths: h.update(f"{p.name} {p.stat().st_mtime_ns if p.exists() else 0}".encode())
    return h.hexdigest()
def done(p, st): return p.exists() and str(np.load(p)["stamp"]) == st
def save(p, **a):
    OUT.mkdir(parents=True, exist_ok=True); t = p.with_name(p.stem + ".part.npz"); np.savez_compressed(t, **a); t.rename(p)
def delta(c, r): return dict(dtop=c["top"] - r["top"], dground=c["ground"] - r["ground"], dkind=c["kind"] ^ r["kind"])
def apply(r, d): return dict(top=r["top"] + d["dtop"], ground=r["ground"] + d["dground"], kind=r["kind"] ^ d["dkind"])
def load(key):
    """Cleaned top, ground and kind of a super-block, laid out like the raw grids."""
    r = raw(key); p = OUT / f"{key[0]}_{key[1]}.npz"; return apply(r, np.load(p)) if p.exists() else r
def block(key):
    t0 = time.time(); p = OUT / f"{key[0]}_{key[1]}.npz"; st = stamp([HI / f"{a}_{b}.npz" for a, b in near(key)])
    if done(p, st): return None
    g, fl = window(key)
    with ThreadPoolExecutor(4) as ex: rgb = hires.imagery(key[0] - PAD, key[1] - PAD, W, ex)
    c, f, n = fix(key, g, fl, rgb, shapes(), coarse()); r = raw(key); own = r["own"]; a = PAD - M; s = (slice(a, a + SB + 2 * M),) * 2; f = f - np.array([a, 0, a, 0, 0, 0], np.int32)
    f = f[(f[:, 0] >= M) & (f[:, 0] < M + SB) & (f[:, 2] >= M) & (f[:, 2] < M + SB)]; f = f[own[(f[:, 2] - M) // BL, (f[:, 0] - M) // BL]]
    save(p, **delta({k: v[s] for k, v in c.items()}, r), fl=f, stamp=st)
    return dict(key=key, sec=round(time.time() - t0, 1), **n)
def sf_block(key):
    t0 = time.time(); p = OUT / f"sf_{key[0]}_{key[1]}.npz"; st = stamp([DATA / "grid/sf.npz", DATA / "grid/sf_float.npy"])
    if done(p, st): return None
    g, fl = sf_window(key); c, f, n = fix(key, g, fl, g["rgb"], shapes(), coarse()); s = (slice(PAD, PAD + SB),) * 2; f = f[(f[:, 0] >= PAD) & (f[:, 0] < PAD + SB) & (f[:, 2] >= PAD) & (f[:, 2] < PAD + SB)]
    save(p, **delta({k: v[s] for k, v in c.items()}, {k: g[k][s] for k in c}), fl=f + np.array([key[0] - PAD - SF["x0"], 0, key[1] - PAD - SF["z0"], 0, 0, 0], np.int32), stamp=st)
    return dict(key=key, sec=round(time.time() - t0, 1), **n)
def restore(key):
    """Tiles as hires.py wrote them."""
    r = raw(key); t0 = time.time()
    with ThreadPoolExecutor(4) as ex: rgb = hires.imagery(key[0] - M, key[1] - M, SB + 2 * M, ex)
    hires.write_tiles(key, r["own"], dict(top=r["top"], rgb=rgb, kind=r["kind"]), r["fl"]); [(d / f"{key[0]}_{key[1]}.npz").unlink(missing_ok=True) for d in (OUT, DATA / "grid/roads")]; return dict(key=key, sec=round(time.time() - t0, 1))
def main(cmd, names):
    if cmd == "sf": every = [(SF["x0"] + a * SB, SF["z0"] + b * SB) for b in range(4) for a in range(4)]
    else: every = sorted((tuple(map(int, p.stem.split("_"))) for p in HI.glob("*_*.npz") if not p.name.endswith(".part.npz")), key=lambda k: k[::-1])
    todo = [k for k in every if not names or f"{k[0]}_{k[1]}" in names]; f = dict(run=block, sf=sf_block, raw=restore)[cmd]; bad = 0; t0 = time.time()
    with ProcessPoolExecutor(2) as ex:
        fs = {ex.submit(f, k): k for k in todo}
        for i, q in enumerate(as_completed(fs), 1):
            try: r = q.result(); print(f"{i}/{len(todo)} {time.time() - t0:.0f}s", r or f"{fs[q]} up to date", flush=True)
            except Exception as e: bad += 1; print("FAILED", fs[q], repr(e)[:300], flush=True)
    print("finished, failed:", bad); return bad
if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("run", "sf", "raw"): sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2:]) > 0)
