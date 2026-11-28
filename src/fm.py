"""Build the fastmob objects used by several stages."""

from __future__ import annotations

import polars as pl
from fastmob import Locations, Staypoints

import common as C


def cells() -> pl.DataFrame:
    return pl.read_parquet(C.WORK / "cells.parquet").rename({"lat": "center_lat", "lon": "center_lng"})


def global_locations() -> Locations:
    """One row per 500 m cell of the dataset (not H3)."""
    return Locations(cells(), scope="global", scheme="external")


def merged_staypoints(real_days: bool = False) -> Staypoints:
    """Merged stays. No coordinates: places come from the Locations catalogue.

    Stored times skip the excluded days (for RECAST). ``real_days`` puts later
    stays back on their own day, for anything that looks at weekdays.
    """
    stays = pl.read_parquet(C.WORK / "stays.parquet", columns=["uid", "location_id", "started_at", "finished_at"])
    if real_days:
        origin = pl.lit(C.EPOCH).str.to_datetime(time_unit="us")
        for day in sorted(C.EXCLUDED_DAYS):
            late = pl.col("started_at") >= origin + pl.duration(days=day)
            stays = stays.with_columns(
                pl.when(late).then(pl.col(name) + pl.duration(days=1)).otherwise(pl.col(name)).alias(name)
                for name in ("started_at", "finished_at")
            )
    return Staypoints(stays, uid_col="uid")


def bin_staypoints() -> Staypoints:
    """One 30-min staypoint per ping (input of the home/work rule, see places.py)."""
    pings = pl.read_parquet(C.WORK / "pings.parquet")
    origin = pl.lit(C.EPOCH).str.to_datetime(time_unit="us")
    start = origin + pl.duration(minutes=pl.col("bin").cast(pl.Int64) * C.BIN_MIN, time_unit="us")
    return Staypoints(
        pings.select(
            "uid",
            "location_id",
            started_at=start,
            finished_at=start + pl.duration(minutes=C.BIN_MIN, time_unit="us"),
        ),
        uid_col="uid",
    )


def user_locations() -> Locations:
    """One row per (uid, cell) the user was seen in; location_id is the global cell id."""
    # from pings, not stays: the robustness run drops contact stays, but every visited cell stays a place
    pairs = pl.read_parquet(C.WORK / "pings.parquet", columns=["uid", "location_id"]).unique().sort("uid", "location_id")
    table = pairs.join(cells(), on="location_id", how="left", maintain_order="left")
    return Locations(table, uid_col="uid", scope="user", scheme="external")
