"""Sparse pings on a 500 m grid -> stays -> fastmob Staypoints and global Locations.

A stay: successive pings in the same cell, no other cell in between, at most one
hour (2 missing half hours) between neighbours, at least 2 pings, within a day.
Missing half hours inside a stay count as presence; nothing is added after the
last ping.

Synthetic data. Run: uv run python snippets/01_stays_and_cells.py
"""
from datetime import datetime, timedelta

import polars as pl
from fastmob import Locations, Staypoints

# (uid, half-hour slot of one day, cell)
pings = pl.DataFrame(
    [(0, s, 1) for s in (18, 19, 22, 23)]  # a gap of 2 half hours: still one stay
    + [(0, 30, 1)]                         # 6 half hours later: a single ping, not a stay
    + [(1, s, 1) for s in (20, 21)]
    + [(2, 18, 1), (2, 19, 2), (2, 20, 1)],  # another cell in between: no stay at all
    schema=["uid", "slot", "location_id"], orient="row",
).sort("uid", "slot")

new_run = (
    (pl.col("uid") != pl.col("uid").shift())
    | (pl.col("location_id") != pl.col("location_id").shift())
    | (pl.col("slot") - pl.col("slot").shift() > 3)
).fill_null(True)
midnight = pl.lit(datetime(2000, 1, 3))
stays = (
    pings.with_columns(run=new_run.cum_sum())  # with several days, also cut at midnight
    .group_by("run", maintain_order=True)
    .agg(pl.col("uid").first(), pl.col("location_id").first(),
         first=pl.col("slot").first(), last=pl.col("slot").last(), n_pings=pl.len())
    .filter(pl.col("n_pings") >= 2)
    .select("uid", "location_id",
            started_at=midnight + pl.duration(minutes=30 * pl.col("first")),
            finished_at=midnight + pl.duration(minutes=30 * (pl.col("last") + 1)))
)
cells = pl.DataFrame({"location_id": [1, 2], "center_lat": [10.000, 10.005], "center_lng": [20.0, 20.0]})

staypoints = Staypoints(stays, uid_col="uid")
locations = Locations(cells, scope="global", scheme="external")   # your own cells, not H3
print(staypoints.df)
print(locations.df)
