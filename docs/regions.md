# Regions: taking the map beyond the Bay Area

The world is cut into 131 km squares. Each is a **region** with its own file, data folder, tiles and address:

| | Bay Area (the first, kept where it was) | Any other region |
|---|---|---|
| Description | `regions/bay.json` | `regions/<id>.json` |
| Working data | `data/` | `data/regions/<id>/` |
| Tiles | `public/tiles/` | `public/regions/<id>/tiles/` |
| Address | `/` | `/r/<id>/` |

`VOXEL_DATA` and `VOXEL_TILES` move the last two to another disk. Downloads stop when the disk has less than
`VOXEL_MIN_FREE_GB` (25) free. `VOXEL_WORKERS` (4) sets how many heavy processes run at once; each takes up to 2.5 GB of memory.

## Adding one

    cd pipeline
    ../.venv/bin/python world.py new placer -120.737 39.02 "Placer County" --within "Placer County"
    ../.venv/bin/python world.py plan placer       # how many km2 at 1 m, and what that will cost
    ../.venv/bin/python world.py build placer      # every step; interrupt it and run it again at will

`new` looks up which USGS lidar surveys cover the square, newest first, whether there are US aerial photos, the time zone, and
the transit timetables published for it, and writes all that to `regions/<id>.json`. Edit the file before building:

- `detail`: which 1 km blocks get 1 m voxels. `within` takes names from the map data, `polygons` takes lon, lat rings; with `all`
  every block in them counts, otherwise only built-up ones. `detail.half` does the same for 0.5 m, and needs lidar.
- `views`: the ready-made views. Their last number, the height of the ground, is filled in.
- `live`: California feeds to switch on (`chp`, `cams` with `caltrans` for the district). Aircraft, weather and earthquakes work everywhere.
- `weather.stations`: US airports for measured weather. Without them a weather model is used.
- `base`: metres above the sea of height 0, for places reaching over 3,276 m. `voxelize.py` says so when one is needed.

Landmark models go in `pipeline/models/<id>/` with `-` as `_`, written the same way as the Bay's. Placer's Foresthill Bridge is the example.

## What the data allows

| | Where there is open lidar | Everywhere else |
|---|---|---|
| Shapes | USGS 3DEP, streamed: 1 m, and 0.5 m in towns | Overture building outlines, extruded; heights where mapped, else a guess from storeys or 5.5 m |
| Ground | the same lidar | Copernicus GLO-30, 30 m, with roofs and trees taken out approximately |
| Trees | the same lidar | Meta and WRI canopy heights, 1 m grid |
| Colour | USGS imagery, 1 m; NAIP 0.6 m with near-infrared in towns | Sentinel-2, 10 m |
| Clean-up, roads, towers, search, lights, timetables | yes | yes, as far as there is data |

The US covers 494 of the 10,118 squares with land to 30% or more by lidar. Much of Europe, Japan, Australia, New Zealand and Canada
publishes lidar too, country by country and mostly as files to download. Those are the next sources to add: a reader
only has to return points the way `points()` in `hires.py` does.

**Paid data.** Nothing here needs any. In the US the free data is as good as what is sold at a modest price. Elsewhere, 30 cm satellite
photos would sharpen colour from 10 m: resellers list roughly $17 to $26 per km2 from the archive
([Geopera](https://geopera.com/blog/how-to-buy-satellite-imagery), [SkyWatch](https://skywatch.com/satellite-imagery-pricing/)), so about
$500 for a historic centre of 25 km2 and far out of reach for whole regions. Ordinary licences are for internal use: showing
derived tiles to the public has to be agreed first. [FABDEM](https://www.fathom.global/insight/fabdem-download/), bare-earth heights, is free for non-commercial use only.

## What it costs

@@COSTS@@

## Why it stays fast however big the world gets

A browser never learns about more than what is in view:

- **Opening a region** takes `root.json`, about 17 KB compressed, in place of the full index, which for the Bay is 1.8 MB. It lists the
  coarse tiles and one version for each 4 km square. The index of a square (`ix/`, up to 37 KB) is fetched when the camera comes near it.
- **Tiles are 2.5 times smaller.** Heights are stored as differences and colour at reduced precision before compression. Heights and
  kinds are exact; colour is off by 1 to 2 steps in 255 on average.
- **Nothing is fetched twice.** Tiles and index pieces are asked for by version and kept by the browser for good. An update changes the
  versions only of the squares it touched.
- **The number of voxels drawn depends on the view,** not on the size of the map: tiles get coarser with distance, and the resolution
  adapts to the computer.
- **Neighbouring regions** appear on the horizon from their coarse tiles only, after the region itself has loaded. Crossing over opens the neighbour
  at the same spot. A page hears only of the 16 nearest regions.
- **The globe** (`/globe`) shows every region at its true place and size over a wire skeleton. Zooming into one opens it, and zooming out of a map leads back.
- **Live feeds** are polled only for regions somebody is looking at, once for all viewers.

Everything but the live feeds is plain files with lasting addresses, so a region can be served by any file host behind a CDN.

Still to do before there are hundreds of regions:

- **Fewer files.** A region has tens of thousands of tiles. Packing each 4 km square into one file, read by byte range, would make uploads
  and copies practical.
- **Coarser levels on the globe.** `/globe` draws each region from its own 1 km level, and keeps 12 loaded at once. Hundreds side by side need
  a few shared levels above that.
- **Build elsewhere.** Building is bound by the connection. The US lidar sits in Amazon's us-west-2, so a machine there would skip the
  slowest part.
