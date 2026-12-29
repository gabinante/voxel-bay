"""Street names to paint on the roads, and the place index for the search box.
Label placement adapted from Warsaw/Portland in voxels, (c) 2026 Piotr Migdał, MIT

usage: names.py [labels|search]   (default: both). Needs fetch_streets.py's extracts and, for clear spots, the 1 m grids.
data/names/{x}_{z}.json.gz: labels whose middle is in that 2048 m square, [text, class, [x, z, ...]] in decimetres from
                            its corner. No heights: the viewer drapes them over the ground it is actually drawing.
data/search.json.gz:        heaviest first, rows of [name, kind, city, area, lon, lat, y, view distance, weight, other names, [[neighborhood, lon, lat, y] of a long street]]
"""
import glob, gzip, json, math, re, shutil, sys, time, unicodedata
from collections import defaultdict
import duckdb, numpy as np, shapely
from shapely.ops import linemerge
from geo import *
CLS = dict(motorway=0, trunk=1, primary=1, secondary=2, tertiary=3, unclassified=4, residential=4, living_street=5, pedestrian=5, service=5)
HEIGHT = [9, 7, 6, 5, 3.8, 3]                      # cap height, m; src/streets.ts has the same table
SPACING = [900, 420, 320, 250, 180, 140]          # m between one name's labels along its street
STEP, TURN, CHUNK, C = 2.0, math.radians(28), 2048, 4
SUFFIX = dict(Street="St", Avenue="Ave", Boulevard="Blvd", Drive="Dr", Road="Rd", Court="Ct", Place="Pl", Lane="Ln", Parkway="Pkwy", Highway="Hwy", Terrace="Ter", Circle="Cir", Square="Sq", Freeway="Fwy", Expressway="Expy")
DIRS = dict(North="N", South="S", East="E", West="W", Northeast="NE", Northwest="NW", Southeast="SE", Southwest="SW")
t0 = time.time(); say = lambda *a: print(*a, f"{time.time()-t0:.0f}s", flush=True)
load = lambda name, cols, where="true": duckdb.connect().execute(f"select {cols} from '{RAW}/{name}.parquet' where {where}").fetchall()
def world(g):
    """lon/lat geometry to world metres."""
    return shapely.transform(g, lambda c: np.column_stack([(np.radians(c[:, 0]) * 6378137 - CMX) * K, (CMY - np.log(np.tan(np.pi / 4 + np.radians(c[:, 1]) / 2)) * 6378137) * K]))
def short(name):
    """'Martin Luther King Junior Way South' -> 'Martin Luther King Jr Way S'."""
    w = ["Jr" if x == "Junior" else x for x in name.split()]; e = len(w) - 1
    if e > 1 and w[e] in DIRS: w[e] = DIRS[w[e]]; e -= 1
    if e > 0 and w[e] in SUFFIX: w[e] = SUFFIX[w[e]]
    if e > 1 and w[0] in DIRS: w[0] = DIRS[w[0]]
    return " ".join(w)
def spans(flags, bad):
    """0-1 spans of a segment whose flags include any of bad."""
    return [f["between"] or [0, 1] for f in flags or [] if set(f["values"] or []) & bad]
# ---------------------------------------------------------------- labels
def clearance():
    """Bay-wide 4 m map: 0 no 1 m grid here, 1 a roof, tree or overpass covers the ground, 2 open."""
    m = np.zeros((2 * HALF // C,) * 2, np.uint8)
    def put(x0, z0, ok, own=None):
        n = ok.shape[0] // C; v = (ok.reshape(n, C, n, C).sum((1, 3), dtype=np.uint8) >= 10).astype(np.uint8) + 1
        if own is not None: v *= own.repeat(n // 4, 0).repeat(n // 4, 1)
        a, b = (z0 + HALF) // C, (x0 + HALF) // C; m[a:a + n, b:b + n] = np.maximum(m[a:a + n, b:b + n], v)
    p = ROOT / "data/grid/sf.npz"
    if p.exists(): put(SF["x0"], SF["z0"], np.load(p)["kind"] == 0)
    for p in glob.glob(str(ROOT / "data/grid/hires/*_*.npz")):
        if p.endswith(".part.npz"): continue
        d = np.load(p); x, z = map(int, p.rsplit("/", 1)[1][:-4].split("_")); put(x, z, d["kind"][16:-16, 16:-16] == 0, d["own"])
    return m
def width(s):      # em, a bold sans; the viewer measures the real font
    return sum(.28 if c == " " else .74 if c.isupper() else .59 if c.isalnum() else .4 for c in s)
def labels():
    rows = load("streets", "name, class, flags, wkb", f"name is not null and subtype = 'road' and class in {tuple(CLS)}")
    geo = world(shapely.from_wkb([r[3] for r in rows])); groups = defaultdict(list); skipped = 0
    for (name, cls, flags, _), g in zip(rows, geo):
        text = short(unicodedata.normalize("NFC", name).replace("’", "'").strip())
        if not text or len(text) > 40 or any(ord(c) > 0x17f for c in text) or spans(flags, {"is_link"}): skipped += 1; continue
        L = g.length; cut = sorted(spans(flags, {"is_bridge", "is_tunnel", "is_covered", "is_indoor", "is_under_construction", "is_abandoned"})); a = 0
        for lo, hi in cut + [[1, 1]]:
            if lo > a and (lo - a) * L > 1: groups[text, CLS[cls]].append(shapely.ops.substring(g, a, lo, normalized=True) if cut else g)
            a = max(a, hi)
    say(len(rows), "named roads,", len(groups), "groups,", skipped, "skipped")
    clear = clearance(); say("clearance", *np.bincount(clear.ravel()).tolist())
    used = np.zeros_like(clear); names = defaultdict(list); out = defaultdict(list); n = [0] * 6; tight = 0
    for text, c in sorted(groups, key=lambda k: (k[1], -sum(g.length for g in groups[k]))):
        h = HEIGHT[c]; need = width(text) * h / .72 * 1.12 + 1.5 * h; half = math.ceil(need / 2 / STEP)
        m = linemerge(shapely.MultiLineString(groups[text, c]).normalize())
        for g in getattr(m, "geoms", [m]):
            P = shapely.get_coordinates(g); d = np.hypot(*np.diff(P, axis=0).T); P = P[np.r_[True, d > 0]]; s = np.r_[0, np.cumsum(d[d > 0])]
            if s[-1] < need: continue
            u = np.arange(0, s[-1], STEP); p = np.column_stack([np.interp(u, s, P[:, i]) for i in (0, 1)]); k = max(1, int(s[-1] // SPACING[c]))
            for q in range(k):
                best = None
                for shift in (0, .5, -.5, 1, -1, 1.5, -1.5, 2.2, -2.2, 3, -3):
                    mid = round(((q + .5) * s[-1] / k + shift * need) / STEP); a, b = mid - half, mid + half
                    if a < 0 or b >= len(p) or abs(p[mid]).max() > HALF - 100: continue
                    seg = p[a:b + 1]; e = np.diff(seg, axis=0); hd = np.unwrap(np.arctan2(e[:, 1], e[:, 0]))
                    if np.ptp(hd) > TURN or any(math.hypot(*(p[mid] - o)) < SPACING[c] * .6 for o in names[text]): continue
                    nrm = np.column_stack([-e[:, 1], e[:, 0]]) / np.hypot(*e.T)[:, None]; o = np.linspace(-.5 * h - 1, .5 * h + 1, max(3, math.ceil((h + 2) / STEP) + 1))
                    cell = ((seg[:-1, None] + nrm[:, None] * o[:, None] + HALF) // C).astype(int).reshape(-1, 2); cell = cell[:, 1], cell[:, 0]
                    if used[cell].any(): continue
                    v = clear[cell]; ok = 1 if not v.any() else (v == 2).mean() - (v == 0).mean()
                    if ok > (best[0] if best else .6): best = ok, seg, cell, p[mid]
                    if best and best[0] > .93: break
                if not best: tight += 1; continue
                _, seg, cell, at = best; used[cell] = 1; names[text].append(at); n[c] += 1; key = tuple(((at + HALF) // CHUNK).astype(int))
                q0 = np.array(key) * CHUNK - HALF; r = shapely.get_coordinates(shapely.simplify(shapely.LineString(seg), .2))
                out[key].append([text, c, np.round((r - q0) * 10).astype(int).ravel().tolist()])
    tmp = ROOT / "data/names.part"; dst = ROOT / "data/names"; shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
    for (x, z), v in out.items(): (tmp / f"{x}_{z}.json.gz").write_bytes(gzip.compress(json.dumps(v, ensure_ascii=False, separators=(",", ":")).encode(), 9))
    shutil.rmtree(dst, ignore_errors=True); tmp.rename(dst)
    say(sum(n), "labels by class", n, "no clear spot", tight, "files", len(out), f"{sum(p.stat().st_size for p in dst.iterdir())/1e6:.1f} MB")
# ---------------------------------------------------------------- search
# class: kind shown to people, base weight, view distance in m
LAND = dict(park=("Park", 12, 900), nature_reserve=("Nature reserve", 12, 2500), protected_landscape_seascape=("Open space", 13, 3000), dog_park=("Dog park", 6, 450), recreation_ground=("Park", 8, 700), garden=("Garden", 9, 500), playground=("Playground", 5, 400),
  school=("School", 9, 600), university=("University", 20, 1800), college=("College", 17, 1200), hospital=("Hospital", 17, 800), stadium=("Stadium", 20, 900), marina=("Marina", 12, 900), golf_course=("Golf course", 11, 1500), cemetery=("Cemetery", 9, 900),
  military=("Military site", 9, 1500), camp_site=("Campground", 7, 600), zoo=("Zoo", 22, 900), plaza=("Plaza", 12, 500), pedestrian=("Plaza", 9, 450), retail=("Shopping area", 13, 700), commercial=("Business area", 7, 800), religious=("Place of worship", 6, 500), theme_park=("Theme park", 20, 900),
  peak=("Peak", 15, 2600), island=("Island", 16, 2200), islet=("Island", 7, 900), beach=("Beach", 15, 900), ridge=("Ridge", 8, 3000), valley=("Valley", 8, 3000), wood=("Woods", 7, 1200), forest=("Woods", 8, 1500), cape=("Point", 11, 1500), peninsula=("Peninsula", 12, 4000), mountain_range=("Mountains", 14, 9000), wetland=("Wetland", 7, 1800),
  international_airport=("Airport", 34, 5500), regional_airport=("Airport", 22, 3500), municipal_airport=("Airport", 18, 3000), airport=("Airport", 15, 2600), seaplane_airport=("Airport", 7, 2000), subway_station=("Station", 20, 500), railway_station=("Station", 17, 500), ferry_terminal=("Ferry terminal", 14, 600), bus_station=("Bus station", 8, 450),
  viewpoint=("Viewpoint", 9, 700), bridge=("Bridge", 12, 1500), movable=("Bridge", 12, 1000), pier=("Pier", 11, 700), dam=("Dam", 9, 1200), artwork=("Artwork", 5, 400), roller_coaster=("Ride", 6, 400), fountain=("Fountain", 6, 400), communication_tower=("Tower", 11, 1500), lighthouse=("Lighthouse", 14, 600),
  lake=("Lake", 18, 1200), lagoon=("Lake", 18, 1200), reservoir=("Reservoir", 13, 1800), pond=("Pond", 7, 500), bay=("Bay", 14, 5000), strait=("Strait", 20, 6000), river=("River", 9, 1200), stream=("Creek", 5, 700), waterfall=("Waterfall", 9, 500))
PLACE = dict(historic_site=("Landmark", 12), monument=("Landmark", 15), memorial_site=("Memorial", 8), museum=("Museum", 15), art_gallery=("Gallery", 5), stadium_arena=("Stadium", 16), performing_arts_venue=("Theater", 11), music_venue=("Music venue", 10), movie_theater=("Cinema", 9),
  amusement_attraction=("Attraction", 13), animal_attraction=("Attraction", 13), science_attraction=("Attraction", 13), amusement_park=("Attraction", 14), zoo=("Zoo", 16), aquarium=("Aquarium", 15), botanical_garden=("Garden", 14), library=("Library", 9), shopping_mall=("Shopping center", 11), farmers_market=("Farmers market", 7), hotel=("Hotel", 7), resort=("Hotel", 7),
  college_university=("University", 9), high_school=("School", 6), middle_school=("School", 5), elementary_school=("School", 5), hospital=("Hospital", 8), park=("Park", 8), dog_park=("Dog park", 5), beach=("Beach", 9), lake=("Lake", 8), garden=("Garden", 7), hiking_trail=("Trail", 7), bridge=("Bridge", 7), pier=("Pier", 7), lighthouse=("Lighthouse", 11), island=("Island", 8), mountain=("Peak", 8),
  train_station=("Station", 8), airport=("Airport", 7), event_venue=("Venue", 5), winery=("Winery", 5), brewery=("Brewery", 5), campground=("Campground", 5), golf_course=("Golf course", 6), government_office=("Government office", 4), fire_station=("Fire station", 5), police_station=("Police station", 6), cultural_center=("Cultural center", 7), marina=("Marina", 7), arts_and_entertainment=("Venue", 6))
# duplicates are merged only within one group
GROUP = {"Station": "st", "Ferry terminal": "st", "Bus station": "st", "Airport": "air", "Lake": "w", "Pond": "w", "Reservoir": "w", "Creek": "w", "River": "w", "Bay": "w", "Strait": "w"}
FOLD = dict(street="st", saint="st", avenue="ave", av="ave", boulevard="blvd", drive="dr", road="rd", court="ct", place="pl", lane="ln", parkway="pkwy", highway="hwy", terrace="ter", circle="cir", square="sq", mount="mt", fort="ft", cal="california", theatre="theater", center="ctr", centre="ctr")
def words(s):
    s = "".join(c for c in unicodedata.normalize("NFKD", s.lower()) if not unicodedata.combining(c))
    return [FOLD.get(w, w) for w in re.findall(r"[^\W_]+", re.sub(r"['’.]", "", s))]
def search():
    from scipy.spatial import cKDTree
    g0 = np.load(ROOT / "data/grid/bay.npz")["ground"]; cell = lambda v: min(len(g0) - 1, max(0, int((v + HALF) // 8)))
    height = lambda x, z: max(0, int(g0[cell(z), cell(x)]) // 10)
    ar = load("areas", "name, subtype, wkb"); poly = world(shapely.from_wkb([r[2] for r in ar])); tree = shapely.STRtree(poly); area = shapely.area(poly); towns = [j for j, a in enumerate(ar) if a[1] == "locality" or a[0] == "San Francisco"]; town = shapely.STRtree(poly[towns])
    div = load("divisions", "name, subtype, class, population, wikidata, lon, lat"); dp = shapely.get_coordinates(world(shapely.points([r[5:7] for r in div])))
    hood = [i for i, r in enumerate(div) if r[1] in ("neighborhood", "macrohood") and not r[0].endswith("Plaza")]; near_hood = cKDTree(dp[hood])
    def where(xy):
        """City and neighborhood names for many points."""
        hit = defaultdict(dict); d, near = near_hood.query(xy); out = []
        for i, j in zip(*tree.query(shapely.points(xy), predicate="within").tolist()):
            k = "h" if ar[j][1] in ("neighborhood", "macrohood") else ar[j][1]
            if k not in hit[i] or (area[j] < area[hit[i][k]]) == (k == "h"): hit[i][k] = j      # the wider city: "North San Jose" is in San Jose
        off = np.array([i for i in range(len(xy)) if "locality" not in hit[i] and "county" not in hit[i]], int)
        for i, j in zip(*town.query_nearest(shapely.points(np.asarray(xy)[off]), max_distance=2500, all_matches=False).tolist()): hit[off[i]]["locality"] = towns[j]     # piers and shoreline
        for i in range(len(xy)):
            a = hit[i]; city = ar[a["locality"]][0] if "locality" in a else ar[a["county"]][0] if "county" in a else ""
            out.append((city, ar[a["h"]][0] if "h" in a else div[hood[near[i]]][0] if d[i] < 900 else ""))
        return out
    items = []     # name, kind, group, x, z, distance, weight, other names, merge radius, trusted
    for (name, sub, cls, pop, wiki, *_), (x, z) in zip(div, dp.tolist()):
        if sub == "locality": pop = pop or 0; items.append([name, "City" if pop else "Community", "city", x, z, 9000 if pop > 3e5 else 5500 if pop > 3e4 else 3500, 22 + 4.5 * math.log10(pop) if pop else 13 + 3 * bool(wiki), [], 0, True])
        elif sub != "county": items.append([name, "Neighborhood", "hood", x, z, 1300 if sub == "microhood" else 2200, dict(macrohood=26, neighborhood=20, microhood=14)[sub] + 5 * bool(wiki), [], 0, True])
    for t in ("infra", "landuse", "land", "waters"):
        rows = [r for r in load(t, "name, alt, class, wikidata, wkb") if r[2] in LAND and (r[3] or r[2] not in ("bridge", "movable", "artwork", "roller_coaster", "fountain", "commercial", "stream"))]
        geo = world(shapely.from_wkb([r[4] for r in rows])); at = shapely.get_coordinates(shapely.point_on_surface(geo)).tolist(); b = shapely.bounds(geo); size = np.hypot(b[:, 2] - b[:, 0], b[:, 3] - b[:, 1]) / 2
        for (name, alt, cls, wiki, _), (x, z), r in zip(rows, at, size.tolist()):
            kind, w, dist = LAND[cls]
            items.append([name, kind, GROUP.get(kind, "x"), x, z, min(9000, max(dist * .6, 2 * r)) if r > 60 else dist, w + 9 * bool(wiki) + min(8, 3 * math.log10(1 + r / 60)), [q.strip() for a in alt or [] for q in a.split(";")], max(500, r * 1.4) if r < 4000 else 500, bool(wiki)])
    roads = {w for n, in load("streets", "distinct name", "name is not null") if (w := tuple(words(n)))[-1:] and w[-1] in {"st", "ave", "blvd", "rd", "dr", "ln", "way", "ct"}}      # stray pins named after a street
    pl = load("places", "name, category, path, confidence, lon, lat"); xy = shapely.get_coordinates(world(shapely.points([r[4:6] for r in pl]))).tolist()
    for (name, cat, path, conf, *_), (x, z) in zip(pl, xy):
        k = next((q for q in [cat, *reversed(path or [])] if q in PLACE), None)
        if re.search(r"\bCity Hall$", name):      # misfiled pins of this name are usually in the wrong place too
            if cat != "government_office": continue
            items.append([name, "City hall", "x", x, z, 650, 14 + 5 * (conf - .75), [], 400, False]); continue
        kind, w = PLACE[k] if k else ("Building", 9) if re.fullmatch(r"[^|,@/]{3,30} (Tower|Building|Pyramid)", name) else (None, 0)
        if kind and len(name) <= 70 and tuple(words(name)) not in roads: items.append([name, kind, GROUP.get(kind, "x"), x, z, 650, w + 5 * (conf - .75), [], 400, False])
    for i in items: i[0] = re.sub(r"\s+", " ", i[0]).strip()
    items = [i for i in items if words(i[0]) and max(abs(i[3]), abs(i[4])) < HALF]; items.sort(key=lambda i: (-i[9], -i[6])); say(len(items), "candidates")
    loc = where(np.array([i[3:5] for i in items])); cells, kept, known = defaultdict(list), [], {}; drop = {"sf", "ca", "usa", "the", "bart", "station", "caltrain", "at", "of", "in", "and"}
    def twin(i, core):
        name, kind, g, x, z, *_, rad, trust = i
        for a in range(-1, 2):
            for b in range(-1, 2):
                for o in cells.get((int(x // 4000) + a, int(z // 4000) + b), ()):
                    p, q = o["i"], o["core"]; d = math.hypot(x - p[3], z - p[4])
                    if g in ("city", "hood"):
                        if p[2] == g and core == q and d < 3000: return o
                    elif d < max(rad, p[8]) and p[2] == g and (core == q or (not trust and kind == p[1] and p[9] and (core < q or (q < core and len(q) > 1)))): return o
    for i, (city, near) in zip(items, loc):
        w = words(i[0]); core = frozenset(w) - drop - (set() if i[2] in ("city", "hood") else set(words(city))) or frozenset(w); o = twin(i, core) or (not i[9] and i[2] == "x" and known.get((core, city)))
        if o: o["n"] += 1; o["i"][7] += [i[0], *i[7]]; continue
        o = dict(i=i, core=core, n=1, city="" if i[1] == "City" else city, hood="" if near == i[0] or i[2] == "city" else near); kept.append(o); i[9] and known.setdefault((core, city), o); cells[int(i[3] // 4000), int(i[4] // 4000)].append(o)
    say(len(kept), "places after merging duplicates"); rows = []; r5 = lambda v: round(v, 5)
    for o in kept:
        name, kind, _, x, z, dist, w, alts, *_ = o["i"]; seen = {tuple(words(name))}; alt = []
        for a in alts:
            k = tuple(words(a))
            if k and k not in seen and len(a) <= 60 and all(ord(c) < 0x250 for c in a) and len(alt) < 6: seen.add(k); alt.append(a)
        if name == "San Francisco": alt.append("SF")
        lo, la = lonlat(x, z); rows.append([name, kind, o["city"], o["hood"], r5(lo), r5(la), height(x, z), round(dist / 50) * 50, round(w + min(9, 3 * math.log2(o["n"])), 1), alt])
    # streets: one row per name and city, with an anchor in each neighborhood the street runs through
    st = load("streets", "name, class, wkb", f"name is not null and subtype = 'road' and class in {tuple(CLS)}"); geo = world(shapely.from_wkb([r[2] for r in st])); L = shapely.length(geo)
    mid = shapely.get_coordinates(shapely.line_interpolate_point(geo, .5, normalized=True)); by = defaultdict(list)
    for i, (city, h) in enumerate(where(mid)):
        if len(st[i][0]) <= 60 and words(st[i][0]) and abs(mid[i]).max() < HALF: by[short(st[i][0].strip()), city].append((i, h))
    def anchor(ii):
        c = np.average(mid[ii], axis=0, weights=L[ii] + .1); x, z = mid[ii][np.argmin(np.hypot(*(mid[ii] - c).T))].tolist(); lo, la = lonlat(x, z); return r5(lo), r5(la), height(x, z)
    for (name, city), v in by.items():
        ii = [i for i, _ in v]; tot = L[ii].sum(); hoods = defaultdict(list); full = st[ii[0]][0]; boost = max(5 - CLS[st[i][1]] for i in ii) * 1.2
        for i, h in v:
            if h: hoods[h].append(i)
        big = sorted(((float(L[a].sum()), h) for h, a in hoods.items()), reverse=True)
        rows.append([name, "Street", city, big[0][1] if big and big[0][0] > .7 * tot else "", *anchor(ii), 420, round(3 + boost + 5 * math.log10(1 + tot / 100), 1), [q for q in (full, name.replace("Martin Luther King Jr", "MLK").replace("Martin Luther King", "MLK")) if q != name], [[h, *anchor(hoods[h])] for l, h in big[:12] if l > 120] if len(big) > 1 else []])
    rows.sort(key=lambda r: -r[8]); b = gzip.compress(json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode(), 9); p = ROOT / "data/search.part"; p.write_bytes(b); p.rename(ROOT / "data/search.json.gz"); say(len(rows), "rows,", len(by), "streets,", f"{len(b)/1e6:.1f} MB")
if __name__ == "__main__":
    for k in sys.argv[1:] or ["labels", "search"]: dict(labels=labels, search=search)[k]()
