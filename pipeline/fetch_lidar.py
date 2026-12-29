"""Resumable download of the 2023 USGS SF lidar octree.

usage: fetch_lidar.py [depth]     7 (default): 1 m point spacing, 4 GB. 8: 0.5 m, 10 GB more.
"""
import json, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from geo import *
U = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public/CA_SanFrancisco_1_B23/"
D = RAW / "lidar"; D.mkdir(exist_ok=True, parents=True); MAXD = int(sys.argv[1]) if len(sys.argv) > 1 else 7
def get(p):
    for t in range(8):
        try:
            with urllib.request.urlopen(U + p, timeout=60) as r: return r.read()
        except Exception as e:
            err = e; time.sleep(1 + 2 * t)
    raise err
nodes = {}; todo = ["0-0-0-0"]
with ThreadPoolExecutor(16) as ex:
    while todo:
        nxt = []
        for h in ex.map(lambda k: json.loads(get(f"ept-hierarchy/{k}.json")), todo):
            for k, v in h.items():
                if int(k.split("-")[0]) > MAXD: continue
                if v == -1: nxt.append(k)
                elif v > 0: nodes[k] = v
        todo = nxt
    print(len(nodes), "nodes", sum(nodes.values()), "points", flush=True)
    def dl(k):
        o = D / f"{k}.laz"
        if not o.exists():
            t = o.with_suffix(".part"); t.write_bytes(get(f"ept-data/{k}.laz")); t.rename(o)
        return o.stat().st_size
    tot = 0
    import shutil
    for n, s in enumerate(ex.map(dl, nodes), 1):
        tot += s
        if n % 100 == 0 and shutil.disk_usage(D).free < 25e9: print("stopped: under 25 GB of disk left", flush=True); ex.shutdown(cancel_futures=True); sys.exit(1)
        if n % 300 == 0: print(n, tot // 2**20, "MB", flush=True)
(D / ("nodes.json" if MAXD == 7 else f"nodes{MAXD}.json")).write_text(json.dumps(nodes)); print("done", tot // 2**20, "MB")
