"""Regions: the squares the world is cut into, and the one command that builds any of them.

usage: world.py where LON LAT                     the grid square a place is in
       world.py new ID LON LAT "Name" [--within "Place, as Overture names it" ...]
                                                  write regions/ID.json and survey it
       world.py survey ID                         look up again which lidar, photos and elevation cover it
       world.py plan ID                           what a build would cover, download and store
       world.py build ID ... [--only STEP ...] [--dry]
                                                  every step not yet done; safe to interrupt and run again. Several regions
                                                  are built one after another, and one that fails does not hold up the rest
       world.py status                            every region: what is built, and the space it takes
       world.py trim ID [--yes]                   delete a finished region's downloads and 8 m grid, which a build can make again
       world.py grid [OUT.json]                   every square with land, and the best data there is for it
A region is 131 km square. Grid squares (r{row}c{column}) tile the Earth between 75 S and 75 N with at least 3 km of
overlap. A region of its own can sit anywhere, so that a city or county need not be cut in two.
"""
import json, math, os, re, shutil, subprocess, sys, time, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; HERE = Path(__file__).parent; REG = ROOT / "regions"
SIZE, STEP = 131.072, 128.0                # km: a region, and from one grid square to the next at most
KM = 111.32
RES = "https://raw.githubusercontent.com/hobuinc/usgs-lidar/master/boundaries/resources.geojson"
def square(lon, lat):
    """Grid square of a place: (row, column, centre lon, centre lat)."""
    dla = STEP / KM; r = math.floor(lat / dla); la = (r + .5) * dla; worst = max(abs(r), abs(r + 1)) if r >= 0 else max(abs(r + 1), abs(r)); edge = min(abs(r), abs(r + 1)) * dla
    n = math.ceil(360 * KM * math.cos(math.radians(edge)) / STEP); c = int((lon + 180) / 360 * n) % n; return r, c, (c + .5) * 360 / n - 180, la       # columns are spaced at the row's wider edge, so none gap
def label(r, c): return f"r{'n' if r >= 0 else 's'}{abs(r):02d}c{c:03d}"
def origin(lon, lat): x = math.radians(lon) * 6378137; y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * 6378137; return dict(lat0=lat, cmx=round(x, 3), cmy=round(y, 3))
def edges(s):
    """West, south, east, north in degrees."""
    k = math.cos(math.radians(s["lat0"])); h = 65536 / k; f = lambda y: math.degrees(2 * math.atan(math.exp(y / 6378137)) - math.pi / 2); g = lambda x: math.degrees(x / 6378137); return g(s["cmx"] - h), f(s["cmy"] - h), g(s["cmx"] + h), f(s["cmy"] + h)
def load(i):
    p = REG / f"{i}.json"
    if not p.exists(): sys.exit(f"no region {i}; there are: " + ", ".join(sorted(q.stem for q in REG.glob("*.json"))))
    return json.loads(p.read_text())
def save(i, s):
    REG.mkdir(exist_ok=True); t = json.dumps(s, indent=1, ensure_ascii=False); t = re.sub(r"\[\s+([-\d.,\s]+?)\s+\]", lambda m: "[" + re.sub(r"\s+", " ", m[1]) + "]", t); (REG / f"{i}.json").write_text(t + "\n")
def year(n):
    """Year a survey was flown, from its name: CA_X_2_2022, CA_X_3_B23, USGS_LPC_CA_X_2017_LAS_2018."""
    m = re.findall(r"(?<!\d)(20[0-3]\d)(?!\d)", n); d = re.findall(r"_[A-E](\d\d)(?!\d)", n); return int(m[0]) if m else 2000 + int(d[0]) if d else 2000
_res = None
def surveys():
    """USGS lidar surveys that can be streamed: [(name, year, outline)]."""
    global _res
    import shapely
    if _res is None:
        f = Path(os.environ.get("VOXEL_DATA", ROOT / "data")) / "cache/usgs_lidar.geojson"
        if not f.exists() or time.time() - f.stat().st_mtime > 30 * 86400: f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(urllib.request.urlopen(RES, timeout=120).read())
        _res = [(q["properties"]["name"], year(q["properties"]["name"]), shapely.make_valid(shapely.from_geojson(json.dumps(q["geometry"])))) for q in json.loads(f.read_text())["features"]]
    return _res
def timezone(lon, lat):
    try: return json.load(urllib.request.urlopen(f"https://api.open-meteo.com/v1/forecast?latitude={lat:.1f}&longitude={lon:.1f}&timezone=auto&current=temperature_2m", timeout=30))["timezone"]
    except Exception: return "UTC"
def survey(i):
    import shapely
    s = load(i); w, so, e, n = edges(s); box = shapely.box(w, so, e, n); hit = sorted(((a, y, p.intersection(box)) for a, y, p in surveys() if p.intersects(box)), key=lambda a: -a[1]); hit = [h for h in hit if h[2].area / box.area > .0005]
    seen = shapely.union_all([p for _, _, p in hit]).area / box.area if hit else 0; s["lidar"] = [a for a, _, _ in hit]
    import globe
    usa = bool(globe.naip_list((*globe_box(s["cmx"] - 500, s["cmy"] - 500, 1000),))); s["imagery"] = "usgs" if usa else "satellite"; s["elevation"] = "3dep" if usa else "copernicus"; s["canopy"] = True; s.setdefault("tz", timezone((w + e) / 2, s["lat0"]))
    if "transit" not in s: s["transit"] = transit(s)
    save(i, s)
    print(f"{i}: {w:.2f} to {e:.2f}, {so:.2f} to {n:.2f}\n  lidar: {len(hit)} surveys over {seen:.0%} of the square" + "".join(f"\n    {y} {p.area / box.area:4.0%} {a}" for a, y, p in hit[:14]) + f"\n  colour: {s['imagery']}, elevation: {s['elevation']}, trees without lidar: satellite heights\n  time zone: {s['tz']}\n  timetables: {', '.join(t['name'] for t in s['transit'].values()) or 'none'}")
FEEDS = "https://files.mobilitydatabase.org/feeds_v2.csv"
def transit(s):
    """Published timetables that serve the region, from the Mobility Database: {id: {name, url, page}}. National ones included, if they stop here."""
    import csv, io
    w, so, e, n = edges(s); o = {}; rows = list(csv.DictReader(io.StringIO(urllib.request.urlopen(FEEDS, timeout=120).read().decode("utf8", "replace")))); gone = {r["redirect.id"] for r in rows if r["status"] == "deprecated"}
    for r in rows:
        try: a, b, c, d = (float(r[f"location.bounding_box.{k}"]) for k in ("minimum_longitude", "minimum_latitude", "maximum_longitude", "maximum_latitude"))
        except ValueError: continue
        if r["data_type"] != "gtfs" or r["status"] in ("deprecated", "inactive") or r["urls.authentication_type"] not in ("", "0") or a > e or c < w or b > n or d < so or not (r["urls.latest"] or r["urls.direct_download"]): continue
        share = (min(c, e) - max(a, w)) * (min(d, n) - max(b, so)) / max((c - a) * (d - b), 1e-6)
        if share < .02: continue
        k = re.sub(r"[^a-z0-9]+", "-", r["provider"].lower()).strip("-")[:24].strip("-")
        if k and k[0].isalpha() and k not in o: o[k] = dict(_=share, name=re.sub(r"\s*\(.*", "", r["provider"])[:40], url=r["urls.direct_download"] or r["urls.latest"], **({"mirror": r["urls.latest"]} if r["urls.latest"] and r["urls.direct_download"] else {}), **({"page": r["urls.license"]} if r["urls.license"].startswith("http") else {}))
    o = dict(sorted(o.items(), key=lambda q: -q[1].pop("_"))[:12]); return o      # those mostly here first; edit the region's file to taste
def globe_box(x, y, w): return x, y, x + w, y + w
def new(i, lon, lat, name, within):
    if not re.fullmatch(r"[a-z][a-z0-9-]{1,30}", i): sys.exit("an ID is lower-case letters, digits and dashes")
    if (REG / f"{i}.json").exists(): sys.exit(f"regions/{i}.json exists")
    s = dict(name=name, place=name, **origin(lon, lat), sea=True, detail=dict(within=within, all=True) if within else dict(built=.05), views={name: [round(lon, 4), round(lat, 4), 90000, 0, 38]}); save(i, s); survey(i)
# --- building --------------------------------------------------------------------------------------------------------
# name, command, what it leaves in the region's data folder, and whether a failure can be lived with
STEPS = [("elevation", ["fetch_rasters.py", "dem"], "raw/bay_dem_7_7.tif|raw/bay_dsm.npy"), ("colour", ["fetch_bay_imagery.py"], "raw/bay_rgb.npy"), ("buildings", ["fetch_buildings.py"], "raw/buildings.parquet"), ("water", ["fetch_water.py"], "raw/water.parquet"),
         ("map", ["fetch_streets.py"], "raw/structures.parquet"), ("trees", ["fetch_canopy.py"], "raw/canopy8.npy"), ("coarse", ["voxelize.py", "bay"], "grid/bay.npz"), ("detail", ["hires.py", "run"], None), ("transit", ["fetch_transit.py"], None),
         ("tiles", ["build.py"], None), ("names", ["names.py"], "search.json.gz"), ("lights", ["lights.py"], "night.bin")]
def skip(n, s): return n == "transit" and not s.get("transit") or n == "trees" and not s.get("canopy")
FIRST = ("elevation", "colour", "buildings", "water", "map", "trees")          # downloads that do not need each other
def where_data(i, s):
    d = Path(os.environ.get("VOXEL_DATA", ROOT / "data")); return d if s.get("stored") == "root" else d / "regions" / i
def build(i, only, dry):
    from concurrent.futures import ThreadPoolExecutor
    s = load(i); D = where_data(i, s); (D / "logs").mkdir(parents=True, exist_ok=True); (D / "raw").mkdir(exist_ok=True); (D / "grid").mkdir(exist_ok=True); env = dict(os.environ, VOXEL_REGION=i)
    def needed(n, out): return n in only if only else not skip(n, s) and not (out and any((D / o).exists() for o in out.split("|")))
    todo = [(n, c) for n, c, out in STEPS if needed(n, out)]; print(f"{i}: " + ", ".join(n for n, _ in todo), flush=True)
    if dry: return
    awake()
    def run(a):
        n, c = a; t = time.time(); log = D / f"logs/{n}.log"
        with open(log, "w") as f: r = subprocess.run([sys.executable, "-u", HERE / c[0], *c[1:]], env=env, stdout=f, stderr=subprocess.STDOUT).returncode
        tail = (log.read_text().strip().splitlines() or [""])[-1][:160]; print(f"{'ok    ' if not r else 'FAILED'} {n:10} {time.time() - t:6.0f}s  {tail}", flush=True); return r
    with ThreadPoolExecutor(3) as ex: bad = [r for r in ex.map(run, [a for a in todo if a[0] in FIRST]) if r]
    for a in [a for a in todo if a[0] not in FIRST]:
        if bad: sys.exit("stopped; the log of the step that failed is in " + str(D / "logs"))
        if run(a): bad.append(1)
        elif a[0] == "coarse" and s.get("stored") != "root": stand(i, load(i))
    if bad: sys.exit(1)
def stand(i, s):
    """Adds the height of the ground to the region's views, so the camera looks at the place and not under it."""
    import numpy as np
    g = np.load(where_data(i, s) / "grid/bay.npz")["ground"]; k = math.cos(math.radians(s["lat0"]))
    for v in s["views"].values(): o = origin(v[0], v[1]); x, z = (o["cmx"] - s["cmx"]) * k, (s["cmy"] - o["cmy"]) * k; v[5:] = [int(g[min(max(int((z + 65536) // 8), 0), 16383), min(max(int((x + 65536) // 8), 0), 16383)] / 10) + 20]
    save(i, s)
def awake():
    """A Mac on mains power stays awake until this process ends: a build takes hours, and stops while it sleeps."""
    if sys.platform == "darwin" and shutil.which("caffeinate"): subprocess.Popen(["caffeinate", "-is", "-w", str(os.getpid())], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def plan(i):
    s = load(i); subprocess.run([sys.executable, HERE / "hires.py", "plan"], env=dict(os.environ, VOXEL_REGION=i)); free = shutil.disk_usage(ROOT).free / 1e9
    print(f"per km2, as measured in Placer County (see docs/regions.md); {free:.0f} GB free now")
def size(p): return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) / 1e9 if p.is_dir() else p.stat().st_size / 1e9 if p.exists() else 0
def tiles_of(i, s): return Path(os.environ.get("VOXEL_TILES", ROOT / "public")) / ("tiles" if s.get("stored") == "root" else f"regions/{i}/tiles")
def status():
    for p in sorted(REG.glob("*.json")):
        i = p.stem; s = load(i); D = where_data(i, s); T = tiles_of(i, s); own = [q for q in (D.iterdir() if D.exists() else ()) if q.name != "regions"]; todo = [n for n, _, out in STEPS if out and not skip(n, s) and not any((D / o).exists() for o in out.split("|"))]
        print(f"{i:16} {s['name'][:24]:24} {'on the map' if (T / 'root.json').exists() else 'not built ':10}  tiles {size(T):6.1f} GB  working files {sum(map(size, own)):6.1f} GB" + (f"  missing: {', '.join(todo)}" if todo else ""))
SCRAP = ("raw/bay_*.npy", "raw/bay_*.tif", "raw/canopy8.npy", "raw/s2", "raw/photo05", "grid/bay.npz")       # not the 1 m grids: those took hours of lidar
def trim(i, yes):
    s = load(i); D = where_data(i, s)
    if s.get("stored") == "root": sys.exit("the Bay Area's downloads are shared with its own scripts; not touched")
    if not (tiles_of(i, s) / "root.json").exists(): sys.exit(f"{i} has no finished tiles yet")
    L = [q for g in SCRAP for q in sorted(D.glob(g))]; print(f"{i}: {sum(map(size, L)):.1f} GB in {len(L)} places" + ("" if yes else "; add --yes to delete"))
    for q in L:
        print("  ", q.relative_to(D), f"{size(q):.2f} GB")
        if yes: shutil.rmtree(q) if q.is_dir() else q.unlink()
def grid(out):
    """Squares with land, from Natural Earth's outlines, and how much of each has USGS lidar."""
    import shapely, numpy as np
    u = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_land.geojson"; land = shapely.union_all([shapely.make_valid(shapely.from_geojson(json.dumps(f["geometry"]))) for f in json.loads(urllib.request.urlopen(u, timeout=120).read())["features"]]); shapely.prepare(land)
    L = shapely.STRtree([p for _, _, p in surveys()]); lid = L.geometries; o = []; dla = STEP / KM
    for r in range(math.floor(-60 / dla), math.ceil(75 / dla)):
        la = (r + .5) * dla; c = 0; _, _, _, _ = square(0, la); n = math.ceil(360 * KM * math.cos(math.radians(min(abs(r), abs(r + 1)) * dla)) / STEP); h = SIZE / KM / 2
        for c in range(n):
            lo = (c + .5) * 360 / n - 180; w = h / math.cos(math.radians(la)); b = shapely.box(lo - w, la - h, lo + w, la + h)
            if not land.intersects(b): continue
            q = L.query(b, predicate="intersects"); us = shapely.union_all([lid[k].intersection(b) for k in q]).area / b.area if len(q) else 0; o.append([label(r, c), round(lo, 3), round(la, 3), round(land.intersection(b).area / b.area, 3), round(float(us), 3)])
    if out: Path(out).write_text(json.dumps(dict(columns=["id", "lon", "lat", "land", "usgs_lidar"], squares=o), separators=(",", ":")))
    k = math.cos; km = sum(a[3] * SIZE ** 2 for a in o); print(f"{len(o)} squares with land, {sum(a[3] > .5 for a in o)} of them mostly land; about {km / 1e6:.0f} M km2 counting overlaps; {sum(a[4] > .3 for a in o)} squares have USGS lidar over 30% or more"); return o
if __name__ == "__main__":
    a = sys.argv[1:]; take = lambda f: [a[j + 1] for j, v in enumerate(a[:-1]) if v == f]
    if a[:1] == ["where"] and len(a) == 3: r, c, lo, la = square(float(a[1]), float(a[2])); print(label(r, c), f"centre {lo:.3f} {la:.3f}")
    elif a[:1] == ["new"] and len(a) >= 5: new(a[1], float(a[2]), float(a[3]), a[4], take("--within"))
    elif a[:1] == ["survey"] and len(a) == 2: survey(a[1])
    elif a[:1] == ["plan"] and len(a) == 2: plan(a[1])
    elif a[:1] == ["build"] and len(a) > 1 and a[1][:1] != "-":
        ids = a[1:next((j for j, v in enumerate(a) if v[:2] == "--"), len(a))]; lost = []
        for i in ids:
            try: build(i, take("--only"), "--dry" in a)
            except (SystemExit, Exception) as e:
                lost.append(i); print(f"{i}: {e}", flush=True)
        if lost: sys.exit("not finished: " + ", ".join(lost))
    elif a == ["status"]: status()
    elif a[:1] == ["trim"] and len(a) > 1: trim(a[1], "--yes" in a)
    elif a[:1] == ["grid"]: grid(a[1] if len(a) > 1 else None)
    else: sys.exit(__doc__)
