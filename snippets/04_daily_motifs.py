"""Daily mobility motifs with fastmob.

Run: uv run python snippets/04_daily_motifs.py
"""
from datetime import datetime, timedelta

import polars as pl
from fastmob import Locations, Staypoints
from fastmob.measures.individual.motifs import motif_distribution

day = datetime(2024, 1, 1)
home, office, cafe = 1, 2, 3
plans = {
    0: [(home, 0, 8), (office, 9, 17), (home, 18, 24)],                 # there and back
    1: [(home, 0, 8), (office, 9, 17), (cafe, 18, 19), (home, 20, 24)], # a stop after work
    2: [(home, 0, 8), (office, 9, 17), (home, 18, 24)],
}
stays = pl.DataFrame(
    [{"uid": 0, "location_id": c, "started_at": day + timedelta(days=d, hours=a),
      "finished_at": day + timedelta(days=d, hours=b)}
     for d, plan in plans.items() for c, a, b in plan]
)
catalogue = Locations(
    pl.DataFrame({"uid": [0] * 3, "location_id": [home, office, cafe], "center_lat": [35.0] * 3,
                  "center_lng": [137.0] * 3, "purpose": ["home", "work", "other"]}),
    uid_col="uid", scope="user", scheme="external",
)
daily = Staypoints(stays, uid_col="uid").generate_daily_motifs(catalogue)
print(daily)
print(motif_distribution(daily))

n_places = daily["motif_id"] // 2**36  # the id packs the node count above the adjacency bits
print("places per day:", n_places.to_list())
