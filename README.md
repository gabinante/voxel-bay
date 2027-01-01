# Voxel Bay

A live 3D voxel map that runs in a browser, starting with the San Francisco Bay Area and able to take in
anywhere on Earth, one [region](docs/regions.md) at a time. Placer County, California is the second. Terrain, buildings and trees come from
public lidar and aerial imagery; aircraft, trains, buses, weather, tides, currents, bike docks, 911 calls, highway incidents,
earthquakes and traffic cameras update live.

![Berkeley in voxels, with live layers](docs/berkeley.jpg)

## Running it

The voxel tiles are several GB, so they are not in this repository. Build them first (see
[Building the voxels](#building-the-voxels)), then, with Node 22 or newer:

    npm install && npm run build && npm start      # http://localhost:8787
    npm run dev                                    # hot reload, needs `npm start` running too

Drag to move, scroll to zoom, right-drag to turn. The compass at the bottom right turns and tilts the view when
dragged and faces north when clicked; "⋯" beside it opens more camera controls. Q/E turn, R/F tilt. "Drag turns" makes a
plain drag turn the view, which is easier on a trackpad. Click the search box, or press /, to jump to a ready-made view or
find a street or place. Zoom all the way out, or use the globe button, to see every region on the globe.

## How it fits together

| Part | Job |
|---|---|
| `pipeline/` | Downloads public survey data and turns it into voxel tiles |
| `server/` | Serves tiles, polls each live feed once for all viewers, pushes updates over SSE |
| `src/` | WebGL client: streams tiles by distance, meshes them in workers, draws live layers |

San Francisco is 0.5 m voxels up close, and the built-up East Bay, South Bay and Peninsula are 1 m, from USGS lidar. Everywhere else is 8 m voxels
from USGS elevation plus Overture building footprints. Each region is 131 km square; neighbours show on the horizon, and the map
crosses into them as you go.

The server listens on localhost only and has no login, so don't expose it to the internet as it is.

## Adding another region

    cd pipeline
    ../.venv/bin/python world.py new placer -120.737 39.02 "Placer County" --within "Placer County"
    ../.venv/bin/python world.py build placer      # then open http://localhost:8787/r/placer/

[docs/regions.md](docs/regions.md) has what data there is where, what it costs in time and disk, and what is left to do.

## Building the voxels

These are the Bay Area's own steps. It has finer sources for San Francisco than `world.py` uses elsewhere.


    uv venv -p 3.12 .venv && uv pip install -p .venv -r requirements.txt
    cd pipeline        # every download resumes if interrupted
    ../.venv/bin/python fetch_lidar.py
    ../.venv/bin/python fetch_rasters.py dem
    ../.venv/bin/python fetch_rasters.py naip
    ../.venv/bin/python fetch_bay_imagery.py
    ../.venv/bin/python fetch_buildings.py
    ../.venv/bin/python fetch_water.py
    ../.venv/bin/python voxelize.py bay        # run bay first: sf matches its colours to it
    ../.venv/bin/python voxelize.py sf         # needs about 12 GB of memory
    ../.venv/bin/python hires.py run           # optional: 1 m East Bay, South Bay and Peninsula, streams about 125 GB over a few hours
    ../.venv/bin/python fetch_streets.py       # roads, bridges, places and areas
    ../.venv/bin/python roads.py fetch         # older surveys of the bay bridges
    ../.venv/bin/python fetch_lidar.py 8       # optional: 0.5 m San Francisco, 10 GB more lidar
    ../.venv/bin/python fetch_noaa_imagery.py  # optional: sharp colour and near-infrared photos for it
    ../.venv/bin/python fetch_sf_imagery.py    # optional: photos where NOAA has none
    ../.venv/bin/python build.py               # lidar cleanup, roads and bridges, and every tile
    ../.venv/bin/python names.py               # street names and search
    ../.venv/bin/python lights.py              # street lights and lit windows
    ../.venv/bin/python fetch_transit.py       # timetables

`build.py` only redoes what has changed, so run it again after any of the steps above it. `build.py --dry` shows what it
would do.

Timetables expire every few months. Run `fetch_transit.py` again when the Data sources panel reports an error for them.

### Landmarks

Lidar makes ragged columns of tall glass towers and broken strings of bridge cables, so 79 landmark models, from the
Golden Gate Bridge to Oakland's Tribune Tower and SFO's control tower, are drawn as code in `pipeline/models/`. `build.py` puts them in place of
the scanned version. Positions, outlines and heights are fitted to the lidar. Windows, colours and small details are
approximate, and some are guesses.

Other buildings over about 30 m, wherever the map is 1 m or finer, are modelled automatically by `towers.py`: mapped outline, flat roof tiers,
and floors and window bays spaced as measured from laser returns where they show. Wall hues, and the spacing where nothing
shows, are invented. It also removes tower cranes that stood beside them outside San Francisco.

`airports.py` clears SFO, Oakland and San Jose airports of the aircraft, jet bridges and floodlight masts that the lidar
caught, since live aircraft are drawn there.

    python survey.py NAME LAT LON 60          # outlines by height, a photo and elevations to draw from
    python landmarks.py build NAME            # turn the model into voxels
    python landmarks.py check NAME out/       # score it against the lidar and draw both side by side

## Live data

Every dataset and provider is defined in `server/sources.mjs`. The in-app **Data sources** panel lists them
with their health, and switches between providers where there is more than one. Choices are saved in `data/config.json`.
To add a provider, add an entry under that dataset's `providers` whose `run` returns the same fields.

- Aircraft models match the broadcast type and are drawn at real size up close, larger from far away.
- BART, Muni, VTA and Caltrain run on their published timetables. BART is shifted by live arrival predictions; the
  others show scheduled positions. Hover over a vehicle to see which. Train lengths are typical, not reported.
- Live Muni needs a free 511.org key in `.env` (see `.env.example`). Not yet tested with a real key.
- Water: level follows the nearest NOAA gauge, ocean swell follows the buoy off the Golden Gate, and chop follows
  the wind. Streaks follow NOAA's predicted currents: direction and relative speed are real, the motion is sped up.
- Rain appears when the nearest weather station reports it.

## Known gaps

- Parts of eastern Contra Costa (Antioch, Pittsburg, Brentwood) have no recent lidar in the archive used here. Buildings
  there are extruded map footprints, some with assumed heights, and there are no trees.
- Traffic speeds, events and store foot traffic are not built yet.
- Anything built or demolished since each lidar survey (2010 to 2023, depending on the area) is out of date.
- Street lights stand where cities publish them; elsewhere they are placed along mapped roads. Which windows are lit is
  a guess from building type and hour, using shares counted from photos of Warsaw.
- Parts of the San Mateo and Richmond bridges were never surveyed and are modelled from published clearances and the
  measured approaches. Bridge piers added by `roads.py` are illustrative.
- The lower deck of San Francisco's double-deck I-80 is missing: lidar cannot see it.

## Data credits

USGS 3D Elevation Program and National Map, Natural Earth, USDA NAIP, Overture Maps Foundation (includes OpenStreetMap data,
© OpenStreetMap contributors, ODbL), NOAA, National Weather Service, BART, SFMTA, VTA, Caltrain, Placer County Transit, Tahoe TART, Roseville
Transit, Auburn Transit, Amtrak, Caltrans, CHP, DataSF, Bay Wheels, 511 SF Bay,
adsb.lol, adsb.fi, OpenSky Network and Open-Meteo. Outside US coverage: Copernicus DEM GLO-30
(produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European
Union and ESA; all rights reserved), ESA WorldCover 2021 Sentinel-2 composites (CC BY 4.0, contains modified Copernicus Sentinel data), and canopy
heights from Meta and the World Resources Institute (CC BY 4.0). NAIP photos via Microsoft's Planetary Computer; timetables found through
the Mobility Database. Each source has its own terms: check them before commercial use.

Muni timetables: reproduced with permission granted by the City and County of San Francisco. The information has been
provided by means of a nonexclusive, limited, and revocable license granted by the City and County of San Francisco. The
City and County of San Francisco does not guarantee the accuracy, adequacy, completeness or usefulness of any
information. The City and County of San Francisco provides this information "as is," without warranty of any kind, express
or implied, including but not limited to warranties of merchantability or fitness for a particular purpose, and assumes
no responsibility for anyone's use of the information.

Street light locations come from public city and county map layers, listed with their terms in `pipeline/lights.py`. Most
state no licence, so check with each city before hosting them publicly; `OPEN_ONLY=1` leaves those out.

Some code is adapted from Warsaw and Portland in voxels by Piotr Migdał, under the MIT licence: see
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
