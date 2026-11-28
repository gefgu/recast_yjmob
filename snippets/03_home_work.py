"""Home / work / other with fastmob, and the one thing to watch out for.

fastmob credits a whole stay to the hour at which it *starts*. Pass one
staypoint per 30-min ping so that a long overnight stay counts as night.

Run: uv run python snippets/03_home_work.py
"""
from datetime import datetime, timedelta

import polars as pl
from fastmob import Locations, Staypoints

monday = datetime(2024, 1, 1)
home, office, gym = 1, 2, 3
stays = []
for d in range(5):
    t = monday + timedelta(days=d)
    stays += [
        (home, t + timedelta(hours=18), t + timedelta(hours=32)),     # 18:00 -> 08:00 next day
        (office, t + timedelta(hours=9), t + timedelta(hours=17)),
        (gym, t + timedelta(hours=22), t + timedelta(hours=22.5)),    # a short late visit
    ]
merged = pl.DataFrame(stays, schema=["location_id", "started_at", "finished_at"], orient="row").with_columns(uid=pl.lit(0))

# the same time, cut into 30-min pieces
pieces = (
    merged.with_columns(started_at=pl.datetime_ranges("started_at", "finished_at", "30m", closed="left"))
    .explode("started_at")
    .with_columns(finished_at=pl.col("started_at") + pl.duration(minutes=30))
)
catalogue = Locations(
    pl.DataFrame({"uid": [0, 0, 0], "location_id": [home, office, gym],
                  "center_lat": [35.0, 35.01, 35.02], "center_lng": [137.0] * 3}),
    uid_col="uid", scope="user", scheme="external",
)
for name, table in [("merged stays", merged), ("30-min pieces", pieces)]:
    labelled = catalogue.identify(Staypoints(table.sort("started_at"), uid_col="uid"))
    print(name, dict(labelled.df.select("location_id", "purpose").sort("location_id").iter_rows()))
