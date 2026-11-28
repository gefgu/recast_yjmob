"""Pings on a 500 m grid -> fastmob Staypoints and a global Locations catalogue.

Synthetic data: three people, two days. Run: uv run python snippets/01_stays_and_cells.py
"""
from datetime import datetime, timedelta

import polars as pl
from fastmob import Locations, Staypoints

day = datetime(2024, 1, 1)
# (uid, cell id, start hour, number of consecutive 30-min pings)
visits = [(u, cell, d * 24 + hour, n)
          for d in range(2)
          for u, cell, hour, n in [(0, 1, 9, 6), (1, 1, 10, 4), (2, 2, 9, 6), (0, 0, 20, 4), (1, 2, 20, 4)]]

stays = pl.DataFrame(
    [{"uid": u, "location_id": c,
      "started_at": day + timedelta(hours=h),
      "finished_at": day + timedelta(hours=h, minutes=30 * n)}   # never stretched to the next ping
     for u, c, h, n in visits]
).sort("uid", "started_at")
cells = pl.DataFrame({"location_id": [0, 1, 2],
                      "center_lat": [35.000, 35.005, 35.010],
                      "center_lng": [137.00, 137.00, 137.00]})

staypoints = Staypoints(stays, uid_col="uid")
locations = Locations(cells, scope="global", scheme="external")   # your own cells, not H3
print(staypoints.df)
print(locations.df)
