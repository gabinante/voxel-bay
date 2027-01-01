"""Street lights and building kinds for the night view, written to data/night.bin and night.json.

usage: lights.py [fetch|build|all]     OPEN_ONLY=1 keeps only inventories published with stated terms
Lamps come from three kinds of source, which stay distinguishable in the output:
  0 inventory  a city or county asset list (SOURCES below), downloaded once to data/raw/streetlights/
  1 mapped     street_lamp points in structures.parquet (OpenStreetMap)
  2 inferred   placed along streets.parquet by road class, in built-up areas that no lamp above covers
Colour temperature and lumens are flagged separately: recorded or decoded from the fixture, or only assumed.
Layout (gzip, little endian): u32 lamps, u32 buildings, then one array after another
  lamps      u16 x[], u16 z[] (2 m units from the world corner)  u8 info[]: cct index | source<<3 | cct assumed<<5 | lumens assumed<<6
             u8 lm[]: lumens / 150
  buildings  largest first. u16 x[], u16 z[] (0.5 m units, low 16 bits)  u8 info[]: x high bits | z high bits<<2 | kind<<4
             u8 half length[], u8 half width[] (m)  u8 angle[] (256 = half a turn)
"""
import gzip, json, os, re, sys, time, urllib.parse, urllib.request
import duckdb, numpy as np, shapely
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from geo import *
OUT = DATA; DIR = RAW / "streetlights"; UA = {"User-Agent": "Mozilla/5.0 (compatible; live-map)"}
CCT = [1800, 2100, 2700, 3000, 4000, 5000]
LMW = dict(LED=115, HPS=95, LPS=135, MH=70, MV=45, IND=75, FL=75, INC=15)        # lumens per watt; LED is checked against San Jose's own figures
KELVIN = dict(HPS=2100, LPS=1800, MH=4000, MV=4000, IND=4000, FL=4000, INC=2700)
AG = "https://services{}.arcgis.com/{}/arcgis/rest/services/{}/FeatureServer/{}"
NONE = "public layer, no licence stated"
# lamp: technology field. watt, model: where the wattage and the fixture code are. full: covers its whole city, so gaps are really dark.
# k: colour temperature assumed when the record has none.
SOURCES = {
 "sanjose": dict(name="City of San José", url="https://geo.sanjoseca.gov/server/rest/services/OPN/OPN_OpenDataService/MapServer/425", terms="open data portal, provided as is", where="LIGHTSTATUS='EXISTING' and (ISDUPLICATE is null or ISDUPLICATE not in ('Yes','YES')) and (LIGHTFIXTURETYPE is null or LIGHTFIXTURETYPE not in ('UPLIGHT','SOFFIT','BANNER LIGHT'))", lamp="LAMPTYPE", watt="LEDCOMMWATTAGE", model="LEDMODELNAME", lumens="LUMENS", full=1, k=4000),
 "sf": dict(name="SFPUC (San Francisco)", url=AG.format("", "Zs2aNLFN00jrS4gG", "SFPUC_Streetlights", 0), terms=NONE, where="status='ACTIVE' and pole_type<>'SL-Ceiling'", full=0, k=3000),   # about 60% of the city: the rest are PG&E's
 "oakland": dict(name="City of Oakland", url=AG.format("", "9tC74aDHuml0x5Yz", "Street_Lights", 0), terms=NONE, where="REMOVED='N'", lamp="LAMPTYPE", watt="FXTR_WATT", model="LED_FXTR_M", heads="HEADS", full=1, k=4000),
 "berkeley": dict(name="City of Berkeley", url=AG.format("1", "IYiCpZoSIq9lAxi8", "Streetlight_View", 0), terms=NONE, where="Status='Active'", lamp="CURNT_LAMP", watt="CURNT_WATT", model="PART_NUM", heads="HEADS", full=1, k=3000),
 "marin": dict(name="Marin General Services Authority", url=AG.format("6", "T8eS7sop5hLmgRRH", "Street_Lights", 0), terms=NONE, lamp="Fixture_Type", model="Model", alt="Fixture_Description", full=1, k=4000),
 "cupertino": dict(name="City of Cupertino", url="https://gis.cupertino.org/cupgis/rest/services/Public/Poles/MapServer/40", terms="public layer, provided as is", where="Status='Active' and isStreetlight in ('Y','Yes')", lamp="LampType", watt="Wattage", full=1, k=4000),
 "mountainview": dict(name="City of Mountain View", url=AG.format("1", "Ps0xUhK5N3PQT26Q", "Streetlight_view", 0), terms=NONE, where="STATUS='Current'", lamp="BULBTYPE", watt="LEDWATTAGE", full=1, k=4000),
 "milpitas": dict(name="City of Milpitas", url=AG.format("8", "OPmRdssd8jj0bT5H", "Street%20Lights%20Milpitas", 0), terms=NONE, lamp="TypeLamp", watt="WATTS", model="NEW_LED_TYPE", full=1, k=4000),
 "southsf": dict(name="City of South San Francisco", url=AG.format("5", "inY93B27l4TSbT7h", "streetlight_service_updated", 1), terms=NONE, where="STATUS='A'", lamp="LITE_TYPE", watt="LITE_SIZE", full=1, k=4000),
 "sanmateo": dict(name="City of San Mateo", url=AG.format("2", "g26Y0m7OCdjU0ObA", "Streetlights_9_25_24", 0), terms=NONE, lamp="LAMPTYPE", watt="WATTAGE", full=1, k=4000),
 "menlopark": dict(name="City of Menlo Park", url=AG.format("7", "uRrQ0O3z2aaiIWYU", "City_of_Menlo_Park_Street_Lights", 0), terms=NONE, lamp="LightType", watt="LightWattage", full=0, k=4000),
 "sanbruno": dict(name="City of San Bruno", url=AG.format("2", "iLsFVn6d1pmqKEfA", "Street_Lights", 0), terms=NONE, model="PartNumber", watt="InstalledFixture", full=1, k=4000),
 "emeryville": dict(name="City of Emeryville", url=AG.format("3", "ljOdqLVbHpS7dOJQ", "Street_Lights_Authoritative_view", 1), terms=NONE, lamp="BulbType", watt="Wattage", full=1, k=4000),
 "oakley": dict(name="City of Oakley", url=AG.format("8", "ql5SF28UZRL4qU2a", "StreetLights", 7), terms=NONE, lamp="Fixture_Type", watt="Wattage", full=1, k=4000),
 "petaluma": dict(name="City of Petaluma", url="https://maps.cityofpetaluma.net/mapping/rest/services/PublicWorks/StreetLights/MapServer/0", terms=NONE, where="Status='A'", model="Size_", watt="LED_Watt", ll=("LON", "LAT"), full=1, k=3000),
}
if REGION != "bay": SOURCES = {}            # these cities are in the Bay Area. Elsewhere lamps come from the map data and from road classes
def ask(u, **p):
    for t in range(5):
        try:
            d = json.load(urllib.request.urlopen(urllib.request.Request(u + "?" + urllib.parse.urlencode(dict(p, f="json")), headers=UA), timeout=90))
            if "error" in d: raise RuntimeError(d["error"])
            return d
        except Exception as e:
            if t == 4: raise
            time.sleep(3 * (t + 1))
def fetch():
    DIR.mkdir(parents=True, exist_ok=True)
    for id, s in SOURCES.items():
        p = DIR / f"{id}.json"
        if p.exists(): continue
        m = ask(s["url"]); oid = m.get("objectIdField") or next(f["name"] for f in m["fields"] if f["type"] == "esriFieldTypeOID"); w = s.get("where", "1=1"); ed = (m.get("editingInfo") or {}).get("lastEditDate")
        cols = [s[c] for c in ("lamp", "watt", "model", "alt", "lumens", "heads") if c in s]; rows, last = [], -1
        while True:
            fs = ask(s["url"] + "/query", where=f"({w}) and {oid}>{last}", outFields=",".join([oid] + cols + list(s.get("ll", ()))), orderByFields=oid, outSR=4326, returnGeometry="true", resultRecordCount=1000)["features"]
            if not fs: break
            for f in fs:
                q = f.get("geometry") or {}; q = [f["attributes"].get(c) for c in s["ll"]] if "ll" in s else [q.get("x"), q.get("y")]
                if all(isinstance(v, (int, float)) for v in q[:2]): rows.append(q[:2] + [f["attributes"].get(c) for c in cols])
            last = fs[-1]["attributes"][oid]; time.sleep(.2)
        n = ask(s["url"] + "/query", where=w, returnCountOnly="true")["count"]; assert len(rows) > .97 * n, (id, len(rows), n)
        t = p.with_suffix(".part"); t.write_text(json.dumps(dict(fetched=time.strftime("%Y-%m-%d"), edited=time.strftime("%Y-%m-%d", time.gmtime(ed / 1000)) if ed else None, cols=cols, rows=rows))); t.rename(p); print(id, len(rows), "of", n, "edited", ed and time.strftime("%Y-%m-%d", time.gmtime(ed / 1000)), flush=True)
def tech(v):
    v = str(v or "").upper()
    for k, r in dict(LED=r"LED|^L$", LPS="LPS", HPS="HPS|HIGH", MV="MV|MERC", MH="MH", IND="IND", FL="FLUOR", INC="INC").items():
        if re.search(r, v) and "NON" not in v: return k
def kelvin(m):
    """Colour temperature written in a fixture's catalogue number: 30K7, LED4K, -NW- (Leotek neutral white), GE's 7407 (70 CRI, 4000 K)."""
    for r, k in ((r"(?<!\d)([345])0K|LED-?([2345])K|\b([345])K\b", 0), (r"-WW-", 3000), (r"-NW-|N40|7407|/840/|/740/|UAC-40|ALED|BLED", 4000), (r"5407", 4000)):
        g = re.search(r, m)
        if g: return k or 1000 * int(next(x for x in g.groups() if x))
num = lambda v: float(g[1]) if (g := re.search(r"(\d+(?:\.\d+)?)", str(v or ""))) else None
def inventory():
    P, info, lm, src, stat = [], [], [], [], {}
    for si, (id, s) in enumerate(SOURCES.items()):
        if not (DIR / f"{id}.json").exists() or (os.environ.get("OPEN_ONLY") and s["terms"] == NONE): continue
        d = json.loads((DIR / f"{id}.json").read_text()); c = d["cols"]; at = {k: c.index(s[k]) + 2 for k in ("lamp", "watt", "model", "alt", "lumens", "heads") if k in s}; kk = kl = 0
        for r in d["rows"]:
            f = lambda k: r[at[k]] if k in at else None
            m = f"{f('model') or ''} {f('alt') or ''}"; T = tech(f("lamp")) or tech(m) or ("LED" if kelvin(m) else None); W = num(f("watt")) or (float(g[1]) if (g := re.search(r"(?<!\d)(\d{2,3})W|:\s+(\d{2,3})", m)) and g[1] else None); L = num(f("lumens"))
            if T == "LED" and W and W > 200: W = None                          # the old lamp's wattage, left in the record
            if not L and W and T: L = W * LMW[T]
            K = kelvin(m) if T in (None, "LED") else KELVIN[T]; two = 2 if str(f("heads") or "")[:4] in ("Twin", "2") else 1
            aK, aL = K is None, not L or not 300 <= L <= 60000; K = K or s["k"]; L = (6000 if aL else L) * two; kk += not aK; kl += not aL
            P.append(world(r[0], r[1])); info.append(CCT.index(min(CCT, key=lambda q: abs(q - K))) | aK << 5 | aL << 6); lm.append(L); src.append(si)
        stat[id] = dict(name=s["name"], url=s["url"], terms=s["terms"], fetched=d["fetched"], edited=d["edited"], lamps=len(d["rows"]), colour_known=kk, brightness_known=kl); print(id, stat[id]["lamps"], "colour known", kk, "brightness known", kl)
    P = np.array(P).reshape(-1, 2); ok = (abs(P) < HALF).all(1); full = np.array([s["full"] for s in SOURCES.values()], bool)[np.array(src, int)]
    return P[ok], np.array(info, int)[ok], np.array(lm, float)[ok], full[ok], stat
def world(lon, lat): return (np.radians(lon) * 6378137 - CMX) * K, (CMY - np.log(np.tan(np.pi / 4 + np.radians(lat) / 2)) * 6378137) * K
metric = lambda g: shapely.transform(g, lambda c: np.column_stack(world(c[:, 0], c[:, 1])))
KINDS = ["residential", "office", "hotel", "retail", "public", "religious", "other", "unlit"]
BY = {"residential": "apartments residential house detached semidetached_house terrace dormitory static_caravan bungalow houseboat cabin", "office": "office commercial", "hotel": "hotel", "retail": "retail supermarket kiosk mall",
 "public": "government public civic university school college kindergarten hospital library train_station transportation fire_station post_office sports_centre sports_hall pavilion",
 "religious": "church cathedral chapel religious synagogue mosque temple monastery shrine", "other": "industrial warehouse hangar service manufacture factory military",
 "unlit": "stadium grandstand shed garage garages carport roof shelter barn greenhouse farm_auxiliary stable hut toilets storage_tank silo outbuilding parking bunker bridge_structure boathouse guardhouse allotment_house cowshed sty ger wayside_shrine"}
CLS = {c: KINDS.index(k) for k, v in BY.items() for c in v.split()}; HOUSE = set("house detached semidetached_house terrace static_caravan bungalow houseboat cabin".split())
def buildings():
    """Oriented boxes for every building that is not an ordinary house, and the built-up density grid. A house needs no record: it is the viewer's default."""
    c = duckdb.connect(); cur = c.execute(f"select height, num_floors, class, wkb from '{RAW}/buildings.parquet'"); B = []
    while (d := cur.fetchmany(200000)):
        g = shapely.from_wkb([r[3] for r in d]); h = np.array([r[0] or (r[1] or 0) * 3.3 for r in d], float); k = np.array([CLS.get(r[2], 6) if r[2] else -1 for r in d]); hs = np.array([r[2] in HOUSE for r in d]); g = metric(g); p = shapely.get_coordinates(shapely.centroid(g)); a = shapely.area(g)
        o = shapely.oriented_envelope(g[(ix := np.flatnonzero(~hs))]); box = np.zeros((len(d), 3)); poly = shapely.get_type_id(o) == 3; q = shapely.get_coordinates(o[poly]).reshape(-1, 5, 2); e0, e1 = q[:, 1] - q[:, 0], q[:, 2] - q[:, 1]; l0, l1 = np.hypot(*e0.T), np.hypot(*e1.T); s = l0 < l1; e = np.where(s[:, None], e1, e0)
        box[ix[poly]] = np.column_stack([np.maximum(l0, l1) / 2, np.minimum(l0, l1) / 2, np.arctan2(e[:, 1], e[:, 0]) % np.pi]); mid = p.copy(); mid[ix[poly]] = (q[:, 0] + q[:, 2]) / 2
        B.append(np.column_stack([mid, a, h, k, hs, box])); print("buildings", sum(map(len, B)), flush=True)
    b = np.concatenate(B); b = b[(abs(b[:, :2]) < HALF - 1).all(1)]; x, z, a, h, k = b[:, 0], b[:, 1], b[:, 2], b[:, 3], b[:, 4].astype(int); n = 2 * HALF // 256; ij = tuple(((b[:, 1::-1] + HALF) // 256).astype(int).T)
    cnt = np.zeros((n, n)); np.add.at(cnt, ij, 1); cov = np.zeros((n, n)); np.add.at(cov, ij, a / 65536); dens = np.maximum(ndi.uniform_filter(cnt, 3) / 20, ndi.uniform_filter(cov, 3) / .10)
    # no class recorded: small and low is a shed, big or tall follows the classified buildings around it, the rest is housing
    un = k < 0; k[un] = 0; k[un & (a < 40) & (h < 4)] = 7; amb = un & ((a > 500) | (h > 18)); kn = np.flatnonzero(~un & (k != 7) & ~((b[:, 5] > 0) & (a < 250)))
    d, i = cKDTree(b[kn, :2]).query(b[amb, :2], k=7); w = 1 / (d + 30); vote = np.zeros((amb.sum(), 8)); np.add.at(vote, (np.arange(len(i))[:, None], k[kn][i]), w)
    tall = h[amb] > 18; vote[:, 4:6] = 0; vote[tall, 3] = vote[tall, 6] = 0; vote[~tall & (a[amb] > 1500), 0] *= .4; vote[d[:, 0] > 900] = 0; best = vote.argmax(1); best[(vote.max(1) == 0) & (a[amb] > 1500)] = 6; k[amb] = best
    keep = (b[:, 6] > 0) & ((k > 0) | (h > 15) | (a > 500)) & (b[:, 5] == 0); r = np.flatnonzero(keep); r = r[np.argsort(-a[r])]
    st = {q: dict(classified=int(((k == j) & ~un).sum()), guessed=int(((k == j) & un).sum())) for j, q in enumerate(KINDS)}; print(st, "stored", len(r))
    return (x[r], z[r], k[r], b[r, 6], b[r, 7], b[r, 8]), dens, st
ROAD = {"motorway": (65, 14000, 1), "trunk": (50, 12000, .5), "primary": (45, 10000, .5), "secondary": (45, 8500, .6), "tertiary": (48, 6000, .8), "residential": (55, 3800, 1), "living_street": (50, 3500, 1), "unclassified": (60, 5000, 1)}   # spacing (m), lumens, built-up density needed
def inferred(known, full, dens):
    q = duckdb.sql(f"select class, flags, wkb from '{RAW}/streets.parquet' where subtype='road' and class in {tuple(ROAD)}").fetchall(); cls = np.array([r[0] for r in q]); g = metric(shapely.from_wkb([r[2] for r in q])); L = shapely.length(g); P, lm, pr = [], [], []
    span = lambda k: {i: [f["between"] or [0, 1] for f in r[1] if k in f["values"]] for i, r in enumerate(q) if r[1]}; tun, bri = span("is_tunnel"), span("is_bridge")      # long bridges are lit even though nothing is built around them
    for j, (c, (sp, lum, need)) in enumerate(ROAD.items()):
        i = np.flatnonzero((cls == c) & (L > sp * .45)); n = np.maximum(1, np.round(L[i] / sp)).astype(int); r = np.repeat(i, n); m = np.concatenate([np.arange(v) for v in n]); s = (m + .5) * L[r] / np.repeat(n, n)
        a, b = (shapely.get_coordinates(shapely.line_interpolate_point(g[r], np.clip(s + o, 0, L[r]))) for o in (-1, 1)); t = b - a; t /= np.maximum(np.hypot(*t.T), 1e-6)[:, None]; side = np.where(m % 2, 1, -1)[:, None]; p = (a + b) / 2 + np.column_stack([-t[:, 1], t[:, 0]]) * side * (3.5 if lum < 5000 else 5.5)
        ok = (abs(p) < HALF - 1).all(1); ij = np.clip((p + HALF) // 256, 0, dens.shape[0] - 1).astype(int); f = s / L[r]; on = lambda D: np.array([any(v[0] <= y <= v[1] for v in D.get(e, ())) for e, y in zip(r.tolist(), f.tolist())], bool); ok &= (dens[ij[:, 1], ij[:, 0]] >= need) | (on(bri) & (j < 3) & (L[r] > 700)); ok &= ~on(tun)
        P.append(p[ok]); lm.append(np.full(ok.sum(), lum)); pr.append(np.full(ok.sum(), j))
    P, lm, pr = map(np.concatenate, (P, lm, pr)); fast = pr == 0; d = cKDTree(known).query(P)[0]
    # where a city lists all its lamps, a gap is a dark street, not a missing record; freeways are the state's, so they are never on a city's list
    n = 2 * HALF // 256; m = np.zeros((n, n)); f = known[full]; np.add.at(m, tuple(((f[:, ::-1] + HALF) // 256).astype(int).T), 1); m = ndi.uniform_filter(m, 3) * 9 >= 6; ij = ((P + HALF) // 256).astype(int); keep = (d > 45) & (fast | ~m[ij[:, 1], ij[:, 0]]); P, lm = P[keep], lm[keep]
    alive = np.ones(len(P), bool)
    for a, b in cKDTree(P).query_pairs(24, output_type="ndarray")[:]:
        if alive[a] and alive[b]: alive[max(a, b)] = False
    return P[alive], lm[alive]
def build():
    P, info, lm, full, stat = inventory()
    o = shapely.get_coordinates(shapely.from_wkb([r[0] for r in duckdb.sql(f"select wkb from '{RAW}/structures.parquet' where class='street_lamp'").fetchall()])); o = np.column_stack(world(o[:, 0], o[:, 1])); o = o[(abs(o) < HALF).all(1)]
    if len(P): o = o[cKDTree(P).query(o)[0] > 15]
    print("mapped lamps not in an inventory", len(o)); b, dens, bst = buildings(); known = np.concatenate([P, o]); g, gl = inferred(known, np.concatenate([full, np.zeros(len(o), bool)]), dens); print("inferred", len(g))
    A = np.concatenate([P, o, g]); I = np.concatenate([info, np.full(len(o), 3 | 1 << 3 | 3 << 5), np.full(len(g), 4 | 2 << 3 | 3 << 5)]).astype(np.uint8); M = np.clip(np.concatenate([lm, np.full(len(o), 5000), gl]) / 150, 1, 255).astype(np.uint8)
    u = ((A + HALF) / 2).round().clip(0, 65535).astype("<u2"); s = np.lexsort((u[:, 0], u[:, 1] >> 7, u[:, 0] >> 7)); x, z, k, l, w, t = b; bx, bz = (((v + HALF) * 2).round().astype(int) for v in (x, z)); c8 = lambda v: np.clip(np.round(v), 1, 255).astype(np.uint8)
    raw = np.array([len(A), len(x)], "<u4").tobytes() + b"".join(v.tobytes() for v in (u[s, 0], u[s, 1], I[s], M[s], (bx & 65535).astype("<u2"), (bz & 65535).astype("<u2"), (bx >> 16 | bz >> 16 << 2 | k << 4).astype(np.uint8), c8(l), c8(w), (np.round(t / np.pi * 256).astype(int) % 256).astype(np.uint8)))
    OUT.mkdir(parents=True, exist_ok=True); meta = dict(built=time.strftime("%Y-%m-%d"), lamps=dict(inventory=len(P), mapped=len(o), inferred=len(g)), buildings=bst, sources=stat)
    for f, d in (("night.bin", gzip.compress(raw, 9)), ("night.json", json.dumps(meta, ensure_ascii=False).encode())): q = OUT / (f + ".part"); q.write_bytes(d); q.rename(OUT / f); print(f, len(d), "bytes")
if __name__ == "__main__":
    a = sys.argv[1] if len(sys.argv) > 1 else "all"
    if a in ("fetch", "all"): fetch()
    if a in ("build", "all"): build()
