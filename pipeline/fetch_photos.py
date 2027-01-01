"""0.5 m colour and near-infrared photos for the blocks a region draws at 0.5 m: USDA NAIP, newest first (public domain).

usage: fetch_photos.py [i_j ...]      512 m squares counted from the region's north-west corner; default: all that are wanted
raw/photo05/{i}_{j}.jpg has the colour, {i}_{j}n.jpg the near-infrared, black where there is no photo.
"""
import sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image
from geo import *
import globe
D = RAW / "photo05"; W, PX = 512, 1024
def get(a):
    i, j = a; out = D / f"{i}_{j}.jpg"
    if out.exists(): return "kept"
    try: o = globe.naip(merc_bbox(-HALF + i * W, -HALF + j * W, W), PX, FILES)
    except Exception as e: return f"FAILED {e!r}"[:200].replace(globe._token[1] or "\0", "***")
    Image.fromarray(o[3]).save(D / f"{i}_{j}n.jpg", quality=88); t = out.with_suffix(".part"); Image.fromarray(o[:3].transpose(1, 2, 0)).save(t, "JPEG", quality=90); t.rename(out); return f"{(o[:3].max(0) > 0).mean():.2f}"
if __name__ == "__main__":
    import hires
    D.mkdir(parents=True, exist_ok=True)
    if SPEC.get("imagery") == "satellite": sys.exit(print("no open photos at this scale here"))
    jobs = [tuple(map(int, a.split("_"))) for a in sys.argv[1:]] or sorted({((x + HALF) // W + a, (z + HALF) // W + b) for x, z in hires.half() for a in range(-1, 3) for b in range(-1, 3) if 0 <= (x + HALF) // W + a < 256 and 0 <= (z + HALF) // W + b < 256})
    todo = [a for a in jobs if not (D / f"{a[0]}_{a[1]}.jpg").exists()]; print(f"{len(todo)} of {len(jobs)} squares to fetch", flush=True); bad = 0
    if todo:
        u = [merc_bbox(-HALF + i * W, -HALF + j * W, W) for i, j in todo]; FILES = globe.naip_list((min(a[0] for a in u), min(a[1] for a in u), max(a[2] for a in u), max(a[3] for a in u))); print(len(FILES), "photos", flush=True)
        with ThreadPoolExecutor(8) as ex:
            for n, (a, r) in enumerate(zip(todo, ex.map(get, todo)), 1):
                bad += r.startswith("FAILED")
                if n % 50 == 0 or r.startswith("FAILED"): print(f"{n}/{len(todo)}", *a, r, flush=True)
    print(f"{len(todo) - bad} fetched, {bad} failed"); sys.exit(bad > 0)
