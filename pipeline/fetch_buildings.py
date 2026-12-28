"""Overture building footprints + heights for the whole Bay window, written to parquet."""
import duckdb, json, urllib.request
from geo import *
rel = [l["href"] for l in json.load(urllib.request.urlopen("https://stac.overturemaps.org/catalog.json"))["links"] if l["rel"] == "child"]
rel = sorted(h.rstrip("/").split("/")[-2] for h in rel)[-1]
lo0, la1 = lonlat(-HALF, -HALF); lo1, la0 = lonlat(HALF, HALF)
print("release", rel, lo0, la0, lo1, la1, flush=True)
c = duckdb.connect(); c.execute("install httpfs; load httpfs; install spatial; load spatial; set s3_region='us-west-2'; set threads=16; set preserve_insertion_order=false")
c.execute(f"""copy (select height, num_floors, class, ST_AsWKB(geometry) wkb
 from read_parquet('s3://overturemaps-us-west-2/release/{rel}/theme=buildings/type=building/*')
 where bbox.xmin between {lo0} and {lo1} and bbox.ymin between {la0} and {la1}) to '{RAW}/buildings.parquet' (format parquet)""")
print(c.execute(f"select count(*), count(height), count(num_floors) from '{RAW}/buildings.parquet'").fetchall())
