"""RECAST in one call, on a small synthetic city.

Run: uv run python snippets/02_recast.py
"""
from collections import Counter
from datetime import datetime, timedelta

import numpy as np
import polars as pl
from fastmob import Locations, Staypoints
from fastmob.social import recast_from_staypoints

rng = np.random.default_rng(0)
day0 = datetime(2024, 1, 1)
rows = []
for d in range(30):
    for u in range(1000):
        office = u // 10                                   # 100 teams of 10 people
        rows.append((u, 10_000 + office, d, 9))            # same office cell most days
        rows.append((u, int(rng.integers(0, 400)), d, 13))  # a random lunch spot
stays = pl.DataFrame(
    [{"uid": u, "location_id": c,
      "started_at": day0 + timedelta(days=d, hours=h),
      "finished_at": day0 + timedelta(days=d, hours=h, minutes=60)}
     for u, c, d, h in rows if rng.random() < 0.7]         # sparse: 30% of visits unseen
)
cells = stays.select("location_id").unique().with_columns(center_lat=pl.lit(35.0), center_lng=pl.lit(137.0))

result = recast_from_staypoints(
    Staypoints(stays, uid_col="uid"),
    Locations(cells, scope="global", scheme="external"),
    min_minutes_for_encounter=30,
    p_rnd=1e-3, random_replicates=5, seed=42,
)
print("thresholds: persistence", result.persistence_threshold, "overlap", result.overlap_threshold)
print("days observed:", result.time_steps)
print(Counter(result.class_names.to_pylist()))

# Friends per person, counting the people with none.
friend = result.class_names.to_numpy(zero_copy_only=False) == "Friends"
ends = np.concatenate([result.source_users.to_numpy()[friend], result.target_users.to_numpy()[friend]])
per_person = np.bincount(ends, minlength=1000)
print("people with no friend:", int((per_person == 0).sum()), "of", per_person.size)

# Meeting days of each contact = persistence x number of days.
meeting_days = np.rint(result.edge_persistence.to_numpy() * result.time_steps)
print("median meeting days, friends vs random:", np.median(meeting_days[friend]),
      np.median(meeting_days[result.class_names.to_numpy(zero_copy_only=False) == "Random"]))
