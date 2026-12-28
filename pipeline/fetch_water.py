"""Overture water polygons (ocean, bay, lakes, ponds) for the Bay window."""
import duckdb, json, urllib.request
from geo import *
rel = [l["href"] for l in json.load(urllib.request.urlopen("https://stac.overturemaps.org/catalog.json"))["links"] if l["rel"] == "child"]
rel = sorted(h.rstrip("/").split("/")[-2] for h in rel)[-1]
lo0, la1 = lonlat(-HALF, -HALF); lo1, la0 = lonlat(HALF, HALF)
print("release", rel, lo0, la0, lo1, la1, flush=True)
c = duckdb.connect(); c.execute("install httpfs; load httpfs; install spatial; load spatial; set s3_region='us-west-2'; set threads=16; set preserve_insertion_order=false")
c.execute(f"""copy (select subtype, class, is_salt, ST_AsWKB(geometry) wkb
 from read_parquet('s3://overturemaps-us-west-2/release/{rel}/theme=base/type=water/*')
 where bbox.xmin < {lo1} and bbox.xmax > {lo0} and bbox.ymin < {la1} and bbox.ymax > {la0} and ST_GeometryType(geometry) in ('POLYGON','MULTIPOLYGON')) to '{RAW}/water.parquet' (format parquet)""")
print(c.execute(f"select count(*), count(distinct subtype), count(is_salt) from '{RAW}/water.parquet'").fetchall())
