"""Overture roads, rail, places and bridge/lamp structures for the Bay window.

usage: fetch_streets.py [streets|places|structures|divisions|areas|landuse|land|waters|infra ...]   (default: all)
streets.parquet: name, subtype (road|rail), class, subclass, flags [{values, between}] (is_bridge, is_tunnel, is_link...),
                 levels [{value, between}], widths, surface, speed_limits, wkb (lines, lon/lat); `between` is a 0-1 span of the line
places.parquet: name, category, path (category, broad to narrow), brand (wikidata id), city, confidence, lon, lat.   structures.parquet: name, subtype, class, height, wkb
The rest hold named features only, for the search index (names.py); alt: other names, airport codes.
"""
import json, sys, urllib.request
import duckdb
from geo import *
rel = [l["href"] for l in json.load(urllib.request.urlopen("https://stac.overturemaps.org/catalog.json"))["links"] if l["rel"] == "child"]
rel = sorted(h.rstrip("/").split("/")[-2] for h in rel)[-1]
lo0, la1 = lonlat(-HALF, -HALF); lo1, la0 = lonlat(HALF, HALF)
BOX = f"bbox.xmin < {lo1} and bbox.xmax > {lo0} and bbox.ymin < {la1} and bbox.ymax > {la0}"
ALT = "list_distinct(list_filter(list_concat([source_tags[k] for k in ['iata', 'short_name', 'alt_name', 'official_name', 'loc_name']], map_values(names.common)), lambda v: v is not null)) as alt"
Q = {
 "streets": ("transportation/type=segment", "names.primary as name, subtype, class, subclass, road_flags as flags, rail_flags, level_rules as levels, width_rules as widths, road_surface as surface, speed_limits, ST_AsWKB(geometry) wkb", "subtype in ('road','rail')"),
 "places": ("places/type=place", "names.primary as name, basic_category as category, taxonomy.hierarchy as path, brand.wikidata as brand, addresses[1].locality as city, confidence, ST_X(geometry) lon, ST_Y(geometry) lat", "confidence > 0.6 and names.primary is not null and coalesce(operating_status, 'open') = 'open'"),
 "divisions": ("divisions/type=division", "names.primary as name, subtype, class, population, wikidata, list_transform(hierarchies[1], lambda h: h.name) as path, ST_X(geometry) lon, ST_Y(geometry) lat", "names.primary is not null"),
 "areas": ("divisions/type=division_area", "names.primary as name, subtype, class, ST_AsWKB(geometry) wkb", "country = 'US' and subtype in ('locality','county','neighborhood','macrohood') and class = 'land'"),
 "landuse": ("base/type=land_use", f"names.primary as name, {ALT}, subtype, class, wikidata, ST_AsWKB(geometry) wkb", "names.primary is not null"),
 "land": ("base/type=land", f"names.primary as name, {ALT}, subtype, class, wikidata, ST_AsWKB(geometry) wkb", "names.primary is not null"),
 "waters": ("base/type=water", f"names.primary as name, {ALT}, subtype, class, wikidata, ST_AsWKB(geometry) wkb", "names.primary is not null"),
 "infra": ("base/type=infrastructure", f"names.primary as name, {ALT}, subtype, class, wikidata, ST_AsWKB(geometry) wkb", "names.primary is not null"),
 "structures": ("base/type=infrastructure", "names.primary as name, subtype, class, height, ST_AsWKB(geometry) wkb", "(subtype in ('bridge','pier','tower') or class = 'street_lamp')"),
}
for k in sys.argv[1:] or Q:
    path, cols, extra = Q[k]; theme, typ = path.split("/"); c = duckdb.connect()
    c.execute("install httpfs; load httpfs; install spatial; load spatial; set s3_region='us-west-2'; set threads=8; set preserve_insertion_order=false")
    c.execute(f"copy (select {cols} from read_parquet('s3://overturemaps-us-west-2/release/{rel}/theme={theme}/{typ}/*') where {BOX} and {extra}) to '{RAW}/{k}.parquet' (format parquet)")
    print(k, rel, c.execute(f"select count(*) from '{RAW}/{k}.parquet'").fetchone(), flush=True)
