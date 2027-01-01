"""Tree heights for the whole region at 8 m, from Meta and WRI's 1 m map: data/raw/canopy8.npy, whole metres."""
import numpy as np
from geo import *
import globe
n = BAY["size"] // BAY["cell"]; a = globe.canopy_coarse(merc_bbox(BAY["x0"], BAY["z0"], BAY["size"]), n); RAW.mkdir(parents=True, exist_ok=True); np.save(RAW / "canopy8.npy", a); print(f"trees on {(a >= 3).mean():.0%} of the region")
