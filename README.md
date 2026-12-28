# Voxel Bay

A live 3D voxel map of the San Francisco Bay Area that runs in a browser. Terrain, buildings and trees come from
public lidar and aerial imagery; aircraft, BART, weather, tides, currents, bike docks, 911 calls, highway incidents,
earthquakes and traffic cameras update live.

![Berkeley in voxels, with live layers](docs/berkeley.jpg)

## Running it

The voxel tiles are several GB, so they are not in this repository. Build them first (see
[Building the voxels](#building-the-voxels)), then, with Node 22 or newer:

    npm install && npm run build && npm start      # http://localhost:8787
    npm run dev                                    # hot reload, needs `npm start` running too

## How it fits together

| Part | Job |
|---|---|
| `pipeline/` | Downloads public survey data and turns it into voxel tiles, once |
| `server/` | Serves tiles, polls each live feed once for all viewers, pushes updates over SSE |
| `src/` | WebGL client: streams tiles by distance, meshes them in workers, draws live layers |

San Francisco and the built-up East Bay and South Bay are 1 m voxels from USGS lidar. Everywhere else is 8 m voxels
from USGS elevation plus Overture building footprints. The world is 131 km square.

The server listens on localhost only and has no login, so don't expose it to the internet as it is.

## Building the voxels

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
    ../.venv/bin/python hires.py run           # optional: 1 m East Bay and South Bay, streams about 100 GB over a few hours
    ../.venv/bin/python tiles.py

BART also needs its schedule: unzip https://www.bart.gov/dev/schedules/google_transit.zip into `data/gtfs/bart/`.

## Live data

Every dataset and provider is defined in `server/sources.mjs`. The in-app **Data sources** panel lists them
with their health, and switches between providers where there is more than one. Choices are saved in `data/config.json`.
To add a provider, add an entry under that dataset's `providers` whose `run` returns the same fields.

- Aircraft models match the broadcast type and are drawn at real size up close, larger from far away.
- BART train positions are estimated from arrival predictions, and train length (6 or 8 cars) is assumed.
- Muni needs a free 511.org key in `.env` (see `.env.example`). Not yet tested with a real key.
- Water: level follows the nearest NOAA gauge, ocean swell follows the buoy off the Golden Gate, and chop follows
  the wind. Streaks follow NOAA's predicted currents: direction and relative speed are real, the motion is sped up.
- Rain appears when the nearest weather station reports it.

## Known gaps

- Parts of eastern Contra Costa (Antioch, Pittsburg, Brentwood) have no recent lidar in the archive used here. Buildings
  there are extruded map footprints, some with assumed heights, and there are no trees.
- Traffic speeds, events and store foot traffic are not built yet.
- Anything built or demolished since each lidar survey (2010 to 2023, depending on the area) is out of date.
- Lit windows and street lights at night are decorative, not data.

## Data credits

USGS 3D Elevation Program and National Map, USDA NAIP, Overture Maps Foundation (includes OpenStreetMap data,
© OpenStreetMap contributors, ODbL), NOAA, National Weather Service, BART, Caltrans, CHP, DataSF, Bay Wheels, 511 SF Bay,
adsb.lol, adsb.fi, OpenSky Network and Open-Meteo. Each source has its own terms: check them before commercial use.
