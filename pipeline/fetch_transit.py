"""Published timetables (GTFS static, no keys) packed for server/transit.mjs: data/transit/<agency>.json

usage: fetch_transit.py [bart muni caltrain vta ...]   (default: all; run again every few weeks, and restart the server)
Zips are kept in data/gtfs/<agency>/ by their dates, so next month's timetable can be published before this month's ends.
Shapes are in world metres. Overture rail and roads (streets.parquet) say where they are in a tunnel or on a bridge.
"""
import csv, io, json, re, sys, time, urllib.request, zipfile
from collections import defaultdict
import numpy as np
import duckdb, shapely, shapely.ops
from geo import *
UA = {"User-Agent": "Mozilla/5.0 (compatible; live-map)"}
STEP = 20                          # metres between height samples along a shape
SURFACE, TUNNEL, TUBE, BRIDGE = range(4)
SRC = {
    "bart": dict(name="BART", page="https://www.bart.gov/schedules/developers/gtfs", links=r"/sites/default/files/[\d-]+/google_transit_\d+-\d+_v\d+\.zip", url="https://www.bart.gov/dev/schedules/google_transit.zip"),
    "muni": dict(name="Muni", url="https://muni-gtfs.apps.sfmta.com/data/muni_gtfs-current.zip"),
    "caltrain": dict(name="Caltrain", url="https://data.trilliumtransit.com/gtfs/caltrain-ca-us/caltrain-ca-us.zip"),
    "vta": dict(name="VTA", url="https://gtfs.vta.org/gtfs_vta.zip"),
}
def http(u, tries=3):
    for k in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=120).read()
        except Exception:
            if k == tries - 1: raise
            time.sleep(3)
def table(z, n):
    if n + ".txt" not in z.namelist(): return []
    return [{k.strip(): (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(io.TextIOWrapper(z.open(n + ".txt"), "utf-8-sig"), skipinitialspace=True)]
def span(z):
    c, d = table(z, "calendar"), table(z, "calendar_dates")
    return min([r["start_date"] for r in c] or [r["date"] for r in d]), max([r["end_date"] for r in c] + [r["date"] for r in d if r["exception_type"] == "1"])
def download(a):
    s, out = SRC[a], ROOT / "data/gtfs" / a; out.mkdir(parents=True, exist_ok=True); urls = [s["url"]]
    if "page" in s: urls = ["https://www.bart.gov" + u for u in sorted(set(re.findall(s["links"], http(s["page"]).decode("utf8", "replace"))))] + urls
    for u in urls:
        b = http(u); z = zipfile.ZipFile(io.BytesIO(b)); lo, hi = span(z)
        (out / f"{lo}-{hi}.zip").write_bytes(b); print(a, u.rsplit("/", 1)[1], lo, hi, len(b) // 1024, "kB", flush=True)
def feeds(a):
    """Downloaded timetables still in use, each cut off on the day the next one starts."""
    today = time.strftime("%Y%m%d"); fs = []
    for p in sorted((ROOT / "data/gtfs" / a).glob("????????-????????.zip"), key=lambda p: p.stat().st_mtime):
        lo, hi = p.stem.split("-"); fs = [f for f in fs if f[0] < lo] + [[lo, hi, p]]      # a newer file replaces any that start later
    for f, g in zip(fs, fs[1:]): f[1] = min(f[1], (np.datetime64(f"{g[0][:4]}-{g[0][4:6]}-{g[0][6:]}") - np.timedelta64(1, "D")).astype(str).replace("-", ""))
    return [f for f in fs if f[1] >= today]

# ---- tunnels and bridges
def structures():
    """Pieces of rail and road as (tree, kind, group): group 0 subway, 1 light rail, 2 mainline, 3 road."""
    q = f"""select case when subtype='road' then 3 when class='subway' then 0 when class in ('light_rail','tram') then 1 when class='standard_gauge' then 2 else 9 end g,
      list_concat(coalesce(flags,[]), coalesce(rail_flags,[])) fl, wkb, name from '{RAW}/streets.parquet'
      where (subtype='rail' and class in ('subway','light_rail','tram','standard_gauge','unknown')) or (subtype='road' and class in ('motorway','trunk','primary','secondary','tertiary','residential','unclassified'))"""
    L, K, G = [], [], []
    for g, fl, wkb, name in duckdb.connect().execute(q).fetchall():
        ln = shapely.from_wkb(bytes(wkb)); c = shapely.get_coordinates(ln); x, y = world(c[:, 0], c[:, 1]); ln = shapely.LineString(np.column_stack([x, y]))
        cuts = [(TUNNEL if "is_tunnel" in f["values"] else BRIDGE, *(f["between"] or (0, 1))) for f in fl or [] if f["values"] and ("is_tunnel" in f["values"] or "is_bridge" in f["values"])]
        at = sorted({0., 1., *(t for _, a, b in cuts for t in (a, b))})
        for a, b in zip(at, at[1:]):
            if b - a < 1e-6: continue
            k = next((k for k, u, v in cuts if u <= (a + b) / 2 <= v), SURFACE); L.append(shapely.ops.substring(ln, a, b, normalized=True)); K.append(k); G.append(g)
    return shapely.STRtree(L), np.array(L, object), np.array(K), np.array(G)
def world(lon, lat):
    return (np.radians(lon) * 6378137 - CMX) * K, -(np.log(np.tan(np.pi / 4 + np.radians(lat) / 2)) * 6378137 - CMY) * K
def runs(m):
    e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0])); return list(zip(e[::2], e[1::2]))
def tidy(m, gap, least):
    """Fill gaps shorter than `gap` samples, then drop runs shorter than `least`."""
    m = m.copy()
    for a, b in runs(~m):
        if b - a <= gap and a > 0 and b < len(m): m[a:b] = True
    for a, b in runs(m):
        if b - a < least: m[a:b] = False
    return m
class Ground:
    def __init__(s): s.a = np.load(ROOT / "data/grid/bay.npz")["ground"]
    def at(s, x, z): n = s.a.shape[0]; i = lambda v: np.clip(((v + HALF) / 8).astype(int), 0, n - 1); return np.maximum(0, s.a[i(z), i(x)] / 10)
def profile(xy, s, mode, G, st):
    """Kind and height every STEP metres. Tunnel heights are the track's own, everything else is bare ground."""
    n = int(np.ceil(s[-1] / STEP)) + 1; q = np.minimum(np.arange(n) * STEP, s[-1]); p = np.column_stack([np.interp(q, s, xy[:, i]) for i in (0, 1)]); y = G.at(p[:, 0], p[:, 1]); kind = np.zeros(n, int)
    if mode is None: return kind, y
    d = np.gradient(p, axis=0); d /= np.maximum(1e-6, np.hypot(*d.T))[:, None]; tree, L, KI, GR = st; near = 18 if mode < 2 else 12
    i, j = tree.query(shapely.points(p), predicate="dwithin", distance=near); ok = GR[j] == mode; i, j = i[ok], j[ok]
    if len(i):
        a = shapely.line_locate_point(L[j], shapely.points(p[i])); u = shapely.get_coordinates(shapely.line_interpolate_point(L[j], np.maximum(0, a - 4))); v = shapely.get_coordinates(shapely.line_interpolate_point(L[j], a + 4))
        w = v - u; w /= np.maximum(1e-6, np.hypot(*w.T))[:, None]; ok = np.abs((w * d[i]).sum(1)) > .85; i, j = i[ok], j[ok]; dist = shapely.distance(L[j], shapely.points(p[i]))
        best = np.full((n, 4), 1e9)
        for k in (SURFACE, TUNNEL, BRIDGE): m = KI[j] == k; np.minimum.at(best[:, k], i[m], dist[m])
        # Muni Metro and streetcars share Market Street one above the other, so for light rail a tunnel wins
        tun = best[:, TUNNEL] < near if mode < 2 else best[:, TUNNEL] < np.minimum(near, best[:, SURFACE]); tun = tidy(tun, 8, 3); bri = tidy((best[:, BRIDGE] < np.minimum(near, best[:, SURFACE] + 1)) & ~tun, 2, 1)
        kind[bri] = BRIDGE; kind[tun] = TUNNEL
    for a, b in runs(kind == TUNNEL):
        in0, in1 = a == 0, b == n; g = y[a:b]; w = min(9, len(g) | 1); g = np.convolve(np.pad(g, w // 2, "edge"), np.ones(w) / w, "valid")[:len(g)]; r = np.arange(b - a) * STEP; e0 = y[a] - (14 if in0 else 0); e1 = y[b - 1] - (14 if in1 else 0)
        goal = np.minimum(np.interp(r, [0, max(1, r[-1])], [e0, e1]), g - 12)          # through hills, not over them
        water = g < 1
        if mode == 0 and water.sum() * STEP > 3000: kind[a:b][water] = TUBE; goal[water] = -18
        if not in0: goal = np.maximum(goal, e0 - r * .06)
        if not in1: goal = np.maximum(goal, e1 - r[::-1] * .06)
        for _ in range(2):                                                               # no steeper than 6%, either way
            for k in range(1, len(goal)): goal[k] = min(goal[k], goal[k - 1] + STEP * .06)
            goal = goal[::-1]
        y[a:b] = goal
    return kind, y
def place(xy, s, stops):
    """Distance along the shape of each stop, never going backwards, by least squared distance over all candidates."""
    A, B = xy[:-1], xy[1:]; d = B - A; l2 = np.maximum(1e-9, (d ** 2).sum(1)); cand = []
    for q in stops:
        t = np.clip(((q - A) * d).sum(1) / l2, 0, 1); e = ((A + d * t[:, None] - q) ** 2).sum(1); m = np.flatnonzero((e <= np.r_[1e18, e[:-1]]) & (e <= np.r_[e[1:], 1e18]) & (e < e.min() + 150 ** 2)); cand.append((s[m] + np.sqrt(l2[m]) * t[m], e[m]))
    cost, back = cand[0][1], []
    for (p, _), (c, e) in zip(cand, cand[1:]):
        o = np.argsort(p, kind="stable"); run = np.minimum.accumulate(cost[o]); arg = o[np.array([np.flatnonzero(cost[o] == v)[0] for v in run])]; k = np.searchsorted(p[o], c + 1e-6, side="right") - 1
        cost = np.where(k >= 0, run[np.maximum(k, 0)], 1e12) + e; back.append(np.where(k >= 0, arg[np.maximum(k, 0)], 0))
    k = int(np.argmin(cost)); out = [cand[-1][0][k]]
    for b, (c, _) in zip(back[::-1], cand[-2::-1]): k = b[k]; out.append(c[k])
    return np.maximum.accumulate(np.array(out[::-1]))

# ---- vehicle kinds and track type, by agency
def kind_of(a, r):
    t = r["route_type"]
    if a == "bart": return ("OAC", None) if r["route_short_name"].startswith("Grey") else ("BUS", 3) if r["route_id"].startswith("BB") else ("BART", 0)
    if a == "muni": return ("CABLE", None) if t == "5" else ("PCC", None) if r["route_id"] == "F" else ("LRV", 1) if t == "0" else ("BUS", 3)
    if a == "caltrain": return ("CALTRAIN", 2) if t == "2" else ("VBUS", 3)
    return ("VLRV", 1) if t == "0" else ("VBUS", 3)
sec = lambda t: (lambda h, m, s: h * 3600 + m * 60 + s)(*map(int, t.split(":")))
def pack(a, G, st):
    fs = feeds(a)
    if not fs: raise SystemExit(f"{a}: no timetable that is still valid")
    out = dict(agency=a, name=SRC[a]["name"], feeds=[], routes=[], shapes=[], stops=[], ids=[], patterns=[], timings=[], trips=[]); shapes, pats, tims, stix = {}, {}, {}, {}; far = 0
    for n, (lo, hi, path) in enumerate(fs):
        z = zipfile.ZipFile(path); svc = {}; sv = lambda s: svc.setdefault(s, f"{n}/{len(svc)}")
        cal = [[sv(r["service_id"]), "".join(r[d] for d in "monday tuesday wednesday thursday friday saturday sunday".split()), r["start_date"], r["end_date"]] for r in table(z, "calendar")]
        exc = defaultdict(list)
        for r in table(z, "calendar_dates"): exc[r["date"]].append([sv(r["service_id"]), int(r["exception_type"])])
        out["feeds"].append(dict(**{"from": lo, "to": hi}, cal=cal, exc=exc)); routes = {}
        for r in table(z, "routes"): k, mode = kind_of(a, r); routes[r["route_id"]] = len(out["routes"]); out["routes"].append([r["route_id"], r["route_short_name"] or r["route_long_name"], r["route_long_name"], k, "#" + (r["route_color"] or "888888"), mode])
        ebart = {}
        P = {r["stop_id"]: (r["stop_name"], world(float(r["stop_lon"]), float(r["stop_lat"]))) for r in table(z, "stops") if r["stop_lat"]}
        raw = defaultdict(list)
        for r in table(z, "shapes"): raw[r["shape_id"]].append((int(r["shape_pt_sequence"]), float(r["shape_pt_lon"]), float(r["shape_pt_lat"])))
        times = defaultdict(list)
        for r in table(z, "stop_times"): times[r["trip_id"]].append((int(r["stop_sequence"]), r["stop_id"], r["arrival_time"], r["departure_time"]))
        valid = {c[0] for c in cal if c[3] >= time.strftime("%Y%m%d") and c[2] <= hi} | {s for d, e in exc.items() if time.strftime("%Y%m%d") <= d <= hi for s, t in e if t == 1}
        for t in table(z, "trips"):
            if sv(t["service_id"]) not in valid or t["trip_id"] not in times: continue
            q = sorted(times[t["trip_id"]]); T = [(sec(b or c), sec(c or b)) if b or c else None for _, _, b, c in q]
            if len(q) < 2 or T[0] is None or T[-1] is None: continue
            known = [i for i, v in enumerate(T) if v]
            for i, v in enumerate(T):
                if v is None: e = int(np.interp(i, known, [T[k][0] for k in known])); T[i] = (e, e)
            ids = tuple(s for _, s, _, _ in q); r = routes[t["route_id"]]
            if a == "bart" and all(s[:3] in ("E20", "E30") for s in ids):     # the Antioch end of the Yellow line is a separate diesel train
                if r not in ebart: ebart[r] = len(out["routes"]); out["routes"].append([*out["routes"][r][:3], "EBART", *out["routes"][r][4:]])
                r = ebart[r]
            pts = raw.get(t["shape_id"]); kk = (n, t["shape_id"], ids)
            if kk not in pats:
                mode = out["routes"][r][5]
                if pts: c = np.array(sorted(pts))[:, 1:]; xy = np.column_stack(world(c[:, 0], c[:, 1]))
                else: xy = np.array([P[s][1] for s in ids])
                xy = np.round(shapely.get_coordinates(shapely.simplify(shapely.LineString(xy), .4)) * 10); xy = xy[np.r_[True, np.any(np.diff(xy, axis=0) != 0, 1)]]; key = (mode, xy.tobytes())
                if len(xy) < 2: continue
                if key not in shapes:
                    m = xy / 10; s = np.r_[0, np.cumsum(np.hypot(*np.diff(m, axis=0).T))]; kd, y = profile(m, s, mode, G, st); shapes[key] = (len(out["shapes"]), m, s)
                    e = np.flatnonzero(np.r_[True, np.diff(kd) != 0]); out["shapes"].append(dict(v=np.diff(xy, axis=0, prepend=0).astype(int).ravel().tolist(), y=np.diff(np.round(y * 2), prepend=0).astype(int).tolist(), k=[[int(i), int(kd[i])] for i in e]))
                si, m, s = shapes[key]; at = np.array([P[i][1] for i in ids]); d = place(m, s, at)
                off = np.hypot(*(np.column_stack([np.interp(d, s, m[:, i]) for i in (0, 1)]) - at).T).max(); far += off > 120
                for i in ids:
                    if i not in stix: stix[i] = len(out["stops"]); out["stops"].append(re.sub(r"\s+", " ", P[i][0])); out["ids"].append(i)
                pats[kk] = len(out["patterns"]); out["patterns"].append([si, [stix[i] for i in ids], [round(float(v)) for v in d]])
            t0 = T[0][0]; tk = tuple(v - t0 for p in T for v in p)
            if tk not in tims: tims[tk] = len(out["timings"]); out["timings"].append(np.diff(tk, prepend=0).tolist())
            out["trips"].append([t["trip_id"], r, pats[kk], tims[tk], sv(t["service_id"]), t.get("block_id") or 0, t.get("trip_headsign") or P[ids[-1]][0], t0])
    out["routes"] = [r[:5] for r in out["routes"]]; f = ROOT / "data/transit" / f"{a}.json"; f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(out, separators=(",", ":")))
    print(f"{a}: {len(out['trips'])} trips, {len(out['patterns'])} stop patterns ({far} with a stop over 120 m from its shape), {len(out['shapes'])} shapes, {len(out['timings'])} timings, valid {fs[0][0]}-{fs[-1][1]}, {f.stat().st_size / 1e6:.1f} MB", flush=True)
if __name__ == "__main__":
    which = [a for a in sys.argv[1:] if a in SRC] or list(SRC)
    if "--packonly" not in sys.argv:
        for a in which: download(a)
    G, st = Ground(), structures()
    for a in which: pack(a, G, st)
