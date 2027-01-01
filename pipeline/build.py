"""Bring the map up to date, redoing only what has changed.

usage: build.py [--dry] [--all]     after new or changed grids (hires.py, voxelize.py), photos or 0.5 m lidar

Runs, where needed: landmarks.py (models), towers.py (other tall buildings), clean.py sf, clean.py run, towers.py region, roads.py, tiles.py, names.py labels, fine.py.
--dry only says what would be done. --all redoes the zoomed-out views in full; for the rest, raise VERSION in a step's file.
Every step remembers what it was built from, so an interrupted run picks up where it stopped.
"""
import hashlib, json, subprocess, sys, time
from pathlib import Path
import numpy as np
from geo import CITY, DATA, HALF, SF, TILES
from tilefmt import OUT
G, SB, HERE = DATA / "grid", 4096, Path(__file__).parent
STATE = OUT / "state.json"                  # what the last tiles.py run was built from
def finished(d): return sorted(p for p in (G / d).glob("*_*.npz") if not p.name.endswith(".part.npz") and not p.name.startswith("sf_"))
def mt(p): return p.stat().st_mtime_ns if p.exists() else 0
def models(): return sorted(p for p in (G / "landmarks").glob("*.npz") if not p.name.endswith(".part.npz"))
def sources():
    """Every super-block's grids and San Francisco's, by name, with their times."""
    road = G / "roads"; s = {p.stem: mt(road / p.name) or mt(p) for p in finished("hires")}
    return s | {"models": [p.name for p in models()]} if not CITY else s | {"sf": [mt(p) for p in (G / "sf.npz", *sorted((G / "clean").glob("sf_*_*[0-9].npz")), *models())], "models": [p.name for p in models()]}
def code(): return hashlib.sha1(b"".join((HERE / f).read_bytes() for f in ("tiles.py", "thin.py", "tilefmt.py", "geo.py", "landmarks.py"))).hexdigest() + str(mt(G / "bay.npz"))
def changed(force=False):
    """Super-blocks (x, z) that differ from the tiles on disk, or None when everything has to be redone."""
    if force or not STATE.exists() or not (OUT / "index.json").exists(): return None
    old, new = json.loads(STATE.read_text()), sources()
    if old["code"] != code(): return None
    d = {k for k in old["src"].keys() | new.keys() if old["src"].get(k) != new.get(k)}; o = {tuple(map(int, k.split("_"))) for k in d - {"sf", "models"}}
    return o | {(SF["x0"] + i * SB, SF["z0"] + j * SB) for i in range(4) for j in range(4)} if CITY and d & {"sf", "models"} else o
def touched(blocks, L):
    """Tiles of a level that show any of these super-blocks, in themselves or in their one-cell apron."""
    s, c, o = 128 << L, 1 << L, set(); n = 2 * HALF // s
    for x, z in blocks: o |= {(i, j) for i in range(max(0, (x + HALF - c) // s), min(n - 1, (x + HALF + SB + c - 1) // s) + 1) for j in range(max(0, (z + HALF - c) // s), min(n - 1, (z + HALF + SB + c - 1) // s) + 1)}
    return o
def main(dry, force):
    import clean, fine, landmarks, roads, towers
    def run(*a):
        t = time.time(); print("->", *a, flush=True); r = subprocess.run([sys.executable, "-u", HERE / a[0], *a[1:]]).returncode; print(f"   {time.time() - t:.0f}s", flush=True)
        if r: sys.exit(f"{a[0]} failed ({r}). Run build.py again to go on from here.")
    L = landmarks.models(); new = [n for n, d in L.items() if not (p := landmarks.home(d) / f"{n}.npz").exists() or str(np.load(p)["stamp"]) != landmarks.stamp(d)]; print(f"landmark models: {len(new)} of {len(L)}", *new[:12], flush=True)
    if new and not dry: run("landmarks.py", "build")
    tall = CITY and towers.stale(); print("other tall buildings:", "check" if tall else "up to date", flush=True)
    if tall and not dry: run("towers.py")
    keys = [(SF["x0"] + a * SB, SF["z0"] + b * SB) for b in range(4) for a in range(4)] if CITY else []; st = clean.stamp([G / "sf.npz", G / "sf_float.npy"]); sf = [k for k in keys if not clean.done(clean.OUT / f"sf_{k[0]}_{k[1]}.npz", st)]
    rough = [p.stem for p in finished("hires") if not clean.done(clean.OUT / p.name, clean.stamp([clean.HI / f"{a}_{b}.npz" for a, b in clean.near(tuple(map(int, p.stem.split("_"))))]))]
    if rough and not dry: run("clean.py", "run", *rough)
    high = towers.rstale(); print(f"tall buildings elsewhere: {len(high)} super-blocks to check", flush=True)
    if high and not dry: run("towers.py", "region")
    road = [p.stem for p in finished("hires") if roads.stale(p.stem)]; print(f"city cleanup: {len(sf)} windows | cleanup and roads: {len(road)} of {len(finished('hires'))} super-blocks", *road[:12], flush=True)
    if not dry:
        if sf: run("clean.py", "sf")
        if road: run("roads.py", "run")
    c = changed(force); print("zoomed-out views:", "all" if c is None else f"{len(c)} super-blocks", "(more once the steps above have run)" if dry and (sf or road) else "", flush=True)
    if not dry and (c is None or c): run("tiles.py", *(["--all"] if force else []))
    names = min((p.stat().st_mtime_ns for p in (DATA / "names").glob("*.json.gz")), default=0); old = names < max([mt(p) for p in finished("roads")] + [mt(G / "sf_8m.npz") or 0], default=0); print("street names:", "redo" if old else "up to date", flush=True)
    if old and not dry: run("names.py", "labels")
    if CITY and (not (DATA / "raw/lidar/nodes8.json").exists() or not (G / "sf_8m.npz").exists()): return print("0.5 m: skipped, no lidar for it (fetch_lidar.py 8)")
    if not CITY and not dry and fine.every(): run("fetch_photos.py")
    f = fine.stale(); print(f"0.5 m: {len(f)} blocks", flush=True)
    if f and not dry: run("fine.py")
if __name__ == "__main__":
    if set(sys.argv[1:]) - {"--dry", "--all"}: sys.exit(__doc__)
    main("--dry" in sys.argv, "--all" in sys.argv)
